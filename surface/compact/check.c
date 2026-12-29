// Standalone contract tests for the immutable, 32-wide dictionary.
#include "Dictionary.h"
#include <assert.h>
#include <stdio.h>

static void capacity(void) {
    Dictionary *d = calloc(1, sizeof(*d));
    assert(d);
    uint16_t cell[GroupX] = {0}, code;
    assert(!intern(d, cell, 0, &code) && !intern(d, cell, GroupX + 1, &code));
    for (unsigned i = 0; i < LookupIndirect; ++i) {
        cell[0] = i % 64;
        cell[1] = i / 64;
        assert(intern(d, cell, GroupX, &code) && code == LookupIndirect + i);
        assert(!memcmp(cell, d->vectors[code - LookupIndirect], sizeof(cell)));
    }
    cell[2] = 1;
    assert(!intern(d, cell, GroupX, &code));
    cell[2] = 0;
    assert(intern(d, cell, GroupX, &code) && code == 65535 && d->count == LookupIndirect);
    free(d);
}

static void maskBounds(void) {
    SpanScene input = {0};
    Operations ops;
    input.colors[0] = 0xff010203;
    input.prefix[PackRows] = 1;
    unsigned x = 514, y = 3060;
    for (unsigned v = 0; v <= 240; v += 240) {
        // Maximal x in the atlas, the very first row and last row.
        input.quads[0] = (PackedQuad){x | (y << 14) | (63u << 26),
                                      PackedFlag | 112u | (v << 7) | (15u << 15) | (15u << 19) | (52u << 24)};
        assert(compileOps(&ops, &input) && ops.op[0] == 0x010203);
        unsigned tag = ops.op[64];
        assert(!(tag & Mixed) && (tag & Mask) && (tag & Blend));
        assert(((tag >> 22) & 63u) == 63 && ((tag >> 16) & 63u) == 52);
        for (unsigned i = 0; i < 16; i++)
            assert(((x + i + tag) & 127u) == 112 + i);
        for (int j = -1; j < 16; j++)
            assert((int)((y + j + (tag >> 7)) & 511u) - 1 == (int)v + j);
    }
    input.quads[0].extent += 1;
    assert(!compileOps(&ops, &input));
    input.quads[0].extent += 127;
    assert(!compileOps(&ops, &input));
    input.quads[0] = (PackedQuad){x, PackedFlag};
    assert(!compileOps(&ops, &input));
    input.quads[0] = (PackedQuad){x, (1u << 23) | (1u << 30) | (18u << 24)};
    assert(compileOps(&ops, &input) && ops.op[64] == (Blend | Flip | (18u << 16)));
    input.prefix[PackRows] = SpanLimit + 1;
    assert(!compileOps(&ops, &input));
}

static void bounds(void) {
    Dictionary *d = calloc(1, sizeof(*d));
    LookupScene *source = calloc(1, sizeof(*source) + sizeof(uint16_t) * 3);
    uint16_t *index = calloc(mapCount(33), sizeof(*index));
    assert(d && source && index);
    source->owners[0] = 17;
    source->owners[1] = LookupIndirect + 2;
    source->owners[2] = 11;
    assert(compactRows(d, index, source, 3, 33) && d->count == 1);
    for (size_t i = 0; i < mapCount(33); i += 2)
        assert(index[i] == 17 && index[i + 1] == LookupIndirect && d->vectors[0][0] == 11);
    for (int i = 1; i < GroupX; i++)
        assert(!d->vectors[0][i]);
    assert(!compactRows(d, index, source, 2, 33));
    assert(!compactRows(d, index, source, 3, LookupWidth + 1));
    source->owners[2] = 64;
    assert(!compactRows(d, index, source, 3, 33));
    source->owners[2] = 0;
    source->lines[1] = UINT32_MAX;
    assert(!compactRows(d, index, source, 3, 33));
    free(index);
    free(source);
    free(d);
}

int main(void) {
    maskBounds();
    bounds();
    capacity();
    puts("Checked 32768 dictionary entries, final group, atlas guards and rejection paths.");
    return 0;
}
