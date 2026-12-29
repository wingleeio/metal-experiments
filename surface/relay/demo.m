// Optional manual test. No NSApplication, window or display link is
// created by the configuration check or by any of the offscreen tests.
#import <Layer.h>
#import "Arrival.h"
#import "Pages.h"
#import "Narrow.h"
#import "Shapes.h"
#include <stdio.h>
#include <string.h>

Shape tile;
char compactMode = 'D';
static unsigned Width = 1531, Height = 961;
static unsigned display;
static bool useHandoff = true, useCards = true, onInput, narrow;

// Only this opaque Dream layout passed both GPU sweeps. A new scene
// needs its own geometry checks before opting in to stretched columns.
static bool verifiedLayout(const BandPlan *p) {
    static const Band expected[] = {{432, 568}, {632, 800}, {864, 1032}, {1088, 1248}};
    if (p->width != 1531 || p->storage != 907 || p->count != 4) return false;
    for (unsigned i = 0; i < 4; ++i)
        if (p->runs[i].start != expected[i].start || p->runs[i].end != expected[i].end) return false;
    return true;
}

@interface ScrollTest : NSView <NSWindowDelegate> {
    CADisplayLink *link;
    CALayer *page;
    RelayState state;
    ArrivalClock timing;
    RelayPacket packet;
    double scale, base, y;
    unsigned inputs, callbacks, updates, curves, receipts;
    BOOL suspended, dirty;
}
@end
@implementation ScrollTest

- (BOOL)acceptsFirstResponder {
    return YES;
}
- (BOOL)isOpaque {
    return YES;
}

- (void)refreshTitle {
    if (onInput && useHandoff) {
        self.window.title = @"Dream   ·   On input    |    Space switches mode    ·    Esc closes";
        return;
    }
    self.window.title = useHandoff ? @"Dream   ·   Handoff    |    Space switches mode    ·    Esc closes"
                                   : @"Dream   ·   Manual    |    Space switches mode    ·    Esc closes";
}
- (void)report {
    printf("%s   events %u   app display callbacks %u   layer updates %u   animations %u   early installations "
           "%u\n",
           useHandoff ? (onInput ? "On input" : "Handoff") : "Manual", inputs, callbacks, updates, curves,
           receipts);
    fflush(stdout);
    inputs = callbacks = updates = curves = receipts = 0;
}
- (void)reset {
    link.paused = YES;
    dirty = NO;
    timing = (ArrivalClock){0};
    relayReset(&state, page, y, scale);
    packet = (RelayPacket){.target = y};
}
- (void)keyDown:(NSEvent *)event {
    if (event.keyCode == 53) {
        [self.window performClose:nil];
        return;
    }
    if ([event.charactersIgnoringModifiers isEqualToString:@" "]) {
        if (!event.isARepeat) {
            [self reset];
            [self report];
            useHandoff = !useHandoff;
            [self refreshTitle];
        }
        return;
    }
    [super keyDown:event];
}

- (void)bind:(CALayer *)owner factor:(double)factor {
    base = CACurrentMediaTime();
    page = owner;
    scale = factor;
    [self refreshTitle];
    link = [self displayLinkWithTarget:self selector:@selector(step:)];
    link.paused = YES;
    link.preferredFrameRateRange = CAFrameRateRangeMake(RelayHz, RelayHz, RelayHz);
    [link addToRunLoop:[NSRunLoop mainRunLoop] forMode:NSRunLoopCommonModes];
}
- (void)windowDidChangeOcclusionState:(NSNotification *)note {
    (void)note;
    suspended = !(self.window.occlusionState & NSWindowOcclusionStateVisible);
    if (suspended && page) [self reset];
}
- (void)windowDidChangeScreen:(NSNotification *)note {
    (void)note;
    timing = (ArrivalClock){0};
    if (page &&
        (self.window.backingScaleFactor != scale || self.window.screen.maximumFramesPerSecond != RelayHz))
        [self.window close];
}
- (void)windowDidChangeBackingProperties:(NSNotification *)note {
    if (page && self.window.backingScaleFactor != scale) [self windowDidChangeScreen:note];
}
- (void)windowWillClose:(NSNotification *)note {
    (void)note;
    [link invalidate];
    link = nil;
    [self report];
    [NSApp terminate:nil];
}

- (void)publish:(CFTimeInterval)t {
    timing.armedFor = 0.;
    state.acceptOverlap = true;
    int64_t tick = llround(fmax(0., t - base) * RelayHz);
    // A contact may arrive while a display target is still in the
    // future. It must cancel the animated coast on this transaction.
    if (state.tail.ready && tick < state.tick) tick = state.tick;
    if (!relayPresent(&state, page, Height, scale, packet, tick, [page convertTime:t fromLayer:nil],
                      useHandoff)) {
        [self reset];
        return;
    }
    ++updates;
    curves += state.autonomous;
    dirty = NO;
    link.paused = !relayNeedsTick(&state);
}

- (void)step:(CADisplayLink *)cad {
    ++callbacks;
    if (suspended || (!dirty && !relayNeedsTick(&state))) {
        cad.paused = YES;
        return;
    }
    if (onInput && useHandoff) {
        double target = cad.targetTimestamp;
        arrivalObserve(&timing, target, llround(fmax(0., target - base) * RelayHz), target - cad.timestamp);
    }
    [self publish:cad.targetTimestamp];
}
- (BOOL)installOnInput {
    ArrivalPlan p;
    if (!arrivalPlan(&timing, &state, packet, CACurrentMediaTime(), &p)) return NO;
    if (p.after.autonomous) {
        double local = [page convertTime:p.target fromLayer:nil];
        if (!relayAnimate(page, &p.curve, Height, scale, local)) return NO;
    } else {
        relayPlace(page, p.curve.y[0], scale, true);
    }
    arrivalAccept(&timing, &state, &p);
    dirty = NO;
    ++receipts;
    ++updates;
    curves += state.autonomous;
    link.paused = !relayNeedsTick(&state);
    return YES;
}
- (void)scrollWheel:(NSEvent *)e {
    if (suspended || !page) return;
    ++inputs;
    NSEventPhase phase = e.phase, momentum = e.momentumPhase;
    const bool precise = e.hasPreciseScrollingDeltas;
    const bool inertial = precise && momentum != NSEventPhaseNone && !(momentum & NSEventPhaseCancelled) &&
                          !(phase & (NSEventPhaseBegan | NSEventPhaseChanged | NSEventPhaseCancelled));
    double dy = e.scrollingDeltaY * scale * (precise ? 1. : 32.);
    if (!isfinite(dy)) return;
    y = fmod(y - dy, PERIOD);
    if (y < 0.) y += PERIOD;
    if (y >= PERIOD) y = 0.;
    packet = (RelayPacket){e.timestamp, glideWrap(relayGrid(y), PERIOD), inertial,
                           inertial && !!(momentum & NSEventPhaseEnded)};
    dirty = YES;
    if (!inertial) {
        timing.consecutive = 0;
        [self publish:CACurrentMediaTime()];
    } else if (!onInput || !useHandoff || ![self installOnInput]) {
        link.paused = NO;
    }
}
@end

@interface Session : NSObject <NSApplicationDelegate> {
    NSWindow *window;
}
@end
@implementation Session
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    (void)n;
    if (display >= NSScreen.screens.count) {
        fprintf(stderr, "Display unavailable.\n");
        exit(2);
    }
    NSScreen *screen = NSScreen.screens[display];
    const double scale = screen.backingScaleFactor;
    if (screen.maximumFramesPerSecond != RelayHz || (scale != 1. && scale != 2.)) {
        fprintf(stderr, "This comparison requires a 120 Hz screen at 1x or 2x scale.\n");
        exit(2);
    }
    CALayer *owner;
    @autoreleasepool {
        // Finish the one-time paint before creating the window. All
        // producer resources can then retire. No strip or drawable.
        Renderer *r = [[Renderer alloc] initWithWidth:Width
                                               height:Height
                                                 mode:GlideMap
                                               scenes:1
                                               verify:NO
                                                cards:useCards];
        SurfaceData data = {0};
        owner = nil;
        if (narrow && r && Width == 1531 && Height == 961 && useCards) {
            BandPlan plan = {0};
            IOSurfaceRef small = paintBands(r, &data, &plan, 4);
            if (small) {
                if (verifiedLayout(&plan))
                    owner = narrowPages(small, &plan, Height, scale, 1, true);
                CFRelease(small);
            }
        }
        if (!owner) {
            IOSurfaceRef surface = r ? paintSurface(r, &data) : NULL;
            if (!surface) {
                fprintf(stderr, "Static page preparation failed.\n");
                exit(2);
            }
            owner = relayPages(surface, Width, Height, scale);
            CFRelease(surface);
        }
        if (!owner) exit(2);
        printf("Source bytes %zu   layers %lu\n", data.bytes, (unsigned long)owner.sublayers.count);
    }
    NSRect area = NSOffsetRect(screen.visibleFrame, -NSMinX(screen.frame), -NSMinY(screen.frame));
    NSRect frame = NSMakeRect(NSMidX(area) - Width / scale / 2, NSMidY(area) - Height / scale / 2,
                              Width / scale, Height / scale);
    // Keep integer device origins at either supported scale.
    frame.origin.x = floor(frame.origin.x * scale) / scale;
    frame.origin.y = floor(frame.origin.y * scale) / scale;
    window = [[NSWindow alloc] initWithContentRect:frame
                                         styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
                                           backing:NSBackingStoreBuffered
                                             defer:NO
                                            screen:screen];
    window.releasedWhenClosed = NO;
    window.movable = NO;
    ScrollTest *view = [[ScrollTest alloc] initWithFrame:NSMakeRect(0, 0, NSWidth(frame), NSHeight(frame))];
    CALayer *clip = [CALayer layer];
    clip.frame = view.bounds;
    clip.contentsScale = scale;
    clip.masksToBounds = YES;
    [clip addSublayer:owner];
    view.layer = clip;
    view.wantsLayer = YES;
    window.contentView = view;
    window.delegate = view;
    [view bind:owner factor:scale];
    [window makeFirstResponder:view];
    [window makeKeyAndOrderFront:nil];
    [NSApp activate];
}
@end

int main(int argc, const char **argv) {
    const bool check = argc > 1 && !strcmp(argv[1], "--check-config");
    if (argc < 2 || (!check && strcmp(argv[1], "--live"))) return 2;
    for (int i = 2; i < argc; i++) {
        if (!strcmp(argv[i], "--manual"))
            useHandoff = false;
        else if (!strcmp(argv[i], "--on-input"))
            onInput = true;
        else if (!strcmp(argv[i], "--compact-page"))
            narrow = true;
        else if (!strcmp(argv[i], "--list"))
            useCards = false;
        else if (!strcmp(argv[i], "--cards"))
            useCards = true;
        else if (!strcmp(argv[i], "--screen") && i + 1 < argc) {
            const char *v = argv[++i];
            if (!v[0] || strspn(v, "0123456789") != strlen(v)) return 2;
            unsigned long d = strtoul(v, NULL, 10);
            if (d > UINT_MAX) return 2;
            display = (unsigned)d;
        } else
            return 2;
    }
    if (!useCards) {
        narrow = false;
        Width = 1440;
        Height = 900;
    }
    if (!chooseShape("6")) return 2;
    if (check) {
        if (narrow) {
            ScrollQuad input[COUNT * QUADS];
            BandPlan layout = {0};
            if (!scroll_glide_cards(input, COUNT * QUADS, Width, 0, 0) ||
                !makeBands(&layout, input, COUNT * QUADS, Width, 4) || !verifiedLayout(&layout))
                return 2;
        }
        printf("%u %u %u %u %u %u %u %u%s\n", useHandoff, useCards, display, tile.x, tile.y, Width, Height,
               onInput, narrow ? " compact" : "");
        return 0;
    }
    fprintf(stderr,
            "Experimental isolated-session test. WindowServer crashed during a previous window study.\n");
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        __attribute__((objc_precise_lifetime)) Session *session = [Session new];
        NSApp.delegate = session;
        [NSApp run];
        NSApp.delegate = nil;
    }
    return 0;
}
