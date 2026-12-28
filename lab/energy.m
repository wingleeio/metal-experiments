// Optional local research instrument. Private, undocumented macOS telemetry.
// Separate executable. No entitlements, privileges, or linkage in the renderer.
#import <Foundation/Foundation.h>
#import <QuartzCore/QuartzCore.h>
#include <dlfcn.h>
#include <math.h>
#include <unistd.h>
#include <signal.h>

typedef CFDictionaryRef Dict;
typedef CFStringRef Str;
typedef CFTypeRef Ref;
#define SYMBOL(type, name, signature)                                                                          \
    type(*name) signature = dlsym(lib, #name);                                                                 \
    if (!name) {                                                                                               \
        fprintf(stderr, "Unavailable symbol %s\n", #name);                                                     \
        return 2;                                                                                              \
    }
static volatile sig_atomic_t stopping;
static void finish(int signal) {
    (void)signal;
    stopping = 1;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        int n = argc > 1 ? atoi(argv[1]) : 0;
        void *lib = dlopen("/usr/lib/libIOReport.dylib", RTLD_LAZY | RTLD_LOCAL);
        if (!lib) return 2;
        SYMBOL(Dict, IOReportCopyChannelsInGroup, (Str, Str, uint64_t, uint64_t, uint64_t))
        SYMBOL(Ref, IOReportCreateSubscription,
               (Ref, CFMutableDictionaryRef, CFMutableDictionaryRef *, uint64_t, Ref))
        SYMBOL(Dict, IOReportCreateSamples, (Ref, CFMutableDictionaryRef, Ref))
        SYMBOL(Dict, IOReportCreateSamplesDelta, (Dict, Dict, Ref))
        SYMBOL(Str, IOReportChannelGetChannelName, (Dict))
        SYMBOL(Str, IOReportChannelGetUnitLabel, (Dict))
        SYMBOL(int64_t, IOReportSimpleGetIntegerValue, (Dict, int32_t))
        NSDictionary *g = CFBridgingRelease(IOReportCopyChannelsInGroup(CFSTR("Energy Model"), NULL, 0, 0, 0));
        if (!g) return 2;
        NSMutableDictionary *mutable = [g mutableCopy];
        CFMutableDictionaryRef ch = (__bridge CFMutableDictionaryRef) mutable, sub = NULL;
        Ref s = IOReportCreateSubscription(NULL, ch, &sub, 0, NULL);
        if (!s) return 2;
        signal(SIGTERM, finish);
        signal(SIGINT, finish);
        double before = CACurrentMediaTime();
        Dict a = IOReportCreateSamples(s, ch, NULL);
        double t0 = (before + CACurrentMediaTime()) * 0.5;
        if (!a) return 2;
        puts("start,end,gpu_mj,alt_gpu_mj,cpu_mj,dram_mj");
        fflush(stdout);
        for (int i = 0; !stopping && (!n || i < n); ++i)
            @autoreleasepool {
                usleep(250000);
                before = CACurrentMediaTime();
                Dict b = IOReportCreateSamples(s, ch, NULL);
                double t1 = (before + CACurrentMediaTime()) * 0.5;
                if (!b) return 2;
                NSDictionary *d = CFBridgingRelease(IOReportCreateSamplesDelta(a, b, NULL));
                if (!d) return 2;
                double values[4] = {NAN, NAN, NAN, NAN};
                for (id v in d[@"IOReportChannels"]) {
                    Dict r = (__bridge Dict)v;
                    NSString *k = (__bridge NSString *)IOReportChannelGetChannelName(r);
                    NSString *unit = (__bridge NSString *)IOReportChannelGetUnitLabel(r);
                    int j = [k isEqual:@"GPU Energy"]   ? 0
                            : [k isEqual:@"GPU"]        ? 1
                            : [k isEqual:@"CPU Energy"] ? 2
                            : [k isEqual:@"DRAM"]       ? 3
                                                        : -1;
                    if (j < 0) continue;
                    double scale = [unit isEqual:@"mJ"]                             ? 1
                                   : [unit isEqual:@"nJ"]                           ? 1e-6
                                   : ([unit isEqual:@"uJ"] || [unit isEqual:@"µJ"]) ? 1e-3
                                                                                    : NAN;
                    int64_t amount = IOReportSimpleGetIntegerValue(r, 0);
                    if (!isnan(values[j]) || !isfinite(scale) || amount < 0) {
                        fprintf(stderr, "Ambiguous or invalid energy channel %s (%s)\n", k.UTF8String,
                                unit.UTF8String);
                        return 2;
                    }
                    values[j] = amount * scale;
                }
                printf("%.9f,%.9f,%.9f,%.9f,%.9f,%.9f\n", t0, t1, values[0], values[1], values[2], values[3]);
                fflush(stdout);
                CFRelease(a);
                a = b;
                t0 = t1;
            }
        CFRelease(a);
        CFRelease(s);
        if (sub) CFRelease(sub);
    }
    return 0;
}
