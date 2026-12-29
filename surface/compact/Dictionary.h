#pragma once
#include "Pack.h"
#include <stdlib.h>
#include <string.h>

// Immutable inputs only. The builder runs before publication, never while
// encoding. Per-group references are indices, not truncated byte offsets.
typedef struct {
    LookupColors colors;
    uint32_t op[64 + SpanLimit];
} Operations;

enum { Mixed = 1u << 31, Blend = 1u << 30, Mask = 1u << 29, Flip = 1u << 28 };
_Static_assert(64 + SpanLimit < LookupIndirect, "bad direct range");
_Static_assert(sizeof(Operations) == 17280, "dictionary ABI");
_Static_assert(GroupX == 32 && LookupIndirect == 32768, "group ABI");

static bool compileOps(Operations *ops, const SpanScene *input) {
    unsigned n = input->prefix[PackRows];
    if (n > SpanLimit) return false;
    memset(ops, 0, sizeof(*ops));
    lookupColors(&ops->colors, input->colors);
    for (unsigned k = 0; k < 64; k++)
        ops->op[k] = input->colors[k] & 0xffffffu;
    for (unsigned i = 0; i < n; i++) {
        const PackedQuad q = input->quads[i];
        unsigned a = q.position >> 26, b = (q.extent >> 24) & 63;
        uint32_t op = Blend | (a << 22) | (b << 16);
        if (q.extent & PackedFlag) {
            // A mask includes the guard row just before the glyph. Add
            // one before reducing the vertical coordinate and subtract it
            // after decoding so even a first-row sample can reach -1.
            unsigned x = q.position & 16383, y = (q.position >> 14) & 4095;
            unsigned u = q.extent & 127, v = (q.extent >> 7) & 255;
            unsigned w = 1 + ((q.extent >> 15) & 15), h = 1 + ((q.extent >> 19) & 31);
            if (u + w > 128 || v + h > 256 || !y) return false;
            op |= Mask | ((u - x) & 127) | (((v + 1 - y) & 511) << 7);
        } else if (q.extent & (1u << 23)) {
            if (q.extent & (1u << 30)) op |= Flip;
        } else
            op = ops->op[a];
        ops->op[64 + i] = op;
    }
    return true;
}

typedef struct {
    uint16_t buckets[2 * LookupIndirect];
    uint16_t vectors[LookupIndirect][GroupX];
    unsigned count;
} Dictionary;

static bool intern(Dictionary *dict, const uint16_t *values, unsigned count, uint16_t *key) {
    if (!count || count > GroupX) return false;
    uint16_t words[GroupX] = {0};
    memcpy(words, values, count * sizeof(*words));
    uint32_t h = 2166136261u;
    for (unsigned k = 0; k < count; ++k)
        h = (h ^ words[k]) * 16777619u;
    // The hash is just a probe sequence. Compare all 64 bytes before
    // sharing a cell. Short end groups have deterministic unused lanes.
    h ^= h >> 16;
    for (unsigned p = h & 65535u;; p = (p + 1) & 65535u) {
        uint16_t b = dict->buckets[p];
        if (!b) {
            if (dict->count >= LookupIndirect) return false;
            unsigned i = dict->count++;
            memcpy(dict->vectors[i], words, sizeof(words));
            dict->buckets[p] = (uint16_t)(i + 1);
            *key = (uint16_t)(i + LookupIndirect);
            return true;
        }
        if (!memcmp(dict->vectors[b - 1], words, sizeof(words))) {
            *key = (uint16_t)(b - 1 + LookupIndirect);
            return true;
        }
    }
}

static bool compactRows(Dictionary *dict, uint16_t *index, const LookupScene *input, size_t words,
                        uint32_t width) {
    unsigned groups = (width + GroupX - 1) / GroupX;
    unsigned owners = 64 + input->source.prefix[PackRows];
    if (!mapCount(width) || words > LookupLimit || owners > 64 + SpanLimit) return false;
    unsigned previous = UINT32_MAX;
    for (unsigned y = 0; y < PackRows * PackHeight; y++) {
        unsigned start = input->lines[y];
        if (start > words || words - start < groups) return false;
        if (start == previous) {
            memcpy(index, index - groups, sizeof(*index) * groups);
            index += groups;
            continue;
        }
        for (unsigned g = 0; g < groups; g++) {
            uint16_t id = input->owners[start + g];
            if (id & LookupIndirect) {
                unsigned k = start + (id - LookupIndirect);
                unsigned n = width - g * GroupX;
                if (n > GroupX) n = GroupX;
                if (k > words || words - k < n) return false;
                for (unsigned i = 0; i < n; i++)
                    if (input->owners[k + i] >= owners) return false;
                if (!intern(dict, input->owners + k, n, &id)) return false;
            } else if (id >= owners)
                return false;
            *index++ = id;
        }
        previous = start;
    }
    return true;
}

#ifdef __OBJC__
#include <sys/mman.h>
static id<MTLBuffer> compactScene(id<MTLDevice> device, const SpanScene *source, size_t words, unsigned width,
                                  bool direct) {
    size_t groups = mapCount(width);
    if (!groups || !words || words > LookupLimit) return nil;
    // The intermediate owner stream is transient and included in setup
    // and peak footprint. No copy of the old flat directory is created.
    // Unmap the arena as soon as the immutable Metal buffer is populated.
    // A general purpose heap may retain these dirty pages in its cache.
    size_t size = sizeof(Dictionary) + sizeof(LookupScene) + (words + groups) * sizeof(uint16_t);
    void *arena = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (arena == MAP_FAILED) return nil;
    _Static_assert(_Alignof(Dictionary) >= _Alignof(LookupScene), "arena alignment");
    Dictionary *dict = arena;
    LookupScene *input = (LookupScene *)(dict + 1);
    uint16_t *directory = input->owners + words;
    Operations ops;
    id<MTLBuffer> result = nil;
    if (compileOps(&ops, source) && lookupScene(input, words, source, width) == words &&
        compactRows(dict, directory, input, words, width)) {
        size_t n = dict->count * GroupX;
        size_t length = direct ? sizeof(LookupColors) + (groups + n) * 4 : sizeof(ops) + (groups + n) * 2;
        result = [device newBufferWithLength:length options:MTLResourceStorageModeShared];
        if (result && direct) {
            memcpy(result.contents, &ops.colors, sizeof(ops.colors));
            uint32_t *out = (uint32_t *)((LookupColors *)result.contents + 1);
            for (size_t i = 0; i < groups; ++i) {
                unsigned v = directory[i];
                out[i] = v & LookupIndirect ? Mixed | ((v - LookupIndirect) * GroupX) : ops.op[v];
            }
            for (size_t i = 0; i < n; ++i)
                out[groups + i] = ops.op[dict->vectors[i / GroupX][i % GroupX]];
        } else if (result) {
            memcpy(result.contents, &ops, sizeof(ops));
            uint16_t *out = (uint16_t *)((Operations *)result.contents + 1);
            memcpy(out, directory, groups * sizeof(*out));
            memcpy(out + groups, dict->vectors, n * sizeof(*out));
        }
    }
    if (munmap(arena, size)) abort();
    return result;
}
#endif
