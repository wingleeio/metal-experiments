// Time only publication work on the document thread. No presentation, no
// drawables, no shader compilation or allocator instrumentation in the loop.
#import "Renderer.h"
#include <sys/resource.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static double cpu(void) {
    struct rusage r;
    if (getrusage(RUSAGE_SELF, &r)) abort();
    return r.ru_utime.tv_sec + r.ru_stime.tv_sec + (r.ru_utime.tv_usec + r.ru_stime.tv_usec) * 1e-6;
}
// Measure the fixed index building surcharge alone. Use an existing span scene
// and preallocated destination so no device allocation enters the interval.
static int prepareIndex(bool flat) {
    puts("width,cards,trial,count,wall_us,cpu_us,words,bytes,line_tables");
    unsigned widths[] = {1440, 1531, 3024, 8192};
    for (unsigned j = 0; j < 4; j++)
        for (int c = 0; c < 2; c++) {
            @autoreleasepool {
                Renderer *r = [[Renderer alloc] initWithWidth:widths[j]
                                                       height:900
                                                         mode:GlideSpans
                                                       scenes:1
                                                       verify:NO
                                                        cards:c];
                size_t words = lookupScene(NULL, 0, r->spans[0], r->width);
                size_t bytes = sizeof(LookupScene) + words * sizeof(uint16_t);
                LookupScene *index = malloc(bytes);
                if (!index || !words || lookupScene(index, words, r->spans[0], r->width) != words) abort();
                size_t entries = flat ? mapCount(r->width) : 0;
                uint32_t *table = flat ? malloc(entries * sizeof(*table)) : NULL;
                if (flat && !mapScene(table, entries, index, words, r->width)) abort();
                bytes += entries * sizeof(*table);
                unsigned unique = 1;
                for (unsigned i = 1; i < PERIOD; i++)
                    unique += index->lines[i] != index->lines[i - 1];
                for (int trial = 1; trial <= 4; trial++) {
                    const unsigned count = 21;
                    double before = cpu(), start = CACurrentMediaTime();
                    for (unsigned i = 0; i < count; i++) {
                        size_t size = lookupScene(NULL, 0, r->spans[0], r->width);
                        if (size != words || lookupScene(index, size, r->spans[0], r->width) != words) abort();
                        if (flat && !mapScene(table, entries, index, words, r->width)) abort();
                    }
                    double wall = CACurrentMediaTime() - start, total = cpu() - before;
                    printf("%u,%d,%d,%u,%.6f,%.6f,%zu,%zu,%u\n", r->width, c, trial, count, wall * 1e6 / count,
                           total * 1e6 / count, words, bytes, unique);
                }
                free(table);
                free(index);
            }
        }
    return 0;
}
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--lookup")) return prepareIndex(false);
    if (argc == 2 && !strcmp(argv[1], "--flat")) return prepareIndex(true);
    if (argc != 1) return 2;
    puts("width,cards,path,trial,count,wall_us,cpu_us,max_primitives,resources,template_bytes,recolors");
    unsigned widths[] = {1440, 3024, 8192};
    DrawMode modes[] = {GlideLinear, GlideCompact, GlideSpans};
    const char *label[] = {"linear", "compact", "opaque"};
    for (size_t w = 0; w < 3; w++)
        for (int c = 0; c < 2; c++)
            @autoreleasepool {
                Renderer *runs[3];
                for (unsigned m = 0; m < 3; m++)
                    runs[m] = [[Renderer alloc] initWithWidth:widths[w]
                                                       height:900
                                                         mode:modes[m]
                                                       scenes:SCENES
                                                       verify:NO
                                                        cards:c];
                for (int trial = 0; trial < 4; ++trial)
                    for (int k = 0; k < 3; ++k) {
                        int m = (trial % 2) ? 2 - k : k;
                        Renderer *s = runs[m];
                        const unsigned count = 101;
                        unsigned peak = 0, beforeHits = atomic_load(&s->recolors);
                        double before = cpu(), start = CACurrentMediaTime();
                        for (unsigned i = 0; i < count; i++) {
                            if (![s prepareScene:0 generation:i]) abort();
                            unsigned n = m == 2   ? s->spans[0]->prefix[PackRows]
                                         : m == 1 ? s->packed[0]->prefix[PackRows]
                                                  : COUNT * QUADS;
                            if (n > peak) peak = n;
                        }
                        double wall = CACurrentMediaTime() - start, total = cpu() - before;
                        printf("%u,%d,%s,%d,%u,%.6f,%.6f,%u,%lu,%lu,%u\n", s->width, c, label[m], trial + 1,
                               count, wall * 1e6 / count, total * 1e6 / count, peak,
                               (unsigned long)s->resourceBytes, (unsigned long)s->paintStorage.length,
                               atomic_load(&s->recolors) - beforeHits);
                        fflush(stdout);
                    }
            }
}
