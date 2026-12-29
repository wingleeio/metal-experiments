#pragma once
#include "DMFinish.h"

// Only on an isolated explicit 120 Hz ending. At two px, each adjacent
// pair covers at most 0.96 px. This costs up to 0.08 px at each endpoint
// relative to the six-sample rule. Preserve the same Q16 clock tolerance.
static inline bool dmFive(double distance, double age, double nominal, double *residual) {
    if (!dmFinish(distance, age, nominal, .4, residual)) return false;
    if (fabs(distance) <= 1.6) return true;
    if (age >= 4.998)
        *residual = 0.;
    else if (age <= 0.)
        *residual = 1.;
    else if (age <= 1.)
        *residual = 1. - 7. * age / 50.;
    else if (age < 4.)
        *residual = (43. - 12. * (age - 1.)) / 50.;
    else
        *residual = 7. * (5. - age) / 50.;
    return true;
}
