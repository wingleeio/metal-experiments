#!/usr/bin/env python3
"""Trace the two wheel point fields through AppKit, CoreGraphics and SkyLight.

The checks fingerprint only the recorded Apple silicon layouts. Inspect disk and
SDK headers. Never read live events, another process or a preferences store.
"""

import argparse
import json
from pathlib import Path
import re
import struct

from apple_stubs import dependencies, mappings, read, resolve
from inspect_scroll import AK, WC, SYSTEM, apple_methods, run, uuid

SKY = SYSTEM / "PrivateFrameworks/SkyLight.framework/Versions/A/SkyLight"
CG = SYSTEM / "Frameworks/CoreGraphics.framework/Versions/A/CoreGraphics"
DOUBLE = "_SLEventGetDoubleValueField"
INTEGER = "_SLEventGetIntegerValueField"
CONFIG = "__NSGetBoolAppConfig"
KEY = b"NSEventFractionScrollingDeltasEnabled"


def address(ops, n, reg):
    base = re.fullmatch(r"adrp " + reg + r", -?\d+ ; (0x[\da-f]+)", ops[n])
    low = re.fullmatch("add " + reg + ", " + reg + r", #(0x[\da-f]+)", ops[n + 1])
    if not (base and low):
        raise ValueError("Scroll reference changed")
    return int(base[1], 16) + int(low[1], 16)


def branch(ops, start, n, name, target):
    return ops[n] == f"{name} {start + 4 * target:#x}"


def signed_points(regions, ops, start):
    # Fields 96/97 arrive at the event type jump table. Require its actual
    # type-22 entry to select the range containing both fields.
    table = address(ops, 130, "x17")
    relative = struct.unpack("<i", read(regions, table + (22 - 1) * 4, 4))[0]
    return (
        ops[4] == "ldr x8, [x0, #0x18]"
        and ops[11] == "cmp w1, #0x54"
        and branch(ops, start, 12, "b.gt", 28)
        and ops[28] == "cmp w1, #0x68"
        and branch(ops, start, 29, "b.le", 42)
        and [ops[n] for n in (42, 44, 46, 48)] == [f"cmp w1, #{v:#x}" for v in (101, 85, 87, 101)]
        and [ops[n].split()[0] for n in (43, 45, 47)] == ["b.gt", "b.eq", "b.eq"]
        and branch(ops, start, 49, "b.ne", 123)
        and ops[124:127] == ["ldr w9, [x8, #0x8]", "sub w16, w9, #0x1", "cmp w16, #0x1e"]
        and ops[129].endswith("x16, x16, xzr, ls")
        and ops[132] == "ldrsw x16, [x17, x16, lsl #2]"
        and ops[133] == "adr x17, #0"
        and ops[134] == "add x16, x17, x16"
        and ops[135] == "br x16"
        and relative == 4 * (243 - 133)
        and ops[244] == "cmp w1, #0x5f"
        and branch(ops, start, 245, "b.gt", 315)
        and [ops[n] for n in (315, 317, 319, 321)] == [f"cmp w1, #{v:#x}" for v in (99, 97, 96, 97)]
        and all(ops[n].startswith("b.gt ") for n in (316, 318))
        and branch(ops, start, 320, "b.eq", 404)
        and branch(ops, start, 322, "b.ne", 441)
        and ops[323] == "ldrsw x0, [x8, #0xa0]"
        and ops[404] == "ldrsw x0, [x8, #0x9c]"
        and all(branch(ops, start, n, "b", 441) for n in (324, 405))
        and ops[442] == "retab"
    )


def doubles(ops, start):
    def jump(n, name, target):
        return branch(ops, start, n, name, target)

    common = (
        ops[12] == "mov x19, x1"
        and ops[13] == "ldr w9, [x8, #0x8]"
        and ops[14].endswith("w9, #0xd")
        and ops[15].endswith("#0x4")
        and ops[16].startswith("b.lo ")
        and ops[17].endswith("w9, #0x1d")
        and ops[18].endswith("#0x3")
        and jump(19, "b.hs", 50)
        and ops[50] == "cmp w9, #0x16"
        and jump(51, "b.ne", 74)
        and ops[53] == "cmp w19, #0xa6"
        and ops[54].startswith("b.gt ")
        and ops[55] == "cmp w19, #0x70"
        and jump(56, "b.le", 164)
        and [ops[n] for n in (164, 166, 168)] == [f"cmp w19, #{v:#x}" for v in (93, 94, 95)]
    )
    return {
        "wheel_double_points_reach_integer_getter": common
        and jump(169, "b.ne", 74)
        and ops[74] == "mov x1, x19"
        and ops[75] == "bl " + INTEGER
        and ops[76] == "scvtf d0, x0",
        "point_conversion_returns_without_division": ops[77] == "cmp w19, #0x13"
        and ops[78].startswith("b.le ")
        and ops[79] == "sub w8, w19, #0x14"
        and ops[80] == "cmp w8, #0x2"
        and ops[81].startswith("b.lo ")
        and ops[82] == "cmp w19, #0x16"
        and ops[83].startswith("b.eq ")
        and ops[84] == "cmp w19, #0x17"
        and jump(85, "b.ne", 99)
        and ops[101] == "retab",
        "fixed_axes_have_separate_signed_16_16_loads": common
        and jump(165, "b.eq", 182)
        and jump(167, "b.eq", 184)
        and ops[182] == "ldr w8, [x8, #0x90]"
        and jump(183, "b", 185)
        and ops[184] == "ldr w8, [x8, #0x94]"
        and ops[185] == "scvtf d0, w8, #0x10"
        and jump(186, "b", 99),
    }


def fallback(ops, start):
    # Test the absent-key and null-callback path without consulting defaults.
    return (
        ops[12:15] == ["mov x22, x3", "mov x25, x2", "mov x21, x1"]
        and "$standardUserDefaults" in ops[20]
        and "$objectForKey:" in ops[23]
        and branch(ops, start, 25, "cbz x0,", 41)
        and "$boolForKey:" in ops[28]
        and branch(ops, start, 41, "cbz x22,", 47)
        and ops[49] == "mov x22, x21"
        and ops[50] == "cmp w22, #0x0"
        and ops[51] == "mov w9, #0x2"
        and ops[52] == "cinc w9, w9, ne"
        and ops[53] == "stlrb w9, [x25]"
        and ops[102] == "tst w22, #0xff"
        and ops[103] == "cset w0, ne"
    )


def precise(regions, ops, start, field):
    config_string = address(ops, 66, "x0")
    value = read(regions, config_string + 16, 8, pointer=True)
    size = int.from_bytes(read(regions, config_string + 24, 8), "little")
    return (
        size == len(KEY)
        and value is not None
        and read(regions, value, size + 1) == KEY + b"\0"
        and address(ops, 22, "x8") == address(ops, 68, "x2")
        and ops[24:26] == ["ldarb w8, [x8]", "cmp w8, #0x2"]
        and branch(ops, start, 26, "b.eq", 74)
        and branch(ops, start, 27, "cbz w8,", 66)
        and ops[70:73] == ["mov w1, #0x0", "mov x3, #0x0", "bl " + CONFIG]
        and branch(ops, start, 73, "cbnz w0,", 28)
        and ops[29] == ops[75] == f"mov w1, #{field:#x}"
        and ops[30] == "bl _CGEventGetDoubleValueField"
        and ops[76] == "bl _CGEventGetIntegerValueField"
        and ops[32] == ops[79] == "cmp x19, #0x3"
        and branch(ops, start, 33, "b.lt", 39)
        and branch(ops, start, 80, "b.lt", 86)
        and ops[39].startswith("fmul ")
        and branch(ops, start, 40, "b", 42)
        and ops[86].startswith("fmul ")
        and ops[87] == "frintm d0, d0"
    )


def sdk_fields():
    fw = Path(run("xcrun", "--show-sdk-path").strip()) / "System/Library/Frameworks"
    header = (fw / "CoreGraphics.framework/Headers/CGEventTypes.h").read_text()
    events = (fw / "IOKit.framework/Headers/hidsystem/IOLLEvent.h").read_text()
    return (
        re.search(r"kCGEventScrollWheel\s*=\s*NX_SCROLLWHEELMOVED\b", header) is not None
        and re.search(r"#define\s+NX_SCROLLWHEELMOVED\s+22\b", events) is not None
        and all(
            re.search(r"kCGScrollWheelEvent" + key + r"\s*=\s*" + str(n) + r"\b", header)
            for key, n in (
                ("PointDeltaAxis1", 96),
                ("PointDeltaAxis2", 97),
                ("FixedPtDeltaAxis1", 93),
                ("FixedPtDeltaAxis2", 94),
            )
        )
    )


def inspect():
    starts = {}
    sky = apple_methods(SKY, "^_SLEventGet(Integer|Double)ValueField:", starts)
    app = apple_methods(AK, "^__NSGetBoolAppConfig:|NSEvent scrollingDelta[XY]", starts)
    regions = list(mappings())
    names = dependencies(run, AK, WC)
    for ops in app.values():
        for n, op in enumerate(ops):
            if re.fullmatch("bl 0x[0-9a-f]+", op):
                symbol = resolve(regions, int(op.split()[1], 16), names)
                if symbol:
                    ops[n] = "bl " + symbol
    imports = run("dyld_info", "-exports", CG)
    checks = {
        "sdk_wheel_and_field_identifiers": sdk_fields(),
        "coregraphics_getter_exports": all(
            f"[re-export] _CGEventGet{k}ValueField (_SLEventGet{k}ValueField from SkyLight)" in imports
            for k in ("Integer", "Double")
        ),
        "wheel_table_and_signed_point_loads": signed_points(regions, sky[INTEGER], starts[INTEGER]),
        **doubles(sky[DOUBLE], starts[DOUBLE]),
        "config_no_registered_value_no_provider_fallback": fallback(app[CONFIG], starts[CONFIG]),
    }
    for axis, field in (("X", 97), ("Y", 96)):
        key = "-[NSEvent scrollingDelta" + axis + "]"
        checks["appkit_fraction_fallback_and_floor_" + axis.lower()] = precise(
            regions, app[key], starts[key], field
        )
    return dict(
        build=run("sw_vers", "-buildVersion").strip(),
        uuids={f.name: uuid(f, "arm64e") for f in (AK, CG, SKY)},
        checks=checks,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = inspect()
    missing = [key for key, v in result["checks"].items() if v is not True]
    if missing:
        raise SystemExit("Unmatched wheel field fingerprints: " + ", ".join(missing))
    with args.out.open("x") as f:
        json.dump(result, f, indent=2, sort_keys=True)
        f.write("\n")
    print("Matched", len(result["checks"]), "wheel field checks on", result["build"])
