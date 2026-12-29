#pragma once
#import <Metal/Metal.h>

NS_ASSUME_NONNULL_BEGIN

// Single owner. Initialization is worker-only, after completion of all writes
// to src. The finished page retains only the compact representation. No other
// component needs to lease or write the original paint.
@interface DMRingPage : NSObject
- (instancetype)init NS_UNAVAILABLE;
// src must be a shared buffer texture containing at least period rows in
// consumer order. inverted means the original page was painted upside down.
// The budget covers backing storage, weights and row data, before opaque
// driver metadata. There are height bindings per bank. Reject excess views.
- (nullable instancetype)initWithPaint:(id<MTLTexture>)src
                                period:(NSUInteger)period
                                height:(NSUInteger)height
                              inverted:(BOOL)inverted
                                 count:(NSUInteger)count
                              maxViews:(NSUInteger)limit
                              maxBytes:(NSUInteger)budget;
@property(nonatomic, readonly) NSUInteger count;
@property(nonatomic, readonly) NSUInteger indexBytes;
@property(nonatomic, readonly) NSUInteger bufferBytes;
@property(nonatomic, readonly) NSUInteger runs;
@property(nonatomic, readonly) NSUInteger batches;
@property(nonatomic, readonly) NSUInteger solids;
@property(nonatomic, readonly) NSUInteger differingPixels;
@property(nonatomic, readonly) NSUInteger lastWrites;
@property(nonatomic, readonly) NSUInteger lastExposed;
@property(nonatomic, readonly) BOOL lastCrossed;
- (unsigned)available;
// A reader owns the entire bank until its last use has completed. Call
// releaseSlot exactly once before the next acquire, passing that command.
// A nil reader only ends an already completed synchronous read. Do not
// allow a consumer to retain the view after releasing the bank.
- (nullable id<MTLTexture>)acquire:(uint32_t)y slot:(NSUInteger)i;
- (BOOL)releaseSlot:(NSUInteger)i reader:(nullable id<MTLCommandBuffer>)reader;
@end
NS_ASSUME_NONNULL_END
