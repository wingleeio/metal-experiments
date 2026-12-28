#import <AppKit/AppKit.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#import "scroll.h"
#import "Pack.h"

enum { ROW_HEIGHT = 96, COUNT = 32, PERIOD = COUNT * ROW_HEIGHT, QUADS = 80, SLOTS = 3, SCENES = 5 };
typedef enum { Retained, Rebuild, Baked, Clear, Packed, Trimmed, Glide, GlideTrim, GlideLinear } DrawMode;
static inline bool fractional(DrawMode m) {
    return m == Glide || m == GlideTrim || m == GlideLinear;
}
static inline bool foldBackground(DrawMode m) {
    return m == Packed || m == Trimmed || m == GlideTrim || m == GlideLinear;
}

@interface Renderer : NSObject {
  @public
    id<MTLDevice> device;
    id<MTLCommandQueue> queue;
    id<MTLRenderPipelineState> glyphs, blit;
    id<MTLTexture> atlas, strip;
    id<MTLBuffer> scenes[SCENES], dynamic[SLOTS];
    MTLRenderPassDescriptor *passes[SLOTS];
    uint32_t width, height;
    NSUInteger sceneCount;
    NSUInteger resourceBytes;
    DrawMode mode;
    BOOL cards;
    MTLClearColor background[SCENES];
    MaskBox boxes[PackCells];
    PackedScene *packed[SCENES];
}
- (instancetype)initWithWidth:(uint32_t)w
                       height:(uint32_t)h
                         mode:(DrawMode)m
                       scenes:(NSUInteger)n
                       verify:(BOOL)verify;
- (instancetype)initWithWidth:(uint32_t)w
                       height:(uint32_t)h
                         mode:(DrawMode)m
                       scenes:(NSUInteger)n
                       verify:(BOOL)verify
                        cards:(BOOL)useCards;
- (BOOL)prepareScene:(unsigned)i generation:(uint32_t)generation;
- (BOOL)encode:(id<MTLCommandBuffer>)cmd
          into:(id<MTLTexture>)target
        offset:(unsigned)offset
         scene:(unsigned)scene
    generation:(uint32_t)generation
          slot:(unsigned)slot
          mode:(DrawMode)kind;
- (CGImageRef)copyRows CF_RETURNS_RETAINED;
- (int)verify:(NSString *)file;
@end
