"""Check captured motion and recontact while the application cannot update the owner."""

from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.relay import packets, run
from surface.center.report import checked_sources, write_table
from surface.tile.search import save
from surface.bands.run import displacement
from surface.finish.replay import windows

FILES = run.FILES + ["surface/relay/stress.py", "lab/gesture.py"]


def phases():
    tests = [
        (f"{name}-{n}-0", list(packets.grid(name, phase=8333 * n // 32)))
        for n in range(32)
        for name in (*packets.FIXTURES, "interrupt")
    ]
    data = packets.selected(tests)
    return [
        dict(
            label=key,
            samples=len(rows),
            manual=sum(bool(r["B"]["keys"]) for r in rows),
            updates=sum(bool(r["H"]["keys"]) for r in rows),
            curves=sum(r["H"]["keys"] > 1 for r in rows),
        )
        for key, rows in data.items()
    ]


def endpoints(label, k, samples, images):
    items = []
    if label.startswith("interrupt"):
        return items
    for i, (a, b, last, y) in enumerate(windows(packets.script(label.split("-")[0])), 1):
        group = [
            (s, p)
            for s, p in zip(samples, images)
            if a * 120 <= s["tick"] * 1000000 < b * 120 and s["packet"][2] >= last
        ]
        target = round(y * 65536)
        nominal = next(s["tick"] for s, _ in group if s["reference"] == target and not s["pending"])
        first = next(
            (s, p)
            for s, p in group
            if s[k]["q"] == target and not s[k]["more"] and s[k]["seen"] == s["idx"]
        )
        row, pic = first
        assert int(pic["q16"]) == target and not int(pic["max_error"])
        assert all(
            s[k]["q"] == target and output["sha256"] == pic["sha256"]
            for s, output in group
            if s["tick"] > row["tick"]
        )
        items.append(
            dict(
                label=label,
                arm=k,
                leg=i,
                last_us=last,
                nominal_tick=nominal,
                actual_tick=row["tick"],
                added_periods=row["tick"] - nominal,
                exact_ms=row["tick"] * 1000 / 120 - last / 1000,
            )
        )
    assert len(items) == 4
    return items


def stats(label, k, samples, images):
    result = dict(
        label=label,
        arm=k,
        frames=len(samples),
        updates=0,
        curves=0,
        blocked=0,
        known_motion=0,
        new_motion=0,
        known_holds=0,
        new_holds=0,
        known_changed=0,
        new_changed=0,
        known_exact=0,
        new_exact=0,
        missed_motion=0,
        off_path=0,
        blocked_error_px=0.0,
        max_error_px=0.0,
        max_resume_px=0.0,
        post_early_holds=0,
        changed_recontact=0,
    )
    prev = None
    for row, pic in zip(samples, images):
        x = row[k]
        result["updates"] += bool(x["keys"])
        result["curves"] += x["keys"] > 1
        y = (x["q"] >> 16) + int(pic["numerator"]) / int(pic["denominator"])
        error = abs(displacement(row["reference"] / 65536.0, y))
        result["off_path"] += x["q"] != row["reference"]
        result["max_error_px"] = max(result["max_error_px"], error)
        if prev is not None:
            last, q, prior = prev
            changed = pic["sha256"] != prior["sha256"]
            wanted = row["reference"] != last["reference"]
            result["missed_motion"] += wanted and not changed
            if row["blocked"]:
                result["blocked"] += 1
                assert not x["keys"]
                result["blocked_error_px"] = max(result["blocked_error_px"], error)
                if wanted:
                    kind = "known" if row["idx"] == x["seen"] else "new"
                    result[kind + "_motion"] += 1
                    result[kind + "_holds"] += not changed
                    result[kind + "_changed"] += changed
                    result[kind + "_exact"] += x["q"] == row["reference"]
            elif last["blocked"]:
                result["max_resume_px"] = max(result["max_resume_px"], abs(displacement(y, q)))
            if label.startswith("interrupt") and not row["packet"][4] & 1:
                fresh = last["idx"] != row["idx"]
                # Contact positions include half pixels on both sides of the seam.
                # Match the exact Q16 input, as well as the full manual image below.
                assert x["q"] == row["packet"][3]
                assert error <= (0.004 if x["q"] & 65535 else 0.0)
                if not fresh:
                    result["changed_recontact"] += changed
                else:
                    result["post_early_holds"] += not changed
        prev = (row, y, pic)
    assert not result["changed_recontact"] and not result["post_early_holds"]
    return result


def audit(folder, collect=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if collect:
        folder.mkdir(parents=True, exist_ok=False)
    source = folder / "environment.json"
    if not collect:
        saved = json.loads(source.read_text())
        checked_sources(saved["source"], FILES)
    meta = dict(
        source={k: run.sha(run.ROOT / k) for k in FILES} if collect else saved["source"], images={}
    )
    summaries = []
    endings = []
    check = phases()
    for tag, grid in packets.selected().items():
        # Keep both sides of every stall, including any missed input and
        # the time to regain the stationary target. Include inactive samples
        # after each touch, to catch an old animation resuming on its own.
        samples = grid if tag == "interrupt" else packets.active(grid)
        tapes = {k: packets.tape(samples, k) for k in run.ARMS}
        for scale in (1, 2) if tag == "interrupt" else (2,):
            name = tag if tag != "interrupt" else tag + f"-{scale}"
            quality, rows = run.pair(folder, name + "-", tapes, collect, scale)
            meta["images"][name] = quality
            if tag == "interrupt":
                assert all(
                    b["sha256"] == h["sha256"]
                    for r, b, h in zip(samples, rows["B"], rows["H"])
                    if not r["packet"][4] & 1
                )
            for k in run.ARMS:
                result = stats(name, k, samples, rows[k])
                summaries.append(result)
                endings.extend(endpoints(name, k, samples, rows[k]))
                if tag.endswith("-0") or tag == "interrupt":
                    assert not result["off_path"]
    if collect:
        save(source, meta)
    else:
        assert saved == meta
    with TemporaryDirectory() as d:
        for name, results in (
            ("phases.csv", check),
            ("stress.csv", summaries),
            ("endpoints.csv", endings),
        ):
            p = Path(d) / name
            write_table(p, results)
            if collect:
                (folder / name).write_bytes(p.read_bytes())
            else:
                assert p.read_bytes() == (folder / name).read_bytes()
    print(
        len(summaries),
        "runs",
        sum(r["frames"] for r in summaries),
        "images",
        len(check),
        "phase checks",
        sum(r["samples"] for r in check),
        "samples",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=packets.HERE / "stalls")
    p.add_argument("--collect", action="store_true")
    args = p.parse_args()
    audit(args.folder.resolve(), args.collect)
