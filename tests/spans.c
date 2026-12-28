#include "Pack.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

enum { W = 1440, N = PackRows * PackPerRow };
static ScrollQuad raw[N];
static uint8_t image[256 * 192], mask[MaskWidth * MaxMaskHeight];
static uint8_t scratch[SpanScratch];
static MaskBox cells[PackCells];
static PackedScene packed;
static SpanScene spans;
static BatchScene batches;

static bool build(void) {
    return spanScene(&spans, raw, cells, W, scratch, sizeof(scratch));
}

static void checkCounts(const uint16_t *prefix) {
    for (unsigned p = 0; p < PackRows * PackHeight; p++) {
        unsigned k = p / PackHeight;
        for (unsigned h = 1; h <= 3072; h += 23) {
            for (unsigned f = 0; f <= 1; f++) {
                unsigned n = 0;
                unsigned first = k, last = (p + h + f - 1) / PackHeight;
                for (unsigned j = first; j <= last; j++) {
                    unsigned i = j % PackRows;
                    n += prefix[i + 1] - prefix[i];
                }
                assert((fractionalCount(prefix, p | (f << 16), h) & ~PackedFlag) == n);
            }
        }
        assert((fractionalCount(prefix, p | 0xffff0000u, 3072) & ~PackedFlag) ==
               (unsigned)(prefix[32] + prefix[k + 1] - prefix[k]));
    }
}

int main(void) {
    for (unsigned i = 0; i < PackCells; ++i)
        image[((i / 16) * 32 + 10) * 256 + (i % 16) * 16 + 4] = 255;
    assert(packLinearMasks(image, cells, mask));
    for (unsigned k = 0; k < PackCells; k++) {
        MaskBox m = cells[k];
        assert(m.y > 0 && m.h == 1 && m.w == 1);
        assert(mask[m.y * MaskWidth + m.x] == 255 && !mask[(m.y - 1) * MaskWidth + m.x] &&
               !mask[(m.y + 1) * MaskWidth + m.x]);
    }
    for (unsigned card = 0; card < 2; card++) {
        for (unsigned gen = 0; gen < 101; gen++) {
            assert((card ? scroll_glide_cards : scroll_rows)(raw, N, W, 0, gen));
            assert(packFractional(&packed, raw, cells, W));
            assert((packed.quads[0].extent >> 16) == 1);
            assert(!spanScene(&spans, raw, cells, W, scratch, sizeof(scratch) - 1));
            assert(build());
            assert(spans.prefix[32] > 0 && spans.prefix[32] <= SpanLimit);
            assert(groupSpans(&batches, &spans));
            assert(batches.mask[32] + batches.fill[32] == spans.prefix[32]);
            unsigned fill = 0, mask = batches.fill[32];
            for (unsigned n = 0; n < spans.prefix[32]; ++n) {
                unsigned index = (spans.quads[n].extent & PackedFlag) ? mask++ : fill++;
                assert(!memcmp(&batches.quads[index], &spans.quads[n], sizeof(PackedQuad)));
            }
            if (!gen) {
                checkCounts(batches.fill);
                checkCounts(batches.mask);
                for (unsigned y = 0; y < 3072; y++) {
                    uint32_t b = batchCount(&batches, y | 0x80000000u, 900);
                    assert((b >> 16) + (b & 65535u) ==
                           (fractionalCount(spans.prefix, y | 0x80000000u, 900) & ~PackedFlag));
                }
                checkCounts(packed.prefix);
                checkCounts(spans.prefix);
            }
        }
    }
    assert(scroll_rows(raw, N, W, 0, 0));
    raw[4] = raw[3];
    assert(!build()); // Two non-disjoint masks.
    assert(scroll_rows(raw, N, W, 0, 0));
    raw[8] = (ScrollQuad){.x = 44, .y = 30, .w = 16, .h = 32, .u = UINT16_MAX, .color = 0xffffff};
    assert(!build()); // A later solid obscures text.
    assert(scroll_rows(raw, N, W, 0, 0));
    raw[2] = (ScrollQuad){.x = 44, .y = 42, .w = 16, .h = 1, .u = UINT16_MAX, .color = 0xffffff};
    assert(!build()); // The glyph backdrop is not a single color.
    assert(scroll_rows(raw, N, W, 0, 0));
    raw[0].w = 10;
    assert(!build());
    puts("Span eligibility, guard texels and fractional prefix counts passed.");
}
