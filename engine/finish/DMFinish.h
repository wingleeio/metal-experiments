#pragma once
#include <math.h>
#include <stdbool.h>

// Only for an isolated final displacement, initially at rest. Return false
// to use the existing policy. The step limit is 0.4 physical px per 120 Hz
// period. The 0.5 option is a sensitivity control for comparison only.
static inline unsigned dmFinishLength(double d, double step) {
    if (!isfinite(d) || d < 0 || d > 2 || !(step == .4 || step == .5)) return 0;
    if (d <= .5 * step) return 1;
    if (d <= step) return 2;
    if (d <= 2 * step) return 3;
    if (d <= 3 * step) return 4;
    if (d <= 4 * step) return 5;
    return 6;
}

static inline bool dmFinish(double distance, double age, double nominal, double step, double *residual) {
    unsigned n = dmFinishLength(fabs(distance), step);
    if (!n || !residual || !isfinite(age) || !isfinite(nominal) || fabs(nominal * 120. - 1.) > 1e-8)
        return false;
    if (!distance || age >= n - .002) {
        *residual = 0.;
    } else if (age <= 0.) {
        *residual = 1.;
    } else if (n == 1) {
        *residual = 1. - age;
    } else {
        // Integrate the symmetric 1,2,...,2,1 increments, with the first
        // and last intervals both at half speed. n=2 gives 1,1.
        double spent = age <= 1. ? age : age < n - 1 ? 2. * age - 1. : age + n - 2.;
        *residual = 1. - spent / (2. * (n - 1));
    }
    return true;
}
