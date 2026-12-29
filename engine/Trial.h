#pragma once
#import "DMScroll.h"

// Card-scene adapter for the reference comparison. The component itself
// has no global state and no dependency on the benchmark or Core Animation.
static DMScroll *component;
static DMPageFeed *published;
static DMPage *paintCompact(Renderer *r, id<MTLLibrary> library) {
    ScrollQuad q[COUNT * QUADS];
    Coordinates map;
    assert((cards ? scroll_glide_cards : scroll_rows)(q, COUNT * QUADS, W, 0, 0));
    assert(planCoordinates(&map, W, q, COUNT * QUADS));
    unsigned w = map.width, h = map.height;
    id<MTLBuffer> original = [device newBufferWithBytes:map.original
                                                 length:(w + h) * sizeof(uint16_t)
                                                options:MTLResourceStorageModeShared];
    NSError *error = nil;
    id<MTLComputePipelineState> shader =
        [device newComputePipelineStateWithFunction:[library newFunctionWithName:@"sheetPrepare"] error:&error];
    assert(original && shader && r->atlas && r->scenes[0] && h > 1);
    pageWidth = w;
    pageHeight = h;
    return [DMPage prepareOn:device
                       width:W
                      period:PERIOD
                           x:map.original
                     columns:w
                           y:map.original + w
                        rows:h - 1
                       paint:^BOOL(id<MTLCommandBuffer> cmd, id<MTLTexture> dst) {
                           assert(dst.width == w && dst.height == h);
                           id<MTLComputeCommandEncoder> e = [cmd computeCommandEncoder];
                           if (!e) return NO;
                           [e setComputePipelineState:shader];
                           [e setBuffer:r->scenes[0] offset:0 atIndex:0];
                           [e setBuffer:original offset:0 atIndex:1];
                           [e setBytes:&W length:sizeof(W) atIndex:2];
                           [e setTexture:r->atlas atIndex:0];
                           [e setTexture:dst atIndex:1];
                           [e dispatchThreads:MTLSizeMake(w, h, 1) threadsPerThreadgroup:MTLSizeMake(32, 8, 1)];
                           [e endEncoding];
                           return YES;
                       }
                  gpuSeconds:&totalPaint];
}

static void setupComponent(Renderer *r, id<MTLLibrary> library) {
    DMPage *content;
    if (r) {
        content = paintCompact(r, library);
        storageBytes = content.mappingBytes + content.texture.allocatedSize;
    } else {
        content = [DMPage pageWithTexture:sheet period:PERIOD];
    }
    published = [[DMPageFeed alloc] initWithPage:content];
    NSError *error = nil;
    component = [[DMScroll alloc] initWithQueue:caQueue library:library error:&error];
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W
                                                                                height:H
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    target = [device newTextureWithDescriptor:d];
    assert(content && published && target && component && storageBytes);
}

static void componentFrame(Tick *r, unsigned k) {
    r->arrive = CACurrentMediaTime();
    assert(!pending[k] && !composing[k]);
    id<MTLCommandBuffer> submitted = nil;
    DMSubmit result = [component tryPage:published.latest
                                  target:target
                                     q16:r->q
                                inverted:YES
                                    slot:k
                                 command:&submitted];
    assert(result == DMSubmitted && submitted);
    composing[k] = submitted;
    pending[k] = r;
    r->returned = CACurrentMediaTime();
}
