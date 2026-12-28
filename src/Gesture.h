#pragma once
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// Only in the opt-in local recording run. No global event source, absolute
// time, keystrokes, screen coordinates, device identifier or pixels captured.
typedef struct {
    uint32_t deliveryUS, eventUS, yQ16, flags;
} GestureEvent;

enum { GestureLimit = 65536, GesturePeriod = 3072u * 65536u };
typedef struct {
    GestureEvent *events;
    unsigned count, cursor;
    bool overflow;
} Gesture;

static const char gestureHeader[] = "delivery_us,event_us,offset_q16,flags\n";
static inline bool gestureOpen(Gesture *t) {
    *t = (Gesture){.events = calloc(GestureLimit, sizeof(GestureEvent))};
    return t->events != NULL;
}
static inline void gestureAppend(Gesture *t, double dispatch, uint64_t packet) {
    if (t->count >= GestureLimit) {
        t->overflow = true;
        return;
    }
    uint32_t delivered = (uint32_t)llround(fmax(0., dispatch) * 1e6);
    t->events[t->count++] = (GestureEvent){
        delivered, packet >> 32, ((uint32_t)packet & 0x0fffffffu) % GesturePeriod, ((uint32_t)packet >> 28)};
}
static inline bool gestureSave(const Gesture *t, const char *path) {
    if (t->overflow) return false;
    FILE *f = fopen(path, "wx");
    if (!f) return false;
    bool ok = fputs(gestureHeader, f) >= 0;
    for (unsigned i = 0; ok && i < t->count; ++i) {
        GestureEvent g = t->events[i];
        ok = fprintf(f, "%u,%u,%u,%u\n", g.deliveryUS, g.eventUS, g.yQ16, g.flags) > 0;
    }
    return fclose(f) == 0 && ok;
}
static inline bool parseGestureLine(const char *line, GestureEvent *result) {
    uint32_t fields[4];
    for (unsigned i = 0; i < 4; ++i) {
        if (*line < '0' || *line > '9') return false;
        uint64_t n = 0;
        do {
            n = n * 10 + (*line++ - '0');
            if (n > UINT32_MAX) return false;
        } while (*line >= '0' && *line <= '9');
        if (*line++ != (i == 3 ? '\n' : ',')) return false;
        fields[i] = (uint32_t)n;
    }
    if (*line || !fields[1] || fields[1] > (uint64_t)fields[0] + 1000 || fields[2] >= GesturePeriod ||
        fields[3] > 15)
        return false;
    *result = (GestureEvent){fields[0], fields[1], fields[2], fields[3]};
    return true;
}
static inline bool gestureLoad(Gesture *t, const char *path, double seconds) {
    FILE *f = fopen(path, "r");
    if (!f) return false;
    char line[96];
    bool ok = fgets(line, sizeof(line), f) && !strcmp(line, gestureHeader);
    while (ok && fgets(line, sizeof(line), f)) {
        GestureEvent g;
        if (t->count >= GestureLimit || !parseGestureLine(line, &g) || g.deliveryUS * 1e-6 > seconds ||
            (t->count && g.deliveryUS < t->events[t->count - 1].deliveryUS)) {
            ok = false;
            break;
        }
        t->events[t->count++] = g;
    }
    ok = ok && !ferror(f) && t->count > 0;
    return fclose(f) == 0 && ok;
}
