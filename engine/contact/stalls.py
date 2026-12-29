"""Exercise the recorded contact interruption and 21 other callback delays."""


def stalls(rows):
    # The first late contact observed with the one-bank M5 Max replay.
    delays = {1534: 9400208}
    manual = []
    last = 0
    for op, tick, index, identifier, q, flags, ns, hold in rows:
        assert not ns and not hold
        if op:
            direct = not (flags & 1)
        elif index:
            if direct and tick == last + 1:
                manual.append(tick)
            if tick == 1534:
                assert direct and (index, identifier, q) == (1012, 923, 1724 << 16)
            last = tick
    assert 1534 in manual
    # Always spaced by at least 24 opportunities. Include controls shorter
    # than one period and account separately for the dates affected later.
    i = 0
    for tick in manual[11::24]:
        if abs(tick - 1534) < 24:
            continue
        delays[tick] = (5, 10, 20, 50)[i % 4] * 1000000
        i += 1
    assert i >= 16
    # The replay clock uses units of 1/120,000,000 s. Delay servicing
    # the two packets immediately before the observed gap to their actual
    # entry offsets in normal-5-R. Preserve source timestamps and values.
    observed = {922: 1534000000 - 139970, 923: 1534000000 - 139870}
    altered = []
    for op, stamp, num, src, q, flags, _, _ in rows:
        service = observed.get(num, stamp) if op else stamp
        assert service >= stamp
        altered.append((op, service, num, src, q, flags, 0 if op else delays.get(stamp, 0), 0))
    return altered


def record(folder, meta, normal, call, sha, save):
    import gzip, json

    rows = [tuple(map(int, r.split())) for r in normal.splitlines()]
    tape = "".join(" ".join(map(str, r)) + "\n" for r in stalls(rows)).encode()
    meta["stalls"] = {}
    for arm in "RIL":
        log = call(arm, "run", tape, 0).stdout
        report = json.loads(log.split(b"\n", 1)[0])
        assert report["arm"] == arm and report["phase"] == 0
        assert report["final"] == meta["checks"][arm]["last"]
        dest = folder / ("stall-" + arm + ".log.gz")
        dest.write_bytes(gzip.compress(log, mtime=0))
        meta["stalls"][arm] = sha(dest)
        save()
        print("additional callback delays", arm, flush=True)
