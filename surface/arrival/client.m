// A real offscreen compositor with event and sampling clocks separated.
#define main fullReplay
#import "bench.m"
#undef main
#import "Events.h"

static EventHost owner;
static double epoch;

static void update(void) {
    if (owner.state.autonomous) {
        assert(relayAnimate(moving, &owner.curve, H, scale, epoch + owner.target));
    } else {
        relayPlace(moving, owner.curve.y[0], scale, true);
    }
    [CATransaction flush];
}

static void render(unsigned i, int64_t tick) {
    bool pendingNow;
    assert(i < Capacity && owner.curve.count);
    Tick *slot = rows + i;
    slot->q = eventPose(&owner, tick, &pendingNow);
    // Layer changes have already occurred, including those made from
    // the event handler. Request only a compositor sample for the image.
    Input noUpdate = {.blocked = 1};
    submitFrame(slot, i % N, epoch + (double)tick / RelayHz, &noUpdate);
    finishSlot(i % N, NULL);
    checkFrame(i, i % N);
}
int main(int argc, const char **argv) {
    if (argc != 3 || strlen(argv[1]) != 1 || !strchr("JR", argv[1][0]) ||
        (strcmp(argv[2], "1") && strcmp(argv[2], "2")) || !chooseShape("6"))
        return 2;
    @autoreleasepool {
        scale = argv[2][0] - '0';
        cached = validation = YES;
        eventInit(&owner, argv[1][0] == 'R');
        prepareSource();
        prepareCompositor();
        originalRows();
        epoch = CACurrentMediaTime() + 3600.;
        puts("i,q16,sha256,max_error,different,numerator,denominator");
        unsigned code, id, event, q, flags, images = 0;
        long long t;
        while (scanf("%u%lld%u%u%u%u", &code, &t, &id, &event, &q, &flags) == 6) {
            @autoreleasepool {
                assert(t >= 0 && code <= 1 && flags < 16 && q < 3072 * 65536);
                if (code) {
                    RelayPacket p = {event * .000001, q / 65536., flags & 1, flags & 4};
                    if (incoming(&owner, id, p, t / 120000000.)) update();
                } else {
                    assert(id <= 1 && t < 1000000);
                    if (eventSample(&owner, t, id)) update();
                    render(images++, t);
                }
            }
        }
        assert(images && feof(stdin) && !ferror(stdin));
        ca.layer = nil;
        CFRelease(image[0]);
        free(output);
        free(reference);
        return fflush(stdout) ? 2 : 0;
    }
}
