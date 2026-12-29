#include "Pack.h"
#include <string.h>

_Static_assert(offsetof(PackedScene, quads) == 328, "packed geometry ABI");
_Static_assert(sizeof(PackedQuad) == 8, "packed primitive ABI");

// Crop every coverage cell to its exact nonzero extent. Pack shelves in
// descending height order. Integer texel reads need no filtering gutters.
static unsigned packAtlas(const uint8_t *r8, MaskBox *boxes, uint8_t *dest, unsigned gap) {
    unsigned x = 0, y = gap, shelf = 0;
    memset(dest, 0, MaskWidth * MaxMaskHeight);
    memset(boxes, 0, sizeof(MaskBox) * PackCells);
    for (unsigned k = 0; k < PackCells; ++k) {
        const uint8_t *p = r8 + (k / 16) * 32 * 256 + (k % 16) * 16;
        unsigned l = 16, t = 32, r = 0, b = 0;
        for (unsigned j = 0; j < 32; ++j) {
            for (unsigned i = 0; i < 16; ++i) {
                if (!p[j * 256 + i]) continue;
                if (i < l) l = i;
                if (j < t) t = j;
                if (i >= r) r = i + 1;
                if (j >= b) b = j + 1;
            }
        }
        if (r > l && b > t) boxes[k] = (MaskBox){l, t, r - l, b - t, 0, 0};
    }
    for (unsigned h = 32; h; --h) {
        for (unsigned k = 0; k < PackCells; ++k) {
            MaskBox *a = boxes + k;
            if (a->h != h) continue;
            if (x + a->w > MaskWidth) {
                x = 0;
                y += shelf + gap;
                shelf = 0;
            }
            if (y + h + gap > MaxMaskHeight) return 0;
            if (shelf < h) shelf = h;
            a->x = x;
            a->y = y;
            const uint8_t *p = r8 + ((k / 16) * 32 + a->dy) * 256 + (k % 16) * 16 + a->dx;
            for (unsigned j = 0; j < h; ++j)
                memcpy(dest + (y + j) * MaskWidth + x, p + j * 256, a->w);
            x += a->w;
        }
    }
    return y + shelf + gap;
}

unsigned packMasks(const uint8_t *r8, MaskBox *boxes, uint8_t *dest) {
    return packAtlas(r8, boxes, dest, 0);
}

// Linear filtering moves vertically only. A single shared row of zeros
// isolates two shelves. Horizontal sampling always hits a texel center.
unsigned packLinearMasks(const uint8_t *r8, MaskBox *boxes, uint8_t *dest) {
    return packAtlas(r8, boxes, dest, 1);
}

// Preserve paint order. Only the first, full, opaque rectangle of a row
// may fold into the pass clear. Zero-area padding and empty masks disappear.
static bool buildPacked(PackedScene *out, const ScrollQuad *in, const MaskBox *boxes, uint32_t width,
                        bool subpixel) {
    if (!out || !in || !boxes || width > 16384 || !width) return false;
    unsigned n = 0, colors = 1;
    out->colors[0] = in[0].color;
    for (unsigned row = 0; row < PackRows; ++row) {
        out->prefix[row] = n;
        for (unsigned i = 0; i < PackPerRow; ++i) {
            ScrollQuad q = in[row * PackPerRow + i];
            if (i == 0 && (q.u != UINT16_MAX || q.x || q.y || q.w != width || q.h != PackHeight)) return false;
            if (!q.w || !q.h) continue;
            if (!i && q.color == out->colors[0]) {
                if (!subpixel) continue;
                q.h = 1;
            }
            if ((unsigned)q.x + q.w > width || q.y + q.h > PackHeight) return false;
            uint32_t x = q.x, y = q.y + row * PackHeight;
            uint32_t extent = q.w | ((uint32_t)q.h << 16);
            if (q.u != UINT16_MAX) {
                if (q.w != 16 || q.h != 32 || q.u % 16 || q.v % 32 || q.u >= 256 || q.v >= 192) return false;
                MaskBox a = boxes[q.v / 32 * 16 + q.u / 16];
                if (!a.w || !a.h) continue;
                x += a.dx;
                y += a.dy;
                extent =
                    PackedFlag | a.x | ((uint32_t)a.y << 8) | ((uint32_t)a.w << 16) | ((uint32_t)a.h << 24);
            }
            unsigned color = 0;
            while (color < colors && out->colors[color] != q.color)
                ++color;
            if (color == 64 || x >= 16384 || y >= 4096) return false;
            if (color == colors) out->colors[colors++] = q.color;
            out->quads[n++] = (PackedQuad){x | (y << 14) | (color << 26), extent};
        }
    }
    out->prefix[PackRows] = n;
    return true;
}

// Same input and transforms as the packed variant, retaining the original
// 16-byte geometry stride and shader. This separates crop/clear work from
// extra unpacking and dependent palette reads on the GPU.
bool trimScene(ScrollQuad *in, const MaskBox *boxes, uint32_t width) {
    if (!in || !boxes || !width || width > 16384) return false;
    uint32_t clear = in[0].color;
    for (unsigned i = 0; i < PackRows * PackPerRow; ++i) {
        ScrollQuad *q = in + i;
        if (!(i % PackPerRow)) {
            if (q->u != UINT16_MAX || q->x || q->y || q->w != width || q->h != PackHeight) return false;
            if (q->color == clear) q->w = 0;
        }
        if (!q->w || !q->h || q->u == UINT16_MAX) continue;
        if (q->w != 16 || q->h != 32 || q->u % 16 || q->v % 32 || q->u >= 256 || q->v >= 192) return false;
        if ((unsigned)q->x + q->w > width || (unsigned)q->y + q->h > PackHeight) return false;
        MaskBox a = boxes[q->v / 32 * 16 + q->u / 16];
        if (a.dx + a.w > 16 || a.dy + a.h > 32 || a.x + a.w > MaskWidth || a.y + a.h > MaxMaskHeight)
            return false;
        q->x += a.dx;
        q->y += a.dy;
        q->w = a.w;
        q->h = a.h;
        q->u = a.x;
        q->v = a.y;
    }
    return true;
}

bool packScene(PackedScene *out, const ScrollQuad *in, const MaskBox *boxes, uint32_t width) {
    return buildPacked(out, in, boxes, width, false);
}
bool packFractional(PackedScene *out, const ScrollQuad *in, const MaskBox *boxes, uint32_t width) {
    return buildPacked(out, in, boxes, width, true);
}

_Static_assert(sizeof(SpanScene) == 32328 && offsetof(SpanScene, quads) == 328, "opaque span ABI");
static unsigned palette(SpanScene *out, unsigned *colors, uint32_t c) {
    unsigned i = 0;
    while (i < *colors && out->colors[i] != c)
        i++;
    if (i == *colors && i < 64) out->colors[(*colors)++] = c;
    return i;
}
static bool pushSpan(SpanScene *out, unsigned *n, ColorSpan span) {
    if (*n == SpanLimit || span.a >= 64 || span.b >= 64 || span.x >= 16384 || span.y >= 4096 || !span.w ||
        !span.h)
        return false;
    uint32_t pos = span.x | ((uint32_t)span.y << 14) | ((uint32_t)span.a << 26);
    uint32_t extent = ((uint32_t)span.b << 24);
    if (span.u == SolidSpan) {
        if (span.h >= 128 || span.v > 2) return false;
        extent |= span.w | ((uint32_t)span.h << 16) | (span.v ? 1u << 23 : 0u) | (span.v == 2 ? 1u << 30 : 0u);
    } else {
        if (span.w > 16 || span.h > 32 || span.u >= 128) return false;
        extent |= PackedFlag | span.u | ((uint32_t)span.v << 7) | ((uint32_t)(span.w - 1) << 15) |
                  ((uint32_t)(span.h - 1) << 19);
    }
    out->quads[(*n)++] = (PackedQuad){pos, extent};
    return true;
}

// Insert a boundary while preparing the row. Exclude padding so the number
// of intervals is bounded by twice the number of source quads.
static unsigned lowerEdge(const uint16_t *edges, unsigned n, uint16_t x) {
    unsigned i = 0;
    while (i < n) {
        unsigned m = (i + n) / 2;
        if (edges[m] < x)
            i = m + 1;
        else
            n = m;
    }
    return i;
}
static void addEdge(uint16_t *edges, unsigned *n, uint16_t x) {
    unsigned i = lowerEdge(edges, *n, x);
    if (i < *n && edges[i] == x) return;
    memmove(&edges[i + 1], &edges[i], (*n - i) * sizeof(*edges));
    edges[i] = x;
    ++*n;
}

// Prepare one row at a time. Keep a temporary 8-bit map, never a color
// image of the whole document. Paint solid interiors in their original
// order. Resolve each changed scanline as a run of adjacent color pairs.
// The GPU interpolates a run once per vertex. Only the cropped glyphs
// need per-fragment coverage. This proof requires a flat, opaque backdrop.
bool spanScene(SpanScene *out, ScrollQuad *in, const MaskBox *boxes, uint32_t w, uint8_t *scratch,
               size_t bytes) {
    if (!out || !in || !scratch || !boxes || !w || w > 16384 || bytes < SpanScratch) return false;
    unsigned colors = 0, n = 0;
    for (unsigned row = 0; row < PackRows; row++) {
        const ScrollQuad *r = in + row * PackPerRow;
        if (r[0].u != UINT16_MAX || r[0].x || r[0].y || r[0].w != w || r[0].h != PackHeight) return false;
        if (palette(out, &colors, r[0].color) >= 64) return false;
    }
    if (!trimScene(in, boxes, w)) return false;
    for (unsigned row = 0; row < PackRows; row++) {
        ScrollQuad *r = in + row * PackPerRow;
        unsigned y0 = row * PackHeight;
        out->prefix[row] = n;
        // Between successive x boundaries, every fill and glyph covers
        // every x position or none. Work in interval indices until emission.
        uint16_t edges[2 * PackPerRow] = {0, w};
        unsigned count = 2;
        for (unsigned i = 1; i < PackPerRow; i++) {
            ScrollQuad q = r[i];
            if (!q.w || !q.h) continue;
            if (q.x + q.w > w || q.y + q.h > PackHeight || !q.y) return false;
            addEdge(edges, &count, q.x);
            addEdge(edges, &count, q.x + q.w);
        }
        unsigned stride = count - 1;
        // trimScene folded the clear-colored background.
        memset(scratch, 0, stride * PackHeight);
        uint8_t shades[PackPerRow + 1] = {0};
        shades[PackPerRow] = palette(out, &colors, in[((row + 1) % PackRows) * PackPerRow].color);
        memset(scratch + stride * PackHeight, PackPerRow, stride);
        for (unsigned i = 0; i < PackPerRow; ++i) {
            ScrollQuad q = r[i];
            if (!q.w || !q.h) continue;
            if (q.u != UINT16_MAX) continue;
            unsigned shade = shades[i] = palette(out, &colors, q.color);
            if (!pushSpan(out, &n, (ColorSpan){q.x, y0 + q.y, q.w, q.h, shade, shade, SolidSpan, 0}))
                return false;
            unsigned first = lowerEdge(edges, count, q.x), end = lowerEdge(edges, count, q.x + q.w);
            // Blending two translucent boundary fragments against one
            // another is not the same as blending their endpoint colors.
            // An existing transition beneath either edge is ineligible.
            unsigned bottom = q.y + q.h;
            uint8_t *top = scratch + q.y * stride + first;
            uint8_t *base = scratch + bottom * stride + first;
            if (q.y && memcmp(top, top - stride, end - first)) return false;
            if (bottom < PackHeight) {
                if (memcmp(base, base - stride, end - first)) return false;
            } else if (q.x || q.w != w) {
                return false; // Only a full-width row end retains full coverage.
            }
            for (unsigned y = q.y; y < q.y + q.h; y++)
                memset(scratch + y * stride + first, i, end - first);
        }
        for (unsigned y = 0; y < PackHeight; ++y) {
            const uint8_t *a = scratch + y * stride, *b = a + stride;
            if (!memcmp(a, b, stride)) continue;
            for (unsigned x = 0; x < stride;) {
                unsigned start = x++;
                if (a[start] == b[start]) continue;
                while (x < stride && a[x] == a[start] && b[x] == b[start])
                    ++x;
                const bool entering = b[start] > a[start];
                const unsigned fg = shades[entering ? b[start] : a[start]];
                const unsigned bg = shades[entering ? a[start] : b[start]];
                if (!pushSpan(out, &n,
                              (ColorSpan){edges[start], y0 + y, edges[x] - edges[start], 1, fg, bg, SolidSpan,
                                          entering ? 1 : 2}))
                    return false;
            }
        }
        for (unsigned i = 0; i < PackPerRow; ++i) {
            ScrollQuad q = r[i];
            if (!q.w || !q.h || q.u == UINT16_MAX) continue;
            if (!q.y || q.u >= SolidSpan || q.v > 255) return false;
            // The whole expanded mask must have one earlier owner. A
            // later solid would have a higher index in at least one cell.
            unsigned first = lowerEdge(edges, count, q.x), end = lowerEdge(edges, count, q.x + q.w);
            unsigned bg = scratch[q.y * stride + first];
            if (bg >= i) return false;
            for (unsigned y = q.y - 1; y <= q.y + q.h; ++y) {
                uint8_t *p = scratch + y * stride + first;
                for (unsigned k = 0; k < end - first; ++k)
                    if (p[k] != bg) return false;
                if (y < q.y + q.h) memset(p, 255, end - first);
            }
            if (!pushSpan(
                    out, &n,
                    (ColorSpan){q.x, y0 + q.y, q.w, q.h, palette(out, &colors, q.color), shades[bg], q.u, q.v}))
                return false;
        }
    }
    out->prefix[PackRows] = n;
    out->prefix[PaletteCount] = colors;
    return true;
}

_Static_assert(sizeof(BatchScene) == 32400 && offsetof(BatchScene, quads) == 400, "batch scene ABI");
bool groupSpans(BatchScene *out, const SpanScene *in) {
    if (!out || !in || in->prefix[0] || in->prefix[PackRows] > SpanLimit) return false;
    if (in->prefix[PaletteCount] > 64) return false;
    memcpy(out->colors, in->colors, in->prefix[PaletteCount] * sizeof(*out->colors));
    unsigned total = in->prefix[PackRows], solid = 0, masks = 0;
    for (unsigned row = 0; row < PackRows; ++row) {
        out->fill[row] = solid;
        out->mask[row] = masks;
        if (in->prefix[row + 1] < in->prefix[row] || in->prefix[row + 1] > total) return false;
        for (unsigned i = in->prefix[row]; i < in->prefix[row + 1]; ++i) {
            PackedQuad q = in->quads[i];
            if (q.extent & PackedFlag)
                ++masks;
            else
                out->quads[solid++] = q;
        }
    }
    out->fill[PackRows] = solid;
    out->fill[PaletteCount] = in->prefix[PaletteCount];
    out->mask[PackRows] = masks;
    unsigned next = solid;
    for (unsigned i = 0; i < total; i++) {
        PackedQuad q = in->quads[i];
        if (q.extent & PackedFlag) out->quads[next++] = q;
    }
    return next == total;
}

_Static_assert(offsetof(ScrollQuad, color) == 12, "paint template shape length");
bool captureMap(ColorMap *map, const ScrollQuad *input, const uint32_t *colors, unsigned count) {
    if (!map || !input || !colors || !count || count > 64) return false;
    map->count = 0;
    for (unsigned i = 0; i < PackRows * PackPerRow; i++) {
        ScrollQuad q = input[i];
        unsigned j = 0;
        if (q.w && q.h) {
            while (j < count && colors[j] != q.color)
                ++j;
            if (j == count) return false;
        }
        q.color = j;
        map->shape[i] = q;
    }
    map->count = count;
    return true;
}

bool recolor(const ColorMap *map, const ScrollQuad *input, uint32_t *colors) {
    if (!map || !input || !colors || !map->count || map->count > 64) return false;
    uint64_t seen = 0;
    uint32_t proposed[64];
    for (unsigned i = 0; i < PackRows * PackPerRow; i++) {
        const ScrollQuad *a = &map->shape[i], *b = &input[i];
        if (memcmp(a, b, offsetof(ScrollQuad, color))) return false;
        if (!a->w || !a->h) continue;
        unsigned k = a->color;
        if (k >= map->count) return false;
        uint64_t bit = 1ull << k;
        if (seen & bit) {
            if (proposed[k] != b->color) return false;
        } else {
            proposed[k] = b->color;
            seen |= bit;
        }
    }
    if (seen != (UINT64_MAX >> (64 - map->count))) return false;
    memcpy(colors, proposed, map->count * sizeof(*colors));
    return true;
}

_Static_assert(offsetof(LookupScene, owners) == 45640, "compute table ABI");
typedef struct {
    uint16_t x, y, w, h, value;
} Range;

static Range rangeOf(const PackedQuad q, unsigned id) {
    bool mask = (q.extent & PackedFlag) != 0;
    unsigned y = (q.position >> 14) & 4095;
    unsigned width = mask ? ((q.extent >> 15) & 15) + 1 : q.extent & 65535;
    unsigned height = mask ? ((q.extent >> 19) & 31) + 2 : (q.extent >> 16) & 127;
    unsigned value = mask || (q.extent & (1u << 23)) ? 64 + id : q.position >> 26;
    return (Range){q.position & 16383, y - (unsigned)mask, width, height, value};
}

_Static_assert(sizeof(LookupColors) == 1024, "Metal colors ABI");
void lookupColors(LookupColors *dest, const uint32_t colors[64]) {
    // Match the different precision at the vertex output and the
    // BGRA8 destination read. Keep the two rounding points explicit.
    for (unsigned i = 0; i < 64; i++) {
        for (unsigned k = 0; k < 4; k++) {
            unsigned byte = k == 3 ? 255 : (colors[i] >> (16 - 8 * k)) & 255u;
            _Float16 ink = (float)byte * (float)(_Float16)(1.0f / 255.0f);
            _Float16 paper = (float)byte * (1.0f / 255.0f);
            memcpy(&dest->ink[i][k], &ink, sizeof(ink));
            memcpy(&dest->paper[i][k], &paper, sizeof(paper));
        }
    }
}

size_t lookupScene(LookupScene *dest, size_t capacity, const SpanScene *source, uint32_t width) {
    if (!width || width > LookupWidth || !source || source->prefix[0] || source->prefix[PackRows] > SpanLimit)
        return 0;
    if (!dest) capacity = LookupLimit;
    if (capacity > LookupLimit) capacity = LookupLimit;
    if (dest) {
        memcpy(&dest->source, source, sizeof(*source));
        LookupColors paint;
        lookupColors(&paint, source->colors);
        memcpy(dest->ink, paint.ink, sizeof(paint.ink));
        memcpy(dest->paper, paint.paper, sizeof(paint.paper));
    }
    uint16_t owner[LookupWidth];
    const size_t groups = (width + GroupX - 1) / GroupX;
    size_t used = 0;
    for (unsigned row = 0; row < PackRows; ++row) {
        const unsigned first = source->prefix[row], last = source->prefix[row + 1];
        if (last < first || last > SpanLimit) return 0;
        const unsigned base = row * PackHeight;
        bool boundary[PackHeight + 1] = {true};
        for (unsigned i = first; i < last; ++i) {
            Range r = rangeOf(source->quads[i], i);
            if (!r.w || !r.h || r.x + r.w > width || r.y < base || r.y + r.h > base + PackHeight) return 0;
            boundary[r.y - base] = boundary[r.y + r.h - base] = true;
        }
        size_t start = 0;
        for (unsigned j = 0; j < PackHeight; ++j) {
            unsigned y = base + j;
            if (boundary[j]) {
                start = used;
                if (groups > capacity - used) return 0;
                used += groups;
                memset(owner, 0, width * sizeof(*owner));
                // Respect source paint order, including edge corrections over
                // solid interiors. The final compute kernel writes each pixel once.
                for (unsigned i = first; i < last; ++i) {
                    Range r = rangeOf(source->quads[i], i);
                    if (y < r.y || y >= r.y + r.h) continue;
                    for (unsigned x = r.x; x < r.x + r.w; ++x)
                        owner[x] = r.value;
                }
                for (unsigned x = 0; x < width; x += GroupX) {
                    unsigned count = width - x < GroupX ? width - x : GroupX;
                    uint16_t value = owner[x];
                    if (memcmp(owner + x, owner + x + 1, (count - 1) * sizeof(*owner))) {
                        if (used - start >= LookupIndirect || count > capacity - used) return 0;
                        value = (uint16_t)(LookupIndirect + (used - start));
                        if (dest) memcpy(dest->owners + used, owner + x, count * sizeof(*owner));
                        used += count;
                    }
                    if (dest) dest->owners[start + x / GroupX] = value;
                }
            }
            if (dest) dest->lines[y] = (uint32_t)start;
        }
    }
    return used;
}

bool mapScene(uint32_t *entries, size_t count, const LookupScene *scene, size_t words, uint32_t width) {
    if (!entries || !scene || !count || count != mapCount(width) || !words || words > LookupLimit) return false;
    size_t groups = (width + GroupX - 1) / GroupX;
    for (unsigned y = 0; y < PackRows * PackHeight; ++y) {
        size_t start = scene->lines[y];
        if (start > words || words - start < groups) return false;
        for (unsigned g = 0; g < groups; ++g) {
            uint32_t owner = scene->owners[start + g];
            if (owner & LookupIndirect) {
                uint32_t mixed = scene->lines[y] + owner - LookupIndirect;
                unsigned length = width - g * GroupX;
                if (length > GroupX) length = GroupX;
                if (mixed > words || words - mixed < length) return false;
                owner = 0x80000000u | mixed;
            } else if (owner < 64) {
                owner = scene->source.colors[owner] & 0xffffffu;
            } else {
                if (owner >= 64 + SpanLimit) return false;
                owner |= 0x40000000u;
            }
            *entries++ = owner;
        }
    }
    return true;
}
