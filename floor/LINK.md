# Latency and missing positions on a Metal display link

After the [24 pairs](COMPUTE4.md) the card page had shorter GPU time with map and more missing positions. During these launches every measured GPU completion and present return was timely. Can the latency preference close the gap, or is the result specific to one screen or one API?

Only use the drawable supplied by [CAMetalDisplayLink](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink) and the ordinary `present` path in this study. The feedback experiments with [ordinary layer drawables](CADENCE.md) have a different contract. During preflight, a temporary build used `presentAtTime:` from the display link and raised `CAMetalDrawableInvalidOperation` before timing could start. The installed QuartzCore 1195.9 on macOS 26.4 (25E246, arm64e UUID B1C40645-C68A-3850-BBC4-29F74E486DF9) contains matching exception paths in both timed presentation methods. We did not force a second exception. The test binary restored the existing option guard. Verify exit status 2 for both invalid combinations with `./floor/check-link.sh`. The pilot produced no usable frames.

For a read-only local check, inspect the installed messages. These may change on other versions.

```sh
dyld_info -section __TEXT __cstring /System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCore |
    grep 'when using CAMetalDisplayLink'
```

## Protocol

* Compare linear Glide and static map in Metal 4 at preferred latency 1 and 2. Include classic Metal map at 1. All five use the same display link, queue bounds, drawable count, 1531 × 961 card image, nominal 120 Hz and 1,375 physical pixels/s driven by the link's target time. Four rounds per display, reversing order in alternate rounds. Each launch asks for 1.5 s warmup and 8.5 s measured. Normalize by elapsed time.
* Keep both screens separate. Count gaps in presented positions, irregular presentation spacing, errors in displacement, zero and missing feedback, missing targets and late calls. Per launch, qualify an uninterrupted run only with full target coverage, actual adjacent presentation periods within 20% of nominal and steps within one pixel. Flag losses at the measurement boundaries. Include failed launches in the denominator.
* Measure the observed interval between the callback and actual presentation. Separate prediction lead and observed distance from target. Report compute work per positive feedback and gross power as well as end footprint. The preference is a request. Do not equate a low error rate here to good interactive latency or proof about manual scrolling.
* No change to the normal driver or to the browser investigation. Do not trade a higher miss rate, larger step count or worse response on either display for a smaller time number. A single clean run cannot establish zero misses under contention.
