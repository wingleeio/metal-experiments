"""Compare both GPU counters in balanced blocks with measured interval lengths."""

from statistics import median


def energy(groups, pairs):
    """Test both channels independently. Preserve pooled and per-pair differences."""
    for a, b in pairs:
        blocks = []
        for i in range(1, 9):
            records = [v for v in groups if v["scenario"] == "normal" and v["block"] == i]
            assert len(records) == 4
            one, two = (next(v for v in records if v["arm"] == k) for k in (a, b))
            blocks.append((one, two, records.index(one) < records.index(two)))
        assert sum(r[2] for r in blocks) == 4
        for channel in ("gpu", "alt_gpu"):
            w = channel + "_mw"
            if any(w not in x for r in blocks for x in r[:2]):
                yield dict(
                    control=a,
                    test=b,
                    channel=channel,
                    lower="",
                    first="",
                    second="",
                    early="",
                    later="",
                    pooled="",
                    passed=0,
                )
                continue

            def pooled(n):
                return sum(r[n][w] * r[n]["energy_seconds"] for r in blocks) / sum(
                    r[n]["energy_seconds"] for r in blocks
                )

            lower = sum(t[w] * t["energy_seconds"] < s[w] * s["energy_seconds"] for s, t, _ in blocks)
            diff = lambda series: median(t[w] - s[w] for s, t, _ in series)
            first, second = (diff([r for r in blocks if r[2] == v]) for v in (True, False))
            early, later = diff(blocks[:4]), diff(blocks[4:])
            delta = pooled(1) - pooled(0)
            yield dict(
                control=a,
                test=b,
                channel=channel,
                lower=lower,
                first=round(first, 6),
                second=round(second, 6),
                early=round(early, 6),
                later=round(later, 6),
                pooled=round(delta, 6),
                passed=int(lower >= 7 and max(first, second, delta) < 0),
            )
