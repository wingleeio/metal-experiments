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
