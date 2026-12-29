#pragma once
#import "DMScroll.h"

NS_ASSUME_NONNULL_BEGIN

// A static page with read-only, viewport-sized Metal textures. Each
// whole-row origin has its own prebuilt binding into ONE shared buffer.
// Supply only to consumers that accept a sampleable, immutable texture.
@interface DMViews : NSObject
- (instancetype)init NS_UNAVAILABLE;
// Run on a preparation worker after painting. The input must be a
// full-width DMPage. These limits bound the number of texture objects
// and backing storage separately. They do not account for driver metadata.
- (nullable instancetype)initWithPage:(DMPage *)page
                               height:(NSUInteger)height
                             inverted:(BOOL)flip
                              library:(id<MTLLibrary>)library
                             maxViews:(NSUInteger)limit
                             maxBytes:(NSUInteger)budget;
// Alternative for producers that can render directly in consumer order.
// The preparation worker owns the queue. The paint block fills every row
// of the supplied BGRA8 buffer texture, with the cycle repeated through
// the guard region. For inverted:YES, row i samples period-1-i%period.
// End encoding only. This initializer commits, waits, and validates the
// command before publishing the read-only views. No interaction-time wait.
- (nullable instancetype)initWithWidth:(NSUInteger)width
                                period:(NSUInteger)period
                                height:(NSUInteger)height
                              inverted:(BOOL)flip
                                 queue:(id<MTLCommandQueue>)queue
                              maxViews:(NSUInteger)limit
                              maxBytes:(NSUInteger)budget
                                 paint:(BOOL (^)(id<MTLCommandBuffer>, id<MTLTexture>))paint;
@property(nonatomic, readonly) NSUInteger height;
@property(nonatomic, readonly) NSUInteger bufferBytes;
@property(nonatomic, readonly) double prepareGPUSeconds;
@property(nonatomic, readonly) BOOL inverted;

// nil for a fractional or out-of-range request. No draw or new allocation.
- (nullable id<MTLTexture>)viewAt:(uint32_t)y;

// A fractional request can use DMScroll with this page, the translated
// Q16 offset, and inverted:NO. UINT32_MAX means invalid input.
@property(nonatomic, readonly) DMPage *filteredPage;
- (uint32_t)offsetFor:(uint32_t)y;
@end

NS_ASSUME_NONNULL_END
