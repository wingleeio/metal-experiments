#pragma once
#include <mach/mach.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>

// Only sample at measurement boundaries. Never enumerate other applications
// or take a task lock from the display callback.
typedef struct {
    uint64_t footprint, resident, anon, compressed;
    int64_t graphics, graphicsCompressed;
} MemoryUsage;

static inline MemoryUsage memoryUsage(void) {
    task_vm_info_data_t v = {0};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&v, &count) != KERN_SUCCESS ||
        count < TASK_VM_INFO_REV1_COUNT)
        return (MemoryUsage){0};
    return (MemoryUsage){v.phys_footprint,
                         v.resident_size,
                         v.internal,
                         v.compressed,
                         v.ledger_tag_graphics_footprint,
                         v.ledger_tag_graphics_footprint_compressed};
}

static inline void reportMemory(const char *suffix, MemoryUsage m) {
    printf("\"resident_%s\":%llu,\"anonymous_%s\":%llu,\"compressed_%s\":%llu,"
           "\"graphics_%s\":%lld,\"graphics_compressed_%s\":%lld,",
           suffix, m.resident, suffix, m.anon, suffix, m.compressed, suffix, m.graphics, suffix,
           m.graphicsCompressed);
}

static inline uint64_t currentThreadCPU(thread_t thread) {
    thread_basic_info_data_t record;
    mach_msg_type_number_t count = THREAD_BASIC_INFO_COUNT;
    if (!thread || thread_info(thread, THREAD_BASIC_INFO, (thread_info_t)&record, &count) != KERN_SUCCESS)
        return UINT64_MAX;
    return ((uint64_t)record.user_time.seconds + (uint64_t)record.system_time.seconds) * 1000000 +
           record.user_time.microseconds + record.system_time.microseconds;
}
