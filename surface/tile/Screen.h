#pragma once
// This header is included only by the texture-only classic benchmark.
// Every batch drains before the shape or resource index can change.
static int screen(Renderer * __strong *renderer, id<MTLTexture> __strong *dest) {
    enum { Configurations = 3 * ShapesCount, Rounds = 6 };
    static const unsigned indices[] = {0, 2, 3}; // M, D, R, no linear control in the search.
    static const unsigned strides[] = {7, 11, 13};
    puts("block,ordinal,code,shape,x,y,simd,limit,bytes,passes,batches,cpu_s,gpu_s,wall_s,thermal");
    for (unsigned block = 0; block <= Rounds; ++block) {
        for (unsigned order = 0; order < Configurations; ++order)
            @autoreleasepool {
                if (NSProcessInfo.processInfo.thermalState >= NSProcessInfoThermalStateSerious) return 3;
                unsigned pair = block ? (block - 1) / 2 : 0;
                unsigned pos = block && !(block % 2) ? Configurations - 1 - order : order;
                unsigned key = (pos * strides[pair] + pair * 11) % Configurations;
                unsigned i = indices[key % 3], shape = key / 3;
                tile = shapes[shape];
                Renderer *r = renderer[i];
                unsigned simd = (unsigned)r->compute.threadExecutionWidth;
                unsigned limit = (unsigned)r->compute.maxTotalThreadsPerThreadgroup;
                assert(validShape(tile, simd, limit));
                if (!block) {
                    batch(r, dest[i], 0, Batch);
                    continue;
                }
                double wall = CACurrentMediaTime(), c = cpu(), gpu = 0;
                unsigned batches = 0;
                for (unsigned j = 0; j < count; j += Batch) {
                    unsigned n = count - j;
                    gpu += batch(r, dest[i], j, n < Batch ? n : Batch);
                    ++batches;
                }
                double elapsed = cpu() - c;
                wall = CACurrentMediaTime() - wall;
                long thermal = NSProcessInfo.processInfo.thermalState;
                printf("%u,%u,%c,%u,%u,%u,%u,%u,%zu,%u,%u,%.9f,%.9f,%.9f,%ld\n", block, order + 1, codes[i],
                       shape, tile.x, tile.y, simd, limit, (size_t)r->scenes[0].length, count, batches, elapsed,
                       gpu, wall, thermal);
                fflush(stdout);
                if (thermal >= NSProcessInfoThermalStateSerious) return 3;
            }
    }
    return 0;
}
