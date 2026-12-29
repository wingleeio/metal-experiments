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
