#pragma once
#include <math.h>
#include <stdbool.h>
#include <stdint.h>

// One owner per scrolling surface. The caller updates the phase from a
// known cadence. Reinitialize when the display or interval changes.
typedef struct {
    unsigned tick, packet;
    uint32_t q;
    double cutoff;
} DMPendingContact;
typedef struct {
    double epoch, period, lead;
    DMPendingContact pending;
} DMWindow;

static inline bool dmInitWindow(DMWindow *w, double epoch, double period, double lead) {
    if (!w || !isfinite(epoch) || !isfinite(period) || !isfinite(lead) || period <= 0 || lead < 0 ||
        lead >= period)
        return false;
    *w = (DMWindow){epoch, period, lead, {0}};
    return true;
}
// Timestamp is the packet's arrival on a monotonic clock. A caller that
// receives it late services the cutoff immediately. Never use a packet
// from a later interval to qualify an earlier position. Flush the old
// pending contact before inserting one from a different interval.
static inline bool dmQueueContact(DMWindow *w, double timestamp, unsigned packet, uint32_t q) {
    if (!w || !packet || !isfinite(timestamp) || timestamp <= w->epoch || w->period <= 0) return false;
    double n = ceil((timestamp - w->epoch) / w->period);
    if (!(n >= 1 && n <= UINT32_MAX)) return false;
    if (w->pending.packet && (n != w->pending.tick || packet <= w->pending.packet)) return false;
    w->pending = (DMPendingContact){(unsigned)n, packet, q, w->epoch + n * w->period - w->lead};
    return true;
}
static inline bool dmTakeContact(DMWindow *w, double now, DMPendingContact *out) {
    if (!w || !out || !w->pending.packet || !isfinite(now) || now < w->pending.cutoff) return false;
    *out = w->pending;
    w->pending = (DMPendingContact){0};
    return true;
}
