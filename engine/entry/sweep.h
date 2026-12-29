#pragma once
#include <stdint.h>
enum { MaxEvents = 2048, MaxDates = 2200, One = 65536, Span = 3072 * One };
typedef struct {
    int delivery, source, q, flags;
} Input;
typedef void Play(const Input *, int, int, int, int *);
Play original_run;
Play revised_run;
