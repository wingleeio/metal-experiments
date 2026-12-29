#pragma once
#include <stdbool.h>
#include <stdlib.h>
typedef struct {
    unsigned x, y;
} Shape;
// Baseline first. Every factor pair is a whole number of SIMD groups.
static const Shape shapes[] = {{32, 4},  {8, 16}, {16, 8}, {64, 2}, {8, 32},
                               {16, 16}, {32, 8}, {64, 4}, {16, 4}, {32, 2}};
enum { ShapesCount = sizeof(shapes) / sizeof(*shapes) };
extern Shape tile;
static inline bool validShape(Shape group, unsigned simd, unsigned limit) {
    unsigned width = group.x * group.y;
    return group.x && group.y && simd && width % simd == 0 && width <= limit;
}
static inline bool chooseShape(const char *arg) {
    char *tail = NULL;
    unsigned long i = strtoul(arg, &tail, 10);
    if (!*arg || !tail || *tail || i >= ShapesCount) return false;
    tile = shapes[i];
    return true;
}
