#pragma once
#include <math.h>
#include <stdbool.h>

// One owner. Reinitialize on a stream or refresh-rate change. Source
// timestamps and service timestamps can have different origins. Only a
// difference of two source timestamps is compared with the available time.
typedef struct {
    double previous;
    unsigned high;
    bool valid;
} DMContactRate;

static inline bool dmAwaitContact(DMContactRate *s, double source, double now, double cutoff, double interval,
                                  bool newStream) {
    if (!s) return false;
    if (!isfinite(source) || !isfinite(now) || !isfinite(cutoff) || !isfinite(interval) || interval <= 0) {
        *s = (DMContactRate){0};
        return false;
    }
    double dt = source - s->previous;
    if (newStream || !s->valid || !(dt > 0 && dt < .75 * interval))
        s->high = 0;
    else if (s->high < 2)
        s->high++;
    s->previous = source;
    s->valid = true;
    return s->high == 2 && dt < cutoff - now;
}
