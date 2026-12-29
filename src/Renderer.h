#import <AppKit/AppKit.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#import "scroll.h"
#import "Pack.h"
#include <stdatomic.h>

enum { ROW_HEIGHT = 96, COUNT = 32, PERIOD = COUNT * ROW_HEIGHT, QUADS = 80, SLOTS = 3, SCENES = 5 };
typedef enum {
    Retained,
    Rebuild,
    Baked,
    Clear,
    Packed,
    Trimmed,
    Glide,
    GlideTrim,
    GlideLinear,
    GlideCompact,
    GlideSpans,
    GlideEmpty,
    GlideCache,
    GlideCompute,
    GlideBatches,
    GlideLookup,
    GlideMap,
    GlidePair
} DrawMode;
static inline bool indexedScene(DrawMode m) {
    return m == GlideLookup || m == GlideMap || m == GlidePair;
}
static inline bool colorCache(DrawMode m) {
    return m == GlideCache || m == GlideCompute;
}
static inline bool fractional(DrawMode m) {
    return m == Glide || m == GlideTrim || m == GlideLinear || m == GlideCompact || m == GlideSpans ||
           m == GlideBatches || indexedScene(m) || m == GlideEmpty || colorCache(m);
}
static inline bool foldBackground(DrawMode m) {
    return m == Packed || m == Trimmed || m == GlideTrim || m == GlideLinear || m == GlideCompact ||
           m == GlideSpans || m == GlideBatches || indexedScene(m) || m == GlideEmpty;
}

@interface Renderer : NSObject {
  @public
    id<MTLDevice> device;
    id<MTLCommandQueue> queue;
    id<MTLRenderPipelineState> glyphs, blit, fills;
    id<MTLComputePipelineState> compute;
    id<MTLTexture> atlas, strip;
    id<MTLBuffer> scenes[SCENES], dynamic[SLOTS], sharedMap;
    MTLRenderPassDescriptor *passes[SLOTS];
    uint32_t width, height;
    NSUInteger sceneCount;
    NSUInteger resourceBytes;
    DrawMode mode;
    BOOL cards;
    MTLClearColor background[SCENES];
    MaskBox boxes[PackCells];
    PackedScene *packed[SCENES];
    SpanScene *spans[SCENES];
    BatchScene *batches[SCENES];
    NSMutableData *paintStorage;
    ColorMap *paintMap;
    bool originalShape[SCENES];
    atomic_uint recolors;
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

static inline void configureViewport(Renderer *r, DrawMode mode, unsigned scene, ScrollView *v) {
    if (mode == Packed)
        v->rows = packedCount(r->packed[scene], v->offset, v->height);
    else if (mode == GlideBatches)
        v->rows = batchCount(r->batches[scene], v->offset, v->height);
    else if (mode == GlideCompact || mode == GlideSpans) {
        const uint16_t *prefix = mode == GlideCompact ? r->packed[scene]->prefix : r->spans[scene]->prefix;
        v->rows = fractionalCount(prefix, v->offset, v->height);
    }
}
