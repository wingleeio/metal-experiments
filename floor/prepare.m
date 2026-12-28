// Time only publication work on the document thread. No presentation, no
// drawables, no shader compilation or allocator instrumentation in the loop.
#import "Renderer.h"
#include <sys/resource.h>
#include <stdio.h>
#include <stdlib.h>

static double cpu(void) {
    struct rusage r;
    if (getrusage(RUSAGE_SELF, &r)) abort();
    return r.ru_utime.tv_sec + r.ru_stime.tv_sec + (r.ru_utime.tv_usec + r.ru_stime.tv_usec) * 1e-6;
}
int main(void) {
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
