#!/usr/bin/env python3
"""Check the installed Mac remote scrolling tree from the wheel handler to layer placement.

Only read selected functions and their referenced dispatch table entries on disk.
All numbers below are build fingerprints. The renderer uses none of these offsets.
"""

import argparse
import json
from pathlib import Path
import re
import sys

from apple_stubs import mappings, read, resolve
from inspect_scroll import WC, WK, apple_methods, run, uuid

CORE = (
    "ScrollingTree((Frame|Overflow)ScrollingNodeMac(25repositionScrollingLayers|C2|16handleWheelEvent)"
    "|ScrollingNodeDelegateMac(C2|16handleWheelEvent)"
    "|ScrollingNode(8scrollTo|22adjustedScrollPosition)"
    "|ScrollingNodeDelegate(22adjustedScrollPosition|17immediateScrollBy))"
    "|^__ZN7WebCore42ThreadedScrollingTreeScrollingNodeDelegateC2"
    "|26ScrollingEffectsController16handleWheelEvent"
)
KIT = "RemoteScrollingTreeMac23createScrollingTreeNode|ScrollingTree(Frame|Overflow)ScrollingNodeRemoteMac6create"
DELEGATE = "ScrollingTreeScrollingNodeDelegateMac"
THREADED = "42ThreadedScrollingTreeScrollingNodeDelegate"
NODE = "26ScrollingTreeScrollingNode"


def only(mapping, fragment, prefix=""):
    (match,) = (name for name in mapping if fragment in name and name.startswith(prefix))
    return match


def unique_index(ops, fragment):
    (n,) = (i for i, op in enumerate(ops) if fragment in op)
    return n


def table(regions, ops, name, slot):
    """Cross-check the named vtable, the derived address point, and its store to the object."""
    indexes = [n for n, op in enumerate(ops) if "__ZTV" in op and name + "E" in op]
    n = indexes[slot]
    high = re.fullmatch(r"adrp x16, -?\d+ ; (0x[\da-f]+)", ops[n - 1])
    low = re.match(r"add x16, x16, #(0x[\da-f]+) ; ", ops[n])
    bias = re.fullmatch(r"add x16, x16, #(0x[\da-f]+)", ops[n + 1])
    dest = re.fullmatch(r"str x16, \[x\d+" + (r", #0x18" if slot else "") + r"\]", ops[n + 5])
    if not (high and low and bias and dest):
        raise ValueError("Review layer dispatch table for " + name)
    base = int(high[1], 16) + int(low[1], 16) + int(bias[1], 16)
    return lambda offset: read(regions, base + offset, 8, pointer=True)


def patch_names(methods, regions, names):
    # Some versions of dyld_info leave the cross-image call targets numeric.
    for ops in methods.values():
        for i, op in enumerate(ops):
            m = re.fullmatch(r"bl (0x[\da-f]+)", op)
            if m:
                symbol = resolve(regions, int(m[1], 16), names)
                if symbol:
                    ops[i] = "bl " + symbol


def nodes(code, remote, starts, regions, kind):
    key = "ScrollingTree" + kind + "ScrollingNode"
    factory = remote[only(remote, key + "RemoteMac6create")]
    ctor = only(code, key + "MacC2")
    init = code[ctor]
    handler = only(code, key + "Mac16handleWheelEvent")
    place = only(code, key + "Mac25repositionScrollingLayers")
    vtable = table(regions, factory, key + "RemoteMac", 0)
    delegate = only(code, DELEGATE + "C2")
    stored = unique_index(init, "bl " + delegate)
    wheel = code[handler]
    forward = unique_index(wheel, "bl " + only(code, DELEGATE + "16handleWheelEvent"))
    layer = code[place]
    if kind == "Frame":
        n = unique_index(layer, "fneg.2s")
        transform = (
            layer[n - 1] in ("ldr d0, [x20, #0x90]", "ldr d0, [x19, #0x90]")
            and layer[n] == "fneg.2s v0, v0"
            and layer[n + 1] == "fcvtl v0.2d, v0.2s"
            and "$setPosition:" in layer[n + 4]
        )
    else:
        n = unique_index(layer, "fadd.2s")
        transform = (
            layer[n - 2] == "ldp d0, d1, [x0, #0x90]"
            and layer[n - 1] == "scvtf.2s v1, v1"
            and layer[n] == "fadd.2s v0, v0, v1"
            and layer[n + 1] == "fcvtl v0.2d, v0.2s"
            and "$_web_setLayerBoundsOrigin:" in layer[n + 4]
        )
    prefix = kind.lower() + "_"
    return {
        prefix + "remote_constructs_mac_base": any(
            key + "RemoteMac6create" in op
            for op in remote[only(remote, "RemoteScrollingTreeMac23create")]
        )
        and "bl " + ctor in factory,
        prefix + "wheel_and_placement_entries": vtable(0x50) == starts[handler]
        and vtable(0xB0) == starts[place],
        prefix + "mac_delegate_route": (
            init[stored + 2] == "str x20, [x19, #0x60]"
            or (init[stored + 2] == "str x20, [x21]" and "str q0, [x21, #0x60]!" in init[:stored])
        )
        and wheel[forward - 2] == "ldr x0, [x19, #0x60]",
        prefix + "layer_from_current_position": transform,
    }


def controller(code, starts, regions):
    init = code[only(code, DELEGATE + "C2")]
    base = init
    if any(THREADED + "C2" in op for op in init):
        base = code[only(code, THREADED + "C2")]
    delegate = code[only(code, DELEGATE + "16handleWheelEvent")]
    handle = only(code, "26ScrollingEffectsController16handleWheelEvent")
    call = unique_index(delegate, "bl " + handle)
    effects = code[handle]
    # Resolve the scrolling effects client's *secondary* dispatch table.
    client = table(regions, init, DELEGATE, 1)
    adapter = only(code, THREADED + "17immediateScrollBy", "__ZThn24")
    fast = only(code, THREADED + "17immediateScrollBy", "__ZN")
    entry = code[adapter]
    direct = code[fast]
    scroll = only(code, NODE + "8scrollTo")

    def adds_delta(ops):
        n = unique_index(ops, "bl " + scroll)
        return (
            ops[n - 7] in ("ldr d0, [x19, #0x90]", "ldr d0, [x0, #0x90]")
            and ops[n - 6].startswith("ldr d1, [")
            and ops[n - 5] == "fadd.2s v0, v0, v1"
            and ops[n - 4].startswith("str d0, [sp,")
            and "mov w2, #0x0" in ops[n - 3 : n]
        )

    offsets = [
        slot
        for slot in (0x40, 0x48)
        if any(
            op == f"ldr x8, [x16, #{slot:#x}]!"
            and effects[i - 5] == "ldr x0, [x19, #0x8]"
            and effects[i + 1].startswith("add x1, sp,")
            and effects[i + 2] == "mov w2, #0x1"
            and effects[i + 4] == "blraa x8, x16"
            for i, op in enumerate(effects)
        )
    ]
    return {
        "delegate_reaches_effects_with_client": delegate[call - 2] == "add x0, x20, #0x20"
        and any(
            "add x8, " + r + ", #0x18" in base and "stp x16, x8, [" + r + ", #0x20]" in base
            for r in ("x19", "x0")
        ),
        "effects_calls_immediate_scroll": len(offsets) == 1 and client(offsets[0]) == starts[adapter],
        "immediate_adds_float_delta_to_current": adds_delta(direct)
        and (entry == ["sub x0, x0, #0x18", "b " + fast] or adds_delta(entry)),
    }


def adjustment(code, starts, regions):
    init = code[only(code, DELEGATE + "C2")]
    primary = table(regions, init, DELEGATE, 0)
    rounder = only(code, THREADED + "22adjustedScrollPosition")
    scroll = code[only(code, NODE + "8scrollTo")]
    helper = code[only(code, NODE + "22adjustedScrollPosition")]
    n = unique_index(scroll, "ldr x8, [x16, #0x68]!")
    clamp = unique_index(scroll, "FloatPoint18constrainedBetween")
    return {
        "scroll_to_dispatches_same_adjustment": scroll[n - 6] == "ldr x0, [x19, #0x60]"
        and scroll[n - 5].startswith("cbz x0,")
        and scroll[n - 4] == "ldr x16, [x0]"
        and scroll[n + 3] == "blraa x8, x16"
        and scroll[n] in helper
        and primary(0x68) == starts[rounder],
        "paired_nearest_ties_away": code[rounder]
        == ["ldp s0, s1, [x1]", "frinta s0, s0", "frinta s1, s1", "ret"],
        "adjustment_before_clamp_and_store": n < clamp
        and scroll[n + 4].startswith("stp s0, s1, [sp,")
        and scroll[clamp - 3] == "add x0, sp, " + scroll[n + 4].split("sp, ")[1].rstrip("]")
        and scroll[clamp + 1] == "stp s0, s1, [x19, #0x90]",
    }


def inspect():
    starts = {}
    code = apple_methods(WC, CORE, starts)
    remote = apple_methods(WK, KIT)
    regions = list(mappings())
    names = {starts[key]: key for key in code if "ScrollingNodeMacC2" in key}
    patch_names(remote, regions, names)
    patch_names(
        {key: ops for key, ops in code.items() if "repositionScrollingLayers" in key}, regions, {}
    )
    checks = {}
    for kind in ("Frame", "Overflow"):
        checks.update(nodes(code, remote, starts, regions, kind))
    checks.update(controller(code, starts, regions))
    checks.update(adjustment(code, starts, regions))
    return dict(
        build=run("sw_vers", "-buildVersion").strip(),
        uuids={b.name: uuid(b, "arm64e") for b in (WC, WK)},
        checks=checks,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    opts = parser.parse_args()
    if opts.out.exists():
        sys.exit("Choose a new output file")
    data = inspect()
    missing = [key for key, value in data["checks"].items() if value is not True]
    if missing:
        sys.exit("Review the following layer checks: " + ", ".join(missing))
    with opts.out.open("x") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
    print("Matched", len(data["checks"]), "layer checks on", data["build"])
