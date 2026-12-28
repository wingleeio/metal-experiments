#pragma once
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>

// Synthetic events live inside the benchmark view only. Each 2 s leg has
// contact, a fast coast, 18 one-point movements, then a quiet interval.
typedef struct {
    unsigned us;
    int points;
    CGScrollPhase phase;
    CGMomentumScrollPhase momentum;
} FlickEvent;

static const FlickEvent flickStart[] = {{80000, 0, kCGScrollPhaseBegan, 0},
                                        {100000, 6, kCGScrollPhaseChanged, 0},
                                        {125000, 10, kCGScrollPhaseChanged, 0},
                                        {155000, 8, kCGScrollPhaseChanged, 0},
                                        {186000, 0, kCGScrollPhaseEnded, 0},
                                        {203000, 10, 0, kCGMomentumScrollPhaseBegin},
                                        {244000, 7, 0, kCGMomentumScrollPhaseContinue},
                                        {275000, 6, 0, kCGMomentumScrollPhaseContinue},
                                        {307000, 5, 0, kCGMomentumScrollPhaseContinue},
                                        {344000, 4, 0, kCGMomentumScrollPhaseContinue},
                                        {380000, 4, 0, kCGMomentumScrollPhaseContinue},
                                        {430000, 4, 0, kCGMomentumScrollPhaseContinue},
                                        {466000, 3, 0, kCGMomentumScrollPhaseContinue},
                                        {500000, 3, 0, kCGMomentumScrollPhaseContinue},
                                        {533000, 3, 0, kCGMomentumScrollPhaseContinue},
                                        {566000, 2, 0, kCGMomentumScrollPhaseContinue},
                                        {600000, 2, 0, kCGMomentumScrollPhaseContinue},
                                        {633000, 2, 0, kCGMomentumScrollPhaseContinue},
                                        {666000, 2, 0, kCGMomentumScrollPhaseContinue},
                                        {700000, 2, 0, kCGMomentumScrollPhaseContinue},
                                        {733000, 2, 0, kCGMomentumScrollPhaseContinue},
                                        {766000, 1, 0, kCGMomentumScrollPhaseContinue},
                                        {783000, 1, 0, kCGMomentumScrollPhaseContinue}};
static const unsigned flickTail[][18] = {
    {820000, 836667, 853333, 870000, 886667, 903333, 920000, 936667, 953333, 970000, 986667, 1003333, 1036667,
     1070000, 1103333, 1136667, 1170000, 1236667},
    {820000, 830000, 842000, 855000, 866000, 885000, 909000, 922000, 949000, 979000, 1012000, 1045000, 1084000,
     1131000, 1178000, 1240000, 1298000, 1389000}};
enum { FlickLeadCount = sizeof(flickStart) / sizeof(*flickStart), FlickCount = FlickLeadCount + 18 };

static inline FlickEvent flickEvent(unsigned index) {
    unsigned n = index % FlickCount;
    FlickEvent e =
        n < FlickLeadCount
            ? flickStart[n]
            : (FlickEvent){flickTail[(index / FlickCount / 2) % 2][n - FlickLeadCount], 1, 0,
                           n == FlickCount - 1 ? kCGMomentumScrollPhaseEnd : kCGMomentumScrollPhaseContinue};
    if (!(index / FlickCount % 2)) e.points = -e.points;
    return e;
}

static inline NSEvent *nativeFlick(FlickEvent e) {
    CGEventRef event = CGEventCreateScrollWheelEvent(NULL, kCGScrollEventUnitPixel, 1, (int32_t)e.points);
    if (!event) abort();
    // In-process scroll events start with a zero timestamp. This clock
    // matches the recorded Metal deadlines. Never present synthetic event
    // timestamps as physical device latency.
    double stamp = CACurrentMediaTime();
    CGEventSetTimestamp(event, (CGEventTimestamp)llround(stamp * 1e9));
    CGEventSetIntegerValueField(event, kCGScrollWheelEventScrollPhase, e.phase);
    CGEventSetIntegerValueField(event, kCGScrollWheelEventMomentumPhase, e.momentum);
    NSEvent *wrapped = [NSEvent eventWithCGEvent:event];
    CFRelease(event);
    if (!wrapped || fabs(wrapped.timestamp - stamp) > 1e-6 || !wrapped.hasPreciseScrollingDeltas ||
        wrapped.scrollingDeltaY != e.points)
        abort();
    return wrapped;
}
