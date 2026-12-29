#include "sweep.h"
#include <stdio.h>
#include <assert.h>
#include <stdlib.h>
#include <inttypes.h>

// All distances and costs stay in integer Q16 units until the summary.
typedef struct {
    int begin, end, tail, wide, target, sign;
} Window;
typedef struct {
    int peak, lag, held, frac, stop;
    int64_t variation, square, errors;
} Metrics;

static int diff(int a, int b) {
    int d = a - b;
    return d > Span / 2 ? d - Span : d < -Span / 2 ? d + Span : d;
}
static int tick(int us, int phase) {
    assert(us > phase);
    return (int)(((us - phase) * 120LL + 999999) / 1000000);
}

static Metrics score(const int *y, const int *q, int a, int b, int target, int sign) {
    Metrics m = {0};
    assert(a > 1 && b > a && y[b - 1] == target);
    int end = b - 1;
    while (end > a && y[end - 1] == target)
        --end;
    assert(end > a);
    m.stop = end;
    int previous = diff(y[a - 1], y[a - 2]);
    for (int t = a; t <= end + 1; t++) {
        int v = t > end ? 0 : diff(y[t], y[t - 1]);
        int step = abs(v - previous);
        m.variation += step;
        m.square += (int64_t)step * step;
        if (step > m.peak) m.peak = step;
        previous = v;
        if (t > end) break;
        assert(v * sign >= 0);
        m.held += !v;
        m.frac += (y[t] % One) != 0;
        int lag = diff(q[t], y[t]) * sign;
        assert(lag >= -1 && lag <= 7 * One / 2 + 1);
        if (lag > m.lag) m.lag = lag;
        m.errors += abs(lag);
    }
    return m;
}

static void write_metrics(Metrics s) {
    printf(",%d,%d,%d,%d,%d,%" PRId64 ",%" PRId64 ",%" PRId64, s.stop, s.peak, s.held, s.frac, s.lag, s.errors,
           s.variation, s.square);
}

int main(void) {
    Input events[MaxEvents];
    Window legs[4];
    int n;
    assert(scanf("%d", &n) == 1 && n > 0 && n <= MaxEvents);
    for (int i = 0; i < n; i++) {
        Input *p = &events[i];
        assert(scanf("%d %d %d %d", &p->delivery, &p->source, &p->q, &p->flags) == 4);
        assert(p->delivery > 8333 && p->delivery >= p->source && p->q >= 0 && p->q < Span);
        assert(!i || p->delivery >= events[i - 1].delivery);
    }
    for (int i = 0; i < 4; i++) {
        Window *s = &legs[i];
        assert(scanf("%d %d %d %d %d %d", &s->begin, &s->end, &s->tail, &s->wide, &s->target, &s->sign) == 6);
    }
    puts("phase,leg,start,old_stop,old_peak,old_held,old_frac,old_lag,old_errors,old_variation,old_square,new_"
         "stop,new_peak,new_held,new_frac,new_lag,new_errors,new_variation,new_square,changed,diff250,diff400");
    for (int phase = 0; phase <= 8333; phase++) {
        int dates = (int)((events[n - 1].delivery + 350000LL) * 120 / 1000000) + 1;
        assert(dates <= MaxDates);
        int old[MaxDates] = {0}, next[MaxDates] = {0}, target[MaxDates] = {0}, received = 0;
        original_run(events, n, phase, dates, old);
        revised_run(events, n, phase, dates, next);
        for (int t = 0; t < dates; t++) {
            while (received < n && (events[received].delivery - phase) * 120LL <= t * 1000000LL)
                received++;
            if (received) target[t] = events[received - 1].q;
        }
        for (int i = 0; i < 4; i++) {
            Window s = legs[i];
            int a = tick(s.begin, phase), b = tick(s.end, phase);
            if (b > dates) b = dates;
            Metrics before = score(old, target, a, b, s.target, s.sign);
            Metrics after = score(next, target, a, b, s.target, s.sign);
            int changed = 0, tail = 0, wide = 0;
            for (int t = a; t < b; t++)
                if (old[t] != next[t]) {
                    changed++;
                    tail += t >= tick(s.tail, phase);
                    wide += t >= tick(s.wide, phase);
                }
            printf("%d,%d,%d", phase, i + 1, a);
            write_metrics(before);
            write_metrics(after);
            printf(",%d,%d,%d\n", changed, tail, wide);
        }
    }
    return ferror(stdout) || fflush(stdout);
}
