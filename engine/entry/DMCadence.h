#pragma once
// Included after TailState. The handler and the preview use the same clock.
static inline bool dmOnePerTick(unsigned *regular, bool eligible, double amount, double dt, double interval,
                                double nominal) {
    if (!eligible || fabs(120. * nominal - 1.) > 1.e-8)
        *regular = 0;
    else if (amount != 0.) {
        if (fabs(dt - nominal) >= .5 * nominal || fabs(interval - nominal) >= .5 * nominal)
            *regular = 0;
        else if (*regular < 2)
            ++*regular;
    }
    return *regular == 2;
}

// Keep one already received pixel to cover a missing delivery near the speed
// threshold. A two-period triangular response spends half its displacement
// on the first sample. The only remaining sample releases the last pixel.
// New contact, cancellation and direction changes always supersede this.
static inline bool dmCarry(TailState *s, double prior, double dx, double frame, double nominal, double period,
                           bool reset) {
    double mag = fabs(dx);
    if (mag <= 3.5 || mag > 8. || prior > 1. || (reset && prior == 0.)) return false;
    double last = copysign(1., dx);
    s->progress = frame;
    s->count = 1;
    s->deltas[0] = (PendingDelta){frame, 2. * last, 2. * nominal, false, false};
    s->y = glideWrap(s->lastTarget - last, period);
    return true;
}
