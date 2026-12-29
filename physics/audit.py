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
    counts = (
        signatures(safari, "Safari", 49),
        signatures(chrome, "Chrome", 29),
        signatures(other, "comparison", 11),
    )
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
    return counts


def sources(files, folder=None, online=False):
    require(len(files) >= 33, "full source manifest")
    for url, digest in files.items():
        base = next((b for b in BASES if url.startswith(b)), None)
        require(base is not None and re.fullmatch("[a-f0-9]{64}", digest), "release URL and digest")
        rel = url[len(base) :]
        require(
            re.fullmatch(r"[\w./-]+", rel) and not rel.startswith("/") and ".." not in rel,
            "repository path",
        )
        if folder:
            content = (folder / rel).read_bytes()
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
        help="Verify a local tree with Source/, content/, cc/ and third_party/",
    )
    a = parser.parse_args()
    n = verify(read("26.4.json"), read("testing-156.json"), read("curve.json"))
    print(
        f"Saved checks passed for Safari ({n[0]}), Chrome Stable ({n[1]}) and Chrome for Testing ({n[2]})."
    )
    print("Eight curve parameters match at float32 precision.")
    total = sources(read("sources.json"), a.source_root, a.online)
    print(
        f"{total} release sources. "
        + ("Contents verified." if a.online or a.source_root else "Manifest only.")
    )
    print("To inspect your local binaries again, use inspect_scroll.py.")
