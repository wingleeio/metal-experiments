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
        from placement import placement_checks
        from queueing import chrome_checks as merge_checks

        checks.update(handoff_checks(thin, read))
        checks.update(edge_checks(thin, read, names, literal_refs))
        checks.update(placement_checks(thin, read))
        checks.update(merge_checks(thin, read))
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


def apple_methods(binary, pattern, starts=None):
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
    return parse_methods(data.decode("utf-8", "replace"), starts)


def parse_methods(text, starts=None):
    result = {}
    method = ""
    current = None
    for line in text.splitlines():
        if line.startswith("0x"):
            if current is not None:
                fields = line.split()
                if starts is not None:
                    address = int(fields[0], 16)
                    if starts.setdefault(method, address) + 4 * len(current) != address:
                        raise ValueError("Non-contiguous code in " + method)
                current.append(" ".join(fields[1:]))
        elif line.endswith(":"):
            method = line[:-1]
            current = result.setdefault(method, [])
    return result


def select(methods, fragment):
    return [op for name, code in methods.items() if fragment in name for op in code]


def adjacent(ops, *tokens):
    return any(
        all(ops[i + j].startswith(prefix) for j, prefix in enumerate(tokens))
        for i in range(len(ops) - len(tokens) + 1)
    )


def hyperbolic_edges(app, effect, coefficients):
    fwd = app.get("__NSHyperbolicElasticDeltaForReboundDelta", [])
    inv = app.get("__NSHyperbolicReboundDeltaForElasticDelta", [])
    return {
        "edge_referenced_trackpad_and_touch": coefficients == {"Trackpad": 0.075, "Touch": 0.55}
        and contains(
            effect,
            "_NSScrollingBehaviorHyperbolicCoefficientTouch",
            "_NSScrollingBehaviorHyperbolicCoefficientTrackpad",
        )
        and adjacent(
            effect,
            "cmp w8, #0x1",
            "csel x8, x9, x10, eq",
            "ldr d0, [x8]",
            "fcvt s1, d0",
            "str s1, [x19, #0x68]",
        ),
        "edge_forward_signed_hyperbola": adjacent(
            fwd,
            "fabs d3, d0",
            "fmul d1, d3, d1",
            "fdiv d1, d1, d2",
            "fmov d3, #1.00000000",
            "fadd d1, d1, d3",
            "fdiv d1, d3, d1",
            "fsub d1, d3, d1",
            "fneg d3, d1",
            "fcmp d0, #0.0",
            "fcsel d0, d3, d1, mi",
            "fmul d0, d2, d0",
        ),
        "edge_inverse_ratio_limit": adjacent(
            inv,
            "fabs d3, d0",
            "fdiv d3, d3, d2",
            "fmov d4, #1.00000000",
            "fsub d5, d4, d3",
            "fdiv d5, d4, d5",
            "fmov d6, #-1.00000000",
            "fadd d5, d5, d6",
            "fcmp d3, d4",
        )
        and adjacent(
            inv,
            "fcsel d3, d5, d3, lt",
            "fneg d4, d3",
            "fcmp d0, #0.0",
            "fcsel d0, d4, d3, mi",
            "fmul d0, d2, d0",
            "fdiv d0, d0, d1",
        )
        and literals(AK, "__const", inv) == [998.9999999999991],
        "edge_hyperbolic_fallback_20": adjacent(fwd, "fmov d1, #20.00000000", "fdiv d0, d0, d1")
        and adjacent(inv, "fmov d1, #20.00000000", "fmul d0, d0, d1"),
        "edge_forward_axes_and_ceiling": all(
            adjacent(
                effect,
                "ldr s1, [x19, #0x68]",
                "fcvt d1, s1",
                f"fcvt d2, {axis}",
                "bl __NSHyperbolicElasticDeltaForReboundDelta",
                "fcvt s0, d0",
                "frintp s0, s0",
            )
            for axis in ("s2", "s3")
        ),
    }


def gain_and_edges(app, w, c, coefficients=None):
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
    modern = coefficients is not None
    if modern:
        calls = (
            count(effect, "^bl __NSHyperbolicElasticDeltaForReboundDelta$") == 3
            and count(effect, "^bl __NSHyperbolicReboundDeltaForElasticDelta$") == 4
        )
        # FloatSize::isZero in this build also has an epsilon check for each axis.
        zeros = (
            contains(rubber, "fcmp s1, #0.0", "fcmp s0, #0.0", "mov s0, v0[1]")
            and count(rubber, "#0x34, lsl #24") == 2
        )
    else:
        calls = (
            count(effect, "^bl __NSElasticDeltaForReboundDelta$") == 2
            and count(effect, "^bl __NSReboundDeltaForElasticDelta$") == 2
        )
        zeros = count(rubber, "^fcmp s0, #0.0$") >= 2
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
        "edge_appkit_calls_for_both_axes": calls
        and count(rubber, "^bl __NSElasticDeltaForTimeDelta$") == 2
        and count(rubber, "^fneg s1, s1$") == (3 if modern else 2),
        **(
            hyperbolic_edges(app, effect, coefficients)
            if modern
            else {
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
                and contains(inverse, "_NSScrollViewRubberbandStiffness", "fmul d0, d8, d0")
            }
        ),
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
        "edge_zero_both_and_after_24ms": zeros
        and contains(rubber, "fcmp d8, d0", "cset w20, gt")
        and close(literals(WC, "__const", rubber), 0.024),
    }


def tail_checks(wheel, consume, display, modern=False):
    # These sequences are confined to this installed WebKit build. The same
    # structure offsets must be written in the builder and read during service.
    def both_components(branch):
        return any(
            a == "fcmp s3, s0" and b.startswith(branch) and c == "fcmp s12, s0" and b == d
            for a, b, c, d in zip(wheel, wheel[1:], wheel[2:], wheel[3:])
        )

    def gap(current, extra, source, old="w9", maximum="w8"):
        # The conditional select is an unsigned max. The complement and add
        # implement maxGap - currentGap - 1 while the same input is pending.
        return (
            adjacent(wheel, f"sub {extra}, {extra}, #0x1", f"add {current}, {current}, #0x1")
            and adjacent(
                wheel,
                f"cmp {old}, {current}",
                f"csel {maximum}, {old}, {current}, hi",
                f"cmp {current}, {old}",
                "b.hs ",
                f"mvn {old}, {current}",
                f"add {extra}, {maximum}, {old}",
                f"add {current}, {current}, #0x1",
            )
            and adjacent(wheel, f"mov {extra}, #0x0", f"add {source}, {source}, #0x1")
        )

    if modern:
        gates = adjacent(
            wheel, "fmov s0, #6.00000000", "fcmp s10, s0", "fccmp s11, s0, #0x0, mi", "b.mi "
        ) and adjacent(
            wheel, "fmov s0, #0.50000000", "fcmp s10, s0", "fccmp s11, s0, #0x0, le", "b.gt "
        )
        carry = (
            adjacent(wheel, "fadd s12, s14, s0", "fadd s13, s13, s1", "frinta s0, s12")
            and contains(wheel, "frinta s0, s13", "scvtf s15, s0", "fcsel s14, s2, s1, ge")
            and adjacent(wheel, "fsub s14, s12, s14", "fsub s13, s13, s15")
        )
        gaps = gap("w27", "w24", "x26", "w11", "w10") and gap("w28", "w22", "x25", "w10", "w9")
        table, size, delay, index, load, screen = "400", "40c", "410", "418", "x10", "w8"
    else:
        gates = both_components("b.pl ") and both_components("b.gt ")
        carry = contains(
            wheel, "fadd s12, s2, s0", "fadd s11, s0, s1", "frinta s0, s12", "frinta s0, s11"
        ) and adjacent(wheel, "fsub s1, s12, s8", "fsub s0, s11, s9", "stp s0, s1, [sp, #0x4c]")
        gaps = gap("w28", "w25", "x22") and gap("w27", "w24", "x26")
        table, size, delay, index, load, screen = "310", "31c", "320", "328", "x8", "w0"
    return {
        "tail_two_components_same_gate_and_loop": gates,
        "tail_round_and_subtract_carry_per_axis": carry,
        "tail_two_minimum_gap_accumulators": gaps,
        "tail_switch_on_builder_delay": f"str d0, [x19, #0x{delay}]" in wheel
        and adjacent(consume, "fsub d0, d0, d1", f"ldr d1, [x19, #0x{delay}]", "fcmp d0, d1", "b.pl "),
        "before_tail_interpolate_reference_pair": close(literals(WK, "__const", consume), 1 / 60)
        and contains(consume, "fdiv d0, d0, d1", "fcvtmu x9, s0", "fsub.2s", "fmla.2s"),
        "tail_one_paired_read_per_matching_refresh": count(display, "consumeDeltaForCurrentTime") == 1
        and adjacent(display, f"cmp w20, {screen}", "b.ne ")
        and f"str w8, [x19, #0x{size}]" in wheel
        and adjacent(
            consume,
            f"ldr w8, [x19, #0x{index}]",
            f"ldr w9, [x19, #0x{size}]",
            "cmp w9, w8",
            "b.ls ",
            "add w9, w8, #0x1",
            f"str w9, [x19, #0x{index}]",
            f"ldr x9, [x19, #0x{table}]",
            f"add {load}, x9, x8, lsl #3",
            f"ldp s0, s1, [{load}]",
        ),
    }


def stopping_checks(event, wheel, display, end, modern):
    """Follow the marker from HID to the decision to retain or interrupt a running coast."""
    phase, active, override = ("w24", "300", "2f4") if modern else ("w28", "210", "204")
    accum = "3e0" if modern else "2f0"
    send = "bl __ZN6WebKit23MomentumEventDispatcher30dispatchSyntheticMomentumEvent"
    stop = "bl __ZN6WebKit23MomentumEventDispatcher19didEndMomentumPhase"
    begin = wheel.index(f"ldrb {phase}, [x20, #0x52]")
    h = wheel[begin : begin + 40]
    # For the same page, the phase and end-type tests skip the call to end
    # via the same branch destination as the already-inactive case.
    skip = adjacent(h, f"ldrb w8, [x19, #0x{active}]", "cmp w8, #0x1", "b.ne ")
    choice = adjacent(
        h,
        f"cmp {phase}, #0x3",
        "cset w9, ne",
        "ldrb w10, [x20, #0x53]",
        "cmp w10, #0x2",
        "cset w10, ne",
        f"cmp {phase}, #0x4",
        "csel w9, w10, w9, eq",
        "cbz x8, ",
        "cmp x8, x21",
        "b.ne ",
        "cbz w9, ",
    )
    skips_stop = (
        skip
        and choice
        and h[3].split()[-1] == h[15].split()[-1]
        and h[12].split()[-1] == h[14].split()[-1]
    )
    return {
        "hid_interruption_bit_and_end_type": count(event, "^bl _IOHIDEventGetScrollMomentum$") == 2
        and adjacent(event, "tst w0, #0x10", "mov w25, #0x1", "cinc w20, w25, eq")
        and adjacent(event, "strb w9, [x19, #0x51]", "strb w8, [x19, #0x52]", "strb w20, [x19, #0x53]"),
        "natural_end_and_change_bypass_active_stop": skips_stop
        and adjacent(h, stop, "ldrb w8, [x20, #0x51]"),
        "direct_phases_require_raw_for_history": adjacent(
            wheel,
            "ldrb w8, [x20, #0x51]",
            "orr w8, w8, #0x2",
            "cmp w8, #0x3",
            "b.ne ",
            "ldr w8, [x20, #0x68]",
            "tbz w8, #0x0, ",
            "ldr d",
        ),
        "begin_applies_and_sends_initial_pair": adjacent(
            wheel,
            f"ldr d1, [x19, #0x{accum}]",
            "fadd.2s v0, v1, v0",
            f"str d0, [x19, #0x{accum}]",
            "ldp s0, s1, [x20, #0x40]",
            "mov x0, x19",
            "mov w1, #0x1",
            send,
            "mov w8, #0x1",
            f"strb w8, [x19, #0x{override}]",
        )
        and count(wheel, "dispatchSyntheticMomentumEvent") == 1,
        "override_excludes_pending_and_clears_on_end": adjacent(
            wheel,
            f"cbz {phase}, ",
            f"cmp {phase}, #0x7",
            "b.eq ",
            f"ldrb w8, [x19, #0x{override}]",
            "tbz w8, #0x0, ",
            "mov w8, #0x1",
            "b ",
        )
        and adjacent(
            wheel,
            f"ldrb w8, [x19, #0x{active}]",
            "ldrb w9, [x20, #0x52]",
            "cmp w9, #0x4",
            "b.ne ",
            f"strb wzr, [x19, #0x{override}]",
            "and w0, w8, #0x1",
        ),
        "display_changed_and_zero_end_stop_link": contains(
            display, "mov w1, #0x3", "dispatchSyntheticMomentumEvent"
        )
        and adjacent(
            end, "movi.2d v0, #0000000000000000", "movi.2d v1, #0000000000000000", "mov w1, #0x4", send
        )
        and contains(end, "15stopDisplayLink"),
    }


def alternate_curve(event, wheel, values):
    # The byte written by the event builder and read by the dispatcher is the
    # central check. No inference from a nearby release is needed to test it.
    simple = adjacent(
        wheel,
        "cmp w26, #0x1",
        "b.ne ",
        "ldr s0, [sp, #0x18]",
        "fmul s15, s15, s0",
        "fmul s12, s12, s0",
        "mov.16b v8, v15",
        "mov.16b v9, v12",
        "b 0x",
    )
    # Both destinations refer to the same function. Check that the fast branch
    # skips exactly the block that calls the regular gain function twice.
    bypass = False
    if simple:
        begin = wheel.index("cmp w26, #0x1") + 8
        after = wheel.index("fabs s10, s15")
        regular = int(wheel[begin - 7].split()[-1], 16)
        joined = int(wheel[begin - 1].split()[-1], 16)
        bypass = (
            joined - regular == 4 * (after - begin)
            and count(wheel[begin:after], "ScrollingAccelerationCurve18accelerationFactor") == 2
            and contains(wheel[begin:after], "bl _hypotf", "bl _pow")
        )
    return {
        "native_event_source_zero": contains(event, "mov x19, x8")
        and adjacent(event, "stp s14, s15, [x19, #0x70]", "strb wzr, [x19, #0x78]", "ldp x29, x30"),
        "alternate_requires_one": contains(
            wheel, "mov x20, x2", "mov x19, x0", "ldrb w26, [x19, #0x301]"
        )
        and adjacent(
            wheel, "ldrb w9, [x20, #0x78]", "cmp w9, #0x1", "cset w9, eq", "strb w9, [x19, #0x301]"
        ),
        "alternate_reference_step": simple
        and values[0] == 0.9671838283538818
        and adjacent(wheel, "adrp x8,", "ldr s0, [x8, #0xbe0]", "str s0, [sp, #0x18]"),
        "alternate_bypasses_two_gains": bypass,
    }


def safari_checks(files, modern=False):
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
    display_match = contains(wheel, "displayProperties")
    if modern:
        # Direct history and both display map lookups have been inlined.
        history = wheel[
            : next(i for i, op in enumerate(wheel) if "scrollingAccelerationCurveForPage" in op)
        ]
        display_match = all(
            contains(seq, "add x0, x19, #0x420", "ldr x8, [x19, #0x420]", "HashTable")
            for seq in (wheel, display)
        )
        # The compiler hoists this page address into callee-saved x27.
        page, load_a, load_b = [op for op in wheel if re.match(r"adrp x27,|ldr d[39], \[x27,", op)]
        span = wheel[wheel.index(page) + 1 : wheel.index(load_b) + 1]
        if count(span, r"^[a-z]+ [xw]27,") or not (
            load_a.endswith("#0xbf8]") and load_b.endswith("#0xbf8]")
        ):
            raise ValueError("Check hoisted interval reference")
        values += literals(WK, "__const", [page, load_a, page, load_b])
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
            "startDisplayLink",
        )
        and display_match,
        "history_four_positive_tests": count(history, r"^cset w\d+, gt$") == 4
        and count(history, r"^fcmp s\d+, #0\.0$") == 4,
        "history_two_half_second_checks": count(history, r"^fmov d\d+, #0\.50+$")
        == (4 if modern else 2),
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
        **stopping_checks(event, wheel, display, select(w, MOM + "19didEndMomentumPhase"), modern),
        **tail_checks(wheel, consume, display, modern),
        **(alternate_curve(event, wheel, values) if modern else {}),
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
    from queueing import WK_FILTER, webkit_checks

    starts = {}
    exe, meta = metadata(SAFARI, "arm64e")
    modern = meta["build"] == "22625.1.29.11.28"
    files = [
        (SF, "BrowserWKView scrollWheel:"),
        (
            AK,
            APPKIT_FILTER
            + " (init|filterInputDelta:timestamp:outputDelta:velocity:)|NSEvent scrollingDelta[XY]"
            + "|NSElasticDeltaFor(ReboundDelta|TimeDelta)|NSReboundDeltaForElasticDelta"
            + "|NSScrollView(RubberbandStiffness|ScrollVelocityMax)"
            + (
                "|NSHyperbolic(ElasticDeltaForReboundDelta|ReboundDeltaForElasticDelta)"
                if modern
                else ""
            ),
        ),
        (
            WK,
            WK_FILTER + "|WebEventFactory19createWebWheelEvent|MomentumEventDispatcher(16handleWheelEvent|17displayDidRefresh|19didEndMomentumPhase|26consumeDeltaForCurrentTime|33didReceiveScrollEventWithInterval)|WebPageProxy41cacheWheelEventScrollingAccelerationCurve|RemoteLayerTreeEventDispatcher(16handleWheelEvent|24internalHandleWheelEvent)|15EventDispatcher10wheelEvent|ScrollingAccelerationCurve18accelerationFactor",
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
        code.append(apple_methods(binary, pattern, starts if binary == WK else None))
    if modern:
        from apple_stubs import resolve_scroll_stubs

        meta["edge_coefficients"] = resolve_scroll_stubs(code, run, AK, WC)
    checks = safari_checks(code, modern)
    checks.update(webkit_checks(code[2],starts,modern))
    checks.update(gain_and_edges(*code[1:], meta.get("edge_coefficients")))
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
        help="Follow phase, wheel queue and placement branches in Chrome Stable 159.0.8154.113",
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
