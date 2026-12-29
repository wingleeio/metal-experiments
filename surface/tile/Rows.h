#pragma once
#include "../compact/Dictionary.h"

// Static opaque groups only. Keep the same material and mixed-vector ABI as
// directCompute. Match on decoded operations so two different solid owner
// numbers painting the same color can share an entire row.
enum { RowsHeight = PackRows * PackHeight, RowSlots = 8192 };
typedef struct {
    LookupColors colors;
    uint32_t start[RowsHeight];
} RowHeaders;
_Static_assert(sizeof(RowHeaders) == 13312, "row table ABI");
_Static_assert(RowsHeight < RowSlots && RowsHeight < 65536, "rows must fit");
_Static_assert((RowSlots & (RowSlots - 1)) == 0, "row hash capacity");

typedef struct {
    uint16_t slots[RowSlots];
    unsigned count;
    RowHeaders header;
    uint32_t rows[];
} UniqueRows;

static bool collectRows(UniqueRows *rows, const Operations *ops, const Dictionary *dict, const uint16_t *index,
                        unsigned width, unsigned owners) {
    const unsigned groups = (width + GroupX - 1) / GroupX;
    if (!mapCount(width) || owners > 64 + SpanLimit || owners < 64 || dict->count > LookupIndirect)
        return false;
    const unsigned mixed = dict->count * GroupX;
    memset(rows, 0, sizeof(*rows));
    rows->header.colors = ops->colors;
    for (unsigned y = 0; y < RowsHeight; ++y) {
        uint32_t *trial = rows->rows + rows->count * groups;
        uint32_t h = 2166136261u;
        for (unsigned g = 0; g < groups; ++g) {
            unsigned v = *index++;
            if (v & LookupIndirect) {
                if (v - LookupIndirect >= dict->count) return false;
                trial[g] = Mixed | ((v - LookupIndirect) * GroupX);
            } else {
                if (v >= owners) return false;
                trial[g] = ops->op[v];
            }
            h = (h ^ trial[g]) * 16777619u;
        }
        h ^= h >> 16;
        unsigned slot = h & (RowSlots - 1);
        while (rows->slots[slot] &&
               memcmp(trial, rows->rows + (rows->slots[slot] - 1) * groups, groups * sizeof(*trial)))
            slot = (slot + 1) & (RowSlots - 1);
        if (!rows->slots[slot]) rows->slots[slot] = ++rows->count;
        rows->header.start[y] = mixed + (rows->slots[slot] - 1) * groups;
    }
    return rows->count > 0;
}

static size_t rowBytes(const UniqueRows *rows, const Dictionary *dict, unsigned width) {
    return sizeof(RowHeaders) +
           (dict->count * GroupX + rows->count * ((width + GroupX - 1) / GroupX)) * sizeof(uint32_t);
}

static bool emitRows(RowHeaders *header, size_t capacity, const UniqueRows *rows, const Operations *ops,
                     const Dictionary *dict, unsigned width, unsigned owners) {
    if (!mapCount(width) || !rows->count || rows->count > RowsHeight || dict->count > LookupIndirect ||
        owners < 64 || owners > 64 + SpanLimit || capacity < rowBytes(rows, dict, width))
        return false;
    *header = rows->header;
    uint32_t *data = (uint32_t *)(header + 1);
    for (unsigned j = 0; j < dict->count; j++)
        for (unsigned k = 0; k < GroupX; k++) {
            unsigned v = dict->vectors[j][k];
            if (v >= owners) return false;
            *data++ = ops->op[v];
        }
    memcpy(data, rows->rows, rows->count * ((width + GroupX - 1) / GroupX) * sizeof(*data));
    return true;
}

#ifdef __OBJC__
static id<MTLBuffer> sharedRows(id<MTLDevice> device, const SpanScene *source, size_t words, unsigned width) {
    const size_t groups = mapCount(width);
    if (!groups || !words || words > LookupLimit) return nil;
    size_t indexBytes = sizeof(LookupScene) + (words + groups) * sizeof(uint16_t);
    size_t size = sizeof(Dictionary) + sizeof(UniqueRows) + groups * sizeof(uint32_t) + indexBytes;
    void *arena = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (arena == MAP_FAILED) return nil;
    Dictionary *dict = arena;
    UniqueRows *rows = (UniqueRows *)(dict + 1);
    LookupScene *lookup = (LookupScene *)(rows->rows + groups);
    uint16_t *directory = lookup->owners + words;
    unsigned owners = 64 + source->prefix[PackRows];
    Operations ops;
    id<MTLBuffer> result = nil;
    if (compileOps(&ops, source) && lookupScene(lookup, words, source, width) == words &&
        compactRows(dict, directory, lookup, words, width) &&
        collectRows(rows, &ops, dict, directory, width, owners)) {
        size_t length = rowBytes(rows, dict, width);
        result = [device newBufferWithLength:length options:MTLResourceStorageModeShared];
        if (result && !emitRows(result.contents, result.length, rows, &ops, dict, width, owners)) result = nil;
    }
    if (munmap(arena, size)) abort();
    return result;
}
#endif
