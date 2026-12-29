"""Score the three fixed feedback rules on recorded constant-velocity submissions."""

from collections import Counter, defaultdict
from heapq import heappop, heappush

RULES = ("late", "gap", "both")


def score(meta, trace, phase):
    hz = meta["hz"]
    earlier = []
    previous = known = positive = None
    counts = {name: Counter() for name in RULES}

    def near(t, n):
        return abs(t * hz - n) <= 0.2

    for i, row in enumerate(trace):
        if not row["commit"]:
            continue
        sample = row["sampled"]
        if previous is not None:
            assert previous["sampled"] <= sample
        # Accept only already delivered positive feedback. Higher indices supersede
        # lower indices, even if an older handler happens to run more recently.
        while earlier and earlier[0][0] <= sample:
            _, j = heappop(earlier)
            if trace[j]["actual"] > 0 and (known is None or known < j):
                known = j
        late = known is not None and near(trace[known]["actual"] - trace[known]["target"], 1)
        gap = previous is not None and near(row["target"] - previous["target"], 2)
        flags = (late, gap, late and gap)

        # Consult the current outcome only for scoring and future observations.
        if row["measured"]:
            assert row["shown"] and row["feedback"] > 0
            if positive is not None:
                recovers = (
                    row["actual"] > 0
                    and near(positive["actual"] - positive["target"], 1)
                    and near(row["actual"] - row["target"], 0)
                    and near(row["target"] - positive["target"], 2)
                    and near(row["actual"] - positive["actual"], 1)
                )
                for key, flag in zip(RULES, flags):
                    r = counts[key]
                    r["opportunities"] += 1
                    r["no_history"] += int(known is None)
                    r["recoveries"] += int(recovers)
                    r["flags"] += int(flag)
                    r["hits"] += int(flag and recovers)
                    r["wrong_positive"] += int(flag and not recovers and row["actual"] > 0)
                    r["wrong_zero"] += int(flag and row["actual"] == 0)
                    r["missed"] += int(not flag and recovers)
            if row["actual"] > 0:
                positive = row
        if row["shown"] and row["feedback"] > 0:
            heappush(earlier, (row["feedback"], i))
        previous = row
    result = []
    for name, c in counts.items():
        assert c["hits"] + c["missed"] == c["recoveries"] == phase["lower_transition"]
        assert c["hits"] + c["wrong_positive"] + c["wrong_zero"] == c["flags"]
        result.append(dict(trial=meta["trial"], label=meta["label"], rule=name, **c))
    return result


def summary(rows):
    groups = defaultdict(Counter)
    for row in rows:
        values = {k: v for k, v in row.items() if k not in ("trial", "label", "rule")}
        for scope in (row["label"], "pooled"):
            groups[(scope, row["rule"])].update(values)
    return [
        dict(
            label=scope,
            rule=rule,
            **v,
            precision_pct=100 * v["hits"] / v["flags"] if v["flags"] else None,
            recall_pct=100 * v["hits"] / v["recoveries"] if v["recoveries"] else None,
        )
        for (scope, rule), v in sorted(groups.items())
    ]
