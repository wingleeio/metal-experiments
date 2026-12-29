"""Release-specific wheel phase checks for the arm64 Chrome framework.

Read just the __TEXT sections used by the input trace labels. All code locations stay local.
"""

from contextlib import contextmanager
import mmap
import struct


@contextmanager
def segments(path):
    with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        magic, cpu, _, _, commands, length = struct.unpack_from("<6I", data)
        if magic != 0xFEEDFACF or cpu != 0x0100000C or length > len(data) - 32:
            raise ValueError("Expected the thin arm64 framework.")
        sections = {}
        offset = 32
        for _ in range(commands):
            kind, size = struct.unpack_from("<II", data, offset)
            if size < 8 or offset + size > 32 + length:
                raise ValueError("Malformed load command.")
            if kind == 0x19 and data[offset + 8 : offset + 15] == b"__TEXT\0":
                (count,) = struct.unpack_from("<I", data, offset + 64)
                if 72 + count * 80 > size:
                    raise ValueError("Malformed text command.")
                for i in range(count):
                    name, va, n, pos = struct.unpack_from("<16s16xQQI", data, offset + 72 + i * 80)
                    if va != pos or pos + n > len(data):
                        raise ValueError("Review new image layout.")
                    sections[name.rstrip(b"\0")] = (pos, pos + n)
            offset += size
        yield data, sections[b"__text"], sections[b"__cstring"]


def trace_reference(data, text, strings, name, *, unique=True):
    """Resolve adjacent arm64 adrp + add pairs loading a specific trace label."""
    tag = name.encode("ascii") + b"\0"
    address = data.find(tag, *strings)
    if address < 0 or data.find(tag, address + 1, strings[1]) >= 0:
        raise ValueError("Expected a unique Chrome trace label for " + name)
    # High halfword of a 64-bit ADD with a 12-bit unshifted page offset.
    end = bytes([(address >> 6) & 63, 0x91])
    cursor = text[0] + 6
    matches = []
    while True:
        index = data.find(end, cursor, text[1])
        if index < 0:
            break
        cursor = index + 1
        if index % 4 != 2 or data[index - 1] >> 2 != address & 63:
            continue
        pc = index - 6
        adrp, add = struct.unpack_from("<II", data, pc)
        if adrp & 0x9F000000 != 0x90000000 or adrp & 31 != (add >> 5) & 31:
            continue
        delta = ((adrp >> 5) & 0x7FFFF) << 2 | ((adrp >> 29) & 3)
        if delta & (1 << 20):
            delta -= 1 << 21
        if (pc >> 12) + delta == address >> 12:
            matches.append(pc + 4)
    if not unique:
        return matches
    if len(matches) != 1:
        raise ValueError("Review the wheel trace reference for " + name)
    return matches[0]


def timeout_store(data, text):
    """Find the two duration fields in one initializer. Units are Chrome TimeDelta µs."""
    # The same object holds two wheel timers. Identify the 100,000 µs immediate
    # written to +0x238, independently check the 500,000 µs field at +0x68.
    stores = []
    start, stop = text
    # MOVZ w8, low16 and MOVK w8, high16 (shift 16). STR x8, [x19, unsigned offset].
    value = 100000
    signature = struct.pack(
        "<3I",
        0x52800008 | ((value & 65535) << 5),
        0x72A00008 | ((value >> 16) << 5),
        0xF9000268 | (0x238 // 8 << 10),
    )
    while True:
        at = data.find(signature, start, stop)
        if at == -1:
            break
        if at % 4 == 0:
            stores.append(at)
        start = at + 1
    if len(stores) != 1:
        raise ValueError("Review timeout initialization on this version.")
    return stores[0]


def handoff_checks(path, read):
    """Follow phase branches into the named pending-end paths in retail Chrome 159."""
    with segments(path) as (data, text, strings):

        def tag(key, **options):
            return trace_reference(data, text, strings, key, **options)

        trace = tag("MouseWheelPhaseHandler::AddPhaseIfNeededAndScheduleEndEvent")
        dispatch = tag("MouseWheelPhaseHandler Dispatched")
        ignored = tag("MouseWheelPhaseHandler Ignored", unique=False)
        send = tag("MouseWheelPhaseHandler::SendSyntheticWheelEventWithPhaseEnded")
        ack = tag("MouseWheelEventQueue::ProcessMouseWheelAck")
        start_tag = tag("InputHandlerProxy::HandleGestureScrollBegin")
        predictor_tag = tag("ScrollPredictor::ResampleScrollEvents")
        init = timeout_store(data, text)

    def block(address, byte_count):
        if address % 4 or not text[0] <= address < address + byte_count <= text[1]:
            raise ValueError("Unexpected wheel function location.")
        ops = read(address, byte_count)
        if len(ops) * 4 != byte_count:
            raise ValueError("Unexpected instruction layout.")
        return dict(zip(range(address, address + byte_count, 4), ops))

    def to(line, kind):
        prefix = kind + " 0x"
        if not line.startswith(prefix):
            raise ValueError("Review phase branch and layout for this Chrome build.")
        return int(line[len(prefix) :], 16)

    def contains(code, *items):
        return all(x in code.values() for x in items)

    def unique(code, test):
        (at,) = (k for k, v in code.items() if v == test)
        return at

    # Trace labels live in the cold branches. Bound every search by an inspected range.
    phase = block(trace - 0x24C, 0x388)
    setup = block(init - 0x128, 0x144)
    q = block(ack - 0x4E4, 0x410)
    begin_check = trace - 0x208
    begin = to(phase[begin_check + 8], "b.eq")
    end = to(phase[begin_check + 16], "b.eq")
    inertia = to(phase[begin_check + 28], "b.eq")
    blocked = to(phase[end + 8], "b.eq")
    timer = to(phase[end + 28], "bl")
    schedule = block(timer, 0xCC)
    broken = block(to(phase[trace + 0x104], "bl"), 0xD8)
    momentum = unique(q, "ldr w10, [x9, #0xc4]")
    inertial = to(q[momentum + 4], "cbnz w10,")
    rail = unique(q, "ldr w11, [x9, #0xc8]")
    checks = {
        "phase_handler_began_ended_then_momentum_began": (
            phase[begin_check] == "ldr w8, [x19, #0xc0]"
            and phase[begin_check + 4] == phase[begin_check + 24] == "cmp w8, #0x1"
            and phase[begin_check + 12] == "cmp w8, #0x8"
            and phase[begin_check + 20] == "ldr w8, [x19, #0xc4]"
        ),
        "direct_begin_dispatches_pending_end": to(phase[begin + 4], "bl") + 0x88 == dispatch,
        "momentum_begin_ignores_pending_end": to(phase[inertia + 4], "bl") + 0x88 in ignored,
        "blocked_end_uses_immediate_empty_end": (
            phase[end] == "ldr w8, [x19, #0xc4]"
            and phase[end + 4] == "cmp w8, #0x40"
            and to(phase[blocked + 8], "bl") + 0x108 == send
            and contains(
                block(send - 0x108, 0x50),
                "stp xzr, xzr, [x19, #0x118]",
                "mov w8, #0x8",
                "str w8, [x19, #0x130]",
            )
        ),
        "phase_timeouts_500_and_100_ms_in_one_initializer": contains(
            setup,
            "mov w9, #0xa120",
            "movk w9, #0x7, lsl #16",
            "stp xzr, x9, [x19, #0x60]",
            "str wzr, [x19, #0x148]",
            "str wzr, [x19, #0x230]",
            "mov w8, #0x86a0",
            "movk w8, #0x1, lsl #16",
            "str x8, [x19, #0x238]",
        ),
        "ended_schedules_with_100_ms_field": (
            phase[end + 12] == "ldr x8, [x20, #0x238]"
            and phase[end + 24] == "mov x2, x8"
            and contains(schedule, "mov x19, x2", "add x0, x20, #0x8", "mov x2, x19")
            and contains(phase, "ldr x2, [x20, #0x68]", "bl " + hex(timer))
        ),
        "timer_direction_test_uses_signed_products_and_ack": (
            contains(
                broken,
                "ldr w8, [x19, #0x230]",
                "cmp w8, #0x2",
                "ldr s0, [x20, #0xa8]",
                "ldr s0, [x20, #0xac]",
                "ldr s1, [x19, #0x200]",
                "ldr s1, [x19, #0x204]",
            )
            and sum(op.startswith("fmul s") for op in broken.values()) == 2
        ),
        "wheel_ack_separates_momentum_and_contact": (
            q[inertial] == "mov w11, #0x2"
            and q[momentum + 8] == "ldr w11, [x9, #0xc0]"
            and q[momentum + 16] == "mov w11, #0x1"
            and to(q[inertial + 4], "b") == momentum + 20
            and q[momentum + 20] == "str w11, [sp, #0x154]"
        ),
        "wheel_ack_preserves_both_axes_before_rail": (
            q[rail - 8] == "str s1, [sp, #0x148]"
            and q[rail - 4] == "str s0, [sp, #0x14c]"
            and q[rail + 4] == "cmp w11, #0x1"
            and q[rail + 12] == "cmp w11, #0x2"
            and q[to(q[rail + 8], "b.eq")] == "str wzr, [sp, #0x144]"
            and q[to(q[rail + 16], "b.eq")] == "str wzr, [sp, #0x140]"
        ),
        "wheel_ack_ends_or_cancels_either_phase": contains(
            q,
            "cmp w10, #0x8",
            "ccmp w10, #0x10, #0x4, ne",
            "cmp w11, #0x8",
            "ccmp w11, #0x10, #0x4, ne",
        ),
    }
    # The trace labels for compositor begin and per-event resampling
    # identify different functions. Follow begin's trace return, its reset
    # helper, and the separate guarded synthetic-update call to the latter.
    entry = to(block(start_tag + 24, 4)[start_tag + 24], "b")
    first = block(entry, 20)
    reset_ptr = to(first[entry + 12], "bl")
    reset = block(reset_ptr, 20)
    synthetic_call = start_tag - 0x540
    caller = block(synthetic_call - 0x24, 0x2C)
    target = to(caller[synthetic_call], "bl")
    generate = block(target, 0x128)
    resample = to(generate[target + 0x124], "bl")
    event = block(resample, 0x6C)
    branch = to(event[resample + 0x64], "cbnz w0,")
    slot = unique(q, "str w11, [sp, #0x180]")
    checks.update(
        {
            "wheel_ack_touchpad_event_device": contains(
                q,
                "add x10, sp, #0xe0",
                "stp x22, x12, [sp, #0xe0]",
                "str s1, [sp, #0x140]",
                "str s0, [sp, #0x144]",
            )
            and q[slot - 4] == "mov w11, #0x1",
            "gesture_begin_reset_requires_device_two": (
                first[entry] == "ldr x0, [x20, #0xa8]"
                and to(first[entry + 4], "cbz x0,") == entry + 16
                and first[entry + 8] == "mov x1, x19"
                and list(reset.values())[:4]
                == ["ldr w8, [x1, #0xa0]", "cmp w8, #0x2", "cset w8, eq", "strb w8, [x0, #0x60]"]
            ),
            "synthetic_update_same_predictor_and_gate": (
                caller[synthetic_call - 0x24] == "ldr x0, [x19, #0xa8]"
                and generate[target + 0x1C] == "ldrb w8, [x0, #0x60]"
                and to(generate[target + 0x20], "cbnz w8,") == target + 0x48
                and generate[target + 0x24] == "mov x20, #0x0"
                and generate[target + 0x28] == "mov x0, x20"
                and generate[target + 0x44] == "ret"
                and to(generate[target + 0x60], "cbz w0,") == target + 0x24
            ),
            "synthetic_update_device_and_resampling_trace": (
                contains(
                    generate,
                    "mov x22, x3",
                    "str w22, [sp, #0x108]",
                    "add x3, sp, #0x68",
                    "mov w5, #0x1",
                )
                and "ldp s0, s1, [x3, #0x60]" in event.values()
                and branch + 0x18 == predictor_tag
            ),
        }
    )
    return checks


def double_loads(data, text, address):
    """Find page-relative scalar loads of one double in the thin image."""
    opcode = 0xFD400000 | (((address & 4095) // 8) << 10)
    suffix = struct.pack("<I", opcode)[2:]
    cursor = text[0] + 6
    while True:
        index = data.find(suffix, cursor, text[1])
        if index < 0:
            break
        cursor = index + 1
        pos = index - 2
        if pos % 4 or data[index - 1] >> 2 != (opcode >> 10) & 63:
            continue
        adrp, load = struct.unpack_from("<II", data, pos - 4)
        if adrp & 0x9F000000 != 0x90000000 or adrp & 31 != (load >> 5) & 31:
            continue
        pages = ((adrp >> 5) & 0x7FFFF) << 2 | ((adrp >> 29) & 3)
        if pages & (1 << 20):
            pages -= 1 << 21
        if ((pos - 4) >> 12) + pages == address >> 12:
            yield pos


def edge_checks(path, read, stubs, literal_refs):
    """Identify the specific elastic response and neighboring displacement conversions."""
    with segments(path) as (data, text, _):
        # Source float constants widened to double. Require a function using
        # both, a time conversion and the expf import, plus the inverse pair.
        parameters = struct.unpack("<ff", struct.pack("<ff", 1.6, 0.31))
        pair = data.find(struct.pack("<dd", *parameters), text[1])
        if pair == -1 or pair & 7:
            raise ValueError("Review the stretch parameter table.")
        period = set(double_loads(data, text, pair))
        gain = set(double_loads(data, text, pair + 8))
        (entry,) = (p for p in period if p + 20 in gain)
        core = read(entry - 0x1C, 0x80)
        refs = literal_refs(core)
        if len(refs) != 3 or any(kind != "d" or addr + 8 > len(data) for addr, kind in refs):
            raise ValueError("Unexpected stretch constant layout")
        values = [struct.unpack_from("<d", data, addr)[0] for addr, _ in refs]
        (call,) = (op for op in core if op.startswith("bl 0x"))
        stub = read(int(call.split()[1], 16), 12)
        destination = int(stub[0].split()[-1], 16) + int(stub[1].split("#")[-1], 16)
        convert = read(entry + 0xB8, 0xD8)
    return {
        "edge_time_us_and_damping_constants": values == [1e6, *parameters]
        and "fmov d0, #-20.00000000" in core
        and sum(op.startswith("fdiv d") for op in core) == 2,
        "edge_decay_target_expf": stub[0].startswith("adrp x16, ")
        and stub[1].startswith("add x16, x16, #")
        and stub[2] == "br x16"
        and stubs.get(destination) == "_expf",
        "edge_initial_position_plus_velocity_then_decay": (
            core.index("fmul.2s v1, v2, v1[0]")
            < core.index("fadd.2s v1, v1, v2")
            < core.index("fmul.2s v0, v1, v0[0]")
            < core.index("frintm.2s v0, v0")
        ),
        "edge_forward_inverse_stretch_rounding": "mov w8, #0xcccd" in convert
        and "movk w8, #0x3d4c, lsl #16" in convert
        and "fmov.2s v1, #20.00000000" in convert
        and convert.count("frintm.2s v0, v0") == 2
        and sum(op.startswith("fmul.2s") for op in convert) == 2,
    }
