#include "Gesture.h"
#include <assert.h>
#include <unistd.h>

int main(void) {
    GestureEvent e;
    assert(parseGestureLine("4,3,1048576,3\n", &e) && e.eventUS == 3 && e.yQ16 == 16 * 65536u);
    const char *bad[] = {"",
                         "",
                         "3,3,4,5",
                         "1,1,0,16\n",
                         "1,-1,3,4\n",
                         "0,90000,0,0\n",
                         "4294967296,1,4,5\n",
                         "1,1,201326592,0\n",
                         "0,0,0,0\n",
                         "2,1,0,2\nmore",
                         "0,0x0,0,0\n"};
    for (unsigned i = 0; i < sizeof(bad) / sizeof(*bad); ++i)
        assert(!parseGestureLine(bad[i], &e));
    Gesture a, b;
    assert(gestureOpen(&a) && gestureOpen(&b));
    char folder[] = "/tmp/scroll-motion-XXXXXX";
    assert(mkdtemp(folder));
    char name[128];
    snprintf(name, sizeof(name), "%s/packets.csv", folder);
    gestureAppend(&a, .000100, ((uint64_t)90 << 32) | 0x30008000u);
    gestureAppend(&a, .250000, ((uint64_t)249510 << 32) | 0x70000000u | GesturePeriod);
    assert(gestureSave(&a, name) && !gestureSave(&a, name));
    assert(gestureLoad(&b, name, 1));
    assert(b.count == 2 && b.events[0].deliveryUS == 100 && b.events[0].flags == 3);
    assert(b.events[1].yQ16 == 0 && b.events[1].flags == 7);
    assert(memcmp(a.events, b.events, 2 * sizeof(GestureEvent)) == 0);
    b.count = 0;
    assert(!gestureLoad(&b, name, .2));
    a.count = GestureLimit;
    gestureAppend(&a, 1., 0);
    assert(a.overflow);
    assert(!unlink(name) && !rmdir(folder));
    free(a.events);
    free(b.events);
    puts("Gesture round trip, file bounds, overflow and no-overwrite checks passed.");
}
