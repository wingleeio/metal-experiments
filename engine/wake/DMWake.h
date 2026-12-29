#pragma once
#import "DMScroll.h"

NS_ASSUME_NONNULL_BEGIN

// Optional bridge for app-owned output, when the renderer can be discarded
// while idle. No automatic eviction. Create the cache on a worker after
// painting. No further writes to the page through completion of its last use.
@interface DMWakePage : NSObject
- (instancetype)init NS_UNAVAILABLE;
- (nullable instancetype)initWithPage:(DMPage *)page queue:(id<MTLCommandQueue>)queue;
@property(nonatomic, readonly) DMPage *page;
@property(nonatomic, readonly) NSUInteger extraBytes;
@property(nonatomic, readonly) double captureGPUSeconds;
@end

// A CPU-writable texture, sampleable by Metal. The caller must not reuse it
// while a downstream reader owns it. Allocate outside the submit path.
@interface DMWakeFrame : NSObject
- (instancetype)init NS_UNAVAILABLE;
- (nullable instancetype)initWithPage:(DMWakePage *)page height:(NSUInteger)height;
@property(nonatomic, readonly) id<MTLTexture> texture;
@property(nonatomic, readonly) NSUInteger extraBytes;
// If a downstream command samples this frame, provide its last reader
// before the next fill. A busy frame rejects a fill without a wait or write.
- (BOOL)protectUntil:(id<MTLCommandBuffer>)lastReader;
- (BOOL)fillFrom:(DMWakePage *)source q16:(uint32_t)y inverted:(BOOL)flip;
@end

// Single consumer. Supply a standby renderer and an exclusive scratch
// output. No command may use them until readyRenderer returns the owner.
// Create before idle. Trigger once on the next update. While readyRenderer
// is nil, use a free DMWakeFrame or record a miss. Never publish the scratch
// result. After successful priming, release this helper off the update path.
// On failure, discard the standby renderer. Do not retry in a loop.
@interface DMWake : NSObject
- (instancetype)init NS_UNAVAILABLE;
- (nullable instancetype)initWithRenderer:(DMScroll *)renderer
                                     page:(DMPage *)page
                                  scratch:(id<MTLTexture>)scratch;
- (void)beginAt:(uint32_t)y inverted:(BOOL)flip;
@property(nonatomic, readonly, nullable) DMScroll *readyRenderer;
@property(nonatomic, readonly) BOOL failed;
// Valid after readyRenderer returns non-nil. Times in the Metal GPU clock.
@property(nonatomic, readonly) double primeStart;
@property(nonatomic, readonly) double primeEnd;
@end

NS_ASSUME_NONNULL_END
