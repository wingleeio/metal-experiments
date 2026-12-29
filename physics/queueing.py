"""Read wheel coalescing decisions on the pinned builds. Keep only the tests and their results."""

from handoff import segments, trace_reference


def chrome_checks(path, read):
    with segments(path) as (data, text, strings):
        anchor = trace_reference(data, text, strings, "MouseWheelEventQueue::CoalescedWheelEvent")
        queue_tags = trace_reference(
            data, text, strings, "MouseWheelEventQueue::QueueEvent", unique=False
        )

    def block(at, length):
        if at % 4 or not text[0] <= at < at + length <= text[1]:
            raise ValueError("Review wheel queue range")
        ops = read(at, length)
        if len(ops) * 4 != length:
            raise ValueError("Review wheel queue instruction count")
        return dict(zip(range(at, at + length, 4), ops))

    # Work back from the coalesced-wheel trace to both direct calls.
    queued = anchor - 0x164
    flight = anchor - 0x4DC
    q = block(flight, anchor - flight + 0x30)

    def direct(at):
        if not q[at].startswith("bl 0x"):
            raise ValueError("Review wheel handler call")
        return int(q[at][3:], 16)

    accept = direct(queued + 0x30)
    merge = direct(queued + 0x4C)
    gate = block(accept, 0x80)
    add = block(merge, 0x128)

    def matches(code, start, *items):
        return all(code[start + i * 4] == item for i, item in enumerate(items))

    def compare(index, field, register, branch):
        return matches(
            gate,
            accept + index,
            f"{register} w8, [x0, #{field:#x}]",
            f"{register} w9, [x1, #{field:#x}]",
            "cmp w8, w9",
            f"b.ne {branch:#x}",
        )

    # A native phase mismatch must return false. The special case refers
    # only to events explicitly marked with a synthetic phase.
    phases = all(
        matches(
            gate,
            accept + i,
            f"ldr w{reg}, [x0, #{field:#x}]",
            f"ldr w{reg + 1}, [x1, #{field:#x}]",
            f"cmp w{reg}, w{reg + 1}",
            f"b.ne {accept + 0x64:#x}",
        )
        for i, reg, field in ((0x3C, 9, 0xC0), (0x4C, 11, 0xC4))
    )
    return {
        "merge_requires_outstanding_and_nonempty_queue": (
            anchor - 0x180 in queue_tags
            and matches(q, flight, "ldr x8, [x19, #0x28]", f"cbnz x8, {queued:#x}")
            and matches(q, queued, "ldp x8, x9, [x19, #0x18]", "cmp x8, x9", f"b.eq {flight + 8:#x}")
            and q[queued + 0x24] == f"b.ne {flight + 8:#x}"
            and q[queued + 0x34] == f"cbz w0, {flight + 8:#x}"
            and q[anchor - 0xB0] == f"cbnz w0, {anchor - 4:#x}"
        ),
        "merge_type_modifiers_units_and_synthetic_flag": (
            matches(gate, accept, "ldr w8, [x1, #0x28]", "cmp w8, #0x6", f"b.ne {accept + 0x68:#x}")
            and all(
                compare(i, field, op, accept + 0x68)
                for i, field, op in ((0xC, 0x34, "ldr"), (0x1C, 0xD5, "ldrb"), (0x2C, 0xD4, "ldrb"))
            )
        ),
        "merge_native_compares_both_phases_without_deltas": (
            phases
            and matches(
                gate,
                accept + 0x5C,
                "mov w0, #0x1",
                "ret",
                f"cbnz w8, {accept + 0x70:#x}",
                "mov w0, #0x0",
                "ret",
            )
            and not any(op.startswith(("f", "bl ")) for op in gate.values())
        ),
        "merge_synthetic_begin_change_exception": (
            matches(
                gate, accept + 0x70, "cmp w9, #0x1", "ccmp w10, #0x4, #0x0, eq", "cset w0, eq", "ret"
            )
            and add[merge + 0x104] == "ldrb w9, [x1, #0xd4]"
            and matches(add, merge + 0x11C, "mov w8, #0x1", "str w8, [x0, #0xc0]")
        ),
        "merge_adds_deltas_ticks_and_reports_totals": (
            add[merge + 0xC] == "ldr d0, [x0, #0xa8]"
            and add[merge + 0x94] == "ldur q5, [x1, #0xa8]"
            and add[merge + 0xA4] == "stur q5, [x0, #0xa8]"
            and add[merge + 0xA8] == "ldp d5, d7, [x0, #0xa8]"
            and matches(add, merge + 0xBC, "fadd.4s v0, v5, v0", "stur q0, [x0, #0xa8]")
            and q[anchor + 0x14] == "ldr s0, [x22, #0xa8]"
            and q[anchor + 0x28] == "ldr s0, [x22, #0xac]"
        ),
        "merge_uses_latest_time_and_rechecks_action_after_sum": (
            q[queued + 0x40] == "ldr x19, [x21, #0x18]"
            and q[queued + 0x50] == "str x19, [x22, #0x18]"
            and q[queued + 0x68] == "ldr w9, [x22, #0xc8]"
            and q[queued + 0x74] == "ldp s0, s1, [x22, #0xa8]"
        ),
    }


WK_FILTER = (
    "22WebWheelEventCoalescer(19next|19should)"
    "|12WebPageProxy(22handleNativeWheelEvent|27wheelEventHandlingCompleted)"
)


def webkit_checks(methods, starts, modern):
    def method(part):
        (name,) = (k for k in methods if part in k)
        return methods[name], starts[name]

    def call(ops, token):
        (i,) = (n for n, op in enumerate(ops) if op.startswith("bl ") and token in op)
        return i

    native, _ = method("12WebPageProxy22handleNativeWheelEvent")
    completed, _ = method("12WebPageProxy27wheelEventHandlingCompleted")
    send, base = method("22WebWheelEventCoalescer19shouldDispatchEvent")
    loop, start = method("22WebWheelEventCoalescer19nextEventToDispatch")
    take = "WebWheelEventCoalescer19nextEventToDispatch"
    dispatch = "12WebPageProxy16handleWheelEvent"
    decide = call(native, "WebWheelEventCoalescer19shouldDispatch")
    limit = send.index("cmp x8, #0xa")
    active = send.index("ldp x10, x11, [x19, " + ("#0x150]" if modern else "#0x120]"))
    plus = loop.index("fadd.4s v0, v0, v1")

    # Seven comparisons of the current candidate and the next queued
    # event. The two object layouts have different temporary storage.
    fields = (0x30, 0x38, 0x10, 0x50, 0x51, 0x52, 0x55)
    first = 174 if modern else 127
    skip = 107 if modern else 155

    def field_ok(i):
        n = first + 4 * i
        f = fields[i]
        a, b = (10, 11) if modern else (9, 10)
        register = "x" if i < 2 else "w"
        op = "ldr" if i < 2 else "ldrb"
        obj = "x8" if not modern else ("x9" if not i else "x0")
        left = (
            f"{op} {register}{a}, [sp, #{0x130 + f:#x}]"
            if modern
            else f"{op.replace('ldr', 'ldur')} {register}{a}, [x29, #-{0x100 - f:#x}]"
        )
        right = f"{op} {register}{b}, [{obj}, #{f:#x}]" + ("!" if modern and i == 0 else "")
        return (
            loop[n - (2 if modern and not i else 1)] == left
            and loop[n] == right
            and loop[n + 1] == f"cmp {register}{a}, {register}{b}"
            and loop[n + 2] == (f"b.ne {start + 4 * skip:#x}" if modern or i < 6 else "cset w9, eq")
        )

    # Verify both predicates on the optional raw vector. Both skip to
    # the unconditional additions for the two remaining pairs of fields.
    raw_branch = f"tbz w8, #0x0, {start + (plus - 1) * 4:#x}"
    result = plus + (38 if modern else 36)
    return {
        "merge_native_and_completion_reach_queue": (
            decide < call(native, take) < call(native, dispatch)
            and native[decide + 1].startswith("cbz w0,")
            and call(completed, "WebWheelEventCoalescer29takeOldest")
            < call(completed, take)
            < call(completed, dispatch)
        ),
        "merge_empty_inflight_bypasses_ten_event_threshold": (
            active < limit
            and send[active + 1] == "cmp x10, x11"
            and send[active + 2] == f"b.eq {base + (limit + 2) * 4:#x}"
            and send[limit + 1] == f"b.lo {base + (limit + 4) * 4:#x}"
            and send[limit + 2] == "mov w0, #0x1"
            and send[limit + 4] == "mov w0, #0x0"
        ),
        "merge_local_global_modifiers_granularity": all(field_ok(i) for i in range(4)),
        "merge_phase_momentum_precision_without_sign": (
            all(field_ok(i) for i in range(4, 7))
            and not any(op.startswith(("fcmp", "fcm", "fabs")) for op in loop[:plus])
            and (modern or (loop[skip] == "mov w9, #0x0" and loop[skip + 6].startswith("cbz w9,")))
        ),
        "merge_vector_add_stored_in_dispatch_event": (
            loop[plus - 18 : plus - 16]
            == (
                ["ldr q0, [sp, #0x170]", "ldr q1, [sp, #0x70]"]
                if modern
                else ["ldur q0, [x29, #-0xc0]", "ldr q1, [sp, #0x1b0]"]
            )
            and loop[plus + 1] == ("str q0, [sp, #0x10]" if modern else "str q0, [sp, #0x20]")
            and loop[result - 1] == ("ldr q1, [sp, #0x10]" if modern else "ldr q1, [sp, #0x20]")
            and loop[result] == ("stp q2, q1, [sp, #0xe0]" if modern else "stp q2, q1, [sp, #0x220]")
            and any("13WebWheelEventE" in op for op in loop[plus:result])
        ),
        "merge_raw_requires_both_unaccelerated_add_unconditional": (
            loop[plus - 13] == loop[plus - 11] == raw_branch
            and loop[plus - 7 : plus - 5] == ["fadd s4, s4, s6", "fadd s5, s5, s7"]
            and loop[plus - 1] == "fadd.2s v9, v2, v3"
            and loop[result + 8].startswith("str d9,")
        ),
        "merge_newer_event_and_hid_timestamps": (
            loop[plus + 3] == ("ldr d0, [sp, #0x48]" if modern else "ldr d0, [sp, #0x188]")
            and ("str d0, [sp, #0x1c8]" if modern else "str d0, [sp, #0x148]") in loop[plus:result]
            and ("ldr d0, [sp, #0x88]" if modern else "ldr d0, [sp, #0x1c8]") in loop[plus:result]
            and loop[result + 4] == ("str d0, [sp, #0x108]" if modern else "str d0, [sp, #0x248]")
        ),
    }
