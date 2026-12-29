#pragma once
#import <Metal/Metal.h>

NS_ASSUME_NONNULL_BEGIN

typedef NS_ENUM(NSInteger, DMColumnMode) {
    DMColumnTable, // one 16-bit index per output column
    DMColumnStrips // one four-vertex instance per constant or translated range
};

// Build on the preparation worker. The immutable packed texture has one
// column per cut, and its final row repeats the first. The producer must
// establish equal content between cuts on every row, including all masks.
// Keep both the texture and any backing storage immutable through completion.
@interface DMColumns : NSObject
- (instancetype)init NS_UNAVAILABLE;
- (nullable instancetype)initWithTexture:(id<MTLTexture>)texture
                                   width:(NSUInteger)width
                                    cuts:(const uint16_t *)cuts
                                   count:(NSUInteger)count
                                    mode:(DMColumnMode)mode
                                 library:(id<MTLLibrary>)library;
@property(nonatomic, readonly) NSUInteger width;
@property(nonatomic, readonly) NSUInteger period;
@property(nonatomic, readonly) NSUInteger instances;
@property(nonatomic, readonly) NSUInteger bindingBytes;

// Encodes one draw and ENDS this render encoder on success. Use an encoder
// on the source device with a distinct single-sample BGRA8Unorm color target
// of width x height and the default viewport and scissor. On NO, no encoding
// occurred. The caller still owns the encoder and must end it.
- (BOOL)encode:(id<MTLRenderCommandEncoder>)encoder
        height:(NSUInteger)height
           q16:(uint32_t)y
      inverted:(BOOL)flip;
@end

NS_ASSUME_NONNULL_END
