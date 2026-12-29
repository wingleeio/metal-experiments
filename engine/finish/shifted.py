"""Compare the guarded owner and its two endings with fixed stalls and phase shifts."""

import argparse, csv, sys
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.finish.build import HERE, build
from surface.arrival.phase import compare, cover
from surface.arrival import interrupt, clock


def plans():
    yield "first", compare.OFFSETS, False, None
    yield "second", cover.OTHER, True, None
    for label, seed in (("third", 482107), ("fourth", 731029)):
        rng = Random(seed)
        phases = rng.sample(range(8333), 8)
        yield label, rng.sample(range(-5000, 6001), 5), False, phases


def metrics(group, k, subset):
    change = lambda label: sum(r[label] for r in subset)
    return dict(
        group=group,
        arm=k,
        stops=len(subset),
        earlier=sum(r["delta"] < 0 for r in subset),
        later=sum(r["delta"] > 0 for r in subset),
        p50_ms=median(r["elapsed_ms"] for r in subset),
        p95_ms=sorted(r["elapsed_ms"] for r in subset)[len(subset) * 95 // 100 - 1],
        worst_ms=max(r["elapsed_ms"] for r in subset),
        large=change("large"),
        new_large=change("new_large"),
        wide_new=change("wide_new_large"),
        reverse=change("reverse"),
        wide_reverse=change("wide_reverse"),
        larger_last=change("higher_last"),
        larger_peak=change("higher_peak"),
        larger_change=change("higher_change"),
        longer_hold=change("longer_hold"),
        max_last=max(r["last_px"] for r in subset),
        max_change=max(r["max_change_px"] for r in subset),
    )


def score(folder, write):
    if write:
        folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as d:
        root = Path(d)
        # compare.held calls its first reference "R". Here it is the
        # original, completely unmodified G, also checked against prior data.
        clients = {"R": cover.compile_owner(root / "G", "G")}
        for k in ("bounded", "half"):
            clients[k] = build(root / k, k)
        for binary in clients.values():
            interrupt.exercise(binary)
        allrows = []
        summaries = []
        for group, shifts, half, phases in plans():
            rows = compare.held(clients, shifts, half, True, dict.fromkeys(clients, "R"), phases)
            for r in rows:
                if r["arm"] == "R":
                    r["arm"] = "G"
                r["prior"] = "G"
            if group != "fourth":
                with (cover.HERE / "boundary" / (group + ".csv")).open() as f:
                    control = [x for x in csv.DictReader(f) if x["arm"] == "G"]
                current = [x for x in rows if x["arm"] == "G"]
                assert len(current) == len(control) == 1280
                for a, b in zip(current, control):
                    assert all(
                        str(a[k]) == b[k]
                        for k in (
                            "name",
                            "leg",
                            "tick",
                            "phase_us",
                            "delay_ms",
                            "shift_us",
                            "max_hold",
                            "large",
                            "reverse",
                        )
                    )
            compare.table(folder / (group + ".csv"), rows, write)
            allrows.extend(rows)
            for k in ("G", "bounded", "half"):
                item = metrics(group, k, [r for r in rows if r["arm"] == k])
                summaries.append(item)
                print(
                    group,
                    k,
                    item["earlier"],
                    item["later"],
                    item["new_large"],
                    item["longer_hold"],
                    flush=True,
                )
        for k in ("G", "bounded", "half"):
            summaries.append(metrics("all", k, [r for r in allrows if r["arm"] == k]))
        compare.table(folder / "summary.csv", summaries, write)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=HERE / "shifted")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    if not __debug__:
        raise RuntimeError("Use assertions")
    score(a.folder.resolve(), a.write)
