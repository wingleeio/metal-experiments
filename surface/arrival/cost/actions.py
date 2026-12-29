"""Validate receipt-to-sample ordering independently of the Metal timing totals."""

from __future__ import annotations

import csv, gzip, json
from pathlib import Path
from surface.relay.paired.shared import sha, quantile


def mutations(folder, block, k, tape, script=None):
    name = f"{k}-{block}"
    meta = json.loads((folder / (name + ".json")).read_text())
    with gzip.open(folder / (name + ".csv.gz"), "rt") as f:
        samples = list(csv.DictReader(f))
    log = folder / ("events-" + name + ".csv.gz")
    assert sha(log) == meta["event_sha256"]
    with gzip.open(log, "rt") as f:
        receipts = list(csv.DictReader(f))
    if script is None:
        with (Path(__file__).parent / "lab/fixtures/continuous.csv").open() as f:
            reader = csv.reader(f)
            assert next(reader) == ["delivery_us", "event_us", "offset_q16", "flags"]
            script = [tuple(map(int, r)) for r in reader]
    assert len(receipts) == len(script) == 1129 and len(samples) == len(tape[1]) == 1215
    anchor = meta["ticks"] / meta["rate"]
    first = tape[1][0][0]
    assert first == 10
    zero = anchor - first / 120
    last = meta["begin"]
    updates, event_us, delay, lead, curve_us, direct = [], [], [], [], [], []
    contacts = callbacks = early = consumed = 0
    for row, (tick, q, pkt, action) in zip(samples, tape[1]):
        ident, stamp, target, flags, paused = pkt
        assert not paused and int(row["accepted"]) == ident and int(row["q16"]) == q
        assert script[ident - 1][1:] == (stamp, target, flags)
        planned = action == 2 and k == "R"
        while consumed < ident:
            e = receipts[consumed]
            due, _, _, f = script[consumed]
            consumed += 1
            assert (int(e["id"]), int(e["due_us"])) == (consumed, due)
            assert due * 120 <= tick * 1000000
            start, returned = float(e["arrive"]), float(e["returned"])
            assert last <= start <= returned <= float(row["arrive"])
            last = returned
            dt = 1.0e6 * (returned - start)
            event_us.append(dt)
            delay.append(1.0e6 * (start - zero) - due)
            install = planned and consumed == ident
            immediate = not f & 1
            assert int(e["action"]) == (2 if install else int(immediate))
            assert int(e["planned_tick"]) == (tick if install else 0)
            contacts += immediate
            if k != "S" and (install or immediate):
                updates.append(dt)
            if install:
                assert not immediate and tick / 120 - due / 1.0e6 >= 0.001
                early += 1
                lead.append(1.0e6 * (zero + tick / 120 - returned))
                curve_us.append(dt)
        assert consumed == len(script) or script[consumed][0] * 120 > tick * 1000000
        assert last <= float(row["arrive"])
        last = float(row["returned"])
        actual = int(row["action"])
        assert actual == (action if flags & 1 and not planned else 0)
        if not flags & 1:
            direct.append(1.0e6 * (float(row["ca_end"]) - zero) - script[ident - 1][0])
        callbacks += actual != 0
        dt = 1.0e6 * (float(row["layer"]) - float(row["producer"]))
        if actual or k == "S":
            updates.append(dt)
        if actual == 2:
            lead.append(1.0e6 * (zero + tick / 120 - float(row["layer"])))
            curve_us.append(dt)
    assert consumed == 1129 and contacts == 796 and len(direct) == 556
    assert callbacks == dict(S=659, B=659, J=426, R=401)[k]
    assert len(updates) == dict(S=1215, B=1455, J=1222, R=1222)[k]
    assert len(lead) == (25 if k in "JR" else 0)
    assert early == (25 if k == "R" else 0)
    return dict(
        updates=len(updates),
        callbacks=callbacks,
        events=consumed,
        contacts=contacts,
        curves=len(lead),
        receipt_installs=early,
        curves_before=sum(x > 0 for x in lead),
        curves_1ms=sum(x >= 1000 for x in lead),
        min_lead_us=min(lead) if lead else None,
        median_lead_us=quantile(lead, 0.5) if lead else None,
        install_p99_us=quantile(curve_us, 0.99) if lead else None,
        event_elapsed_ms=sum(event_us) / 1000,
        event_p99_us=quantile(event_us, 0.99),
        late_event_us=quantile(delay, 0.99),
        event_past_ms=sum(t > 1000 for t in delay),
        contact_end_p99_us=quantile(direct, 0.99),
        contact_end_p50_us=quantile(direct, 0.5),
        layer_update_p99_us=quantile(updates, 0.99),
    )
