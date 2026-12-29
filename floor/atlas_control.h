// Included only in the generated copy used by atlas.sh.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void compareAtlas(void *pixels, size_t width, size_t height) {
    enum { Bytes = 256 * 192 };
    static uint8_t local[Bytes], reference[Bytes];
    static int initialized;
    const char *action = getenv("ATLAS_ACTION"), *path = getenv("ATLAS_FILE");
    if (!pixels || width != 256 || height != 192 || !action || !path) abort();
    const int apply = !strcmp(action, "apply");
    if (!initialized) {
        memcpy(local, pixels, Bytes);
        FILE *f = fopen(path, apply ? "rb" : "wbx");
        if (!f) {
            perror("atlas control");
            exit(2);
        }
        if (apply) {
            if (fread(reference, 1, Bytes, f) != Bytes || fgetc(f) != EOF || ferror(f)) {
                fprintf(stderr, "Expected one 256 by 192 coverage file\n");
                exit(2);
            }
        } else if (fwrite(local, 1, Bytes, f) != Bytes) {
            perror("capture");
            exit(2);
        }
        if (fclose(f)) {
            perror("coverage file");
            exit(2);
        }
        initialized = 1;
    } else if (memcmp(pixels, local, Bytes)) {
        fprintf(stderr, "The source atlas changed within one run\n");
        exit(1);
    }
    if (apply) memcpy(pixels, reference, Bytes);
}
