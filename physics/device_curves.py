#!/usr/bin/env python3
"""Compare WebKit's fallback to numerical scroll tables without reading any wheel events."""

import argparse
import json
from pathlib import Path
import plistlib
import struct
import subprocess as sp

FIELDS = (
    "GainLinear",
    "GainParabolic",
    "GainCubic",
    "GainQuartic",
    "TangentSpeedLinear",
    "TangentSpeedParabolicRoot",
)
NAMES = (*FIELDS, "Resolution", "DispatchRate")
CURVES = "HIDScrollAccelCurves"
RESOLUTION = "HIDScrollResolution"
RATE = "ScrollMomentumDispatchRate"
SCALE = 65536


def registry(key):
    """Read just matching registry entries. Never persist a registry dump or any device IDs."""
    blob = sp.check_output(["/usr/sbin/ioreg", "-ar", "-d", "1", "-k", key])
    return plistlib.loads(blob) if blob.strip() else []


def pair(table, setting):
    # Use the same two neighboring indices as WebKit. An exact upper endpoint
    # gives amount one. A setting outside the table uses the endpoint.
    points = [r["HIDAccelIndex"] for r in table]
    if not points or any(b <= a for a, b in zip(points, points[1:])):
        raise ValueError("Expected an ordered scroll curve table")
    i = max((k for k, x in enumerate(points) if x < setting), default=0)
    if i + 1 >= len(points) or setting <= points[i]:
        return table[i], table[i], 0.0
    return table[i], table[i + 1], (setting - points[i]) / (points[i + 1] - points[i])


def row_values(row):
    return [row.get("HIDAccel" + p, 0) for p in FIELDS]


def interpolate(a, b, ratio, resolution_q16, rate):
    if not 0 <= ratio <= 1 or len(a) != len(FIELDS) or len(b) != len(FIELDS):
        raise ValueError("Invalid interpolation input")
    values = [(x + (y - x) * ratio) / SCALE for x, y in zip(a, b)]
    # One final conversion. The observed middle point and Q16 source
    # coefficients are exactly representable. General inputs may round at
    # intermediate stages differently in other builds.
    return values + [resolution_q16 / SCALE, rate]


def equal_at_float32(left, right):
    return struct.pack("<8f", *left) == struct.pack("<8f", *right)


def evidence(device, setting, fallback):
    table = device[CURVES]
    lo, hi, weight = pair(table, setting)
    a, b = row_values(lo), row_values(hi)
    resolution = device[RESOLUTION]
    rate = device.get(RATE, 60)
    result = interpolate(a, b, weight, resolution, rate)
    return dict(
        setting_q16=setting,
        table_entries=len(table),
        lower_index_q16=lo["HIDAccelIndex"],
        upper_index_q16=hi["HIDAccelIndex"],
        lower_parameters_q16=a,
        upper_parameters_q16=b,
        interpolation_weight=weight,
        resolution_q16=resolution,
        dispatch_rate=rate,
        dispatch_rate_defaulted=RATE not in device,
        parameter_order=list(NAMES),
        derived=result,
        matches_fallback_float32=equal_at_float32(result, fallback),
    )


def compare(fallback):
    # A system-level property is only a comparison point. WebKit asks a
    # wheel sender's service and may get a different value or no answer.
    settings = {
        x["HIDParameters"]["HIDScrollAcceleration"]
        for x in registry("HIDParameters")
        if isinstance(x.get("HIDParameters"), dict)
        and type(x["HIDParameters"].get("HIDScrollAcceleration")) is int
    }
    tables = [
        x
        for x in registry(CURVES)
        if x.get("HIDScrollAccelerationType") == "HIDTrackpadScrollAcceleration"
        and isinstance(x.get(CURVES), list)
        and type(x.get(RESOLUTION)) is int
    ]
    matches = []
    if len(settings) == 1:
        (setting,) = settings
        for device in tables:
            row = evidence(device, setting, fallback)
            if row not in matches:
                matches.append(row)
    return dict(
        comparison_property="HIDParameters.HIDScrollAcceleration",
        comparison_available=len(settings) == 1 and bool(tables),
        unique_results=matches,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inspection", type=Path, help="Result of inspect_scroll.py --safari")
    args = p.parse_args()
    safari = json.loads(args.inspection.read_text())["safari"]
    fallback = safari["fallback_curve"]
    result = compare([fallback[key] for key in NAMES])
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
