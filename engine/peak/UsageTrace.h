#pragma once
#import "DMOnePaint.h"

unsigned workerLimit;
static char version;
static struct {
    const char *name;
    MemoryUsage mem;
    uint64_t peak, allocated;
    double wall, cpu;
} states[24];
static unsigned sampleCount;
static double wallZero, cpuZero;
static void dmTraceStage(const char *stage) {
    if (validation) return;
    unsigned i = sampleCount++;
    assert(i < 24);
    states[i].name = stage;
    states[i].wall = CACurrentMediaTime() - wallZero;
    states[i].cpu = cpu() - cpuZero;
    states[i].mem = memoryUsage();
    states[i].peak = account().ri_lifetime_max_phys_footprint;
    states[i].allocated = device.currentAllocatedSize;
}
static void dumpSamples(void) {
    printf("method,stage,cpu_ms,wall_ms,gpu_ms,footprint,peak,graphics,metal,resident,anon\n");
    for (unsigned i = 0; i < sampleCount; i++) {
        MemoryUsage m = states[i].mem;
        printf("%c,%s,%.6f,%.6f,%.6f,%llu,%llu,%lld,%llu,%llu,%llu\n", version, states[i].name,
               states[i].cpu * 1e3, states[i].wall * 1e3, totalPaint * 1e3, m.footprint, states[i].peak,
               m.graphics, states[i].allocated, m.resident, m.anon);
    }
}
