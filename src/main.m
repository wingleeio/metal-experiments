#import "Surface.h"
#import "Cadence.h"
#import "Flick.h"
#import "Gesture.h"
#import "WheelFields.h"
#import "Trace.h"
#import "Counters.h"
#import "Metal4.h"
#import "Usage.h"
#include <sys/resource.h>
#include <libproc.h>
#include <mach/mach.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>

enum Driver { Split, Main, Legacy, Ahead, Ticket, Demand, CoreAnimation, LayerMotion, Surface };
static BOOL dedicated(enum Driver d) {
    return d == Split || d == Ahead || d == Ticket || d == Demand;
}
enum Input { ClockMotion, Tape, Static, Pulse, Wheel, Coast, Flick, Replay };
enum Document { None, OnMain, Worker };
enum Timing { Immediate, Target, Minimum, Grid };
enum Rest { Pause, Hold, Detach, Renew, Redraw };

typedef struct {
    int width, height, hz, latency, cap, drawableCount, display;
    int stallMS, documentHz, tapeHz, lateUS, lateEvery, retireMS;
    double duration, warmup, speed, delayMS, leadMS;
    DrawMode mode;
    TailFilter filter;
    enum Timing timing;
    enum Rest rest;
    BOOL wave, cards, left, submitOnWorker, confirmFirst, reuseFirst;
    enum Driver driver;
    enum Input input;
    enum Document document;
    BOOL cadence, admission, lean, verify, earlyPause, four, counters, retryFinal, helper;
    const char *csv, *png, *record, *motion, *fields;
} Settings;

static double now(void) {
    return CACurrentMediaTime();
}
static host_cpu_load_info_data_t cpuLoad(void) {
    host_cpu_load_info_data_t load = {0};
    mach_msg_type_number_t count = HOST_CPU_LOAD_INFO_COUNT;
    host_t host = mach_host_self();
    kern_return_t result = host_statistics(host, HOST_CPU_LOAD_INFO, (host_info_t)&load, &count);
    mach_port_deallocate(mach_task_self(), host);
    if (result != KERN_SUCCESS) abort();
    return load;
}
static double usedCPU(host_cpu_load_info_data_t a, host_cpu_load_info_data_t b) {
    uint64_t total = 0;
    for (int i = 0; i < CPU_STATE_MAX; ++i)
        total += (unsigned)(b.cpu_ticks[i] - a.cpu_ticks[i]);
    unsigned idle = b.cpu_ticks[CPU_STATE_IDLE] - a.cpu_ticks[CPU_STATE_IDLE];
    return total ? 100.0 * (total - idle) / total : -1;
}
static double cpuTime(void) {
    struct rusage r;
    getrusage(RUSAGE_SELF, &r);
    return r.ru_utime.tv_sec + r.ru_stime.tv_sec + (r.ru_utime.tv_usec + r.ru_stime.tv_usec) / 1e6;
}
// Two process snapshots per run. The kernel CPU accounting counter is
// separate from system-wide GPU rail estimates and Metal GPU times.
typedef struct {
    struct rusage_info_v6 ru;
    bool valid;
} ProcessUsage;
static ProcessUsage processUsage(void) {
    ProcessUsage u = {0};
    u.valid = proc_pid_rusage(getpid(), RUSAGE_INFO_V6, (rusage_info_t *)&u.ru) == 0;
    return u;
}
static void reportUsage(ProcessUsage a, ProcessUsage b) {
    if (!a.valid || !b.valid) return;
#define DELTA(name, field)                                                                                     \
    if (b.ru.field >= a.ru.field) printf("\"" name "\":%llu,", b.ru.field - a.ru.field)
    DELTA("instructions", ri_instructions);
    DELTA("cycles", ri_cycles);
    DELTA("process_energy_nj", ri_energy_nj);
    DELTA("interrupt_wakes", ri_interrupt_wkups);
    DELTA("package_wakes", ri_pkg_idle_wkups);
    DELTA("pageins", ri_pageins);
#undef DELTA
    printf("\"peak_bytes\":%llu,", b.ru.ri_lifetime_max_phys_footprint);
}
static double wrapped(double px) {
    double r = fmod(px, (double)PERIOD);
    return r < 0 ? r + PERIOD : r;
}

@interface InputView : NSView
@property(copy) void (^wheel)(NSEvent *);
@end
@implementation InputView
- (void)scrollWheel:(NSEvent *)event {
    if (_wheel) _wheel(event);
}
- (BOOL)isOpaque {
    return YES;
}
@end

enum { ScheduledBit = 1, CompleteBit = 2, Available = 3 };
typedef struct {
    atomic_uint state;
    Frame *sample;
    __strong id<CAMetalDrawable> drawable;
    MTLCommandBufferHandler __strong scheduled, completed;
} Slot;

// Process-lifetime instance. Handlers contain only pointers into preallocated
// storage. No captured block is created from the display link's callback.
typedef struct {
    double began, awake, prepared;
    atomic_bool published;
} Production;

@interface Lab : NSObject <CAMetalDisplayLinkDelegate> {
  @public
    Settings config;
    NSWindow *window;
    CAMetalLayer *layer;
    CALayer *animated;
    atomic_ullong prior;
    unsigned deferredSamples, lateSamples;
    Frame *held;
    id<CAMetalDrawable> heldImage;
    SurfaceData *sheet;
    double caStart, caEnd;
    InputView *view;
    Renderer *renderer;
    Counters *stages;
    id metal4;
    NSThread *thread;
    CFRunLoopRef loop;
    CFRunLoopSourceRef keepAlive;
    dispatch_source_t fetchSource, fetchedSource;
    dispatch_queue_t acquisition;
    atomic_uintptr_t offered;
    atomic_bool requested, fetchReady, fetchStarted, awaitSlot;
    double fetchBegan, fetchEnded;
    CADisplayLink *legacy;
    CAMetalDisplayLink *link;
    dispatch_source_t documentSource, tapeSource, coldTimer;
    atomic_uintptr_t availableQueue;
    _Atomic(Frame *) lastWork;
    atomic_uint retirements, retireFailed;
    Frame *frames;
    MTLDrawablePresentedHandler __strong *shownHandlers;
    Slot slots[SLOTS];
    CostHistory history;
    unsigned capacity, count, overflow, nextSlot, activeScene, promotions;
    atomic_uint sceneRefs[SCENES];
    unsigned generations[SCENES];
    atomic_int pending;
    atomic_uint published, docSkipped, docStarted, inputs;
    unsigned productionLimit;
    Production *production;
    atomic_ullong packet, motion[8];
    atomic_bool sleeping, stopping;
    _Atomic(double) gridAnchor;
    uint64_t lastDrawn;
    double epoch, startTime, endTime, cpuStart, cpuEnd, wheelOffset, scale;
    ProcessUsage usageStart, usageEnd;
    MemoryUsage startMemory, endMemory;
    uint64_t startMetal, endMetal;
    thread_t mainThread, presenterThread;
    uint64_t mainStart, mainEnd, presenterStart, presenterEnd;
    BOOL wasVisible, isVisible;
    atomic_bool latestVisibility;
    atomic_uint occlusions;
    unsigned pauses, wakes, retries, failedLast, retriesForPacket;
    Frame *lastSubmitted, *waitingTicket;
    host_cpu_load_info_data_t loadStart, loadEnd;
    atomic_uint wakeCount;
    unsigned wakeStart, wakeEnd;
    int screenHz;
    GlideState glideState;
    TailState tail;
    unsigned wheelFlags, flickCursor;
    Gesture gesture;
    FieldBuffer wheelFields;
    double coastLast;
}
- (void)start;
- (void)fetched;
- (void)requestDrawable;
- (void)runLink;
- (void)publish;
- (void)inputAt:(double)t offset:(double)p;
- (void)resume;
- (void)finish;
- (void)report;
@end

static void deliver(void *context) {
    Lab *l = (__bridge Lab *)context;
    @autoreleasepool {
        [l fetched];
    }
}

@implementation Lab
// A conventional layer can block in nextDrawable. A single acquisition worker
// owns that call. A one-element mailbox transfers a retained drawable to the
// display-link consumer (Ahead), or wakes an otherwise idle consumer (Demand).
- (void)signalFetched {
    if (config.submitOnWorker) {
        dispatch_source_merge_data(fetchedSource, 1);
    } else {
        CFRunLoopSourceSignal(keepAlive);
        CFRunLoopWakeUp(loop);
    }
}
- (void)slotReturned {
    // Only the input-driven fractional path can park an offered drawable.
    if (atomic_exchange(&awaitSlot, false) && !atomic_load(&stopping)) {
        [self signalFetched];
    }
}
- (void)requestDrawable {
    // A manual wheel event can arrive before the acquisition worker.
    // Its offset is already in the packet. The first paint will pick it up.
    if (!atomic_load(&fetchStarted) || atomic_load(&stopping) || atomic_exchange(&requested, true)) return;
    dispatch_source_merge_data(fetchSource, 1);
}
// A new window can lose the first several drawables while the surface
// becomes visible. Allow a larger, still finite retry budget only for
// the untouched initial packet. Never delay incoming input to retry it.
- (unsigned)retryLimit {
    return config.confirmFirst && !atomic_load(&inputs) && lastSubmitted && lastSubmitted->generation == 0 &&
                   lastSubmitted->packet == samplePacket(0, 0)
               ? 12
               : 3;
}
- (void)fetched {
    if (atomic_load(&stopping)) return;
    if (config.driver == Demand) {
        if (atomic_load(&fetchReady)) {
            if (fractional(config.mode)) {
                // Publish the request for a wake before checking availability.
                // A concurrent completion either becomes visible below or wakes
                // us. Keep the same single drawable until a slot is available.
                atomic_store(&awaitSlot, true);
                int busy = 0;
                for (unsigned i = 0; i < SLOTS; ++i)
                    busy += atomic_load(&slots[i].state) != Available;
                if (busy >= config.cap) return;
                atomic_store(&awaitSlot, false);
            }
            // The consumer is the sole reader. No new offer can arrive
            // until it clears requested in consume:.
            atomic_store(&fetchReady, false);
            [self render:nil cad:nil at:now()];
            return;
        }
        // A negative acknowledgement can be stale. Only retry the last
        // unchanged packet when no acquisition is in progress.
        Frame *last = lastSubmitted;
        if (config.retryFinal && last && !atomic_load(&requested) && atomic_load(&packet) == lastDrawn &&
            atomic_load_explicit(&last->shown, memory_order_acquire) && last->actual == 0) {
            if (retriesForPacket >= [self retryLimit]) {
                ++failedLast;
                return;
            }
            ++retriesForPacket;
            ++retries;
            [self requestDrawable];
        }
    }
    if (config.driver == Ticket && waitingTicket && atomic_load(&offered)) {
        Frame *t = waitingTicket;
        waitingTicket = NULL;
        t->code = 0;
        [self consume:t update:nil];
    }
}
- (void)beginFetching {
    atomic_init(&fetchReady, false);
    atomic_init(&requested, false);
    atomic_init(&offered, 0);
    dispatch_queue_t q = dispatch_queue_create(
        "dream.acquire",
        dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL, QOS_CLASS_USER_INTERACTIVE, 0));
    if (config.submitOnWorker) {
        acquisition = q;
        // The worker owns rendering state after nextDrawable returns.
        // Serialize callbacks for slot availability and dropped final input
        // onto that same queue. No event can re-enter an active submission.
        fetchedSource = dispatch_source_create(DISPATCH_SOURCE_TYPE_DATA_ADD, 0, 0, q);
        dispatch_source_set_event_handler(fetchedSource, ^{
            @autoreleasepool {
                [self fetched];
            }
        });
        dispatch_activate(fetchedSource);
    }
    fetchSource = dispatch_source_create(DISPATCH_SOURCE_TYPE_DATA_ADD, 0, 0, q);
    dispatch_source_set_event_handler(fetchSource, ^{
        @autoreleasepool {
            if (atomic_load(&self->stopping)) return;
            self->fetchBegan = now();
            id<CAMetalDrawable> d = [self->layer nextDrawable];
            self->fetchEnded = now();
            uintptr_t address = (uintptr_t)(__bridge_retained void *)d;
            if (atomic_load(&self->stopping)) {
                if (address) CFRelease((CFTypeRef)address);
                return;
            }
            if (atomic_exchange(&self->offered, address)) abort();
            if (self->config.driver == Demand) atomic_store(&self->fetchReady, true);
            if (self->config.submitOnWorker) {
                [self fetched];
            } else if (self->config.driver == Demand || (self->config.driver == Ticket && address)) {
                [self signalFetched];
            } else if (!address) {
                atomic_store(&self->requested, false);
            }
        }
    });
    dispatch_activate(fetchSource);
    atomic_store(&fetchStarted, true);
    [self requestDrawable];
}

// Cold-idle experiment. The queue mailbox contains a +1 strong reference.
// Only the serial presenter can take it. The utility worker can replace a
// nonempty mailbox with a ready queue, never take it or leave it empty.
// The owner is the process-lifetime Lab. No slot or frame pointer is reused.
- (void)armColdTimer:(double)seconds {
    dispatch_source_set_timer(coldTimer,
                              dispatch_time(DISPATCH_TIME_NOW, (int64_t)(fmax(0., seconds) * NSEC_PER_SEC)),
                              DISPATCH_TIME_FOREVER, 1000000);
}
- (void)checkCold {
    if (atomic_load(&stopping)) return;
    Frame *t = atomic_load(&lastWork);
    if (!t) return;
    double remaining = t->callback + config.retireMS * .001 - now();
    if (remaining > 0) {
        [self armColdTimer:remaining];
        return;
    }
    // Disarm once per quiet interval. A racing submission either re-arms
    // the timer itself or changes the pointer and we arrange the next check.
    if (!atomic_compare_exchange_strong(&lastWork, &t, NULL)) {
        if (t) [self armColdTimer:t->callback + config.retireMS * .001 - now()];
        return;
    }
    if (!atomic_load_explicit(&t->shown, memory_order_acquire) || t->actual <= 0 ||
        !atomic_load_explicit(&t->completed, memory_order_acquire) ||
        t->status != MTLCommandBufferStatusCompleted)
        return;
    for (unsigned i = 0; i < SLOTS; i++)
        if (atomic_load(&slots[i].state) != Available) return;
    uintptr_t old = atomic_load(&availableQueue);
    if (!old) return;
    id replacement = nil;
    if (metal4) {
        if (@available(macOS 26.0, *)) replacement = [(MetalFour *)metal4 newPresentationQueue];
    } else {
        replacement = [renderer->device newCommandQueueWithMaxCommandBufferCount:8];
    }
    if (!replacement) {
        atomic_fetch_add(&retireFailed, 1);
        return;
    }
    uintptr_t next = (uintptr_t)(__bridge_retained void *)replacement;
    if (atomic_load(&stopping) || atomic_load(&lastWork) ||
        !atomic_compare_exchange_strong(&availableQueue, &old, next)) {
        CFRelease((CFTypeRef)next);
        return;
    }
    CFRelease((CFTypeRef)old);
    atomic_fetch_add(&retirements, 1);
}
- (void)enableCold {
    id q = renderer->queue;
    if (metal4) {
        if (@available(macOS 26.0, *)) {
            MetalFour *backend = metal4;
            q = backend->commands;
            backend->commands = nil;
        }
    } else
        renderer->queue = nil;
    if (!q) abort();
    atomic_init(&availableQueue, (uintptr_t)(__bridge_retained void *)q);
    atomic_init(&lastWork, NULL);
    atomic_init(&retirements, 0);
    atomic_init(&retireFailed, 0);
    dispatch_queue_t worker = dispatch_queue_create(
        "dream.cold", dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL, QOS_CLASS_UTILITY, 0));
    coldTimer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, worker);
    dispatch_source_set_event_handler(coldTimer, ^{
        @autoreleasepool {
            [self checkCold];
        }
    });
    dispatch_activate(coldTimer);
}
- (void)prepareSamples {
    double traceRate = fmax(160, config.hz * 1.25);
    if (config.driver == Demand && (config.input == Tape || config.input == Wheel))
        traceRate = fmax(traceRate, config.input == Tape ? config.tapeHz + 8 : 512);
    capacity = (unsigned)ceil((config.duration + config.warmup + 6.0) * traceRate);
    frames = calloc(capacity, sizeof(*frames));
    shownHandlers = (MTLDrawablePresentedHandler __strong *)calloc(capacity, sizeof(*shownHandlers));
    if (!frames || !shownHandlers) exit(2);
    // The process-lifetime lab outlives every installed callback.
    atomic_init(&gridAnchor, 0.0);
    _Atomic(double) *reference = config.timing == Grid ? &gridAnchor : NULL;
    Lab *__unsafe_unretained retry = config.retryFinal ? self : nil;
    Lab *__unsafe_unretained coast = config.driver == Demand && fractional(config.mode) ? self : nil;
    for (unsigned i = 0; i < capacity; ++i) {
        Frame *t = &frames[i];
        atomic_init(&t->called, false);
        atomic_init(&t->completed, false);
        atomic_init(&t->shown, false);
        if (!config.lean && config.driver != LayerMotion)
            shownHandlers[i] = ^(id<MTLDrawable> drawable) {
                t->actual = drawable.presentedTime;
                t->feedback = now();
                // Each timestamp stands on its own. A delayed callback can
                // replace the phase estimate, but stale samples age out.
                if (reference && t->actual > 0)
                    atomic_store_explicit(reference, t->actual, memory_order_relaxed);
                atomic_store_explicit(&t->shown, true, memory_order_release);
                if (retry && t->actual == 0 && !atomic_load(&retry->stopping)) {
                    [retry signalFetched];
                }
            };
    }
    for (int i = 0; i < SLOTS; ++i) {
        Slot *s = &slots[i];
        atomic_init(&s->state, Available);
        atomic_uint *refs = sceneRefs;
        s->scheduled = ^(id<MTLCommandBuffer> cmd) {
            (void)cmd;
            Frame *t = s->sample;
            id<CAMetalDrawable> d = s->drawable;
            t->present = now();
            showDrawable(d, t);
            t->presentedCallEnd = now();
            s->drawable = nil;
            atomic_store_explicit(&t->called, true, memory_order_release);
            atomic_fetch_or_explicit(&s->state, ScheduledBit, memory_order_release);
            if (coast) [coast slotReturned];
        };
        s->completed = ^(id<MTLCommandBuffer> cmd) {
            Frame *t = s->sample;
            t->gpuStart = cmd.GPUStartTime;
            t->gpuEnd = cmd.GPUEndTime;
            t->status = (unsigned)cmd.status;
            atomic_fetch_sub_explicit(&refs[t->scene], 1, memory_order_release);
            atomic_store_explicit(&t->completed, true, memory_order_release);
            atomic_fetch_or_explicit(&s->state, CompleteBit, memory_order_release);
            if (coast) [coast slotReturned];
        };
    }
}
- (void)installWheel {
    if (config.input == Wheel || config.input == Flick) {
        __weak Lab *owner = self;
        view.wheel = ^(NSEvent *e) {
            Lab *l = owner;
            if (!l || atomic_load(&l->stopping)) return;
            NSEventPhase momentum = e.momentumPhase;
            BOOL inertial = e.hasPreciseScrollingDeltas && momentum != NSEventPhaseNone &&
                            !(momentum & NSEventPhaseCancelled) &&
                            !(e.phase & (NSEventPhaseBegan | NSEventPhaseChanged));
            l->wheelFlags = (inertial ? 1u : 0u) | (e.hasPreciseScrollingDeltas ? 2u : 0u) |
                            (momentum & NSEventPhaseEnded ? 4u : 0u) | (e.phase & NSEventPhaseBegan ? 8u : 0u);
            l->wheelOffset =
                wrapped(l->wheelOffset - e.scrollingDeltaY * l->scale * (e.hasPreciseScrollingDeltas ? 1 : 32));
            double delivery = l->wheelFields.samples ? now() - l->epoch : 0;
            [l inputAt:e.timestamp offset:l->wheelOffset];
            if (l->wheelFields.samples)
                captureWheelFields(&l->wheelFields, e, delivery, l->scale, atomic_load(&l->packet));
        };
    }
}
- (void)start {
    mainThread = pthread_mach_thread_np(pthread_self());
    if (config.fields) {
        wheelFields.samples = calloc(FieldCapacity, sizeof(FieldSample));
        if (!wheelFields.samples) exit(2);
    }
    if ((config.record || config.motion) && !gestureOpen(&gesture)) exit(2);
    if (config.motion && !gestureLoad(&gesture, config.motion, config.duration + config.warmup)) {
        fprintf(stderr, "Motion file is invalid, empty, too large or longer than the run.\n");
        exit(2);
    }
    if (config.driver != CoreAnimation) [self prepareSamples];
    renderer = [[Renderer alloc] initWithWidth:config.width
                                        height:config.height
                                          mode:(config.driver == LayerMotion ? Retained : config.mode)
                                        scenes:config.document == None ? 1 : SCENES
                                        verify:NO
                                         cards:config.cards];
    for (unsigned i = 0; i < SCENES; ++i)
        atomic_init(&sceneRefs[i], i == 0 ? 1 : 0);
    if (config.counters) {
        stages = [[Counters alloc] initWithDevice:renderer->device capacity:capacity];
        if (!stages) {
            fprintf(stderr, "Stage timestamp sampling unavailable\n");
            exit(2);
        }
    }
    if (config.csv && config.document != None) {
        productionLimit = (unsigned)ceil((config.duration + config.warmup + 6.) * config.documentHz);
        production = calloc(productionLimit, sizeof(Production));
        if (!production) exit(2);
        for (unsigned i = 0; i < productionLimit; ++i)
            atomic_init(&production[i].published, false);
    }
    atomic_init(&pending, -1);
    atomic_init(&stopping, false);
    atomic_init(&sleeping, false);
    atomic_init(&fetchStarted, false);
    atomic_init(&awaitSlot, false);
    atomic_init(&packet, 0);
    atomic_init(&prior, 0);
    for (int i = 0; i < 8; ++i)
        atomic_init(&motion[i], 0);
    if ((NSUInteger)config.display >= NSScreen.screens.count) {
        fprintf(stderr, "Display unavailable\n");
        exit(2);
    }
    NSScreen *screen = NSScreen.screens[config.display];
    scale = screen.backingScaleFactor;
    screenHz = (int)screen.maximumFramesPerSecond;
    // NSWindow's screen: initializer interprets the rect relative to
    // that screen. visibleFrame is expressed in global desktop coordinates.
    NSRect bounds = NSOffsetRect(screen.visibleFrame, -NSMinX(screen.frame), -NSMinY(screen.frame));
    NSRect rect = NSMakeRect(NSMaxX(bounds) - config.width / scale - 18, NSMinY(bounds) + 18,
                             config.width / scale, config.height / scale);
    if (config.left) rect.origin.x = NSMinX(bounds) + 18;
    NSPanel *panel =
        [[NSPanel alloc] initWithContentRect:rect
                                   styleMask:NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel
                                     backing:NSBackingStoreBuffered
                                       defer:NO
                                      screen:screen];
    panel.hidesOnDeactivate = NO;
    panel.becomesKeyOnlyIfNeeded = YES;
    panel.opaque = YES;
    panel.hasShadow = NO;
    panel.ignoresMouseEvents = config.input != Wheel;
    panel.releasedWhenClosed = NO;
    panel.backgroundColor = [NSColor colorWithWhite:0.1 alpha:1];
    window = panel;
    view = [[InputView alloc] initWithFrame:NSMakeRect(0, 0, rect.size.width, rect.size.height)];
    if (config.driver >= CoreAnimation) {
        [self startAnimationInView];
        if (window.screen != screen) {
            fprintf(stderr, "Test window opened on the wrong display.\n");
            exit(2);
        }
        return;
    }
    layer = [CAMetalLayer layer];
    layer.device = renderer->device;
    layer.pixelFormat = MTLPixelFormatBGRA8Unorm;
    layer.framebufferOnly = config.mode != GlideCompute && !indexedScene(config.mode);
    layer.presentsWithTransaction = NO;
    layer.displaySyncEnabled = YES;
    layer.maximumDrawableCount = config.drawableCount;
    layer.opaque = YES;
    layer.contentsScale = scale;
    layer.drawableSize = CGSizeMake(config.width, config.height);
    if (config.four) {
        if (@available(macOS 26.0, *)) {
            MetalFour *backend = [[MetalFour alloc] initWithRenderer:renderer layer:layer];
            if (!backend) {
                fprintf(stderr, "Metal 4 unavailable\n");
                exit(2);
            }
            renderer->queue = nil;
            if (config.reuseFirst) [backend pinScene];
            metal4 = backend;
            Lab *__unsafe_unretained coast = config.driver == Demand && fractional(config.mode) ? self : nil;
            for (unsigned i = 0; i < SLOTS; ++i) {
                Slot *s = &slots[i];
                atomic_uint *refs = sceneRefs;
                backend->feedback[i] = ^(id<MTL4CommitFeedback> result) {
                    Frame *t = s->sample;
                    t->gpuStart = result.GPUStartTime;
                    t->gpuEnd = result.GPUEndTime;
                    t->status = result.error ? MTLCommandBufferStatusError : MTLCommandBufferStatusCompleted;
                    atomic_fetch_sub_explicit(&refs[t->scene], 1, memory_order_release);
                    atomic_store_explicit(&t->completed, true, memory_order_release);
                    atomic_fetch_or_explicit(&s->state, CompleteBit, memory_order_release);
                    if (coast) [coast slotReturned];
                };
            }
        } else {
            fprintf(stderr, "Requires macOS 26+\n");
            exit(2);
        }
    }
    if (config.retireMS) [self enableCold];
    view.layer = layer;
    view.wantsLayer = YES;
    window.contentView = view;
    [window orderFrontRegardless];
    [CATransaction flush];
    if (window.screen != screen) {
        fprintf(stderr, "Test window opened on the wrong display.\n");
        exit(2);
    }
    epoch = now();
    atomic_store(&packet, samplePacket(0, 0));
    [self installWheel];
    if (config.driver == Legacy || config.driver == Ahead || config.driver == Ticket) {
        legacy = [view displayLinkWithTarget:self selector:@selector(tick:)];
    }
    if (dedicated(config.driver) && !config.submitOnWorker) {
        thread = [[NSThread alloc] initWithTarget:self selector:@selector(runLink) object:nil];
        thread.name = @"Dream presentation";
        thread.qualityOfService = NSQualityOfServiceUserInteractive;
        [thread start];
    } else {
        [self runLink];
    }
}
- (void)startAnimationInView {
    @autoreleasepool {
        if (config.driver == Surface) {
            sheet = calloc(1, sizeof(*sheet));
            if (!sheet) exit(2);
        }
        CGImageRef image = sheet ? NULL : [renderer copyRows];
        IOSurfaceRef surface = sheet ? paintSurface(renderer, sheet) : NULL;
        if (!image && !surface) {
            fprintf(stderr, "Surface not supported\n");
            exit(2);
        }
        renderer->compute = nil;
        // The cached image is self-contained. Keep only the device for
        // memory accounting after the one-time render.
        renderer->glyphs = nil;
        renderer->scenes[0] = nil;
        renderer->atlas = nil;
        renderer->queue = nil;
        renderer->resourceBytes = 0;
        [CATransaction begin];
        [CATransaction setDisableActions:YES];
        CALayer *root = [CALayer layer];
        root.frame = view.bounds;
        root.masksToBounds = YES;
        const double w = config.width / scale, h = config.height / scale, period = PERIOD / scale;
        if (surface) {
            animated = scrollPages(surface, config.width, config.height, scale);
            CFRelease(surface);
        } else {
            animated = [CALayer layer];
            animated.frame = CGRectMake(0, h - 2 * period, w, 2 * period);
            for (int i = 0; i < 2; ++i) {
                CALayer *page = [CALayer layer];
                page.frame = CGRectMake(0, i * period, w, period);
                page.contentsScale = scale;
                page.opaque = YES;
                page.contents = (__bridge id)image;
                [animated addSublayer:page];
            }
            CGImageRelease(image);
        }
        [root addSublayer:animated];
        if (sheet) {
            layer = [CAMetalLayer layer];
            layer.device = renderer->device;
            layer.pixelFormat = MTLPixelFormatBGRA8Unorm;
            layer.presentsWithTransaction = YES;
            layer.framebufferOnly = NO;
            layer.opaque = YES;
            layer.maximumDrawableCount = config.drawableCount;
            layer.displaySyncEnabled = YES;
            layer.contentsScale = scale;
            layer.frame = CGRectMake(0, 0, 1. / scale, h);
            layer.drawableSize = CGSizeMake(1, config.height);
            CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
            layer.colorspace = space;
            CGColorSpaceRelease(space);
            [root addSublayer:layer];
        }
        view.layer = root;
        view.wantsLayer = YES;
        window.contentView = view;
        [window orderFrontRegardless];
        if (config.driver == CoreAnimation) {
            CABasicAnimation *a = [CABasicAnimation animationWithKeyPath:@"transform.translation.y"];
            a.fromValue = @0;
            a.toValue = @(period);
            a.timingFunction = [CAMediaTimingFunction functionWithName:kCAMediaTimingFunctionLinear];
            a.repeatCount = HUGE_VALF;
            a.duration = PERIOD / config.speed;
            a.preferredFrameRateRange = CAFrameRateRangeMake(config.hz, config.hz, config.hz);
            [animated addAnimation:a forKey:@"knownMotion"];
        }
        [CATransaction commit];
        [CATransaction flush];
    }
    epoch = now();
    if (config.driver == Surface) {
        atomic_store(&packet, samplePacket(0, 0));
        [self installWheel];
        [self runLink];
        return;
    }
    loop = (CFRunLoopRef)CFRetain(CFRunLoopGetCurrent());
    if (config.driver == LayerMotion) {
        atomic_store(&packet, samplePacket(0, 0));
        legacy = [view displayLinkWithTarget:self selector:@selector(updateLayerPosition:)];
        legacy.preferredFrameRateRange = CAFrameRateRangeMake(config.hz, config.hz, config.hz);
        [legacy addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
    }
    [self scheduleRun];
}
- (void)updateLayerPosition:(CADisplayLink *)cad {
    // This records a Core Animation model change. It cannot observe a swap.
    if (atomic_load(&stopping)) return;
    if (count >= capacity) {
        ++overflow;
        return;
    }
    Frame *t = &frames[count++];
    t->callback = now();
    t->target = cad.targetTimestamp;
    uint64_t value = atomic_load(&packet);
    t->sampled = now();
    if (config.input == Replay) {
        // Cost-only control. Apply exactly the same paced kernel as the
        // Metal link. There is no MTLDrawable or reported visibility time.
        t->packet = value;
        t->eventFlags = (uint32_t)value >> 28;
        t->input = t->content = epoch + (value >> 32) * 1e-6;
        t->sourceOffset = ((uint32_t)value & 0x0fffffffu) / 65536.;
        double y = tailStep(&tail, Paced, t->sourceOffset, t->input, t->target, 1. / config.hz, PERIOD,
                            t->eventFlags & 1u);
        t->settling = tail.count > 0;
        t->offset = (unsigned)llround(y) % PERIOD;
        t->visualOffset = y;
        t->acquired = t->sampled;
        lastDrawn = value;
        if (count > 1 && glideUniform(frames[count - 2].visualOffset, PERIOD) == glideUniform(y, PERIOD)) {
            t->code = 5;
        } else {
            [CATransaction begin];
            [CATransaction setDisableActions:YES];
            animated.transform =
                CATransform3DMakeTranslation(0, wrapped(round(y * 65536.) / 65536.) / scale, 0);
            [CATransaction commit];
            t->encoded = now();
            t->code = 7;
        }
        if (!t->settling) [self pauseIfClean];
        return;
    }
    if (config.input == Tape) {
        t->input = epoch + (value >> 32) * 1e-6;
        t->content = t->input;
        t->offset = (unsigned)llround((uint32_t)value / 65536.) % PERIOD;
    } else {
        t->offset = (unsigned)llround(wrapped((t->target - epoch) * config.speed)) % PERIOD;
    }
    t->acquired = t->sampled;
    lastDrawn = value;
    if (count > 1 && t->offset == frames[count - 2].offset) {
        t->code = 5;
        return;
    }
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    animated.transform = CATransform3DMakeTranslation(0, t->offset / scale, 0);
    [CATransaction commit];
    t->encoded = now();
    t->code = 7;
}
- (void)attachLink {
    link = [[CAMetalDisplayLink alloc] initWithMetalLayer:layer];
    link.preferredFrameLatency = config.latency;
    link.preferredFrameRateRange = CAFrameRateRangeMake(config.hz, config.hz, config.hz);
    link.delegate = self;
    [link addToRunLoop:NSRunLoop.currentRunLoop forMode:NSRunLoopCommonModes];
}
- (void)runLink {
    @autoreleasepool {
        loop = (CFRunLoopRef)CFRetain(CFRunLoopGetCurrent());
        if (dedicated(config.driver) && !config.submitOnWorker)
            presenterThread = pthread_mach_thread_np(pthread_self());
        if (!config.submitOnWorker &&
            (config.input == Static || config.input == Pulse || config.input == Replay)) {
            CFRunLoopObserverRef observer = CFRunLoopObserverCreateWithHandler(
                NULL, kCFRunLoopAfterWaiting, true, 0,
                ^(CFRunLoopObserverRef unused, CFRunLoopActivity activity) {
                    (void)unused;
                    (void)activity;
                    atomic_fetch_add_explicit(&self->wakeCount, 1, memory_order_relaxed);
                });
            CFRunLoopAddObserver(loop, observer, kCFRunLoopCommonModes);
            CFRelease(observer);
        }
        // A leaf such as scroll_ahead becomes pure arithmetic. Enter an
        // exported Dream function that actually attaches the current thread.
        ScrollQuad warm[QUADS];
        if (!scroll_rows(warm, QUADS, (unsigned)config.width, 0, 0)) abort();
        CAFrameRateRange rates = CAFrameRateRangeMake(config.hz, config.hz, config.hz);
        if (dedicated(config.driver) && !config.submitOnWorker) {
            CFRunLoopSourceContext ctx = {0};
            ctx.info = (__bridge void *)self;
            ctx.perform = deliver;
            keepAlive = CFRunLoopSourceCreate(NULL, 0, &ctx);
            CFRunLoopAddSource(loop, keepAlive, kCFRunLoopDefaultMode);
        }
        if (config.driver == Demand || config.driver == Ahead || config.driver == Ticket) [self beginFetching];
        if (config.driver == Demand) {
            // Only initial paint, input, finite coast steps and bounded retries request work.
            // A high-rate stream coalesces while nextDrawable occupies its worker.
        } else if (legacy) {
            legacy.preferredFrameRateRange = rates;
            [legacy addToRunLoop:NSRunLoop.currentRunLoop forMode:NSRunLoopCommonModes];
        } else {
            [self attachLink];
        }
        if (dedicated(config.driver) && !config.submitOnWorker) {
            dispatch_async(dispatch_get_main_queue(), ^{
                [self scheduleRun];
            });
            CFRunLoopRun();
        } else {
            [self scheduleRun];
        }
    }
}
- (void)armReplay {
    if (gesture.cursor >= gesture.count) return;
    double when = epoch + gesture.events[gesture.cursor].deliveryUS * 1e-6;
    dispatch_source_set_timer(
        tapeSource, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(fmax(0., when - now()) * NSEC_PER_SEC)),
        DISPATCH_TIME_FOREVER, 50000);
}
- (void)armFlick {
    FlickEvent next = flickEvent(flickCursor);
    double when = epoch + 2. * (flickCursor / FlickCount) + next.us * 1e-6;
    dispatch_source_set_timer(
        tapeSource, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(fmax(0., when - now()) * NSEC_PER_SEC)),
        DISPATCH_TIME_FOREVER, 50000);
}
- (void)scheduleRun {
    // AppKit visibility is sampled and updated only on the main thread.
    atomic_init(&latestVisibility, (window.occlusionState & NSWindowOcclusionStateVisible) != 0);
    atomic_init(&occlusions, 0);
    [[NSNotificationCenter defaultCenter]
        addObserverForName:NSWindowDidChangeOcclusionStateNotification
                    object:window
                     queue:nil
                usingBlock:^(NSNotification *notification) {
                    (void)notification;
                    BOOL visible = (self->window.occlusionState & NSWindowOcclusionStateVisible) != 0;
                    atomic_store(&self->latestVisibility, visible);
                    if (!visible && !atomic_load(&self->stopping)) atomic_fetch_add(&self->occlusions, 1);
                }];
    if (config.document != None) {
        dispatch_queue_t q =
            config.document == OnMain
                ? dispatch_get_main_queue()
                : dispatch_queue_create("dream.document",
                                        dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL,
                                                                                QOS_CLASS_USER_INITIATED, 0));
        documentSource = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, q);
        dispatch_source_set_timer(documentSource, dispatch_time(DISPATCH_TIME_NOW, 41300000),
                                  NSEC_PER_SEC / config.documentHz, 50000);
        dispatch_source_set_event_handler(documentSource, ^{
            [self publish];
        });
        dispatch_activate(documentSource);
    }
    if (config.input == Replay) {
        // Reissue the original sampled scroll packets in the app. No
        // global event injection or access to any other view.
        tapeSource = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
        dispatch_source_set_event_handler(tapeSource, ^{
            if (atomic_load(&self->stopping) || self->gesture.cursor >= self->gesture.count) return;
            GestureEvent g = self->gesture.events[self->gesture.cursor++];
            self->wheelFlags = g.flags;
            [self inputAt:self->epoch + g.eventUS * 1e-6 offset:g.yQ16 / 65536.];
            [self armReplay];
        });
        [self armReplay];
        dispatch_activate(tapeSource);
    }
    if (config.input == Flick) {
        // One-shot timers feed this view directly. No event tap, CGEventPost,
        // cursor movement or access to other applications.
        tapeSource = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
        dispatch_source_set_event_handler(tapeSource, ^{
            if (atomic_load(&self->stopping)) return;
            [self->view scrollWheel:nativeFlick(flickEvent(self->flickCursor++))];
            [self armFlick];
        });
        [self armFlick];
        dispatch_activate(tapeSource);
    }
    if (config.input == Tape || config.input == Pulse || config.input == Coast) {
        // Software input only. Demand tests let input request an asynchronous
        // drawable. Every other continuous path uses a display link.
        tapeSource = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
        uint64_t interval = config.input == Pulse ? 250000000 : NSEC_PER_SEC / config.tapeHz;
        dispatch_source_set_timer(tapeSource, dispatch_time(DISPATCH_TIME_NOW, 31000000), interval, 50000);
        dispatch_source_set_event_handler(tapeSource, ^{
            double t = now();
            if (atomic_load(&self->stopping)) return;
            // Leave the sparse test's final pulse time to reach the screen.
            // Otherwise a timer coalesced with shutdown looks like lost input.
            if (self->config.input == Pulse &&
                t - self->epoch > self->config.warmup + self->config.duration - 0.12)
                return;
            double x = t - self->epoch;
            if (self->config.input == Coast) {
                // A sparse, quantized displacement source. No simulated
                // input is sent to AppKit or to other applications.
                double u = fmod(x, 4.0);
                double elapsed = fmod(u, 2.0);
                double position = elapsed >= 1.5 ? 480. : 2. * floor(240. * (1 - exp(-elapsed / .24)));
                if (u >= 2.) position = 480. - position;
                if (position == self->coastLast) return;
                self->coastLast = position;
                self->wheelFlags = 3u;
                [self inputAt:t offset:position];
                return;
            }
            if (self->config.wave) {
                // Only the source knows the motion path. Two smooth lobes and
                // two 200 ms stops per cycle, with a direction reversal.
                double u = fmod(x, 2.0);
                double v = u < 1 ? fmin(0.8, u) : fmax(0., 0.8 - (u - 1));
                x = (0.8 / M_PI) * (1 - cos(M_PI * v / 0.8));
            }
            [self inputAt:t offset:wrapped(x * self->config.speed)];
        });
        dispatch_activate(tapeSource);
    }
    // Never let a blocked main display callback move measurement boundaries.
    // The Core Animation control reads its presentation layer on the main thread.
    dispatch_queue_t clockQueue =
        animated ? dispatch_get_main_queue() : dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, config.warmup * NSEC_PER_SEC), clockQueue, ^{
        self->wasVisible = atomic_load(&self->latestVisibility);
        self->startMemory = memoryUsage();
        self->mainStart = currentThreadCPU(self->mainThread);
        self->presenterStart = currentThreadCPU(self->presenterThread);
        self->startMetal = self->renderer->device.currentAllocatedSize;
        if (self->animated) self->caStart = self->animated.presentationLayer.transform.m42;
        self->loadStart = cpuLoad();
        self->wakeStart = atomic_load(&self->wakeCount);
        self->usageStart = processUsage();
        self->cpuStart = cpuTime();
        self->startTime = now();
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, self->config.duration * NSEC_PER_SEC), clockQueue, ^{
            [self finish];
        });
    });
}
- (void)publish {
    unsigned gen = atomic_fetch_add(&docStarted, 1) + 1;
    Production *span = gen <= productionLimit ? &production[gen - 1] : NULL;
    if (span) span->began = now();
    if (config.stallMS) usleep((useconds_t)config.stallMS * 1000); // Deliberate fault in producer only.
    if (span) span->awake = now();
    if (atomic_load(&stopping)) return;
    for (unsigned i = 0; i < SCENES; ++i) {
        unsigned expected = 0;
        if (!atomic_compare_exchange_strong(&sceneRefs[i], &expected, 1)) continue;
        if (![renderer prepareScene:i generation:gen]) {
            // Reject a revision outside the shape contract before publishing.
            // The presenter keeps the most recent complete generation.
            atomic_fetch_sub_explicit(&sceneRefs[i], 1, memory_order_release);
            atomic_fetch_add(&docSkipped, 1);
            return;
        }
        if (span) span->prepared = now();
        generations[i] = gen;
        int old = atomic_exchange_explicit(&pending, (int)i, memory_order_acq_rel);
        if (old >= 0) atomic_fetch_sub(&sceneRefs[old], 1);
        atomic_fetch_add(&published, 1);
        if (span) atomic_store_explicit(&span->published, true, memory_order_release);
        [self resume];
        return;
    }
    atomic_fetch_add(&docSkipped, 1);
}
- (void)inputAt:(double)t offset:(double)p {
    uint64_t value = samplePacket(t - epoch, p);
    // The 3072 px document fits in 28 bits at Q16 precision. Publish
    // phase and position together, avoiding a race on finger re-contact.
    if (config.input == Wheel || config.input == Coast || config.input == Flick || config.input == Replay)
        value |= (uint64_t)(wheelFlags & 15u) << 28;
    if (config.record) gestureAppend(&gesture, now() - epoch, value);
    // One writer (the main thread). The latest sample is self-contained.
    // Extra history is read only by the resampling experiment.
    if (config.delayMS || config.leadMS) {
        unsigned i = atomic_load(&inputs);
        atomic_store(&motion[i % 8], value);
    }
    if (config.cadence) atomic_store(&prior, atomic_load(&packet));
    atomic_store(&packet, value);
    atomic_fetch_add(&inputs, 1);
    // Surface is owned by the main run loop. Use the unspent callback
    // only if this delivery leaves time to present. The next callback
    // supersedes it even if no new input arrives.
    if (sheet && held) {
        Frame *offer = held;
        held = NULL;
        if (canLatch(now(), offer->deadline) && value != lastDrawn) {
            ++lateSamples;
            offer->code = 0;
            [self presentSurface:heldImage trace:offer];
        }
        heldImage = nil;
    }
    if (config.driver == Demand)
        [self requestDrawable];
    else
        [self resume];
}
- (void)resume {
    // One edge per pause. Mutations before sleeping becomes true are caught
    // by the consumer's second read after it announces that it is asleep.
    if (!atomic_load(&sleeping) || !atomic_exchange(&sleeping, false)) return;
    CFRunLoopPerformBlock(loop, kCFRunLoopCommonModes, ^{
        if (!atomic_load(&self->stopping)) {
            self->wakes++;
            if (self->config.rest == Renew) {
                [self attachLink];
            } else if (self->config.rest == Detach) {
                [self->link addToRunLoop:NSRunLoop.currentRunLoop forMode:NSRunLoopCommonModes];
            } else {
                self->link.paused = NO;
                self->legacy.paused = NO;
            }
        }
    });
    CFRunLoopWakeUp(loop);
}
- (void)pauseIfClean {
    if (config.input == ClockMotion || config.input == Tape || config.driver == Demand) return;
    if (config.rest == Hold) return; // Fully subscribed negative control.
    if (config.rest == Detach) {
        [link removeFromRunLoop:NSRunLoop.currentRunLoop forMode:NSRunLoopCommonModes];
    } else if (config.rest == Renew) {
        [link invalidate];
        link = nil;
    } else {
        link.paused = YES;
        legacy.paused = YES;
    }
    ++pauses;
    atomic_store(&sleeping, true);
    if (atomic_load(&packet) != lastDrawn || atomic_load(&pending) >= 0) [self resume];
}
// Codes 0 submitted, 1 backpressure, 2 refused by budget, 3 drawable,
// 4 encoding, 5 clean, 6 command buffer. No wait on a slot or the GPU.
- (void)render:(CAMetalDisplayLinkUpdate *)update cad:(CADisplayLink *)cad at:(double)arrived {
    if (atomic_load(&stopping)) return;
    if (count >= capacity) {
        ++overflow;
        return;
    }
    if (sheet && held) {
        held = NULL;
        heldImage = nil;
    }
    unsigned index = count++;
    Frame *t = &frames[index];
    t->callback = arrived;
    t->target = update ? update.targetPresentationTimestamp : cad.targetTimestamp;
    // CADisplayLink doesn't provide a Metal present deadline.
    t->deadline = update ? update.targetTimestamp : 0;
    if (config.timing == Grid) {
        t->anchor = atomic_load_explicit(&gridAnchor, memory_order_relaxed);
        t->displayRequest = feedbackRequest(t->anchor, arrived, 1.0 / config.hz);
    }
    if (config.timing == Target) t->displayRequest = t->target;
    if (config.timing == Minimum) t->displayRequest = -1.0 / config.hz;
    if (config.lateUS && index % config.lateEvery == (unsigned)config.lateEvery - 1) {
        // Fault injection ONLY. Never used for pacing.
        usleep(config.lateUS);
    }
    if (index >= 6) measureHistory(&history, &frames[index - 6]);
    if (config.driver == Ticket) {
        // A new tick supersedes any older unfulfilled request. Never queue
        // more than one. An asynchronously available drawable can resume it.
        waitingTicket = NULL;
        if (!atomic_load(&offered)) {
            waitingTicket = t;
            t->code = 3;
            [self requestDrawable];
            return;
        }
    }
    if (!config.retireMS) {
        [self consume:t update:update];
        return;
    }
    uintptr_t ptr = atomic_exchange(&availableQueue, 0);
    if (!ptr) abort();
    // Keep the +1 in ptr throughout the synchronous encoding call.
    id q = (__bridge id)(void *)ptr;
    if (metal4) {
        if (@available(macOS 26.0, *)) ((MetalFour *)metal4)->commands = q;
    } else
        renderer->queue = q;
    [self consume:t update:update];
    if (metal4) {
        if (@available(macOS 26.0, *)) ((MetalFour *)metal4)->commands = nil;
    } else
        renderer->queue = nil;
    BOOL arm = t->commit && !atomic_exchange(&lastWork, t);
    atomic_store(&availableQueue, ptr);
    if (arm) [self armColdTimer:config.retireMS * .001];
}
- (unsigned)sampleOffset:(Frame *)t tailState:(TailState *)motionTail {
    uint64_t input = atomic_load_explicit(&packet, memory_order_acquire);
    if (config.cadence) {
        uint64_t choice =
            contactPacket(lastDrawn, atomic_load(&prior), input, now() - epoch, 1. / config.hz, PERIOD);
        deferredSamples += choice != input;
        input = choice;
    }
    t->packet = input;
    t->sampled = now();
    double y;
    if (config.input == ClockMotion) {
        y = wrapped((t->target - epoch) * config.speed);
    } else {
        t->input = epoch + (input >> 32) * 1e-6;
        t->content = t->input;
        y = ((uint32_t)input & 0x0fffffffu) / 65536.;
        t->eventFlags = (uint32_t)input >> 28;
        if (config.delayMS || config.leadMS) {
            // Anchor interpolation on the display grid, not callback jitter.
            // Only a fixed cadence CAMetalDisplayLink tape is eligible.
            unsigned n = atomic_load(&inputs);
            if (n >= 4) {
                MotionPoint samples[4];
                uint64_t item = 0;
                for (int j = 0; j < 4; ++j) {
                    item = atomic_load(&motion[(n - 4 + j) % 8]);
                    samples[j] = (MotionPoint){(item >> 32) * 1e-6, (uint32_t)item / 65536.};
                }
                // Fall back to the sampled packet on overlap. Never spin.
                if (atomic_load(&inputs) == n && input == item) {
                    double grid = fmin(t->sampled, t->deadline - 1.0 / config.hz);
                    MotionPoint result =
                        scroll_sample(samples[0], samples[1], samples[2], samples[3],
                                      grid - epoch - config.delayMS * 0.001, config.leadMS * 0.001, PERIOD);
                    y = wrapped(result.y);
                    t->content = epoch + result.at;
                }
            }
        }
    }
    if ((config.input == Coast || config.input == Wheel || config.input == Flick || config.input == Replay) &&
        y >= PERIOD)
        y -= PERIOD;
    t->sourceOffset = y;
    if (fractional(config.mode) && config.filter != Damped) {
        const bool driven = config.driver == Demand;
        // Elapsed-time coasts share the same step limit across both drivers.
        // The original worker control still uses one tick per drawable.
        TailFilter filter = driven && config.filter == Paced ? DrawablePaced : config.filter;
        y = tailPhaseStep(motionTail, filter, y, t->input, driven ? t->sampled : t->target, 1. / config.hz,
                          PERIOD, (t->eventFlags & 1u) != 0, (t->eventFlags & 4u) != 0);
        t->settling = motionTail->count > 0;
        if (motionTail == &tail) glideState.pending = t->settling;
    } else if (fractional(config.mode)) {
        y = glideStep(&glideState, y, t->input, t->target, 1. / config.hz, PERIOD, (t->eventFlags & 1u) != 0);
        t->settling = glideState.pending;
    }
    t->offset = (unsigned)llround(y) % PERIOD;
    t->visualOffset = fractional(config.mode) ? y : t->offset;
    return fractional(config.mode) ? glideUniform(y, PERIOD) : t->offset;
}
- (void)presentSurface:(id<CAMetalDrawable>)drawable trace:(Frame *)t {
    t->acquired = now();
    id<MTLTexture> tex = drawable.texture;
    if (!tex || tex.storageMode == MTLStorageModePrivate || tex.width != 1 ||
        tex.height != (NSUInteger)config.height) {
        t->code = 3;
        return;
    }
    t->decision = t->begin = now();
    uint32_t packed = [self sampleOffset:t tailState:&tail];
    unsigned first = packed & 65535, f = packed >> 16;
    [tex replaceRegion:MTLRegionMake2D(0, 0, 1, config.height)
           mipmapLevel:0
             withBytes:surfaceColumn(sheet, packed, config.height)
           bytesPerRow:4];
    [drawable addPresentedHandler:shownHandlers[t - frames]];
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    animated.transform = scrollTransform(first + f / 65536., scale);
    t->encoded = now();
    t->present = now();
    [drawable present];
    t->presentedCallEnd = now();
    atomic_store(&t->called, true);
    t->commit = now();
    [CATransaction commit];
    t->returned = now();
    if (t->packet != lastDrawn) retriesForPacket = 0;
    lastDrawn = t->packet;
    lastSubmitted = t;
}
- (void)consume:(Frame *)t update:(CAMetalDisplayLinkUpdate *)update {
    unsigned index = (unsigned)(t - frames);
    double arrived = t->callback;
    if (config.rest != Redraw && config.driver != Demand && config.input != ClockMotion &&
        config.input != Tape && !glideState.pending && atomic_load(&packet) == lastDrawn &&
        atomic_load(&pending) < 0) {
        if (config.cadence && contactActive(lastDrawn, arrived - epoch, 1. / config.hz)) {
            if (sheet && update && canLatch(arrived, t->deadline)) {
                held = t;
                heldImage = update.drawable;
            }
            t->code = 5;
            return;
        }
        // Stay subscribed until the final drawable has feedback. No redundant
        // Metal work while it is outstanding. Retry only an unshown update.
        if (!lastSubmitted || !atomic_load_explicit(&lastSubmitted->shown, memory_order_acquire)) {
            t->code = 5;
            if (lastSubmitted && arrived - lastSubmitted->callback > 0.15) {
                ++failedLast;
                [self pauseIfClean];
            }
            return;
        }
        if (lastSubmitted->actual > 0 || retriesForPacket >= [self retryLimit]) {
            if (lastSubmitted->actual <= 0) ++failedLast;
            t->code = 5;
            [self pauseIfClean];
            return;
        }
        ++retriesForPacket;
        ++retries;
    }
    if (sheet) {
        [self presentSurface:update.drawable trace:t];
        return;
    }
    int found = -1;
    for (unsigned j = 0; j < SLOTS; ++j) {
        unsigned i = (nextSlot + j) % SLOTS;
        if (atomic_load_explicit(&slots[i].state, memory_order_acquire) != Available)
            ++t->busy;
        else if (found == -1)
            found = (int)i;
    }
    if (found < 0 || t->busy >= (unsigned)config.cap) {
        // Rejecting a demand request must not leave the acquisition worker
        // permanently armed. The next sparse input can schedule a fresh draw.
        if (config.driver == Demand) {
            uintptr_t old = atomic_exchange(&offered, 0);
            if (old) CFRelease((CFTypeRef)old);
            atomic_store(&requested, false);
        }
        t->code = 1;
        return;
    }
    t->slot = (unsigned)found;
    Slot *s = &slots[found];
    id<CAMetalDrawable> drawable;
    if (config.driver == Demand || config.driver == Ahead || config.driver == Ticket) {
        uintptr_t addr = atomic_exchange(&offered, 0);
        drawable = (__bridge_transfer id<CAMetalDrawable>)(void *)addr;
        if (drawable || config.driver == Demand) {
            t->fetch = fetchBegan;
            t->ready = fetchEnded;
            atomic_store(&requested, false);
        }
        if (config.driver == Ahead || config.driver == Ticket) [self requestDrawable];
    } else {
        drawable = update ? update.drawable : [layer nextDrawable];
    }
    t->acquired = now();
    if (!drawable || drawable.texture.width != (unsigned)config.width ||
        drawable.texture.height != (unsigned)config.height) {
        t->code = 3;
        return;
    }
    BOOL ready = atomic_load_explicit(&pending, memory_order_acquire) >= 0;
    ScrollCost hot = predict(&history);
    t->cpuFit = hot.cpu;
    t->totalFit = hot.total;
    t->decision = now();
    ScrollBudget b = {t->deadline - t->decision, t->target - t->decision, 0.000075, 0.000150};
    // A ready generation swaps one immutable buffer binding. No upload here.
    unsigned plan = scroll_admit(b, hot, hot, true, ready);
    if (!config.admission || !update) plan = ready ? 2 : 1;
    if (plan == 0) {
        t->code = 2;
        return;
    }
    if (plan == 2) {
        int next = atomic_exchange_explicit(&pending, -1, memory_order_acq_rel);
        if (next >= 0) {
            atomic_fetch_sub(&sceneRefs[activeScene], 1);
            activeScene = (unsigned)next;
            ++promotions;
        }
    }
    t->scene = activeScene;
    t->generation = generations[activeScene];
    id<MTLCommandBuffer> cmd = [renderer->queue commandBuffer];
    t->begin = now();
    if (!cmd && !metal4) {
        t->code = 6;
        return;
    }
    // The finish is paced by submissions. If creating the encoder fails,
    // the next opportunity must start at the last committed position.
    TailState candidate;
    TailState *trial = &tail;
    if (config.filter == ShortFinish || config.filter == Taper) {
        candidate = tail;
        trial = &candidate;
    }
    unsigned drawOffset = [self sampleOffset:t tailState:trial];
    uint64_t input = t->packet;
    if (metal4) {
        if (@available(macOS 26.0, *)) {
            MetalFour *backend = metal4;
            if (![backend encode:drawable.texture offset:drawOffset scene:t->scene slot:t->slot]) {
                t->code = 4;
                return;
            }
            t->encoded = now();
            s->sample = t;
            atomic_fetch_add_explicit(&sceneRefs[t->scene], 1, memory_order_relaxed);
            atomic_store_explicit(&s->state, 0, memory_order_release);
            if (!config.lean) [drawable addPresentedHandler:shownHandlers[index]];
            [backend submit:drawable trace:t];
            atomic_fetch_or_explicit(&s->state, ScheduledBit, memory_order_release);
        }
    } else {
        if (stages) [stages record:renderer->passes[t->slot] index:index];
        if (![renderer encode:cmd
                         into:drawable.texture
                       offset:drawOffset
                        scene:t->scene
                   generation:t->generation
                         slot:t->slot
                         mode:config.mode]) {
            t->code = 4;
            return;
        }
        t->encoded = now();
        s->sample = t;
        atomic_fetch_add_explicit(&sceneRefs[t->scene], 1, memory_order_relaxed);
        atomic_store_explicit(&s->state, (config.lean || config.helper) ? ScheduledBit : 0,
                              memory_order_release);
        [cmd addCompletedHandler:s->completed];
        if (!config.lean) [drawable addPresentedHandler:shownHandlers[index]];
        if (config.lean || config.helper) {
            [cmd presentDrawable:drawable];
        } else {
            s->drawable = drawable;
            // commit enqueues the work. Present only after Metal schedules its
            // writes, without blocking for scheduling on the display-link thread.
            [cmd addScheduledHandler:s->scheduled];
        }
        t->commit = now();
        [cmd commit];
        t->returned = now();
    }
    if (trial != &tail) {
        tail = *trial;
        glideState.pending = t->settling;
    }
    if (input != lastDrawn || (lastSubmitted && lastSubmitted->generation != t->generation))
        retriesForPacket = 0;
    lastDrawn = input;
    lastSubmitted = t;
    // Keep all resource versions. Reuse a free allocator before
    // touching a fresh one when submissions are sufficiently spaced.
    nextSlot = config.reuseFirst ? 0 : (found + 1) % SLOTS;
    // Sampling the older of a pair must not strand the newest packet
    // if both arrived while a single drawable was being acquired.
    if (config.driver == Demand &&
        (glideState.pending || (config.cadence && atomic_load(&packet) != lastDrawn)))
        [self requestDrawable];
    if (config.earlyPause) [self pauseIfClean];
}
- (void)metalDisplayLink:(CAMetalDisplayLink *)sender needsUpdate:(CAMetalDisplayLinkUpdate *)update {
    double arrived = now();
    @autoreleasepool {
        [self render:update cad:nil at:arrived];
    }
}
- (void)tick:(CADisplayLink *)cad {
    double arrived = now();
    @autoreleasepool {
        [self render:nil cad:cad at:arrived];
    }
}
- (void)finish {
    endTime = now();
    cpuEnd = cpuTime();
    usageEnd = processUsage();
    if (animated) caEnd = animated.presentationLayer.transform.m42;
    wakeEnd = atomic_load(&wakeCount);
    loadEnd = cpuLoad();
    mainEnd = currentThreadCPU(mainThread);
    presenterEnd = currentThreadCPU(presenterThread);
    endMemory = memoryUsage();
    endMetal = renderer->device.currentAllocatedSize;
    isVisible = atomic_load(&latestVisibility);
    atomic_store(&stopping, true);
    if (coldTimer) dispatch_source_cancel(coldTimer);
    if (documentSource) dispatch_source_cancel(documentSource);
    if (tapeSource) dispatch_source_cancel(tapeSource);
    if (config.submitOnWorker) {
        // Drain the serial encoder before accessing its trace on main.
        // A pending acquisition may time out. It sees stopping and exits.
        dispatch_async(acquisition, ^{
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 350000000), dispatch_get_main_queue(), ^{
                [self report];
            });
        });
        return;
    }
    CFRunLoopPerformBlock(loop, kCFRunLoopCommonModes, ^{
        // Keep the link subscribed while the last presentation drains.
        // The stopping flag prevents any new submissions during this time.
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 150000000), dispatch_get_main_queue(), ^{
            CFRunLoopPerformBlock(self->loop, kCFRunLoopCommonModes, ^{
                [self->link invalidate];
                [self->legacy invalidate];
                dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 200000000), dispatch_get_main_queue(), ^{
                    [self report];
                });
                if (dedicated(self->config.driver)) CFRunLoopStop(self->loop);
            });
            CFRunLoopWakeUp(self->loop);
        });
    });
    CFRunLoopWakeUp(loop);
}
- (void)report {
    if (stages) [stages resolve:count];
    isVisible = isVisible && (window.occlusionState & NSWindowOcclusionStateVisible) != 0;
    [window orderOut:nil];
    if (config.fields && !saveWheelFields(&wheelFields, config.fields)) {
        fprintf(stderr, "Cannot write input fields or the fixed recording buffer is full.\n");
        exit(2);
    }
    free(wheelFields.samples);
    if (config.record && !gestureSave(&gesture, config.record)) {
        fprintf(stderr, "Cannot write the motion file or the recording exceeded its fixed capacity.\n");
        exit(2);
    }
    if (config.motion && gesture.cursor != gesture.count) {
        fprintf(stderr, "Replay ended before the last packet.\n");
        exit(2);
    }
    free(gesture.events);
    FILE *file = config.csv ? fopen(config.csv, "w") : NULL;
    if (config.csv && !file) {
        perror(config.csv);
        exit(2);
    }
    if (file)
        fprintf(file,
                "i,measured,callback,deadline,target,acquired,decision,sampled,input,begin,encoded,commit,"
                "returned,present,present_end,gpu_start,gpu_end,actual,feedback,cpu_fit,total_fit,offset,"
                "generation,scene,slot,busy,code,status,called,completed,shown,fetch,ready,content,visual_"
                "offset,source_offset,event_flags,settling%s%s\n",
                config.timing == Grid ? ",anchor,request" : "",
                stages ? ",vertex_begin,vertex_end,fragment_begin,fragment_end" : "");
    unsigned measured = 0, submitted = 0, shown = 0, zero = 0, unknown = 0, errors = 0;
    for (unsigned i = 0; i < count; ++i) {
        Frame *t = &frames[i];
        BOOL timed = t->callback >= startTime && t->callback < endTime;
        BOOL called = atomic_load_explicit(&t->called, memory_order_acquire);
        BOOL done = atomic_load_explicit(&t->completed, memory_order_acquire);
        BOOL seen = atomic_load_explicit(&t->shown, memory_order_acquire);
        if (timed) {
            ++measured;
            if (t->commit) {
                ++submitted;
                if (config.driver == Surface ? !called
                                             : (!done || t->status != MTLCommandBufferStatusCompleted))
                    ++errors;
                if (!seen)
                    ++unknown;
                else if (t->actual > 0)
                    ++shown;
                else
                    ++zero;
            }
        }
        if (file)
            fprintf(file,
                    "%u,%d,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%."
                    "9f,%.9f,%.9f,%u,%u,%u,%u,%u,%u,%u,%d,%d,%d,%.9f,%.9f,%.9f",
                    i, timed, t->callback, t->deadline, t->target, t->acquired, t->decision, t->sampled,
                    t->input, t->begin, t->encoded, t->commit, t->returned, called ? t->present : 0,
                    called ? t->presentedCallEnd : 0, done ? t->gpuStart : 0, done ? t->gpuEnd : 0,
                    seen ? t->actual : 0, seen ? t->feedback : 0, t->cpuFit, t->totalFit, t->offset,
                    t->generation, t->scene, t->slot, t->busy, t->code, done ? t->status : 0, called, done,
                    seen, t->fetch, t->ready, t->content);
        if (file) {
            fprintf(file, ",%.9f,%.9f,%u,%u", t->visualOffset, t->sourceOffset, t->eventFlags, t->settling);
            if (config.timing == Grid) fprintf(file, ",%.9f,%.9f", t->anchor, t->displayRequest);
            if (stages) [stages write:file index:i];
            fputc('\n', file);
        }
    }
    if (file && fclose(file)) exit(2);
    printf("{\"screen\":%d,\"thermal_state\":%ld,\"ca_image_bytes\":%llu,\"ca_start\":%.4f,\"ca_end\":%.4f,",
           config.display, (long)NSProcessInfo.processInfo.thermalState,
           sheet      ? (unsigned long long)sheet->bytes
           : animated ? (unsigned long long)config.width * PERIOD * 4
                      : 0,
           caStart, caEnd);
    if (sheet)
        printf("\"edge_width\":1,\"cache_gpu_us\":%.3f,\"cache_extra_bytes\":%zu,", sheet->gpuSeconds * 1e6,
               sizeof(*sheet));
    if (config.cadence) printf("\"deferred_samples\":%u,\"late_samples\":%u,", deferredSamples, lateSamples);
    if (production) {
        printf("\"producer_times\":[");
        unsigned n = MIN(atomic_load(&docStarted), productionLimit);
        bool comma = false;
        for (unsigned i = 0; i < n; ++i) {
            Production *span = &production[i];
            if (!atomic_load_explicit(&span->published, memory_order_acquire)) continue;
            printf("%s[%u,%.9f,%.9f,%.9f]", comma ? "," : "", i + 1, span->began, span->awake, span->prepared);
            comma = true;
        }
        printf("],");
    }
    reportUsage(usageStart, usageEnd);
    reportMemory("start", startMemory);
    reportMemory("end", endMemory);
    printf("\"paint_template_bytes\":%lu,\"recolors\":%u,", (unsigned long)renderer->paintStorage.length,
           atomic_load(&renderer->recolors));
    if (mainEnd != UINT64_MAX && mainEnd >= mainStart) printf("\"main_cpu_us\":%llu,", mainEnd - mainStart);
    if (presenterEnd != UINT64_MAX && presenterEnd >= presenterStart)
        printf("\"presenter_cpu_us\":%llu,", presenterEnd - presenterStart);
    if (metal4) {
        if (@available(macOS 26.0, *)) {
            MetalFour *backend = metal4;
            printf("\"allocator_bytes\":[");
            for (unsigned i = 0; i < SLOTS; i++)
                printf("%s%llu", i ? "," : "", [backend->allocators[i] allocatedSize]);
            printf("],");
        }
    }
    if (config.retireMS)
        printf("\"retirements\":%u,\"retire_failed\":%u,", atomic_load(&retirements),
               atomic_load(&retireFailed));
    if (stages)
        printf("\"gpu_tick_us\":%.14g,\"cpu_ticks_per_second\":%.14g,", stages.microsecondsPerTick,
               stages.cpuNanosecondsPerSecond);
    printf("\"occlusions\":%u,", atomic_load(&occlusions));
    printf("\"machine_busy_pct\":%.2f,\"loop_wakes\":%u,\"retries\":%u,\"last_failed\":%u,",
           usedCPU(loadStart, loadEnd), wakeEnd - wakeStart, retries, failedLast);
    printf("\"width\":%d,\"height\":%d,\"max_hz\":%d,\"hz\":%d,\"scale\":%.1f,\"epoch\":%.9f,\"start\":%.9f,"
           "\"end\":%.9f,"
           "\"cpu_pct\":%.5f,\"phys_start\":%llu,\"phys_end\":%llu,\"metal_start\":%llu,\"metal_end\":%llu,"
           "\"content_resources\":%lu,"
           "\"visible_start\":%d,\"visible_end\":%d,\"callbacks_total\":%u,\"overflow\":%u,\"callbacks\":%u,"
           "\"submitted\":%u,"
           "\"positive\":%u,\"zero\":%u,\"unknown\":%u,\"errors\":%u,\"published\":%u,\"promotions\":%u,"
           "\"producer_skips\":%u,"
           "\"inputs\":%u,\"pauses\":%u,\"wakes\":%u,\"caught_up\":%d,\"last_gpu_us\":%.1f,\"last_queue_us\":%."
           "1f}\n",
           config.width, config.height, screenHz, config.hz, scale, epoch, startTime, endTime,
           100 * (cpuEnd - cpuStart) / (endTime - startTime), startMemory.footprint, endMemory.footprint,
           startMetal, endMetal, (unsigned long)renderer->resourceBytes, wasVisible, isVisible, count, overflow,
           measured, submitted, shown, zero, unknown, errors, atomic_load(&published), promotions,
           atomic_load(&docSkipped), atomic_load(&inputs), pauses, wakes, atomic_load(&packet) == lastDrawn,
           1e6 * history.tail[3], 1e6 * history.tail[2]);
    fflush(stdout);
    exit(((!count && config.driver != CoreAnimation) || overflow || errors || !wasVisible || !isVisible ||
          atomic_load(&occlusions) ||
          ((!animated || sheet) && (config.input == ClockMotion || config.input == Tape) && !submitted) ||
          (sheet && !lastSubmitted))
             ? 3
             : 0);
}
@end
static void usage(int code) {
    fprintf(
        stderr,
        "Dream scroll lab, fixed window on the primary display\n"
        "  --verify [--png FILE]  |  --csv FILE [options]\n"
        "  --mode "
        "retained|packed|trimmed|glide|glide-trim|glide-linear|glide-compact|glide-spans|glide-batches|glide-"
        "empty|glide-"
        "cache|glide-compute|glide-lookup|glide-map|glide-pair|rebuild|"
        "baked|clear  --driver "
        "split|main|legacy|ahead|ticket|demand|ca|layer|surface\n"
        "  --wheel-fields FILE (local wheel view only, no replay)\n"
        "  --record-motion FILE (wheel or flick) | --replay-motion FILE (replay)\n"
        "  --rest pause|hold|detach|renew|redraw (sparse split-link diagnostics)\n"
        "  --filter damped|four|seven|adaptive|paced|settle|extend|finish|taper (glide mode)\n"
        "  --cadence (bounded contact history on split, automatic on surface)\n"
        "  --confirm-first (up to 12 retries of the initial unchanged image)\n"
        "  --reuse-first (Metal 4 static scene, prefer the first free slot)\n"
        "  --submit-on-worker (120 Hz demand only, encode after acquisition on the same queue)\n"
        "  --retire-ms N (replace the queue after confirmed idle, 100 to 60000 ms)\n"
        "  --document none|main|worker --stall MS --doc-hz N\n"
        "  --input clock|tape|static|pulse|wheel|coast|flick|replay --tape-hz N --speed PX/S\n"
        "  --delay-ms N --lead-ms N (fixed-rate CAMetalDisplayLink tape input)\n"
        "  --present asap|target|minimum|grid (grid only on 120 Hz paced demand) --cards --wave (tape, "
        "reversal and stop)\n"
        "  --retry-final (demand only, fractional at 120 Hz) --helper (Metal 3 present helper)\n"
        "  --early-pause (negative control for static or pulse input)\n"
        "  --screen N --left --width PX --height PX --hz N --latency 1|2 --cap 1|2 --drawables 2|3\n"
        "  --seconds N --warmup N --guard --metal4 --lean --counters --late-us N --late-every N\n");
    exit(code);
}
static double number(const char *s) {
    char *end = NULL;
    double n = strtod(s, &end);
    if (!end || end == s || *end || !isfinite(n) || fabs(n) > 1e7) usage(2);
    return n;
}
static Settings options(int argc, const char **argv) {
    Settings c = {.width = 1440,
                  .height = 900,
                  .hz = 120,
                  .latency = 1,
                  .cap = 2,
                  .drawableCount = 3,
                  .duration = 5,
                  .warmup = 1,
                  .speed = 6000,
                  .documentHz = 8,
                  .tapeHz = 240,
                  .lateEvery = 30};
    for (int i = 1; i < argc; ++i) {
        const char *a = argv[i];
        if (!strcmp(a, "--help")) usage(0);
        if (!strcmp(a, "--cadence")) {
            c.cadence = YES;
            continue;
        }
        if (!strcmp(a, "--confirm-first")) {
            c.confirmFirst = YES;
            continue;
        }
        if (!strcmp(a, "--reuse-first")) {
            c.reuseFirst = YES;
            continue;
        }
        if (!strcmp(a, "--submit-on-worker")) {
            c.submitOnWorker = YES;
            continue;
        }
        if (!strcmp(a, "--retry-final")) {
            c.retryFinal = YES;
            continue;
        }
        if (!strcmp(a, "--helper")) {
            c.helper = YES;
            continue;
        }
        if (!strcmp(a, "--left")) {
            c.left = YES;
            continue;
        }
        if (!strcmp(a, "--cards")) {
            c.cards = YES;
            continue;
        }
        if (!strcmp(a, "--wave")) {
            c.wave = YES;
            continue;
        }
        if (!strcmp(a, "--counters")) {
            c.counters = YES;
            continue;
        }
        if (!strcmp(a, "--metal4")) {
            c.four = YES;
            continue;
        }
        if (!strcmp(a, "--verify")) {
            c.verify = YES;
            continue;
        }
        if (!strcmp(a, "--guard")) {
            c.admission = YES;
            continue;
        }
        if (!strcmp(a, "--early-pause")) {
            c.earlyPause = YES;
            continue;
        }
        if (!strcmp(a, "--lean")) {
            c.lean = YES;
            continue;
        }
        if (++i >= argc) usage(2);
        const char *s = argv[i];
        // clang-format off
#define OPT(name, member) if (!strcmp(a, "--" name)) { c.member = number(s); continue; }
#define INT(name, member) if (!strcmp(a, "--" name)) { double v=number(s); if (trunc(v)!=v) usage(2); c.member=(int)v; continue; }
        INT("screen", display)
        INT("width", width)
        INT("height", height)
        INT("hz", hz)
        INT("latency", latency)
        OPT("seconds", duration)
        OPT("warmup", warmup)
        INT("cap", cap)
        INT("drawables", drawableCount)
        INT("stall", stallMS)
        INT("retire-ms", retireMS)
        INT("doc-hz", documentHz)
        INT("tape-hz", tapeHz)
        OPT("speed", speed)
        OPT("delay-ms", delayMS)
        OPT("lead-ms", leadMS)
        INT("late-us", lateUS)
        INT("late-every", lateEvery)
#undef OPT
#undef INT
#define PICK(name, member, value, id) if (!strcmp(a, "--" name) && !strcmp(s, value)) { c.member=id; continue; }
        PICK("present", timing, "asap", Immediate)
        PICK("present", timing, "target", Target)
        PICK("present", timing, "minimum", Minimum)
        PICK("present", timing, "grid", Grid)
        PICK("rest", rest, "pause", Pause)
        PICK("rest", rest, "hold", Hold)
        PICK("rest", rest, "detach", Detach)
        PICK("rest", rest, "renew", Renew)
        PICK("rest", rest, "redraw", Redraw)
        PICK("filter", filter, "damped", Damped)
        PICK("filter", filter, "four", FourTap)
        PICK("filter", filter, "seven", SevenTap)
        PICK("filter", filter, "adaptive", Adaptive)
        PICK("filter", filter, "paced", Paced)
        PICK("filter", filter, "settle", Settle)
        PICK("filter", filter, "extend", Extended)
        PICK("filter", filter, "finish", ShortFinish)
        PICK("filter", filter, "taper", Taper)
        PICK("mode", mode, "retained", Retained)
        PICK("mode", mode, "packed", Packed)
        PICK("mode", mode, "trimmed", Trimmed)
        PICK("mode", mode, "glide", Glide)
        PICK("mode", mode, "glide-trim", GlideTrim)
        PICK("mode", mode, "glide-linear", GlideLinear)
        PICK("mode", mode, "glide-compact", GlideCompact)
        PICK("mode", mode, "glide-spans", GlideSpans)
        PICK("mode", mode, "glide-batches", GlideBatches)
        PICK("mode", mode, "glide-empty", GlideEmpty)
        PICK("mode", mode, "glide-cache", GlideCache)
        PICK("mode", mode, "glide-compute", GlideCompute)
        PICK("mode", mode, "glide-lookup", GlideLookup)
        PICK("mode", mode, "glide-map", GlideMap)
        PICK("mode", mode, "glide-pair", GlidePair)
        PICK("mode", mode, "rebuild", Rebuild)
        PICK("mode", mode, "baked", Baked)
        PICK("mode", mode, "clear", Clear)
        PICK("driver", driver, "ca", CoreAnimation)
        PICK("driver", driver, "layer", LayerMotion)
        PICK("driver", driver, "surface", Surface)
        PICK("driver", driver, "ticket", Ticket)
        PICK("driver", driver, "ahead", Ahead)
        PICK("driver", driver, "demand", Demand)
        PICK("driver", driver, "split", Split)
        PICK("driver", driver, "main", Main)
        PICK("driver", driver, "legacy", Legacy)
        PICK("document", document, "none", None)
        PICK("document", document, "main", OnMain)
        PICK("document", document, "worker", Worker)
        PICK("input", input, "clock", ClockMotion)
        PICK("input", input, "tape", Tape)
        PICK("input", input, "static", Static)
        PICK("input", input, "pulse", Pulse)
        PICK("input", input, "wheel", Wheel)
        PICK("input", input, "coast", Coast)
        PICK("input", input, "flick", Flick)
        PICK("input", input, "replay", Replay)
#undef PICK
        // clang-format on
        if (!strcmp(a, "--csv"))
            c.csv = s;
        else if (!strcmp(a, "--wheel-fields"))
            c.fields = s;
        else if (!strcmp(a, "--record-motion"))
            c.record = s;
        else if (!strcmp(a, "--replay-motion"))
            c.motion = s;
        else if (!strcmp(a, "--png"))
            c.png = s;
        else
            usage(2);
    }
    BOOL directWorker = c.driver == Demand && c.cadence && c.mode == GlideMap &&
                        (c.filter == Settle || c.filter == Extended) && c.timing == Immediate && c.hz == 120;
    BOOL coastDemand = directWorker || (c.driver == Demand && fractional(c.mode) && c.filter == Paced &&
                                        !c.helper && c.hz == 120);
    BOOL paced = c.filter == Paced || c.filter == Settle || c.filter == Extended || c.filter == ShortFinish ||
                 c.filter == Taper;
    BOOL layerControl =
        (c.driver == LayerMotion && c.input == Replay && c.mode == GlideLinear && c.filter == Paced) ||
        (c.driver == Surface && c.mode == GlideMap && paced);
    if (c.driver == Surface) c.cadence = YES;
    if (c.cadence && ((c.driver != Split && c.driver != Surface && !directWorker) || !fractional(c.mode) ||
                      !paced || c.verify || c.earlyPause || c.helper || c.lean || c.delayMS || c.leadMS))
        usage(2);
    if ((c.confirmFirst &&
         (c.lean || c.verify || c.earlyPause || c.rest != Pause || c.input == ClockMotion || c.input == Tape ||
          (c.driver != Split && c.driver != Surface && !(c.driver == Demand && c.retryFinal)))) ||
        (c.reuseFirst && (!c.four || c.document != None || c.verify || !fractional(c.mode))) ||
        (c.submitOnWorker && !coastDemand) ||
        (c.retireMS &&
         (c.retireMS < 100 || c.retireMS > 60000 || c.verify || c.lean || c.counters ||
          (c.driver != Split && c.driver != Demand) || (c.input == ClockMotion || c.input == Tape))) ||
        (colorCache(c.mode) && c.four) || ((colorCache(c.mode) || indexedScene(c.mode)) && c.counters) ||
        (c.rest != Pause && (c.driver != Split || c.input == ClockMotion || c.input == Tape)) ||
        (c.fields && (c.input != Wheel || c.record || c.motion || !c.csv || !strcmp(c.csv, c.fields) ||
                      c.verify || !fractional(c.mode) || c.delayMS || c.leadMS)) ||
        (c.record && (c.input != Wheel && c.input != Flick)) || ((c.motion != NULL) != (c.input == Replay)) ||
        ((c.record || c.motion) && (c.verify || (c.driver != Split && !coastDemand && !layerControl) ||
                                    !c.csv || !strcmp(c.csv, c.record ? c.record : c.motion))) ||
        ((c.filter == ShortFinish || c.filter == Taper) && c.driver != Split) ||
        (c.filter != Damped && !fractional(c.mode)) ||
        (fractional(c.mode) && ((c.driver != Split && !coastDemand && !layerControl) ||
                                (c.input != Wheel && c.input != Coast && c.input != Flick &&
                                 c.input != Replay && c.input != Static && c.input != ClockMotion) ||
                                c.verify)) ||
        ((c.input == Coast || c.input == Flick || c.input == Replay) && c.driver != Split && !coastDemand &&
         !layerControl) ||
        ((c.mode == Packed || c.mode == Trimmed) && c.driver >= CoreAnimation) ||
        (c.timing == Grid && !coastDemand) ||
        (c.timing != Immediate && c.timing != Grid &&
         ((c.driver != Ahead && c.driver != Ticket && !(coastDemand && c.timing == Minimum)) || c.helper ||
          c.lean || c.verify)) ||
        (c.wave && c.input != Tape) || (c.retryFinal && c.driver != Demand) ||
        (c.driver == Surface &&
         (!layerControl || c.document != None || c.four || c.counters || c.helper || c.lean || c.earlyPause)) ||
        (c.driver == LayerMotion &&
         (c.document != None ||
          (!layerControl && ((c.input != Tape && c.input != ClockMotion) || c.mode != Retained)) ||
          c.speed <= 0 || c.four || c.counters || c.helper || c.lean || c.lateUS)) ||
        (c.helper && (c.four || c.lean || c.admission || c.driver == CoreAnimation || c.verify)) ||
        (c.counters && (c.four || !c.csv || c.verify || c.driver == CoreAnimation)) ||
        (c.driver == CoreAnimation &&
         (c.document != None || c.input != ClockMotion || c.mode != Retained || c.speed <= 0 || c.four)) ||
        (c.driver == Demand &&
         (c.document != None || c.input == ClockMotion || c.lean || (c.input == Tape && c.retryFinal))) ||
        (c.delayMS < 0 || c.delayMS > 40 || c.leadMS < 0 || c.leadMS > 4) ||
        ((c.delayMS || c.leadMS) && (c.driver >= Legacy || c.input != Tape)) ||
        (c.earlyPause && (c.driver == Demand || (c.input != Pulse && c.input != Static))) ||
        ((c.driver == Ahead || c.driver == Ticket) && c.input != Tape && c.input != ClockMotion) ||
        (c.four && c.mode != Retained && c.mode != Packed && c.mode != Trimmed && !fractional(c.mode)) ||
        c.width < 800 || c.width > 8192 || c.height < 1 || c.height > PERIOD || c.hz < 30 || c.hz > 240 ||
        c.latency < 1 || c.latency > 2 || c.cap < 1 || c.cap > 2 || c.duration < 0.25 || c.duration > 600 ||
        c.warmup < 0 || c.warmup > 30 || c.drawableCount < 2 || c.drawableCount > 3 || c.stallMS < 0 ||
        c.stallMS > 100 || c.tapeHz < 10 || c.tapeHz > 1000 || c.documentHz < 1 || c.documentHz > 60 ||
        c.lateUS < 0 || c.lateUS > 50000 || c.lateEvery < 1 ||
        (c.document != None && c.mode != Retained && c.mode != Packed && c.mode != Trimmed &&
         c.mode != GlideLinear && c.mode != GlideCompact && c.mode != GlideSpans &&
         !(c.mode == GlideMap && !c.cards && c.driver == Split)) ||
        (c.lean && c.input != ClockMotion && c.input != Tape) || (c.png && !c.verify) ||
        (c.admission && (c.lean || c.driver >= Legacy)))
        usage(2);
    return c;
}
#ifdef TILE_KERNEL
#import "Shapes.h"
// The alternate build only supports the immutable full-viewport workload.
char compactMode = 'D';
Shape tile = {32, 8};
#endif
static Lab *app;
int main(int argc, const char **argv) {
    @autoreleasepool {
        Settings cfg = options(argc, argv);
#ifdef TILE_KERNEL
        if (!cfg.four || cfg.mode != GlideMap || cfg.document != None || cfg.driver != Split || !cfg.cadence ||
            !cfg.reuseFirst || !cfg.confirmFirst || cfg.verify ||
            (cfg.filter != Extended && cfg.filter != Taper))
            usage(2);
#endif
        if (cfg.verify) {
            Renderer *r = [[Renderer alloc] initWithWidth:cfg.width
                                                   height:cfg.height
                                                     mode:Retained
                                                   scenes:1
                                                   verify:YES
                                                    cards:cfg.cards];
            return [r verify:cfg.png ? [NSString stringWithUTF8String:cfg.png] : nil];
        }
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        app = [Lab new];
        app->config = cfg;
        dispatch_async(dispatch_get_main_queue(), ^{
            [app start];
        });
        [NSApp run];
    }
    return 0;
}
