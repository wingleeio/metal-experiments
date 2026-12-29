#pragma once
#include <libproc.h>
#include <mach/mach_time.h>
#include <pthread/qos.h>
#include <sys/resource.h>
#include <sys/event.h>
#include <errno.h>
#include <stdio.h>

static double cpu(void) {
    struct rusage r = {0};
    assert(!getrusage(RUSAGE_SELF, &r));
    return r.ru_utime.tv_sec + r.ru_stime.tv_sec + 1.e-6 * (r.ru_utime.tv_usec + r.ru_stime.tv_usec);
}
static struct rusage_info_v6 account(void) {
    struct rusage_info_v6 u;
    assert(!proc_pid_rusage(getpid(), RUSAGE_INFO_V6, (rusage_info_t *)&u));
    return u;
}
static void recordedTime(int queueFD, uint64_t when) {
    if (mach_absolute_time() >= when) return;
    struct kevent item, fired;
    EV_SET(&item, 1, EVFILT_TIMER, EV_ADD | EV_ONESHOT, NOTE_ABSOLUTE | NOTE_MACHTIME | NOTE_CRITICAL,
           (intptr_t)when, NULL);
    struct timespec limit = {5, 0};
    int success;
    do {
        success = kevent(queueFD, &item, 1, &fired, 1, &limit);
    } while (success < 0 && errno == EINTR);
    assert(success == 1 && fired.ident == 1 && !(fired.flags & EV_ERROR));
}
