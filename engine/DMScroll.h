#pragma once
#import <Metal/Metal.h>

NS_ASSUME_NONNULL_BEGIN

// The producer owns setup. Visible pages are immutable through GPU completion.
// y = 0 is the top of the document. The texture contains a copy of row zero
// immediately after the period to support filtered sampling across the seam.
@interface DMPage : NSObject
- (instancetype)init NS_UNAVAILABLE;
@property(nonatomic, readonly) NSUInteger width;
@property(nonatomic, readonly) NSUInteger period;
@property(nonatomic, readonly) id<MTLDevice> device;
@property(nonatomic, readonly) NSUInteger mappingBytes;
@property(nonatomic, readonly) id<MTLTexture> texture;
+ (nullable instancetype)pageWithTexture:(id<MTLTexture>)texture period:(NSUInteger)period;

// Compute a compact page on a preparation worker only. Each sorted list
// starts at 0. Between cut points material must be identical. Preserve
// every column and row of nonconstant content such as glyphs. The paint
// block fills columns × (rows+1) texels, duplicating the first row last.
// End encoding but leave commit and completion to this method. Never
// retain the preparation command or queue. Failure leaves the old page valid.
+ (nullable instancetype)prepareOn:(id<MTLDevice>)device
                             width:(NSUInteger)width
                            period:(NSUInteger)period
                                 x:(const uint16_t *)x
                           columns:(NSUInteger)columns
                                 y:(const uint16_t *)y
                              rows:(NSUInteger)rows
                             paint:(BOOL (^)(id<MTLCommandBuffer>, id<MTLTexture>))paint
                        gpuSeconds:(nullable double *)gpuSeconds;
@end

// One producer and one consumer. Finish setup before starting either.
// Producer can publish repeatedly while a long-lived consumer is asleep.
// Latest only, with one extra reference for safe retirement by the producer.
@interface DMPageFeed : NSObject
- (instancetype)init NS_UNAVAILABLE;
- (nullable instancetype)initWithPage:(DMPage *)page;
- (BOOL)publish:(DMPage *)page;
- (DMPage *)latest;
@end

typedef NS_ENUM(NSInteger, DMSubmit) {
    DMSubmitted,
    DMBusy,
    DMInvalid,
    DMFailed,
};

// One owner per renderer. The queue must be private to this instance
// with capacity for more than two command buffers. Construct before use.
// Inputs use unsigned Q16 document pixels in [0, period). The caller owns
// the destination and its synchronization with any subsequent consumer.
@interface DMScroll : NSObject
- (instancetype)init NS_UNAVAILABLE;
- (nullable instancetype)initWithQueue:(id<MTLCommandQueue>)queue
                               library:(id<MTLLibrary>)library
                                 error:(NSError *_Nullable *_Nullable)error;

// Slot 0 or 1. Never waits on a previous command. A busy slot leaves the
// destination untouched. Inspect the returned command for GPU errors or
// timing. No application completion block is created on this path.
- (DMSubmit)tryPage:(DMPage *)page
             target:(id<MTLTexture>)target
                q16:(uint32_t)q16
           inverted:(BOOL)inverted
               slot:(NSUInteger)slot
            command:(id<MTLCommandBuffer> _Nullable *_Nullable)result;

// Poll once on a scheduled update, drain off-thread only after ownership
// transfer. No timer or spin is needed while idle.
- (nullable id<MTLCommandBuffer>)commandInSlot:(NSUInteger)slot;
- (BOOL)retireCompleted;
@end

NS_ASSUME_NONNULL_END
