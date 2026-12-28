#import "Flick.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    @autoreleasepool {
        NSInteger points = 0;
        for (unsigned i = 0; i < FlickCount * 4; ++i) {
            FlickEvent src = flickEvent(i);
            NSEvent *event = nativeFlick(src);
            points -= event.scrollingDeltaY;
            assert(event.timestamp > 0 && event.timestamp <= CACurrentMediaTime() + 1e-6);
            assert(event.hasPreciseScrollingDeltas && event.type == NSEventTypeScrollWheel);
            assert((event.momentumPhase != NSEventPhaseNone) == (src.momentum != 0));
            assert((event.phase != NSEventPhaseNone) == (src.phase != 0));
            if ((i + 1) % FlickCount == 0) {
                assert(event.momentumPhase == NSEventPhaseEnded);
                assert(points == (i / FlickCount % 2 ? 0 : 105));
            }
        }
        printf("Checked %u in-process AppKit events and their timestamps, phases and endpoints.\n",
               FlickCount * 4);
    }
}
