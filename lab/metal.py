"""Recalculate the offscreen thresholds on verified trial rows. No GPU or window."""

from pathlib import Path
import argparse, csv, json, statistics as st


if __package__:
    from .recordings import recorded_chips
else:
    from recordings import recorded_chips

ROOT = Path(__file__).resolve().parents[1] / "surface/arrival"
PAIRS = {
    "direct": ("NF", "NX", "ND"),
    "slots": ("DM", "XZ"),
    "dispatch": ("FT", "DK", "FK"),
    "component": ("FA", "XP", "FP", "AP"),
    "views": ("FV", "DC", "FC"),
    "columns": ("FP", "FL", "FB", "PL", "PB", "LB"),
    "candidate": ("FQ", "TQ", "VQ", "FT", "FV"),
    "entry": ("QL", "LA", "FQ", "FL", "FA", "QA"),
    "copy": ("FC", "FH", "FK", "CH", "HK"),
    "consume": ("FP", "FB", "FT", "PB", "PT", "BT"),
    "contact": ("FR", "FI", "FL"),
    "ring": ("FS", "FR", "FD"),
    "edges": ("FA", "FS", "AS", "FD", "AD"),
    "lean": ("QL", "LA", "FQ", "FL", "FA", "QA"),
    "batch": ("QP", "QB", "FQ", "FP", "FB", "PB"),
}
NAMES = dict(
    A="Full API",
    P="Packed API",
    N="Local CA",
    F="Page draw",
    D="Dictionary",
    X="Packed",
    M="Dict 4",
    Z="Packed 4",
    T="Page write",
    K="Dict write",
)


def table(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def summarize(folder, study):
    patched = {"edges": "SD", "ring": "SRD", "contact": "RIL"}.get(study, "")
    runs = table(folder / "trials.csv")
    m = json.loads((folder / "environment.json").read_text())
    assert len(runs) == 48 and m["mode"] == "time"
    names = dict(NAMES)
    if study in ("lean", "entry"):
        names.update(Q="Staged", L="Direct", A="Early")
    if study == "copy":
        names.update(C="Compute", H="Whole blit", K="Dictionary")
    if study == "consume":
        names.update(P="Private", B="Ring blit", T="Ring draw")
    if study == "contact":
        names.update(R="On callback", I="On input", L="Latter half")
    if study == "ring":
        names.update(S="Full page", R="One ring", D="Two rings")
    if study == "edges":
        names.update(A="Early", S="One backing", D="Two backings")
    if study == "batch":
        names.update(Q="Current", P="One ahead", B="Two ahead")
    if study == "views":
        names.update(V="Alias", D="Draw twice", C="Alias+draw")
    if study == "columns":
        names.update(P="Packed", L="Column map", B="Strips")
    if study == "candidate":
        names.update(V="Alias draw", Q="Alias write")
    print(f"\n{m['machine']}   {study}   local texture, 120 Hz schedule")
    print("P99 in µs, as median / worst run. Normal misses of 9,720. Stress misses of 4,860.")
    print("Method          Submit      GPU      Normal    Stress    End MiB   Peak MiB    GPU mW")
    groups = {}
    for k in dict.fromkeys("".join(PAIRS[study])):
        cases = sorted(
            [r for r in runs if r["arm"] == k], key=lambda x: (x["scenario"], int(x["block"]))
        )
        assert [(r["scenario"], int(r["block"])) for r in cases] == [
            (mode, n + 1) for mode, count in (("normal", 8), ("stress", 4)) for n in range(count)
        ]
        assert all(
            int(r["submitted"]) - int(r["retry_submitted"]) + int(r["skipped"]) == 1215 for r in cases
        )
        assert all(int(r["missed"]) == int(r["skipped"]) + int(r["late"]) for r in cases)
        assert all(int(r["waits"]) == int(r["gpu_waits"]) == 0 for r in cases)
        groups[k] = cases[:8]

        def durations(metric):
            if metric == "gpu_p99_us" and k in patched:
                assert all(not r[metric] and not int(r["commands"]) for r in cases)
                return "n/a"
            values = [float(x[metric]) for x in cases[:8]]
            return f"{st.median(values):.0f}/{max(values):.0f}"

        def misses(rows):
            return sum(int(r["missed"]) for r in rows)

        def med(key):
            return st.median(float(r[key]) for r in cases[:8])

        mw = sum(float(r["gpu_mj"]) for r in cases[:8]) / sum(float(r["seconds"]) for r in cases[:8])
        print(
            f"{names[k]:<12} {durations('through_submit_p99_us'):>10} {durations('gpu_p99_us'):>10}"
            f"{misses(cases[:8]):8} {misses(cases[8:]):9} {med('end_mib'):10.1f} {med('peak_mib'):10.1f} {mw:9.1f}"
        )
    print("Check each candidate against its matched control. Listed items missed at least one goal.")
    for a, b in PAIRS[study]:
        rows = groups[b]
        ref = groups[a]
        results = []
        for name, metric in (
            ("CPU", "cpu_ms"),
            ("GPU", "gpu_ms"),
            ("end memory", "end_mib"),
            ("peak memory", "peak_mib"),
            ("process energy", "process_mj"),
        ):
            if st.median(float(r[metric]) / float(c[metric]) for c, r in zip(ref, rows)) >= 1:
                results.append(name)
        pair = next(r for r in table(folder / "paired.csv") if r["reference"] == a and r["arm"] == b)
        if not int(pair["passed"]):
            results.append("whole-GPU power")
        for name, metric, threshold in (
            ("submit", "through_submit_p99_us", 300.0),
            ("execution", "gpu_p99_us", 500.0),
        ):
            if b in patched and metric == "gpu_p99_us":
                continue
            n = sum(float(x[metric]) >= threshold for x in rows)
            if n:
                results.append(f"{name} P99 in {n}/8")
        if sum(int(r["missed"]) for r in rows) >= 10:
            results.append("normal miss rate")
        if sum(int(r["missed"]) for r in rows) > sum(int(r["missed"]) for r in ref):
            results.append("extra misses")
        detail = ", ".join(results) if results else "normal targets met"
        print(f"  {names[b]} vs {names[a]}   {detail}")
    print("Physical display and trackpad response require separate measurements.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, nargs="?")
    cli.add_argument("study", choices=list(PAIRS), nargs="?")
    opt = cli.parse_args()
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    if opt.folder:
        if not opt.study:
            cli.error("Choose the study recorded in this directory.")
        summarize(opt.folder, opt.study)
    else:
        for study in PAIRS:
            for chip in recorded_chips(study):
                path = ROOT / study
                if study in (
                    "component",
                    "views",
                    "columns",
                    "candidate",
                    "batch",
                    "lean",
                    "entry",
                    "edges",
                    "ring",
                    "consume",
                    "contact",
                    "copy",
                ):
                    path = ROOT.parents[1] / "engine"
                    if study != "component":
                        path /= study
                summarize(path / chip, study)
