// Record display geometry and refresh information without capturing any content.
#import <AppKit/AppKit.h>
#import <Metal/Metal.h>
#include <stdio.h>

int main(void) {
    @autoreleasepool {
        for (NSScreen *screen in NSScreen.screens) {
            CGDirectDisplayID display = [screen.deviceDescription[@"NSScreenNumber"] unsignedIntValue];
            CGDisplayModeRef mode = CGDisplayCopyDisplayMode(display);
            double hz = mode ? CGDisplayModeGetRefreshRate(mode) : 0;
            printf("%s scale %.1f maxHz %ld minInterval %.4f maxInterval %.4f modeHz %g asleep %d "
                   "size pts %g x %g\n",
                   screen.localizedName.UTF8String, screen.backingScaleFactor,
                   (long)screen.maximumFramesPerSecond, screen.minimumRefreshInterval,
                   screen.maximumRefreshInterval, hz, CGDisplayIsAsleep(display), screen.frame.size.width,
                   screen.frame.size.height);
            if (mode) CGDisplayModeRelease(mode);
        }
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (!device) {
            fputs("Metal device unavailable\n", stderr);
            return 1;
        }
        printf("Metal %s\n", device.name.UTF8String);
        BOOL modern = NO;
        if (@available(macOS 26.0, *)) modern = [device supportsFamily:MTLGPUFamilyMetal4];
        printf("Renderer Metal4 %d\n", modern);
    }
    return 0;
}
