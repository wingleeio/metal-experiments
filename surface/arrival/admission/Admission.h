#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <math.h>

// All state belongs to a single owner. No sorting or sampling thread.
enum { PriceCount = 128, PriceBins = 80 };
typedef struct {
    uint8_t recent[PriceCount], bins[PriceBins + 1];
    unsigned next, count;
} CompletionHistory;

static inline void priceCompletion(CompletionHistory *h, double seconds) {
    if (!isfinite(seconds) || seconds < 0.) return;
    unsigned i = (unsigned)fmax(2., fmin(PriceBins, ceil(seconds * 20000.)));
    if (h->count == PriceCount)
        h->bins[h->recent[h->next]]--;
    else
        h->count++;
    h->recent[h->next] = (uint8_t)i;
    h->bins[i]++;
    h->next = (h->next + 1) % PriceCount;
}
static inline unsigned reserveMicros(const CompletionHistory *h) {
    if (h->count < 16) return 1000;
    unsigned rank = (h->count * 99 + 99) / 100;
    for (unsigned i = 2; i <= PriceBins; i++) {
        if (rank <= h->bins[i]) return i * 50;
        rank -= h->bins[i];
    }
    return 4000;
}

typedef enum { Accepted, Expired, NoSlot, LowBudget } Admission;
static inline Admission admit(double now, double deadline, unsigned reserveUS, unsigned mask) {
    if (!isfinite(now) || !isfinite(deadline) || now >= deadline) return Expired;
    if (!(mask & 3)) return NoSlot;
    if (now + reserveUS * .000001 >= deadline) return LowBudget;
    return Accepted;
}
