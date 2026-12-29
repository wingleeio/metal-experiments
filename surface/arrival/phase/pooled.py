"""Recompute the stop comparison across all three timing sets."""

from __future__ import annotations
import argparse, csv, sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.phase import compare
from surface.arrival.phase.prepare import HERE


def collect(folder):
    group = []
    for case in ("first", "second", "third"):
        with (folder / (case + ".csv")).open() as f:
            group.extend(csv.DictReader(f))
    assert len(group) == 3 * 3840
    rows = []
    for i in range(0, len(group), 3):
        trio = group[i : i + 3]
        first = trio[0]
        assert "".join(r["arm"] for r in trio) == "RFG"
        for shot in trio:
            assert all(
                shot[k] == first[k]
                for k in ("name", "phase_us", "shift_us", "delay_ms", "leg", "normal")
            )
            data = {
                k: (
                    v
                    if k in ("name", "arm", "prior")
                    else float(v)
                    if k.endswith(("_px", "_ms"))
                    else int(v)
                )
                for k, v in shot.items()
            }
            assert data["tick"] - int(first["tick"]) == data["delta"]
            assert data["tick"] - data["normal"] == data["added"]
            data["hold_delta"] = data["max_hold"] - int(first["max_hold"])
            data["last_delta"] = data["last_px"] - float(first["last_px"])
            rows.append(data)
    result = []
    for row in compare.totals(rows, "RFG"):
        subset = [x for x in rows if x["arm"] == row["arm"] and row["script"] in ("all", x["name"])]
        assert all(not x["wide_reverse"] for x in subset)
        row.update(
            mean_ms=mean(x["elapsed_ms"] for x in subset),
            max_added_hold=max(x["hold_delta"] for x in subset),
            shorter_hold=sum(x["hold_delta"] < 0 for x in subset),
            max_last_increase_px=max(x["last_delta"] for x in subset),
            wide_peak_px=max(x["wide_peak_px"] for x in subset),
        )
        result.append(row)
        if row["script"] == "all":
            print(row)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "boundary")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    if not __debug__:
        raise RuntimeError("Keep assertions enabled.")
    compare.table(a.folder / "pooled.csv", collect(a.folder), a.write)
