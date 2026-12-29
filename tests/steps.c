#include "Step.h"
#include <assert.h>
#include <stdio.h>

#define DT (1. / 120.)
#define P 3072.

static TailState first(double y, double d, TailFilter kind) {
    TailState s = {0};
    assert(sampleFinalStep(&s, kind, y, 0., 1., DT, P, false, false, false) == y);
    sampleFinalStep(&s, kind, glideWrap(y + d, P), .12, 1.12, DT, P, true, true, false);
    assert(s.ready && s.ending && s.count == 1 && s.deltas[0].finalStep);
    return s;
}
static void unchanged(TailState x, double target, double event, double dt, double nominal, bool momentum,
                      bool ended, bool same) {
    TailState y = x;
    double a =
        sampleFinalStep(&x, Extended, target, event, x.lastFrame + dt, nominal, P, momentum, ended, same);
    double b = tailPhaseStep(&y, Extended, target, event, y.lastFrame + dt, nominal, P, momentum, ended);
    assert(a == b && x.progress == y.progress && x.count == y.count && x.lastFrame == y.lastFrame);
}
static void exceptions(void) {
    TailState x = first(10, 2, Extended);
    unchanged(x, 12, .12, 0., DT, true, true, true);
    unchanged(x, 12, .12, -.001, DT, true, true, true);
    unchanged(x, 12, .12, .201, DT, true, true, true);
    unchanged(x, 12, .12, .002, 1. / 60., true, true, true);
    unchanged(x, 12, .12, .002, DT, true, true, false);
    unchanged(x, 12, .12, .002, DT, false, true, true);
    unchanged(x, 12, .12, .002, DT, true, false, true);
    unchanged(x, 12, .11, .002, DT, true, true, true);
    unchanged(x, 11, .13, .002, DT, true, true, true);
    unchanged(x, 13, .13, .002, DT, true, true, true);
    unchanged(x, 12, .12, .015, DT, true, true, true);
    x.deltas[0].finalStep = false;
    unchanged(x, 12, .12, .002, DT, true, true, true);
}
static void finish(double y, double d, TailFilter kind) {
    TailState s = first(y, d, kind);
    unsigned n = kind == Taper && fabs(d) <= 4. / 3. ? 5 : 6;
    const double expected5[] = {.10, .25, .30, .25, .10};
    const double expected6[] = {.10, .20, .20, .20, .20, .10};
    const double *amount = n == 5 ? expected5 : expected6;
    double target = glideWrap(y + d, P), pos = s.y;
    assert(fabs(glideDelta(pos, y, P) - d * amount[0]) < 1e-10);
    for (unsigned j = 1; j < n; j++) {
        TailState staged = s;
        double time = s.lastFrame + (j % 2 ? .0005 : .020);
        double next = sampleFinalStep(&staged, kind, target, .12, time, DT, P, true, true, true);
        assert(fabs(glideDelta(next, pos, P) - d * amount[j]) < 1e-10);
        // Dropping a failed encoding must leave the accepted state intact.
        assert(s.y == pos && s.count == 1);
        TailState retry = s;
        assert(sampleFinalStep(&retry, kind, target, .12, time, DT, P, true, true, true) == next);
        assert(sampleFinalStep(&retry, kind, target, .12, time, DT, P, true, true, true) == next);
        s = retry;
        pos = next;
    }
    assert(pos == target && !s.count);
}
int main(void) {
    exceptions();
    for (int sign = -1; sign <= 1; sign += 2)
        for (int j = 1; j <= 200; j++) {
            double d = sign * j * .01, y = sign > 0 ? P - .25 : .25;
            finish(y, d, Extended);
            finish(y, d, Taper);
        }
    puts("800 worker endings, both directions and reset guards");
    return 0;
}
