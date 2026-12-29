#include "Rows.h"
#include "Shapes.h"
#include <assert.h>
#include <stdio.h>
Shape tile;
int main(void) {
    for (unsigned i = 0; i < ShapesCount; i++) {
        assert(validShape(shapes[i], 32, 256));
        assert(!validShape(shapes[i], 0, 512));
        assert(!validShape(shapes[i], 32, 32));
    }
    assert(!chooseShape("") && !chooseShape("10") && !chooseShape("2b") && chooseShape("6"));
    assert(tile.x == 32 && tile.y == 8);
    Dictionary *dict = calloc(1, sizeof(*dict));
    Operations ops = {0};
    SpanScene scene = {0};
    assert(compileOps(&ops, &scene));
    // The first two owners paint the same color. Third is different.
    ops.op[0] = ops.op[1] = 0x112233;
    ops.op[2] = 0x112234;
    unsigned width = 65;
    size_t groups = mapCount(width);
    uint16_t *directory = calloc(groups, sizeof(*directory));
    UniqueRows *rows = calloc(1, sizeof(*rows) + groups * sizeof(uint32_t));
    LookupScene *input = calloc(1, sizeof(*input) + 4 * sizeof(uint16_t));
    assert(dict && directory && rows && input);
    input->owners[0] = 1;
    input->owners[1] = 2;
    input->owners[2] = LookupIndirect + 3;
    input->owners[3] = 2;
    assert(compactRows(dict, directory, input, 4, width));
    assert(!compactRows(dict, directory, input, 3, width));
    assert(dict->count == 1);
    // Two equal rows expressed by different owner indices, one unequal
    // row, then thousands more repeats. The last group uses one lane.
    directory[0] = 0;
    directory[6] = 2;
    assert(collectRows(rows, &ops, dict, directory, width, 64));
    assert(rows->count == 2);
    assert(rows->header.start[0] == rows->header.start[1]);
    assert(rows->header.start[0] != rows->header.start[2]);
    size_t bytes = rowBytes(rows, dict, width);
    assert(bytes == sizeof(RowHeaders) + (32 + 6) * 4);
    RowHeaders *out = malloc(bytes);
    assert(out && !emitRows(out, bytes - 1, rows, &ops, dict, width, 64));
    assert(emitRows(out, bytes, rows, &ops, dict, width, 64));
    uint32_t *data = (uint32_t *)(out + 1);
    assert(data[out->start[0]] == 0x112233);
    assert(data[out->start[2]] == 0x112234);
    assert(data[out->start[3071] + 2] == Mixed && data[0] == 0x112234);
    dict->vectors[0][0] = 64;
    assert(!emitRows(out, bytes, rows, &ops, dict, width, 64));
    assert(!collectRows(rows, &ops, dict, directory, 0, 64));
    assert(!collectRows(rows, &ops, dict, directory, LookupWidth + 1, 64));
    directory[0] = LookupIndirect + 1;
    assert(!collectRows(rows, &ops, dict, directory, width, 64));
    directory[0] = 64;
    assert(!collectRows(rows, &ops, dict, directory, width, 64));
    free(directory);
    free(input);
    free(dict);
    free(rows);
    free(out);
    puts("Matched row indices, mixed cells, odd widths and bounds.");
}
