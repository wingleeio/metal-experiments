// The exact foreground, event, shader, compositor and slot code from
// the portable study. Replace only the outer loop and time boundaries.
#define main entireReplay
#import "bench.m"
#undef main

enum { Pieces = 64 };
static uint64_t ticksPerSecond;
static int timerFD;
static double localBase;
static unsigned sequence;
static struct {
    uint64_t origin;
    unsigned lo, hi;
    double before, drained, end, used;
    uint64_t instructions, energy;
} sample;

static void warm(void) {
    @autoreleasepool {
        prepareSource();
        prepareCompositor();
    }
    localBase = CACurrentMediaTime() + 60.;
    for (unsigned i = 0; i < 16; ++i)
        @autoreleasepool {
            Tick t = {.q = rows[i].q};
            submitFrame(&t, i % N, localBase - 1. + i / 120.);
            finishSlot(i % N, NULL);
        }
}

// Delays and slot drains are measured. A slice boundary never causes the
// next client to start while the preceding one has commands in flight.
static void runSlice(void) {
    const unsigned j = sequence % Pieces, round = sequence / Pieces;
    const double length = duration / Pieces, base = length * j;
    unsigned lo = 0;
    while (lo < count && rows[lo].due < base)
        ++lo;
    unsigned hi = lo;
    while (hi < count && rows[hi].due < length * (j + 1))
        ++hi;
    sample.lo = lo;
    sample.hi = hi;
    double first = cpu();
    struct rusage_info_v6 prior = account();
    sample.before = CACurrentMediaTime();
    sample.origin = mach_absolute_time();
    for (unsigned i = lo; i < hi; ++i)
        @autoreleasepool {
            Tick *row = &rows[i];
            *row = (Tick){.q = row->q, .due = row->due};
            recordedTime(timerFD, sample.origin + (uint64_t)llround((row->due - base) * ticksPerSecond));
            submitFrame(row, i % N, localBase + duration * round + row->due);
        }
    for (unsigned i = 0; i < N; i++)
        finishSlot((hi + i) % N, NULL);
    sample.drained = CACurrentMediaTime();
    recordedTime(timerFD, sample.origin + (uint64_t)llround(length * ticksPerSecond));
    sample.end = CACurrentMediaTime();
    sample.used = cpu() - first;
    struct rusage_info_v6 after = account();
    assert(after.ri_energy_nj >= prior.ri_energy_nj && after.ri_instructions >= prior.ri_instructions);
    sample.energy = after.ri_energy_nj - prior.ri_energy_nj;
    sample.instructions = after.ri_instructions - prior.ri_instructions;
}

static void trace(void) {
    long thermal = NSProcessInfo.processInfo.thermalState;
    assert(thermal >= 0 && thermal < NSProcessInfoThermalStateSerious);
    printf("{\"seq\":%u,\"lo\":%u,\"hi\":%u,\"begin\":%.9f,\"origin\":%llu,\"drained\":%.9f,"
           "\"end\":%.9f,\"cpu\":%.9f,\"instructions\":%llu,\"energy\":%llu,\"thermal\":%ld}\n",
           sequence, sample.lo, sample.hi, sample.before, sample.origin, sample.drained, sample.end,
           sample.used, sample.instructions, sample.energy, thermal);
    for (unsigned i = sample.lo; i < sample.hi; i++) {
        Tick *t = rows + i;
        printf("%u,%u,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%u\n", i, t->q, t->due,
               t->arrive, t->begin, t->encoded, t->producer, t->layer, t->composition, t->returned, t->start,
               t->end, t->caStart, t->caEnd, t->waited);
    }
    if ((sequence + 1) % Pieces == 0) {
        char hex[65];
        readTarget(hex);
        puts(hex);
    }
    sequence++;
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 3 || strlen(argv[1]) != 1 || !strchr("SBF", argv[1][0]) || !chooseShape("6")) return 2;
        if (pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0) ||
            qos_class_self() != QOS_CLASS_USER_INTERACTIVE)
            return 3;
        char arm = argv[1][0];
        redraw = arm == 'S';
        center = arm == 'F';
        cached = !redraw;
        limit = center ? 4 : 0;
        // The original tape reader expects EOF. Reserve the input pipe
        // separately, before replacing stdin with the immutable tape.
        int input = dup(STDIN_FILENO);
        assert(input >= 0 && freopen(argv[2], "r", stdin));
        readInput();
        assert(count == 1091 && duration > 13. && duration < 14.);
        mach_timebase_info_data_t tb;
        mach_timebase_info(&tb);
        ticksPerSecond = (uint64_t)llround(1.e9 * tb.denom / tb.numer);
        timerFD = kqueue();
        assert(timerFD >= 0);
        warm();
        printf("{\"arm\":\"%c\",\"count\":%u,\"rate\":%llu,\"bytes\":%zu,\"regions\":%u}\n", arm, count,
               ticksPerSecond, storageBytes, bands.count);
        assert(!fflush(stdout));
        bool report = false;
        char cmd;
        ssize_t n;
        while ((n = read(input, &cmd, 1)) == 1) {
            @autoreleasepool {
                if (cmd == 'R' && !report) {
                    runSlice();
                    puts("done");
                } else if (cmd == 'T' && report)
                    trace();
                else
                    return 4;
                report = !report;
                assert(!fflush(stdout));
            }
        }
        assert(!n && !report && sequence && !(sequence % Pieces));
        ca.layer = nil;
        for (unsigned i = 0; i < N; i++)
            if (image[i]) CFRelease(image[i]);
        free(output);
        assert(!close(timerFD) && !close(input));
        return 0;
    }
}
