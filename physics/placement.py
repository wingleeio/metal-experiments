"""Additional arm64 Chrome 159 checks. Only use on the framework pinned in inspect_scroll.

Trace the floating scroll accumulator and screen transform snapping independently.
Match the snap field by a named diagnostic, then use its *observed* offset to
find the paired write. No addresses, machine code or disassembly are exported.
"""

import re
import struct

from handoff import segments, trace_reference


def paired_store(data, text, offset):
    """Find a unique aligned pair of float stores for the two adjacent components."""

    def store(i):
        # ARM64 STR S with an unsigned, scaled immediate. Fixed allocation in this build.
        return 0xBD000000 | ((offset // 4 + i) << 10) | (21 << 5) | i

    if offset % 4 or not 0 < offset < 4096:
        raise ValueError("Unexpected transform field")
    needle = struct.pack("<II", store(0), store(1))
    first = data.find(needle, *text)
    if first < 0 or first % 4 or data.find(needle, first + 1, text[1]) >= 0:
        raise ValueError("Review the Chrome snap correction store")
    return first


def placement_checks(thin, read):
    with segments(thin) as (data, text, strings):

        def block(base, lo, hi):
            if base % 4 or not text[0] <= base + lo < base + hi <= text[1]:
                raise ValueError("Unexpected scroll instruction range")
            seq = read(base + lo, hi - lo)
            if len(seq) * 4 != hi - lo:
                raise ValueError("Review scroll instruction boundaries")
            return dict(zip(range(lo, hi, 4), seq))

        def label(tag):
            return trace_reference(data, text, strings, tag)

        def field(op):
            return int(re.fullmatch(r"add x1, x20, #(0x[0-9a-f]+)", op)[1], 16)

        diagnostic = label("snap_amount")
        tags = block(diagnostic, -24, 16)
        name = label("ScrollTree::ScrollBy")
        setter_label = label("ScrollTree::SetScrollOffset")
        raw = field(tags[-16])
        snap = field(tags[4])
        # The vector traced immediately before snap_amount must actually be scroll_offset.
        ptr = int(re.fullmatch(r"adrp x0, (0x[0-9a-f]+)", tags[-24])[1], 16)
        ptr += int(re.fullmatch(r"add x0, x0, #(0x[0-9a-f]+)", tags[-20])[1], 16)
        other = (
            strings[0] <= ptr and ptr + 14 <= strings[1] and data[ptr : ptr + 14] == b"scroll_offset\0"
        )
        write = paired_store(data, text, snap)

    def target(op, prefix):
        if not op.startswith(prefix + " 0x"):
            raise ValueError("Unexpected scroll branch")
        return int(op.split()[-1], 16)

    move = block(name, -0x210, 0x50)
    move.update(block(name, 0x68, 0x2AC))
    setter = target(move[-0x128], "bl")
    save = block(setter, 0, 0x26C)
    update = block(write, -0x444, 0x20)
    alternate = target(update[-0x64], "tbnz w9, #0x0,")
    wide = block(alternate, 0, 0x10)
    apply = target(update[0xC], "b.ne")
    correction = block(apply, 0, 0x8C)

    return {
        "scroll_pair_axis_mask_and_add": target(move[-0x204], "cbnz w0,") == name - 4
        and move[-0x200] == "ldr d0, [x19]"
        and move[-0x1E8].startswith("cmtst.2s ")
        and move[-0x1E4] == "and.8b v0, v1, v0"
        and move[-0x16C] == "ldur d1, [x8, #0xc]"
        and move[-0x168] == "ldur d2, [x8, #0x14]"
        and move[-0x164] == "fadd.2s v8, v1, v2"
        and move[-0x15C] == "fadd.2s v9, v0, v8",
        "clamped_pair_reaches_named_setter": move[-0x148] == "fcmgt.2s v1, v9, v0"
        and move[-0x144] == "bif.8b v0, v9, v1"
        and move[-0x140] == "fcmlt.2s v1, v0, #0.0"
        and move[-0x13C] == "bic.8b v9, v0, v1"
        and move[-0x138] == "str d9, [sp, #0x8]"
        and move[-0x130] == "add x2, sp, #0x8"
        and target(save[0x58], "cbnz w0,") == setter_label - 4
        and setter + 0x264 == setter_label,
        "float_offset_delta_and_remainder": save[0x2C] == "mov x19, x2"
        and save[0x1EC] == "ldr d0, [x19]"
        and save[0x1F0] == "ldur d1, [x8, #0xc]"
        and save[0x1F4] == "fsub.2s v0, v0, v1"
        and save[0x20C] == "stur d0, [x8, #0x14]"
        and move[-0xFC] == "fadd.2s v0, v8, v0"
        and move[-0xF8] == "fsub.2s v0, v0, v9",
        "named_scroll_offset_and_snap_fields": other
        and tags[-8] == tags[12]
        and snap == raw + 8
        and raw == 0x14C,
        "update_writes_scroll_offset_without_rounding": target(move[-0x114], "bl") == name + 0x68
        and move[0x1E4] == f"ldr s1, [x9, #{raw:#x}]"
        and move[0x1E8] == f"ldr s2, [x9, #{raw + 4:#x}]"
        and move[0x268] == "ldur d0, [x11, #0xc]"
        and move[0x26C] == "ldur d1, [x11, #0x14]"
        and move[0x270] == "fadd.2s v0, v0, v1"
        and move[0x298] == f"add x10, x9, #{raw:#x}"
        and move[0x29C] == "str d0, [x10]"
        and not any(op.startswith(("frint", "fcvt")) for i, op in move.items() if 0x270 < i < 0x29C),
        "snap_flag_and_animation_gate": update[-0x444] == f"str w8, [x21, #{raw - 4:#x}]"
        and update[-0x440] == "mov w9, #0x840"
        and update[-0x43C] == "and w9, w8, w9"
        and update[-0x438] == "cmp w9, #0x800"
        and target(update[-0x434], "b.eq") == write - 0xB8
        and target(update[-0x8C], "tbz w8, #0x3,") == write - 0x430,
        "translation_round_both_widths": update[-0x60] == "ldr d0, [x8, #0x98]"
        and update[-0x5C] == "frinta.2s v0, v0"
        and update[-0x58] == "str d0, [x8, #0x98]"
        and wide[0] == "ldr q0, [x8, #0xf0]"
        and wide[4] == "frinta.2d v0, v0"
        and wide[8] == "str q0, [x8, #0xf0]"
        and target(wide[12], "b") == write - 0x54,
        "correction_pair_separate_from_scroll": update[0] == f"str s0, [x21, #{snap:#x}]"
        and update[4] == f"str s1, [x21, #{snap + 4:#x}]"
        and update[8] == "fcmp s0, #0.0"
        and update[0x10] == "fcmp s1, #0.0"
        and target(update[0x14], "b.ne") == apply
        and correction[8] == "fneg s2, s1"
        and correction[12] == "fneg s3, s0"
        and correction[0x80].startswith("fmul.2s ")
        and correction[0x84].startswith("fadd.2s ")
        and correction[0x88] == "str d0, [x21, #0xb8]",
    }
