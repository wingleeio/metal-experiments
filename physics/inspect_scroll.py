#!/usr/bin/env python3
"""Read only the macOS browser wheel paths. No input generation or process attachment."""

import argparse
import json
import math
import os
from pathlib import Path
import plistlib
import re
import struct
import subprocess as sp
import sys
import tempfile

from device_curves import NAMES

SYSTEM = Path("/System/Library")
SAFARI = Path("/Applications/Safari.app")
SF = SYSTEM / "PrivateFrameworks/Safari.framework/Versions/A/Safari"
WK = SYSTEM / "Frameworks/WebKit.framework/Versions/A/WebKit"
WC = WK.parent / "Frameworks/WebCore.framework/Versions/A/WebCore"
AK = SYSTEM / "Frameworks/AppKit.framework/Versions/C/AppKit"
APPKIT_FILTER = "NSScrollingPredominantAxisFilter"
MOM = "MomentumEventDispatcher"
AXIS = "filterInputDelta:timestamp:outputDelta:velocity:"
CHROME = Path("/Applications/Google Chrome.app")


def run(*args):
    return sp.check_output(args, encoding="utf-8", errors="replace", env={**os.environ, "LC_ALL": "C"})


def info(plist):
    with plist.open("rb") as f:
        return plistlib.load(f)


def uuid(binary, arch):
    out = run("dyld_info", "-arch", arch, "-uuid", binary)
    values = re.findall(r"\b[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\b", out)
    if len(values) != 1:
        raise RuntimeError(f"Cannot identify {binary.name} {arch}")
    return values[0].upper()


def metadata(app, arch):
    details = info(app / "Contents/Info.plist")
    exe = app / "Contents/MacOS" / details["CFBundleExecutable"]
    sig = sp.run(["codesign", "-dv", "--verbose=2", app], text=True, capture_output=True, check=True)
    team = re.search(r"^TeamIdentifier=(.*)$", sig.stderr, re.M)
    return exe, dict(
        bundle=details["CFBundleIdentifier"],
        version=details["CFBundleShortVersionString"],
        build=details["CFBundleVersion"],
        uuid=uuid(exe, arch),
        arch=arch,
        signing_team=team[1] if team and team[1] != "not set" else None,
    )


def literal_refs(instructions, kinds="sd"):
    """Find scalar page-relative reads immediately after the page load."""
    # dyld_info annotates a relative page number. llvm-objdump prints the address directly.
    refs = []
    for a, b in zip(instructions, instructions[1:]):
        page = re.fullmatch(r"adrp (x\d+), (?:-?\d+ ; )?(0x[0-9a-fA-F]+)", a)
        load = re.match(r"ldr ([" + kinds + "])\d+, \[(x\d+)(?:, #(0x[0-9a-f]+))?\]", b)
        if page and load and page[1] == load[2]:
            refs.append((int(page[2], 16) + int(load[3] or "0", 16), load[1]))
    return refs


def literals(binary, section, instructions):
    refs = literal_refs(instructions)
    data = literal_bytes(
        binary, section, {a + i for a, kind in refs for i in range(4 if kind == "s" else 8)}
    )
    values = []
    for addr, kind in refs:
        keys = range(addr, addr + (4 if kind == "s" else 8))
        if all(i in data for i in keys):
            values.append(struct.unpack("<f" if kind == "s" else "<d", bytes(data[i] for i in keys))[0])
    return values


def literal_bytes(binary, section, wanted):
    data = {}
    if wanted:
        out = run("dyld_info", "-section_bytes", "__TEXT", section, binary)
        # A symbol boundary can split a literal or cause a row to start at an unaligned address.
        for row in out.splitlines():
            if not row.startswith("0x") or ":" not in row:
                continue
            addr, digits = row.split(":", 1)
            base = int(addr, 16)
            if not any(a in wanted for a in range(base, base + 16)):
                continue
            for i, byte in enumerate(bytes.fromhex(digits)):
                if base + i in wanted:
                    data[base + i] = byte
    return data


def fallback_curve(methods):
    # Require the failed-optional branch, two consecutive vector loads and a
    # store to the same result slot as the successful native curve path.
    code = select(methods, "WebPageProxy41cacheWheelEventScrollingAccelerationCurve")
    (start,) = (
        i for i, op in enumerate(code) if "ScrollingAccelerationCurve20fromNativeWheelEvent" in op
    )
    block = code[start : start + 16]
    if (
        not contains(block, "ldrb ", "cmp w8, #0x1", "b.ne ", "ldp q0, q1, [sp]")
        or block.count("stp q0, q1, [sp, #0x40]") != 2
    ):
        raise ValueError("Review native versus fallback curve selection")
    first, second = literal_refs(block, "q")
    address = first[0]
    if second[0] != address + 16:
        raise ValueError("Expected eight contiguous curve parameters")
    keys = range(address, address + 32)
    raw = literal_bytes(WK, "__const", set(keys))
    return dict(zip(NAMES, struct.unpack("<8f", bytes(raw[k] for k in keys))))


def close(values, expected):
    return any(math.isclose(x, expected, rel_tol=2e-7) for x in values)


def contains(code, *patterns):
    return all(any(x in line for line in code) for x in patterns)


def count(code, pattern):
    return sum(bool(re.search(pattern, line)) for line in code)


def cg_fields():
    sdk = Path(run("xcrun", "--sdk", "macosx", "--show-sdk-path").strip())
    header = (
        sdk / "System/Library/Frameworks/CoreGraphics.framework/Headers/CGEventTypes.h"
    ).read_text()
    return {
        int(n): key
        for key, n in re.findall(
            r"kCGScrollWheelEvent(IsContinuous|ScrollCount|(?:Point)?DeltaAxis[12])\s*=\s*(\d+)", header
        )
    }


def chrome_paths(thin, handoff=False):
    # Anchor at two Objective-C methods. Only consider their shared direct calls up to the first return.
    objc = run("dyld_info", "-objc", thin)
    stubs = run(
        "dyld_info", "-section", "__TEXT", "__stubs", "-section", "__TEXT", "__objc_stubs", thin
    )
    names = {int(addr, 16): key for key, addr in re.findall(r"^(\S+):\n(0x[0-9a-fA-F]+)", stubs, re.M)}

    def read(address, size, until_return=False):
        result = []
        lines = run(
            "xcrun",
            "llvm-objdump",
            "--no-show-raw-insn",
            "-d",
            "--start-address=" + hex(address),
            "--stop-address=" + hex(address + size),
            thin,
        )
        for line in lines.splitlines():
            clean = " ".join(line.split()).split(" <")[0].split(" ;")[0]
            if not re.match(r"^[0-9a-f]+: ", clean):
                continue
            op = clean.split(": ", 1)[1]
            call = re.fullmatch(r"bl (0x[0-9a-f]+)", op)
            if call:
                op = "bl " + names.get(int(call[1], 16), call[1])
            result.append(op)
            if until_return and op == "ret":
                break
        return result

    def method(selector):
        hit = re.search(r"(0x[0-9A-Fa-f]+)\s+-\[RenderWidgetHostViewCocoa " + selector + r"\]", objc)
        if not hit:
            raise RuntimeError("Missing RenderWidgetHostViewCocoa " + selector)
        return read(int(hit[1], 16), 0x280, True)

    def direct(seq):
        return [int(op[3:], 16) for op in seq if re.fullmatch(r"bl 0x[0-9a-f]+", op)]

    wheel = method("scrollWheel:")
    monitor = method("shortCircuitScrollWheelEvent:")
    shared = [dest for dest in direct(wheel) if dest in direct(monitor)]
    if len(shared) != 2 or shared != [x for x in direct(monitor) if x in shared]:
        raise RuntimeError("Wheel helper call structure changed. Review both methods manually.")
    # The discrete-device branch follows the first ret and joins the phase handling.
    builder = read(shared[0], 0x260)
    if "bl __Unwind_Resume" in builder:
        builder = builder[: builder.index("bl __Unwind_Resume")]
    got = []
    for prev, op in zip(builder, builder[1:]):
        m = re.fullmatch(r"mov w1, #(0x[0-9a-f]+)", prev)
        if op == "bl _CGEventGetIntegerValueField" and m:
            got.append(int(m[1], 16))
    fields = cg_fields()
    named = [fields.get(i, "unknown") for i in got]
    rail = read(shared[1], 0xC0)
    literal = literals(thin, "__literals", rail)
    helpers = direct(rail)
    mul, add = [read(h, 0x30, True) for h in helpers] if len(helpers) == 2 else ([], [])
    checks = {
        "local_monitor_and_phase": contains(
            wheel, "$phase", "$addLocalMonitorForEventsMatchingMask:handler:"
        ),
        "monitor_removal": contains(monitor, "$removeMonitor:"),
        "timestamp_cg_phase_momentum": contains(
            builder, "$timestamp", "$CGEvent", "$phase", "$momentumPhase"
        ),
        "continuous_xy_then_discrete_yx": named
        == ["IsContinuous", "PointDeltaAxis2", "PointDeltaAxis1", "DeltaAxis1", "DeltaAxis2"],
        "integer_to_float": count(builder, r"^scvtf s\d+, x0") == 4,
        "tick_divisor_40": contains(builder, "#0x42200000") and count(builder, r"^fdiv s") == 2,
        "discrete_delta_times_40": contains(builder, "$deltaX", "$deltaY", "#0x4044000000000000")
        and count(builder, r"^fmul d") == 2,
        "rail_phase_gate_and_begin_reset": contains(rail, "orr ", "cbnz ", "#0x1", "str xzr,")
        and count(rail, r"^fcmp .*#0\.0") == 2,
        "rail_two_component_multiply_0.8": close(literal, 0.8) and contains(mul, "fmul.2s"),
        "rail_accumulate_absolute": contains(rail, "fabs.2s") and count(add, r"^fadd s") == 2,
        "rail_min_doubled_strictly_greater": count(rail, r"^fcsel s") == 2
        and contains(rail, "fadd s3, s3, s3", "fcmp s3, s2", "b.gt "),
    }
    if handoff:
        from handoff import handoff_checks, edge_checks

        checks.update(handoff_checks(thin, read))
        checks.update(edge_checks(thin, read, names, literal_refs))
    return dict(shared_helpers=len(shared), fields=dict(zip(named, got)), checks=checks)


def chrome(app, handoff=False):
    exe, meta = metadata(app, "arm64")
    name = exe.name
    if name not in ("Google Chrome", "Google Chrome for Testing"):
        raise RuntimeError("Expected a Chrome application bundle")
    framework = (
        app
        / "Contents/Frameworks"
        / (name + " Framework.framework")
        / "Versions/Current"
        / (name + " Framework")
    )
    meta["framework_uuid"] = uuid(framework, "arm64")
    if handoff and (meta["version"], meta["framework_uuid"]) != (
        "159.0.8154.113",
        "4C4C4448-5555-3144-A16B-7544B60BF9D8",
    ):
        raise ValueError(
            "The deeper wheel queue check is pinned to the Chrome 159.0.8154.113 arm64 framework."
        )
    with tempfile.TemporaryDirectory(prefix="wheel-path-") as folder:
        if len(run("lipo", "-archs", framework).split()) > 1:
            thin = Path(folder) / "ChromeFramework"
            sp.run(["lipo", framework, "-thin", "arm64", "-output", thin], check=True)
        else:
            thin = framework
        return {**meta, **chrome_paths(thin, handoff)}


def apple_methods(binary, pattern):
    """Stream the shared cache through a fixed method-name filter. Do not persist disassembly."""
    select = "/^[^0].*:$/ {on=($0 ~ query)} on {print}"
    with sp.Popen(["dyld_info", "-arch", "arm64e", "-disassemble", binary], stdout=sp.PIPE) as process:
        try:
            data = sp.check_output(
                ["/usr/bin/awk", "-v", "query=" + pattern, select],
                stdin=process.stdout,
                env={**os.environ, "LC_ALL": "C"},
            )
        finally:
            process.stdout.close()
        if process.wait():
            raise RuntimeError("Failed reading " + binary.name)
    return parse_methods(data.decode("utf-8", "replace"))


def parse_methods(text):
    result = {}
    current = None
    for line in text.splitlines():
        if line.startswith("0x"):
            if current is not None:
                current.append(" ".join(line.split()[1:]))
        elif line.endswith(":"):
            current = result.setdefault(line[:-1], [])
    return result


def select(methods, fragment):
    return [op for name, code in methods.items() if fragment in name for op in code]


def gain_and_edges(app, w, c):
    """Check WebKit gain and trace both edge directions into AppKit, separately from inertia."""
    gain = select(w, "ScrollingAccelerationCurve18accelerationFactor")
    effect = select(c, "ScrollingEffectsController16handleWheelEvent")
    rubber = select(c, "ScrollAnimationRubberBand16serviceAnimation")
    forward = app.get("__NSElasticDeltaForReboundDelta", [])
    inverse = app.get("__NSReboundDeltaForElasticDelta", [])
    timed = app.get("__NSElasticDeltaForTimeDelta", [])
    decay = app.get("__NSElasticDeltaForTimeDelta2", [])
    stiffness = app.get("_NSScrollViewRubberbandStiffness", [])
    maximum = app.get("_NSScrollViewScrollVelocityMax", [])
    return {
        "gain_normalization_67_and_96_over_67": contains(
            gain, "computeIntermediateValuesIfNeeded", "#0x42860000", "fmul s0, s0, s1"
        )
        and count(gain, "^fdiv s") == 2
        and close(literals(WK, "__const", gain), 96 / 67),
        "gain_quartic_tangent_and_root": count(gain, "^bl _pow$") == 2
        and contains(gain, "#4.00000000", "#3.00000000", "fsqrt s0, s0")
        and count(gain, "^fcmp s") == 3
        and count(gain, "^fmadd s") == 2,
        "edge_appkit_calls_for_both_axes": count(effect, "^bl __NSElasticDeltaForReboundDelta$") == 2
        and count(effect, "^bl __NSReboundDeltaForElasticDelta$") == 2
        and count(rubber, "^bl __NSElasticDeltaForTimeDelta$") == 2
        and count(rubber, "^fneg s1, s1$") == 2,
        "edge_stiffness_default_20_and_inverse": contains(
            stiffness, "#20.00000000", "__NSGetCGFloatAppConfig"
        )
        and contains(
            forward,
            "_NSScrollViewRubberbandStiffness",
            "#1.00000000",
            "fcsel d0, d1, d0, mi",
            "fdiv d0, d8, d0",
        )
        and contains(inverse, "_NSScrollViewRubberbandStiffness", "fmul d0, d8, d0"),
        "edge_default_amplitude_period_and_damping": contains(
            timed, "_NSScrollViewRubberbandStiffness", "b __NSElasticDeltaForTimeDelta2"
        )
        and literals(AK, "__const", decay) == [0.31, 1.6]
        and count(decay, "^bl __NSGetCGFloatAppConfig$") == 2
        and contains(
            decay,
            "fnmul d1, d8, d11",
            "fdiv d0, d1, d0",
            "bl _exp",
            "fmadd d0, d0, d12, d9",
            "fmul d0, d11, d0",
        ),
        "edge_velocity_limit_default_20000": literals(AK, "__const", maximum) == [20000.0]
        and contains(maximum, "__NSGetCGFloatAppConfig")
        and count(decay, "^bl _NSScrollViewScrollVelocityMax$") == 2
        and count(decay, "^fcsel d") == 2,
        "edge_quantization_eighth_and_half_ties": contains(
            rubber,
            "frinta.2s",
            "fabd.2s",
            "#0x3e, lsl #24",
            "#0xbf, lsl #24",
            "#0x3f, lsl #24",
            "frintp.2s",
            "frintm.2s",
        ),
        "edge_zero_both_and_after_24ms": count(rubber, "^fcmp s0, #0.0$") >= 2
        and contains(rubber, "fcmp d8, d0", "cset w20, gt")
        and close(literals(WC, "__const", rubber), 0.024),
    }


def tail_checks(wheel, consume, display):
    # These sequences are confined to this installed WebKit build. The same
    # structure offsets must be written in the builder and read during service.
    def adjacent(ops, *tokens):
        return any(
            all(ops[i + j].startswith(prefix) for j, prefix in enumerate(tokens))
            for i in range(len(ops) - len(tokens) + 1)
        )

    def both_components(branch):
        return any(
            a == "fcmp s3, s0" and b.startswith(branch) and c == "fcmp s12, s0" and b == d
            for a, b, c, d in zip(wheel, wheel[1:], wheel[2:], wheel[3:])
        )

    def gap(current, extra, source):
        # The conditional select is an unsigned max. The complement and add
        # implement maxGap - currentGap - 1 while the same input is pending.
        return (
            adjacent(wheel, f"sub {extra}, {extra}, #0x1", f"add {current}, {current}, #0x1")
            and adjacent(
                wheel,
                f"cmp w9, {current}",
                f"csel w8, w9, {current}, hi",
                f"cmp {current}, w9",
                "b.hs ",
                f"mvn w9, {current}",
                f"add {extra}, w8, w9",
                f"add {current}, {current}, #0x1",
            )
            and adjacent(wheel, f"mov {extra}, #0x0", f"add {source}, {source}, #0x1")
        )

    return {
        "tail_two_components_same_gate_and_loop": both_components("b.pl ") and both_components("b.gt "),
        "tail_round_and_subtract_carry_per_axis": contains(
            wheel, "fadd s12, s2, s0", "fadd s11, s0, s1", "frinta s0, s12", "frinta s0, s11"
        )
        and adjacent(wheel, "fsub s1, s12, s8", "fsub s0, s11, s9", "stp s0, s1, [sp, #0x4c]"),
        "tail_two_minimum_gap_accumulators": gap("w28", "w25", "x22") and gap("w27", "w24", "x26"),
        "tail_switch_on_builder_delay": "str d0, [x19, #0x320]" in wheel
        and adjacent(consume, "fsub d0, d0, d1", "ldr d1, [x19, #0x320]", "fcmp d0, d1", "b.pl "),
        "before_tail_interpolate_reference_pair": close(literals(WK, "__const", consume), 1 / 60)
        and contains(consume, "fdiv d0, d0, d1", "fcvtmu x9, s0", "fsub.2s", "fmla.2s"),
        "tail_one_paired_read_per_matching_refresh": count(display, "consumeDeltaForCurrentTime") == 1
        and adjacent(display, "cmp w20, w0", "b.ne ")
        and "str w8, [x19, #0x31c]" in wheel
        and adjacent(
            consume,
            "ldr w8, [x19, #0x328]",
            "ldr w9, [x19, #0x31c]",
            "cmp w9, w8",
            "b.ls ",
            "add w9, w8, #0x1",
            "str w9, [x19, #0x328]",
            "ldr x9, [x19, #0x310]",
            "add x8, x9, x8, lsl #3",
            "ldp s0, s1, [x8]",
        ),
    }


def safari_checks(files):
    s, app, w, c = files
    wrapper = select(s, "BrowserWKView scrollWheel:")
    event = select(w, "WebEventFactory19createWebWheelEvent")
    delta = select(c, "getWheelEventDeltas")
    axis = select(c, "WheelEventDeltaFilterMac15updateFromEvent")
    axis_init = select(app, APPKIT_FILTER + " init]")
    axis_filter = select(app, APPKIT_FILTER + " " + AXIS + "]")
    cache = select(w, "WebPageProxy41cacheWheelEventScrollingAccelerationCurve")
    remote = select(w, "RemoteLayerTreeEventDispatcher16handleWheelEvent")
    dispatch = select(w, "15EventDispatcher10wheelEvent")
    remote_filter = select(w, "RemoteLayerTreeEventDispatcher24internalHandleWheelEvent")
    wheel = select(w, MOM + "16handleWheelEvent")
    history = select(w, MOM + "33didReceiveScrollEventWithInterval")
    display = select(w, MOM + "17displayDidRefresh")
    consume = select(w, MOM + "26consumeDeltaForCurrentTime")
    values = literals(WK, "__const", wheel)
    wc_values = literals(WC, "__const", axis)
    fields = cg_fields()

    def scroll_count(axis, point):
        method = select(app, "NSEvent scrollingDelta" + axis + "]")
        seen = []
        for a, b in zip(method, method[1:]):
            m = re.fullmatch(r"mov w1, #(0x[0-9a-f]+)", a)
            if m and b in ("bl _CGEventGetIntegerValueField", "bl _CGEventGetDoubleValueField"):
                seen.append(fields.get(int(m[1], 16)))
        return (
            seen == ["ScrollCount", point, point]
            and contains(method, "$hasPreciseScrollingDeltas", "_NSGetBoolAppConfig", "frintm")
            and count(method, "^cmp x19, #0x3$") == 2
            and count(method, "#0x4059000000000000") == 2
            and count(method, "^fdiv ") == count(method, "^fmul ") == 2
        )

    return {
        "appkit_point_x_count_3_scale_100_and_floor": scroll_count("X", "PointDeltaAxis2"),
        "appkit_point_y_count_3_scale_100_and_floor": scroll_count("Y", "PointDeltaAxis1"),
        "safari_view_delegation_and_momentum": contains(
            wrapper, "$handleScrollEvent:", "$momentumPhase"
        ),
        "webkit_wheel_phase_and_direction": contains(
            event, "getWheelEventDeltas", "$phase", "$momentumPhase", "$isDirectionInvertedFromDevice"
        ),
        "webkit_hid_xy": contains(event, "_CGEventCopyIOHIDEvent")
        and count(event, "^bl _IOHIDEventGetFloatValue$") == 2,
        "webkit_unaccelerated_xy_and_hid_time": contains(
            event,
            "$_unacceleratedScrollingDeltaX",
            "$_unacceleratedScrollingDeltaY",
            "_IOHIDEventGetTimeStamp",
            "_IOHIDEventGetScrollMomentum",
        ),
        "webcore_precise_and_discrete": contains(
            delta,
            "$hasPreciseScrollingDeltas",
            "$scrollingDeltaX",
            "$scrollingDeltaY",
            "$deltaX",
            "$deltaY",
        ),
        "webcore_filter_and_reset": contains(axis, "$" + AXIS, "$reset", "fdiv.2s"),
        "webcore_interval_literal_1ms": close(wc_values, 0.001),
        "appkit_default_mode_3_to_4": contains(axis_init, "mov w8, #0x3", "str x8, [x19, #0x8]")
        and contains(
            axis_filter,
            "$predominantAxisMode",
            "mov w8, #0x4",
            "cmp x0, #0x3",
            "csel x23, x8, x0, eq",
            "cmp x23, #0x4",
        ),
        "appkit_compare_magnitudes": count(axis_filter, r"^fabs d") == 2
        and contains(
            axis_filter,
            "fcmp d0, d1",
            "fcsel d8, d2, d8, lt",
            "fcsel d10, d10, d2, lt",
            "stp d10, d8, [x21]",
        ),
        "appkit_delta_history_and_velocity": contains(
            axis_filter, "$addDelta:withTimestamp:", "$filteredVelocity"
        ),
        "remote_delta_and_velocity_branches": contains(
            remote_filter,
            "shouldApplyFilteringForEvent",
            "eventCopyWithFilteredDeltas",
            "eventCopyWithVelocity",
        ),
        "preference_and_curve_lookup": contains(
            cache, "momentumScrollingAnimatorEnabledKey", "getBoolValueForKey", "fromNativeWheelEvent"
        ),
        "remote_calls_momentum": contains(remote, MOM + "16handleWheelEvent"),
        "webprocess_calls_momentum": contains(dispatch, MOM + "16handleWheelEvent"),
        "momentum_stop_curve_display": contains(
            wheel,
            "didEndMomentumPhase",
            "scrollingAccelerationCurveForPage",
            "displayProperties",
            "startDisplayLink",
        ),
        "history_four_positive_tests": count(history, r"^cset w\d+, gt$") == 4
        and count(history, r"^fcmp s\d+, #0\.0$") == 4,
        "history_two_half_second_checks": count(history, r"^fmov d\d+, #0\.50+$") == 2,
        "history_two_size_ten_checks": count(history, r"^cmp x\d+, #0xa$") == 2,
        "intervals_1ms_150ms": close(values, 0.001) and close(values, 0.15),
        "curve_60_and_inverse": contains(wheel, "#0x42700000") and close(values, 1 / 60),
        "velocity_magnitude_and_250": contains(wheel, "_hypotf", "#0x437a0000"),
        "decay_0.975_slope_minus_0.065": close(values, 0.975)
        and close(values, -0.065)
        and contains(wheel, "fmadd"),
        "power_exponent_1_over_60_over_8ms": close(values, (1 / 60) / 0.008)
        and contains(wheel, "bl _pow"),
        "gain_literals_and_two_axis_calls": close(values, -955 / 65536)
        and close(values, 98369 / 65536)
        and count(wheel, "ScrollingAccelerationCurve18accelerationFactor") == 2,
        **tail_checks(wheel, consume, display),
        "tail_6_and_half": count(wheel, r"^fmov s\d+, #6\.0+$") >= 1
        and count(wheel, r"^fmov s\d+, #0\.50+$") >= 1,
        "two_sort_directions": contains(wheel, "sort", "greaterIvE", "lessIffE"),
        "refresh_consume_emit_and_stop": contains(
            display,
            "consumeDeltaForCurrentTime",
            "dispatchSyntheticMomentumEvent",
            "didEndMomentumPhase",
        ),
        "elapsed_time_round_and_increment": contains(
            consume, "MonotonicTime3now", "frinta", "add w9, w8, #0x1"
        ),
    }


def safari():
    exe, meta = metadata(SAFARI, "arm64e")
    files = [
        (SF, "BrowserWKView scrollWheel:"),
        (
            AK,
            APPKIT_FILTER
            + " (init|filterInputDelta:timestamp:outputDelta:velocity:)|NSEvent scrollingDelta[XY]"
            + "|NSElasticDeltaFor(ReboundDelta|TimeDelta)|NSReboundDeltaForElasticDelta"
            + "|NSScrollView(RubberbandStiffness|ScrollVelocityMax)",
        ),
        (
            WK,
            "WebEventFactory19createWebWheelEvent|MomentumEventDispatcher(16handleWheelEvent|17displayDidRefresh|26consumeDeltaForCurrentTime|33didReceiveScrollEventWithInterval)|WebPageProxy41cacheWheelEventScrollingAccelerationCurve|RemoteLayerTreeEventDispatcher(16handleWheelEvent|24internalHandleWheelEvent)|15EventDispatcher10wheelEvent|ScrollingAccelerationCurve18accelerationFactor",
        ),
        (
            WC,
            "getWheelEventDeltas|WheelEventDeltaFilterMac15updateFromEvent|ScrollAnimationRubberBand16serviceAnimation|ScrollingEffectsController16handleWheelEvent",
        ),
    ]
    meta["frameworks"] = {}
    code = []
    for binary, pattern in files:
        print("Reading", binary.name, file=sys.stderr, flush=True)
        meta["frameworks"][binary.name] = dict(
            uuid=uuid(binary, "arm64e"),
            build=info(binary.parent / "Resources/Info.plist")["CFBundleVersion"],
        )
        code.append(apple_methods(binary, pattern))
    checks = safari_checks(code)
    checks.update(gain_and_edges(*code[1:]))
    meta["fallback_curve"] = fallback_curve(code[2])
    checks["fallback_curve_parameters"] = list(meta["fallback_curve"].values()) == [
        0.9249954223632812,
        0.75,
        0,
        0,
        6.299995422363281,
        12,
        400,
        60,
    ]
    for caller, callee in ((exe, SF), (SF, WK), (SF, AK), (WK, WC)):
        libs = run("dyld_info", "-arch", "arm64e", "-linked_dylibs", caller)
        key = ("launcher" if caller == exe else caller.name) + "_links_" + callee.name
        checks[key] = any(line.endswith(str(callee)) for line in libs.splitlines())
    return {**meta, "checks": checks}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--safari", action="store_true", help="Read Safari and the installed shared frameworks"
    )
    p.add_argument(
        "--chrome", type=Path, nargs="?", const=CHROME, help="Read Chrome.app or supply its path"
    )
    p.add_argument(
        "--handoff",
        action="store_true",
        help="Follow phase and wheel queue branches in Chrome Stable 159.0.8154.113",
    )
    p.add_argument("--out", type=Path, help="New JSON file for metadata and checks")
    opts = p.parse_args()
    if opts.handoff and not opts.chrome:
        p.error("--handoff requires --chrome")
    if not opts.safari and not opts.chrome:
        p.error("Choose --safari and/or --chrome [app path]")
    if opts.out and opts.out.exists():
        p.error("Choose a fresh output file")
    data = dict(
        format=1,
        os=run("sw_vers", "-productVersion").strip(),
        build=run("sw_vers", "-buildVersion").strip(),
    )
    if opts.chrome:
        data["chrome"] = chrome(opts.chrome.resolve(), opts.handoff)
    if opts.safari:
        data["safari"] = safari()
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    if opts.out:
        with opts.out.open("x") as f:
            f.write(text)
    else:
        print(text, end="")
    failures = [
        k + "." + name
        for k in ("chrome", "safari")
        for name, value in data.get(k, {}).get("checks", {}).items()
        if not value
    ]
    if failures:
        raise SystemExit("Review this build. Missing signatures include " + ", ".join(failures))


if __name__ == "__main__":
    main()
