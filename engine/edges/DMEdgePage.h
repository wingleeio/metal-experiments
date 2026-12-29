#pragma once
#import "DMViews.h"
NS_ASSUME_NONNULL_BEGIN

// One serialized layer owner. The initializer consumes exclusive ownership
// of one clean DMViews and optionally a byte-identical second one. Do not
// access either through DMViews again. A generation is never repainted.
@interface DMEdgePage : NSObject
- (instancetype)init NS_UNAVAILABLE;
// Call on a worker after both paints complete. Budget covers the index and
// row state. The backing buffers and view objects are charged separately.
- (nullable instancetype)initWithFirst:(DMViews *)first
                                 spare:(nullable DMViews *)spare
                           indexBudget:(NSUInteger)budget;
@property(nonatomic, readonly) NSUInteger indexBytes;
@property(nonatomic, readonly) NSUInteger runs;
@property(nonatomic, readonly) NSUInteger differingPixels;
@property(nonatomic, readonly) NSUInteger lastWrites;
@property(nonatomic, readonly) NSUInteger count;
// Bit i indicates that backing i has no outstanding reader.
- (unsigned)available;
// Returns nil for invalid or busy backing. The borrowed texture stays valid
// through this lease. Encode all dependent reads, then pass the last reader
// on that queue to releaseSlot before committing it. Pass nil only when no
// GPU read was encoded and synchronous use has ended. No reader may escape.
- (nullable id<MTLTexture>)acquire:(uint32_t)q16 slot:(NSUInteger)slot;
- (BOOL)releaseSlot:(NSUInteger)slot reader:(nullable id<MTLCommandBuffer>)reader;
@end
NS_ASSUME_NONNULL_END
