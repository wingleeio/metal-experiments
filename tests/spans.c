#include "Pack.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W = 1440, N = PackRows * PackPerRow };
static ScrollQuad raw[N];
static uint8_t image[256 * 192], mask[MaskWidth * MaxMaskHeight];
static uint8_t scratch[SpanScratch];
static MaskBox cells[PackCells];
static PackedScene packed;
static SpanScene spans;
static BatchScene batches;
static ColorMap mapping;
static SpanScene first;
static ScrollQuad rawTemplate[N];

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

// Decode all lines, including the last partial cell. No owner lookup may
// point outside the allocated table, palette or reconstructed geometry.
static void checkLookup(const SpanScene *s) {
    size_t n = lookupScene(NULL, 0, s, W);
    assert(n && n < LookupLimit);
    LookupScene *a = malloc(sizeof(*a) + n * sizeof(uint16_t));
    assert(a && !lookupScene(a, n - 1, s, W));
    assert(n == lookupScene(a, n, s, W));
    assert(!lookupScene(NULL, 0, s, LookupWidth + 1));
    size_t count = mapCount(W);
    uint32_t *map = malloc(count * sizeof(*map));
    assert(map && count && !mapCount(0) && !mapCount(LookupWidth + 1));
    assert(!mapScene(map, count - 1, a, n, W));
    assert(!mapScene(map, count, a, 1, W));
    assert(mapScene(map, count, a, n, W));
    for (unsigned y = 0; y < PackRows * PackHeight; y++) {
        size_t line = a->lines[y];
        for (unsigned x = 0; x < W; x++) {
            assert(line + x / GroupX < n);
            unsigned id = a->owners[line + x / GroupX];
            if (id >= LookupIndirect) {
                size_t pos = line + id - LookupIndirect + x % GroupX;
                assert(pos < n);
                id = a->owners[pos];
            }
            uint32_t e = map[y * ((W + GroupX - 1) / GroupX) + x / GroupX];
            if (e & 0x80000000u) {
                size_t pos = (e & 0x7fffffffu) + x % GroupX;
                assert(pos < n && id == a->owners[pos]);
            } else if (e & 0x40000000u) {
                assert(id >= 64 && (e & 0x3fffffffu) == id);
            } else {
                assert(id < 64 && e == (s->colors[id] & 0xffffffu));
            }
            if (id < 64)
                assert(id < s->prefix[PaletteCount]);
            else {
                unsigned row = y / PackHeight;
                assert(id - 64 >= s->prefix[row] && id - 64 < s->prefix[row + 1]);
                assert(s->quads[id - 64].extent & (PackedFlag | (1u << 23)));
            }
        }
    }
    free(map);
    free(a);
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
            if (!gen) memcpy(rawTemplate, raw, sizeof(raw));
            bool painted = gen && recolor(&mapping, raw, first.colors);
            if (gen && !card) assert(painted);
            if (card && gen == 1) assert(!painted);
            assert((packed.quads[0].extent >> 16) == 1);
            assert(!spanScene(&spans, raw, cells, W, scratch, sizeof(scratch) - 1));
            assert(build());
            assert(spans.prefix[32] > 0 && spans.prefix[32] <= SpanLimit);
            if (!gen) {
                first = spans;
                assert(captureMap(&mapping, rawTemplate, first.colors, first.prefix[PaletteCount]));
                uint32_t unchanged[64];
                memcpy(unchanged, first.colors, sizeof(unchanged));
                // A formerly shared color splits. Reject the whole update.
                rawTemplate[2].color ^= 0x55;
                assert(!recolor(&mapping, rawTemplate, first.colors));
                assert(!memcmp(unchanged, first.colors, sizeof(unchanged)));
                rawTemplate[2].color ^= 0x55;
                rawTemplate[2].x++;
                assert(!recolor(&mapping, rawTemplate, first.colors));
                assert(!memcmp(unchanged, first.colors, sizeof(unchanged)));
            }
            if (painted) {
                assert(!memcmp(first.prefix, spans.prefix, (PackRows + 1) * sizeof(uint16_t)));
                for (int n = 0; n < spans.prefix[PackRows]; n++) {
                    PackedQuad a = first.quads[n], b = spans.quads[n];
                    assert((a.position & 0x3ffffffu) == (b.position & 0x3ffffffu));
                    assert((a.extent & ~(63u << 24)) == (b.extent & ~(63u << 24)));
                    assert(first.colors[a.position >> 26] == spans.colors[b.position >> 26]);
                    if ((a.extent & PackedFlag) || (a.extent & (1u << 23)))
                        assert(first.colors[(a.extent >> 24) & 63] == spans.colors[(b.extent >> 24) & 63]);
                }
            }
            assert(groupSpans(&batches, &spans));
            assert(batches.mask[32] + batches.fill[32] == spans.prefix[32]);
            unsigned fill = 0, mask = batches.fill[32];
            for (unsigned n = 0; n < spans.prefix[32]; ++n) {
                unsigned index = (spans.quads[n].extent & PackedFlag) ? mask++ : fill++;
                assert(!memcmp(&batches.quads[index], &spans.quads[n], sizeof(PackedQuad)));
            }
            if (!gen) {
                checkLookup(&spans);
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
    raw[5] = raw[2];
    raw[5].color = 0xf0f;
    assert(!build()); // Coincident partially covered edges.
    assert(scroll_rows(raw, N, W, 0, 0));
    raw[5] = (ScrollQuad){.x = 0, .y = 93, .w = 8, .h = 3, .u = UINT16_MAX};
    assert(!build()); // Partial-width fill on the cyclic seam.
    assert(scroll_rows(raw, N, W, 0, 0));
    raw[0].w = 10;
    assert(!build());
    puts("Span eligibility, guard texels and fractional prefix counts passed.");
}
