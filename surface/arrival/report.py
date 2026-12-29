"""Count delivered movement, catch-up and ending delays in the captured images."""

from __future__ import annotations
import argparse, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.arrival import images, clock
from surface.center.report import write_table
from surface.bands.run import displacement
from surface.relay.stress import windows
from surface.relay import packets


def projection(im):
    return (int(im["q16"]) >> 16) + int(im["numerator"]) / int(im["denominator"])


def endpoints(name, samples, pics, original, arm):
    events = packets.script(name.split("-")[0])
    marks = []
    for a, b, last, y in windows(events):
        q = round(y * 65536.0)
        end = [
            (i, delivery, stamp)
            for i, (delivery, stamp, x, flags) in enumerate(events, 1)
            if a <= delivery < b and flags & 5 == 5 and x == q
        ]
        assert len(end) == 1
        ident, arrival, stamp = end[0]

        def stop(x, k):
            relevant = [
                s for s in x if a * 120 <= s["tick"] * 1000000 < b * 120 and s[k]["accepted"] == ident
            ]
            s = next(r for r in relevant if not r[k]["pending"] and r[k]["q"] == q)
            assert all(
                z[k]["q"] == q and not z[k]["pending"] for z in relevant if z["tick"] >= s["tick"]
            )
            return s["tick"]

        normal = stop(original, "J")
        endpoint = stop(samples, arm)
        i = endpoint - samples[0]["tick"]
        assert int(pics[i]["q16"]) == q and not int(pics[i]["max_error"])
        assert all(
            p["sha256"] == pics[i]["sha256"]
            for p, r in zip(pics[i:], samples[i:])
            if r["tick"] * 1000000 < b * 120
        )
        first = next(r["tick"] for r in samples if r["available"] >= ident)
        accepted = next(r["tick"] for r in samples if r[arm]["accepted"] == ident)
        marks.append(
            dict(
                scenario=name,
                leg=len(marks) + 1,
                arm=arm,
                last_us=last,
                end_us=stamp,
                delivery_us=arrival,
                end_event=ident,
                received_tick=first,
                accepted_tick=accepted,
                expected_tick=normal,
                actual_tick=endpoint,
                added=endpoint - normal,
                exact_ms=1000 * endpoint / 120 - last / 1000,
            )
        )
    assert len(marks) == 4
    return marks


def summarize(label, arm, samples, pics, ref, unpaused):
    assert len(samples) == len(ref) == len(pics) == len(unpaused)
    last = samples[-1][arm]
    marks = []
    error = resume = 0
    off = holds = 0
    for i, (s, now, r, ideal) in enumerate(zip(samples, pics, ref, unpaused)):
        assert s["tick"] == r["tick"]
        match = ideal["sha256"] == now["sha256"]
        error = max(error, abs(displacement(projection(now), projection(ideal))))
        off += not match
        if not i:
            continue
        target = displacement(r["J"]["q"] / 65536.0, ref[i - 1]["J"]["q"] / 65536.0)
        step = displacement(projection(now), projection(pics[i - 1]))
        changed = now["sha256"] != pics[i - 1]["sha256"]
        moved = changed and target * step > 0 and s[arm]["q"] != samples[i - 1][arm]["q"]
        holds += bool(target) and not moved
        if s["blocked"]:
            assert not s[arm]["call"]
            if target:
                marks.append(
                    dict(
                        scenario=label,
                        tick=s["tick"],
                        arm=arm,
                        latest=int(s["available"] == r["available"]),
                        accepted=int(s[arm]["accepted"] == r["available"]),
                        matches=int(match),
                        moving=int(moved),
                        target_step=target,
                        step=step,
                        target_q16=r["J"]["q"],
                        q16=s[arm]["q"],
                    )
                )
        elif samples[i - 1]["blocked"]:
            resume = max(resume, abs(step))
    if label.endswith("-0") or label.startswith("interrupt"):
        assert not off
    return dict(
        scenario=label,
        arm=arm,
        samples=len(samples),
        **{k: last[k] for k in ("callbacks", "mutations", "installs", "early")},
        off=off,
        lost_direction=holds,
        error_px=error,
        recovery_px=resume,
        blocked_moves=len(marks),
        latest=sum(r["latest"] for r in marks),
        matches=sum(r["matches"] for r in marks),
        moving=sum(r["moving"] for r in marks),
    ), marks


def tables(capture):
    summary = []
    scores = []
    stops = []
    for name, (samples, pics) in capture.items():
        intr = name.startswith("interrupt")
        key = name if intr else name.split("-")[0] + "-0"
        ref, unpaused = capture[key]
        for k in clock.ARMS:
            row, marks = summarize(name, k, samples, pics[k], ref, unpaused["J"])
            scores += marks
            summary.append(row)
            if not intr:
                stops += endpoints(name, samples, pics[k], ref, k)
    return {"summary.csv": summary, "steps.csv": scores, "endpoints.csv": stops}


def verify(folder, write=False):
    results = tables(images.check(folder))
    with TemporaryDirectory() as d:
        for name, items in results.items():
            p = Path(d) / name
            write_table(p, items)
            if write:
                (folder / name).write_bytes(p.read_bytes())
            else:
                assert (folder / name).read_bytes() == p.read_bytes()
    for k in clock.ARMS:
        for kind, delays in (("lead", ["5", "10", "20", "50"]), ("before", ["before"])):

            def selected(rows):
                return [r for r in rows if r["arm"] == k and r["scenario"].split("-")[1] in delays]

            ends = selected(results["endpoints.csv"])
            print(
                k,
                kind,
                len(ends),
                "stops",
                sum(r["added"] == 0 for r in ends),
                "on time",
                max(r["exact_ms"] for r in ends),
                "worst ms",
            )
            for flag in (0, 1):
                rows = [r for r in selected(results["steps.csv"]) if r["latest"] == flag]
                print(
                    "received" if flag else "queued",
                    len(rows),
                    sum(r["moving"] for r in rows),
                    "moving",
                    sum(r["matches"] for r in rows),
                    "exact bytes",
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=clock.HERE / "data")
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    verify(args.folder, args.write)
