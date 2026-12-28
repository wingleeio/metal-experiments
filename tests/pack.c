#include "Pack.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>

static uint8_t image[256 * 192], out[MaskWidth * MaxMaskHeight];
static MaskBox map[PackCells];
static PackedScene set;
static ScrollQuad quads[PackRows * PackPerRow];

int main(void) {
    memset(image, 0, sizeof(image));
    assert(packMasks(image, map, out) == 0);
    image[0] = 255;
    image[255 + 191 * 256] = 124;
    image[128 + 9 * 256] = 164;
    unsigned h = packMasks(image, map, out);
    assert(h == 1 && out[map[0].x] == 255 && out[map[95].x] == 124 && out[map[8].x] == 164);
    assert(map[0].w == 1 && map[95].dx == 15 && map[95].dy == 31);
    memset(image, 255, sizeof(image));
    assert(packMasks(image, map, out) == 0);
    memset(image, 0, sizeof(image));
    for (unsigned k = 0; k < 96; ++k)
        image[k % 16 * 16 + 2 + ((k / 16) * 32 + 3) * 256] = 127;
    assert(packMasks(image, map, out));
    for (unsigned w = 800; w <= 8192; w += 137) {
        for (unsigned gen = 0; gen < 4; ++gen) {
            assert(scroll_rows(quads, PackRows * PackPerRow, w, 0, gen));
            assert(packScene(&set, quads, map, w));
            assert(set.prefix[0] == 0 && set.prefix[32] <= 2560 && set.prefix[32] > 0);
            for (unsigned y = 0; y < 3072; ++y) {
                unsigned k = y / PackHeight;
                unsigned n = packedCount(&set, y, 3072) & ~PackedFlag;
                assert(n == set.prefix[32] + (y % 96 ? set.prefix[k + 1] - set.prefix[k] : 0));
                unsigned m = packedCount(&set, y, 1) & ~PackedFlag;
                assert(m == (unsigned)(set.prefix[k + 1] - set.prefix[k]));
            }
        }
    }
    assert(scroll_rows(quads, 2560, 1440, 0, 0));
    quads[0].w = 3;
    assert(!packScene(&set, quads, map, 1440));
    puts("Packed scene tests passed.");
}
