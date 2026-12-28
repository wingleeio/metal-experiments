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
bool packScene(PackedScene *out, const ScrollQuad *in, const MaskBox *boxes, uint32_t width) {
    if (!out || !in || !boxes || width > 16384 || !width) return false;
    unsigned n = 0, colors = 1;
    out->colors[0] = in[0].color;
    for (unsigned row = 0; row < PackRows; ++row) {
        out->prefix[row] = n;
        for (unsigned i = 0; i < PackPerRow; ++i) {
            ScrollQuad q = in[row * PackPerRow + i];
            if (i == 0 && (q.u != UINT16_MAX || q.x || q.y || q.w != width || q.h != PackHeight)) return false;
            if (!q.w || !q.h || (!i && q.color == out->colors[0])) continue;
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
        MaskBox a = boxes[q->v / 32 * 16 + q->u / 16];
        q->x += a.dx;
        q->y += a.dy;
        q->w = a.w;
        q->h = a.h;
        q->u = a.x;
        q->v = a.y;
    }
    return true;
}
