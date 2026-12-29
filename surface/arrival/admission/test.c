#include "Admission.h"
#include <assert.h>
#include <stdlib.h>
static int order(const void *left, const void *right) {
    return *(const int *)left - *(const int *)right;
}
int main(void) {
    CompletionHistory h = {0};
    assert(reserveMicros(&h) == 1000);
    priceCompletion(&h, NAN);
    priceCompletion(&h, -.1);
    assert(!h.count);
    int ring[128] = {0};
    for (unsigned j = 0; j < 8192; j++) {
        double us = j % 17 == 0 ? 30000. : (j * 47 % 2600) + .5;
        int v = (int)ceil(us / 50.) * 50;
        ring[j % 128] = v < 100 ? 100 : v > 4000 ? 4000 : v;
        priceCompletion(&h, us * 1.e-6);
        unsigned len = j >= 127 ? 128 : j + 1;
        int prices[128];
        for (unsigned i = 0; i < len; i++)
            prices[i] = ring[i];
        qsort(prices, len, sizeof(int), order);
        unsigned ref = len < 16 ? 1000 : (unsigned)prices[(99 * len + 99) / 100 - 1];
        assert(reserveMicros(&h) == ref && h.count == len);
    }
    for (unsigned i = 0; i < 128; i++)
        priceCompletion(&h, 0.);
    assert(reserveMicros(&h) == 100);
    assert(admit(1., 1., 0, 3) == Expired && admit(NAN, 1., 0, 1) == Expired);
    assert(admit(1., 2., 0, 0) == NoSlot && admit(1., 2., 0, 4) == NoSlot);
    assert(admit(1., 1.0004, 500, 1) == LowBudget);
    for (unsigned k = 1; k <= 3; k++)
        assert(admit(1., 1.00051, 500, k) == Accepted);
    return 0;
}
