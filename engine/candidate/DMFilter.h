#pragma once
#import "DMViews.h"

NS_ASSUME_NONNULL_BEGIN
// Compute fallback for a viewport sampled by another client. Create this
// on a preparation worker. The caller owns the queue and both slot lifetimes.
@interface DMFilter : NSObject
- (instancetype)init NS_UNAVAILABLE;
- (nullable instancetype)initWithLibrary:(id<MTLLibrary>)library;
// Both pages use a guard row. For a reversed DMViews source, use the
// translated offset and flip=NO. The writable target must be disjoint from
// the immutable page. Never reuse the target until its reader is done.
// Encodes and ends one compute encoder without submitting or waiting.
- (BOOL)encode:(DMPage *)page
        target:(id<MTLTexture>)target
           q16:(uint32_t)y
      inverted:(BOOL)flip
       command:(id<MTLCommandBuffer>)cmd;
@end

// Ready immediately with no command or slot when viewAt: returns non-nil.
// This method is for the fractional case after obtaining a free slot.
static inline BOOL dmEncodeFraction(DMFilter *filter, DMViews *views, id<MTLTexture> dst, uint32_t y,
                                    id<MTLCommandBuffer> cmd) {
    return (y & 65535u) && dst.height == views.height &&
           [filter encode:views.filteredPage target:dst q16:[views offsetFor:y] inverted:NO command:cmd];
}
NS_ASSUME_NONNULL_END
