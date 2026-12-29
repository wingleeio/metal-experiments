#!/usr/bin/env python3
"""Check saved browser evidence offline. Optionally verify the exact tagged upstream sources."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess as sp

import device_curves as curves

DATA = Path(__file__).resolve().parent / "data"
BASES = (
    "https://raw.githubusercontent.com/WebKit/WebKit/WebKit-7624.1.16.11.4/",
    "https://raw.githubusercontent.com/chromium/chromium/159.0.8154.113/",
    "https://raw.githubusercontent.com/WebKit/WebKit/WebKit-7625.1.29.11.27/",
)


def read(name):
    return json.loads((DATA / name).read_text())


def require(test, context):
    if not test:
        raise ValueError("Check failed for " + context)


def signatures(row, key, minimum):
    checks = row["checks"]
    require(len(checks) >= minimum and all(v is True for v in checks.values()), key + " signatures")
    return len(checks)


def verify_layers(report, browser):
    require(report["build"] == browser["build"], "layer OS")
    require(
        report["uuids"]
        == {k: browser["safari"]["frameworks"][k]["uuid"] for k in ("WebCore", "WebKit")},
        "layer image identity",
    )
    stages = {
        "adjustment_before_clamp_and_store",
        "delegate_reaches_effects_with_client",
        "effects_calls_immediate_scroll",
        "immediate_adds_float_delta_to_current",
        "paired_nearest_ties_away",
        "scroll_to_dispatches_same_adjustment",
    }
    stages.update(
        kind + "_" + role
        for kind in ("frame", "overflow")
        for role in (
            "layer_from_current_position",
            "mac_delegate_route",
            "remote_constructs_mac_base",
            "wheel_and_placement_entries",
        )
    )
    require(set(report["checks"]) == stages, "layer stages")
    return signatures(report, "layer routing", 14)


def verify_points(report, browser):
    require(report["build"] == browser["build"], "wheel field OS")
    ids = report["uuids"]
    require(set(ids) == {"AppKit", "CoreGraphics", "SkyLight"}, "wheel frameworks")
    require(ids["AppKit"] == browser["safari"]["frameworks"]["AppKit"]["uuid"], "AppKit identity")
    require(
        all(re.fullmatch("[0-9A-F]{8}(?:-[0-9A-F]{4}){3}-[0-9A-F]{12}", x) for x in ids.values()),
        "wheel UUIDs",
    )
    require(
        set(report["checks"])
        == {
            "appkit_fraction_fallback_and_floor_x",
            "appkit_fraction_fallback_and_floor_y",
            "config_no_registered_value_no_provider_fallback",
            "coregraphics_getter_exports",
            "fixed_axes_have_separate_signed_16_16_loads",
            "point_conversion_returns_without_division",
            "sdk_wheel_and_field_identifiers",
            "wheel_double_points_reach_integer_getter",
            "wheel_table_and_signed_point_loads",
        },
        "wheel checks",
    )
    return signatures(report, "wheel points", 9)


def verify(signals, testing, comparison):
    safari, chrome = signals["safari"], signals["chrome"]
    require(safari["version"] == "26.4" and safari["build"] == "21624.1.16.11.4", "Safari build")
    framework = safari["frameworks"]
    require(set(framework) == {"WebKit", "WebCore", "AppKit", "Safari"}, "linked images")
    require(
        all(framework[k]["build"] == safari["build"] for k in ("WebCore", "WebKit", "Safari")),
        "engine builds",
    )
    require(len(set(v["uuid"] for v in framework.values())) == 4, "distinct images")
    require(
        chrome["signing_team"] == "EQHXZ8M8AV" and chrome["version"] == "159.0.8154.113", "retail build"
    )
    other = testing["chrome"]
    require(
        other["version"] == "156.0.8078.4" and other["framework_uuid"] != chrome["framework_uuid"],
        "second build",
    )
    require(other["checks"].items() <= chrome["checks"].items(), "native checks across releases")
    require(
        other["fields"] == chrome["fields"]
        and chrome["fields"]["PointDeltaAxis2"] == 97
        and chrome["fields"]["PointDeltaAxis1"] == 96,
        "continuous CG fields",
    )
    for image, expected in (
        (
            safari,
            {
                "native_and_completion_reach_queue",
                "empty_inflight_bypasses_ten_event_threshold",
                "local_global_modifiers_granularity",
                "phase_momentum_precision_without_sign",
                "vector_add_stored_in_dispatch_event",
                "raw_requires_both_unaccelerated_add_unconditional",
                "newer_event_and_hid_timestamps",
            },
        ),
        (
            chrome,
            {
                "requires_outstanding_and_nonempty_queue",
                "type_modifiers_units_and_synthetic_flag",
                "native_compares_both_phases_without_deltas",
                "synthetic_begin_change_exception",
                "adds_deltas_ticks_and_reports_totals",
                "uses_latest_time_and_rechecks_action_after_sum",
            },
        ),
    ):
        require(
            {k[6:] for k in image["checks"] if k.startswith("merge_")} == expected, "queue merge checks"
        )
    counts = (
        signatures(safari, "Safari", 62),
        signatures(chrome, "Chrome", 43),
        signatures(other, "comparison", 11),
    )
    verify_curve(safari, comparison)
    return counts


def verify_second(first, second, comparison):
    reference = first["safari"]
    apple = second["safari"]
    require(second["os"] == "27.0.1" and second["build"] == "26A434", "second OS")
    require(apple["version"] == "27.0.1" and apple["build"] == "22625.1.29.11.28", "second Safari")
    require(apple["arch"] == "arm64e" and apple["uuid"] != reference["uuid"], "second launcher")
    for key in ["WebKit", "WebCore", "Safari", "AppKit"]:
        image = apple["frameworks"][key]
        build = "2775.10.103.1" if key == "AppKit" else apple["build"]
        require(
            image["build"] == build and image["uuid"] != reference["frameworks"][key]["uuid"],
            "second " + key,
        )
    require(apple["fallback_curve"] == reference["fallback_curve"], "same fallback")
    require(apple["edge_coefficients"] == {"Touch": 0.55, "Trackpad": 0.075}, "edge coefficients")
    common = reference["checks"].keys() - {"edge_stiffness_default_20_and_inverse"}
    changes = {
        "native_event_source_zero",
        "alternate_requires_one",
        "alternate_reference_step",
        "alternate_bypasses_two_gains",
        "edge_referenced_trackpad_and_touch",
        "edge_forward_signed_hyperbola",
        "edge_inverse_ratio_limit",
        "edge_hyperbolic_fallback_20",
        "edge_forward_axes_and_ceiling",
    }
    require(apple["checks"].keys() == common | changes, "specific Safari 27 evidence")
    verify_curve(apple, comparison)
    return signatures(apple, "Safari 27", 70)


def verify_curve(safari, comparison):
    target = [safari["fallback_curve"][k] for k in curves.NAMES]
    require(
        comparison["comparison_available"] and len(comparison["unique_results"]) == 1, "table result"
    )
    table = comparison["unique_results"][0]
    require(table["parameter_order"] == list(curves.NAMES), "parameter order")
    require((table["lower_index_q16"], table["upper_index_q16"]) == (8192, 32768), "curve indices")
    require(table["dispatch_rate_defaulted"] and table["dispatch_rate"] == 60, "rate fallback")
    low, high = table["lower_index_q16"], table["upper_index_q16"]
    weight = (table["setting_q16"] - low) / (high - low)
    require(weight == table["interpolation_weight"] == 0.5, "index midpoint")
    require(table["table_entries"] == 10 and table["resolution_q16"] == 400 * 65536, "device table")
    derived = curves.interpolate(
        table["lower_parameters_q16"],
        table["upper_parameters_q16"],
        table["interpolation_weight"],
        table["resolution_q16"],
        table["dispatch_rate"],
    )
    require(
        table["derived"] == derived and table["matches_fallback_float32"] is True,
        "recomputed parameters",
    )
    require(curves.equal_at_float32(derived, target), "eight binary coefficients")


def sources(files, folder=None, online=False):
    require(
        len(files) == 60 and sum(1 for url in files if url.startswith(BASES[2])) == 8,
        "full source manifest",
    )
    for url, digest in files.items():
        base = next((b for b in BASES if url.startswith(b)), None)
        require(base is not None and re.fullmatch("[a-f0-9]{64}", digest), "release URL and digest")
        rel = url[len(base) :]
        require(
            re.fullmatch(r"[\w./-]+", rel) and not rel.startswith("/") and ".." not in rel,
            "repository path",
        )
        if folder:
            root = folder / "WebKit-7625.1.29.11.27" if base == BASES[2] else folder
            content = (root / rel).read_bytes()
        elif online:
            content = sp.check_output(
                [
                    "curl",
                    "--proto",
                    "=https",
                    "-fsS",
                    "--max-time",
                    "45",
                    "--retry",
                    "2",
                    "--max-filesize",
                    "8000000",
                    url,
                ]
            )
        else:
            continue
        require(sha256(content).hexdigest() == digest, rel)
    return len(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--online", action="store_true", help="Use curl to verify public release source bytes"
    )
    group.add_argument(
        "--source-root",
        type=Path,
        help="Verify a local tree with Source/, content/, cc/, third_party/ and WebKit-7625.1.29.11.27/Source/",
    )
    a = parser.parse_args()
    n = verify(read("26.4.json"), read("testing-156.json"), read("curve.json"))
    n2 = verify_second(read("26.4.json"), read("27.0.1.json"), read("curve-27.json"))
    print(
        f"Saved checks passed for Safari 26 ({n[0]}), Safari 27 ({n2}), Chrome Stable ({n[1]}) and Chrome for Testing ({n[2]})."
    )
    print("All eight curve parameters match at float32 precision on both Macs.")
    for os, version in [("26", "26.4"), ("27", "27.0.1")]:
        verify_points(read(f"points-{os}.json"), read(version + ".json"))
        verify_layers(read(f"layers-{os}.json"), read(version + ".json"))
    print("Nine additional wheel field checks and 14 scrolling layer checks match on each OS build.")
    total = sources(read("sources.json"), a.source_root, a.online)
    print(
        f"{total} release sources. "
        + ("Contents verified." if a.online or a.source_root else "Manifest only.")
    )
    print("To inspect your local binaries again, use inspect_scroll.py, points.py and layers.py.")
