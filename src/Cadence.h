#pragma once
#include "Glide.h"

// The two most recent physical samples are enough. Never interpolate a
// finger position. A delayed event can leave us with two steps to choose
// from. Take the previous one only if it is the next regular step and the
// newest one is still moving the same way. Bound its age even under stalls.
static inline uint64_t contactPacket(uint64_t last, uint64_t prior, uint64_t newest, double now,
                                     double interval, double period) {
    if ((uint32_t)last >> 28 != 2 || (uint32_t)prior >> 28 != 2 || (uint32_t)newest >> 28 != 2) return newest;
    double a = (last >> 32) * 1.e-6;
    double b = (prior >> 32) * 1.e-6;
    double c = (newest >> 32) * 1.e-6;
    if (b - a <= .75 * interval || b - a >= 1.25 * interval || c - b <= .35 * interval ||
        c - b >= 1.25 * interval || now - b >= 1.55 * interval || c > now)
        return newest;
    double y0 = (last & 0xfffffffu) / 65536.;
    double y1 = (prior & 0xfffffffu) / 65536.;
    double y2 = (newest & 0xfffffffu) / 65536.;
    return glideDelta(y1, y0, period) * glideDelta(y2, y1, period) > 0 ? prior : newest;
}

static inline bool contactActive(uint64_t last, double t, double interval) {
    return (uint32_t)last >> 28 == 2 && t - (last >> 32) * 1e-6 < 2.1 * interval;
}

// A late event may use the one outstanding display callback. No wait, timer,
// retry loop or work past the measured callback's presentation deadline.
static inline bool canLatch(double now, double deadline) {
    return now + .0012 < deadline;
}
