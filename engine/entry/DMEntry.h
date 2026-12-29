#pragma once
#include <math.h>
#include <stdbool.h>

// Bound the unspent part of a new momentum packet, in physical pixels.
// The caller retains the original response, the gap clamp and every reset.
// Only limit the onset of dense momentum at 120 Hz. Never round the input.
enum { DMOriginal, DMRise, DMThree, DMNative, DMNativeThree };

static inline double dmEntryLimit(int mode, double dx, double prior, double interval, double nominal,
                                  bool ended) {
    if (mode == DMOriginal || ended || dx == 0 || fabs(nominal * 120. - 1.) > 1.e-8 || interval < 0 ||
        interval > 2.5 * nominal)
        return 3.5;
    double amount = fabs(dx);
    // A step larger than the entire lag allowance stays native if the
    // previous movement has already reached its target.
    if ((mode == DMNative || mode == DMNativeThree) && amount > 3.5 && prior == 0.) return 0.;
    double cap = (mode == DMThree || mode == DMNativeThree) ? 3. : 3.5;
    return fmin(fmax(cap, prior), prior + fmin(1., amount * .5));
}
