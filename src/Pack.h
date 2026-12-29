#pragma once
#include "scroll.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Layout shared with PackedScene in scroll.metal. The fixed bounds match
// the synthetic workload. Unsupported input must use the ordinary path.
enum {
    PackRows = 32,
    PackPerRow = 80,
    PackHeight = 96,
    PackCells = 96,
    MaskWidth = 128,
    MaxMaskHeight = 256,
    PackedFlag = 0x80000000u
};

typedef struct {
    uint32_t position, extent;
} PackedQuad;
typedef struct {
    uint32_t colors[64];
    uint16_t prefix[36];
    PackedQuad quads[PackRows * PackPerRow];
} PackedScene;
typedef struct {
    uint8_t dx, dy, w, h, x, y;
} MaskBox;

unsigned packMasks(const uint8_t *r8, MaskBox *boxes, uint8_t *dest);
unsigned packLinearMasks(const uint8_t *r8, MaskBox *boxes, uint8_t *dest);
bool packScene(PackedScene *out, const ScrollQuad *in, const MaskBox *boxes, uint32_t width);
static inline uint32_t packedCount(const PackedScene *s, uint32_t offset, uint32_t height) {
    unsigned first = offset / PackHeight;
    unsigned end = (offset + height + PackHeight - 1) / PackHeight;
    unsigned last = end <= PackRows ? s->prefix[end] : s->prefix[PackRows] + s->prefix[end - PackRows];
    return (last - s->prefix[first]) | PackedFlag;
}
bool trimScene(ScrollQuad *in, const MaskBox *boxes, uint32_t width);

// Fractional versions preserve the top transition of a row folded into
// the render-pass clear. The prefix table indexes only surviving quads.
bool packFractional(PackedScene *out, const ScrollQuad *in, const MaskBox *boxes, uint32_t width);

// A specialized static group with opaque fills and small isolated glyphs.
// A solid span carries the two colors on either side of its vertical edge.
// A glyph carries its foreground and the flat color behind its whole cell.
enum { SpanLimit = 4000, SolidSpan = 255, SpanScratch = 2 * PackPerRow * (PackHeight + 1) };
typedef struct {
    uint16_t x, y, w, h;
    uint8_t a, b, u, v;
} ColorSpan;
typedef struct {
    uint32_t colors[64];
    uint16_t prefix[36];
    PackedQuad quads[SpanLimit];
} SpanScene;

// Reject unsupported groups during preparation, before publication.
bool spanScene(SpanScene *out, ScrollQuad *in, const MaskBox *boxes, uint32_t width, uint8_t *scratch,
               size_t bytes);
static inline uint32_t fractionalCount(const uint16_t *prefix, uint32_t packed, uint32_t height) {
    unsigned y = packed & 65535u, first = y / PackHeight;
    unsigned end = (y + height + (packed >> 16 ? 1 : 0) + PackHeight - 1) / PackHeight;
    unsigned last = end <= PackRows ? prefix[end] : prefix[PackRows] + prefix[end - PackRows];
    return (last - prefix[first]) | PackedFlag;
}

// Opaque masks only cover a flat constant background. Keep fills and
// masks in separate contiguous ranges for the two-pipeline experiment.
typedef struct {
    uint32_t colors[64];
    uint16_t fill[36], mask[36];
    PackedQuad quads[SpanLimit];
} BatchScene;
bool groupSpans(BatchScene *out, const SpanScene *in);

static inline uint32_t batchCount(const BatchScene *scene, uint32_t packed, uint32_t height) {
    unsigned fills = fractionalCount(scene->fill, packed, height) & ~PackedFlag;
    unsigned masks = fractionalCount(scene->mask, packed, height) & ~PackedFlag;
    return fills | (masks << 16);
}

// A paint-only update can reuse immutable interval geometry if each
// previous color is replaced consistently and all primitive shapes agree.
// Keep one CPU-side template only for documents with changing generations.
typedef struct {
    ScrollQuad shape[PackRows * PackPerRow];
    unsigned count;
} ColorMap;
enum { PaletteCount = PackRows + 1 };
bool captureMap(ColorMap *map, const ScrollQuad *input, const uint32_t *palette, unsigned colors);
bool recolor(const ColorMap *map, const ScrollQuad *input, uint32_t *palette);

// A compute-only static group. Adjacent lines can share a run table.
// A cell contains a palette index, a span index biased by 64, or a high
// bit plus a line-relative offset to at most 32 individual owners.
enum { GroupX = 32, LookupIndirect = 32768, LookupWidth = 8192, LookupLimit = 2 * 1024 * 1024 };
typedef struct {
    SpanScene source;
    uint32_t lines[PackRows * PackHeight];
    uint16_t ink[64][4], paper[64][4];
    uint16_t owners[];
} LookupScene;

// A shape-stable generation can change just these 1,024 bytes. The
// immutable texture and ownership indices can serve all in-flight slots.
typedef struct {
    uint16_t ink[64][4], paper[64][4];
} LookupColors;
void lookupColors(LookupColors *out, const uint32_t colors[64]);

// Count first with a NULL destination. Return zero on an unsupported shape.
// Capacity and the returned count are both in 16-bit words after the header.
size_t lookupScene(LookupScene *dest, size_t capacity, const SpanScene *source, uint32_t width);

// First-level array for the flat compute comparison. A uniform group holds
// RGB directly or a transition index tagged with bit 30. A mixed group
// holds an absolute offset in the same 16-bit owner stream tagged with bit 31.
static inline size_t mapCount(uint32_t width) {
    if (!width || width > LookupWidth) return 0;
    return ((width + GroupX - 1) / GroupX) * PackRows * PackHeight;
}
bool mapScene(uint32_t *entries, size_t count, const LookupScene *scene, size_t words, uint32_t width);
