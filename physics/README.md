# What macOS browsers actually do with a scroll

**A turn under the finger, a catch during momentum and a slow natural stop are three different cases.** On these builds the two browsers differ even before the rendering pipeline. Chrome uses integer point deltas and retains axis history. Safari’s WebKit receives AppKit’s result, can also see raw device movement and has a display-driven momentum generator. A common low-pass filter across all three situations would obscure those differences.

This is a static inspection of shipping arm64 code with release-source cross-checks. No browser received generated wheel events. No live user gestures or browser display times are part of this evidence. The controlled GPU replays in [the Metal study](../floor/REPORT.md) answer separate questions about our renderer.

## Evidence and limits

* Safari 26.4, build 21624.1.16.11.4 on macOS 26.4 (25E246). Followed the signed arm64e launcher into Safari.framework, the shared WebKit and WebCore images with the same build, and AppKit 2685.50.120. The Safari view checks momentum and delegates scrolling. The engine behavior below is in the linked system frameworks. The launcher alone cannot answer this question.
* [Safari 27.0.1](#what-changed-on-the-second-mac), a second signed build on an M4 Pro, has an additional curve and a different edge law.
* Chrome Stable 159.0.8154.113 for arm64, signed by Google LLC (EQHXZ8M8AV). Read the framework of the expanded, notarized [Google package](https://dl.google.com/chrome/mac/universal/stable/gcem/GoogleChrome.pkg) without installing or executing it. The rolling URL can change. The package inspected had SHA-256 `6884f1f65cb8d4514f8855bd97d2e4ba1b2745f294e2cbb4c6323f1a94ff55d5`. Safari 26.4 and this expanded Chrome application passed `codesign --verify --strict --all-architectures`. [All image UUIDs and 105 checks](data/26.4.json) identify the actual targets.
* An independent [Chrome for Testing 156.0.8078.4](data/testing-156.json) also matched the 11 native event and rail checks. It has no signing team in its metadata. The retail build is the primary observation.
* The probe follows named Objective-C methods and a bounded set of their direct calls on Chrome. Both wheel entry points call the same two helpers in order. Imported selectors, Core Graphics field numbers from the installed SDK, conversion instructions, the loaded coefficient and the comparisons distinguish event construction from axis selection. The names of stripped helpers are inferred from their behavior and the release source.
* For the Apple frameworks, the probe streams selected functions from `dyld_info`, checks call sites, immediate constants and referenced scalar data in the shared cache. Only constants actually loaded in the selected functions count. The checks are fingerprints for manual review. They cannot prove every branch is taken, prove the current preference value or measure a trajectory. Compiler or architecture changes can invalidate a fingerprint even when behavior is unchanged.
* [Source hashes](data/sources.json) pin 60 public files used for interpretation. The first WebKit release tag shares the installed version suffix. The second is adjacent. Safari can contain additional patches. The primary evidence is the local machine code. No browser executable, proprietary disassembly, profile, browsing history, customer recording or private framework is redistributed.

## Contact and direction

| Stage | Chrome | Safari and WebKit |
|---|---|---|
| Continuous input | The native wheel builder tests continuity, then reads CG integer point fields 97 for X and 96 for Y. It stores floating representations. Dividing by 40 produces a separate tick count. | WebCore branches on `hasPreciseScrollingDeltas`. The precise branch reads `scrollingDeltaX` and `scrollingDeltaY`. Other fields carry unaccelerated movement, HID time, raw scroll components and interruption information when available. |
| Axis choice | With phases present, the builder’s next helper keeps decayed magnitudes per axis. History resets at direct begin. A nonempty event multiplies history by 0.8 and adds the absolute component, per event. A dominant magnitude at least twice the other engages a rail. A diagonal inside the ratio stays free. | The inspected default AppKit filter mode resolves to a comparison of the two current absolute components. It keeps Y on a tie. WebCore also computes velocity from the event and elapsed HID time with a 1 ms minimum, then applies the axis mask. Direct began and changed are eligible for filtered deltas. |
| Turn on one axis | An upward-to-downward turn changes the sign of the incoming Y. The history used for the rail contains magnitudes, so it is not a signed velocity that has to decay through zero. | Active movement and the historical samples used to estimate subsequent momentum are separate. The latter history clears per axis on a change of the test `component > 0` or an interval above 500 ms. Zero is grouped with nonpositive values in that test. |
| Queueing | Compatible wheel events may add their components. The queue keeps an unconstrained delta and can suppress the non-dominant component on non-page scrolls. | Compatible wheel events can also merge. The event type, positions, modifiers, phases, precision and other conditions matter. The engine has separate dispatch paths and an additional dominant-axis decision for some scroll effects. |

### Can a turn disappear before a frame?

**Yes, when opposite movements are waiting in the same eligible queue.** Adding signed deltas preserves the net displacement. It cannot preserve the point at which direction changed or how far the finger travelled on either side of it. Both native paths compare direct and momentum phases separately. Neither inspected merge test compares signs. This is a reason to measure a turn before combining packets. It does not show how often a browser receives two eligible events together.

* **Chrome 159.** The [queue](https://github.com/chromium/chromium/blob/159.0.8154.113/components/input/mouse_wheel_event_queue.cc#L55-L83) takes the merge path with an outstanding acknowledgement and another event already waiting. The comparison reached from the coalesced-wheel trace checks event type, modifiers, units, synthetic-phase status and both phase fields. A separate synthetic-phase branch allows began followed by changed. That exception does not apply to native phases. The merge helper adds the X and Y deltas and ticks. Chrome [keeps the newer time](https://github.com/chromium/chromium/blob/159.0.8154.113/components/input/event_with_latency_info.h#L34-L51) and recomputes the default action after summation. A newer timestamp on the result cannot recover intermediate motion. See also the [wheel-event operations][cc].
* **Safari 26.4 and 27.0.1.** The native handler and completion path both call WebKit’s wheel coalescer. With no sequence in progress the first event can proceed immediately. With outstanding work, ten queued events trigger dispatch even before completion. A completion can take the next queued event earlier. This threshold imposes no fixed delay or batch size. A merge needs matching local position, global position, modifiers, granularity, direct phase, momentum phase and precision. The code adds deltas, ticks and unaccelerated components, adds raw components only when both have them, and carries the newer event and HID times. [26.4 queue](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/Shared/WebWheelEventCoalescer.cpp#L38-L156) · [Adjacent 27 release](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebKit/Shared/WebWheelEventCoalescer.cpp#L36-L148) · [Field layout](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebKit/Shared/WebWheelEvent.h#L88-L106).

The [binary checks](queueing.py) follow the calls, conditional branches, field comparisons and vector additions. Six Chrome and seven checks in each WebKit build cover this question. The queue sees events after the platform has delivered them. A miss in the presentation pipeline is a separate way to lose an intermediate position.

### What survives at low speed?

Reading the same point field as a double cannot recover missing subpoint motion on either tested Mac. The [field inspector](points.py) follows CoreGraphics re-exports into SkyLight. It resolves the wheel entry of the event-type jump table, both signed point loads, the double getter’s fallback and the configuration branch in AppKit. All nine checks matched on [macOS 26.4](data/points-26.json) and [macOS 27.0.1](data/points-27.json).

* For a valid scroll event, the double getter on [point](https://developer.apple.com/documentation/coregraphics/cgeventfield/scrollwheeleventpointdeltaaxis1) fields 96 and 97 calls the integer getter, converts its result to double and returns it without further scaling. The [fixed-point](https://developer.apple.com/documentation/coregraphics/cgeventfield/scrollwheeleventfixedptdeltaaxis1) fields 93 and 94 use different signed loads with 16 fractional bits. A fractional reading there does not establish a pixel conversion factor or give the same raw components as WebKit’s HID path.
* The precise `NSEvent` getter can read [scroll count](https://developer.apple.com/documentation/coregraphics/cgeventfield/scrollwheeleventscrollcount) from field 100. Below count three the scale is one. At counts of three and above it is `1 + count / 100`. AppKit’s fractional branch preserves the scaled product. The other takes the floor. Both start with the same point on these builds. The inspected Chrome wheel builder uses the integer point directly.
* If the configuration lookup finds no registered value and there is no fallback provider, the call sites pass false. The resulting cached value selects the floor branch. A browser can register a value. The checks examine no preference store and cannot identify an active choice in Safari. The precision flag alone does not select the fractional branch.

At count three, opposite one-point inputs yield products of +1.03 and −1.03. Taking the floor gives **+1 and −2**. That is a property of the instructions, with no evidence yet for how often a physical device reaches them. The asymmetry needs a nonintegral product. It cannot explain a first flick with a count below three. Compare both signs and the same event before changing gain. Never apply the count multiplier to AppKit output a second time.

The corresponding source locations are the Chromium [Cocoa entry points][cocoa], [wheel builder][build], [rail filter][rails], [wheel queue][queue] and [coalescing][cc]. Chromium’s [scroll predictor][predict] gates this resampling path on a touchscreen, while the wheel queue creates touchpad gestures. It would be misleading to import a touchscreen fling curve to explain this Mac path. These findings do not exclude downstream scheduling, scroll snap, zoom or other filters. On the WebKit side see [event creation][web], [precise deltas][platform], [filter eligibility][eligibility], [macOS filter][filter], [coalescing][wc] and [scroll effects][effects].

## Where the engines round the content position

There are three separate places to look for a visible step. A native wheel field can already be integral. A scroller can round its accumulated position. The compositor can also align the image when it places the layer. **A fractional input type or DOM sample tells us little about the last two steps.**

### Safari’s threaded scrolling tree

The [layer inspector](layers.py) matched 14 additional checks on [26.4](data/layers-26.json) and [27.0.1](data/layers-27.json). This route covers a scrollable document and an overflow region on the Mac remote scrolling tree. It does not establish which route every element or page takes.

1. The [remote factory](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/UIProcess/RemoteLayerTree/mac/RemoteScrollingTreeMac.mm#L124-L136) constructs subclasses for both. Their method tables in the installed framework resolve to WebCore’s Mac wheel handlers and scrolling-layer placement methods. Both constructors install the Mac delegate.
2. The [delegate](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/page/scrolling/mac/ScrollingTreeScrollingNodeDelegateMac.mm#L128-L150) can route a wheel event to the scrolling effects controller. The [immediate branch](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/platform/mac/ScrollingEffectsController.mm#L213-L239) dispatches through its client. We checked the client’s secondary method table against the immediate-scroll entry in each build. That entry adds two floating components to the node’s current position and calls the position setter.
3. The [base adjustment](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/page/scrolling/ScrollingTreeScrollingNodeDelegate.h#L63) passes the proposed position through. The actual Mac table points at the [threaded adjustment](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/page/scrolling/ThreadedScrollingTreeScrollingNodeDelegate.cpp#L211-L214). The binary rounds each component to the nearest integer with ties away from zero. In the [clamped path](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/page/scrolling/ScrollingTreeScrollingNode.cpp#L426-L451) this happens **after adding the movement, before limiting the position to the scrollable extent**. A fractional bound can still alter the result.
4. The [frame path](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/page/scrolling/mac/ScrollingTreeFrameScrollingNodeMac.mm#L169-L185) negates the current pair for layer position. The [overflow path](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/page/scrolling/mac/ScrollingTreeOverflowScrollingNodeMac.mm#L99-L104) adds the scroll origin and sets the container’s bounds origin. These are engine coordinates. The physical result depends on backing scale, zoom, layer transforms and compositing.

### Chrome’s compositor

The [retail checks](placement.py) follow two parts of the stripped arm64 image. The first starts at `ScrollTree::ScrollBy` and resolves the direct call into the function carrying the `ScrollTree::SetScrollOffset` trace. It checks the axis mask, two-component float addition, clamping, the stored floating delta relative to its base and the unconsumed remainder. The update path sums the base and delta into the transform node’s `scroll_offset` field. It can preserve fractions even though the continuous native point getter starts with integers. Compare [scroll consumption](https://github.com/chromium/chromium/blob/159.0.8154.113/cc/trees/property_tree.cc#L2468-L2493) and [offset storage](https://github.com/chromium/chromium/blob/159.0.8154.113/cc/trees/property_tree.cc#L2314-L2340).

The second uses the [two adjacent trace names](https://github.com/chromium/chromium/blob/159.0.8154.113/cc/trees/transform_node.cc#L66-L70) to read the offsets of `scroll_offset` and `snap_amount`. A unique paired float store to the latter locates the correction. The code tests a combination of flags, rounds both translation components in single- and double-precision paths, and records the two-component correction separately. The [flag definitions](https://github.com/chromium/chromium/blob/159.0.8154.113/cc/trees/transform_node.h#L72-L105), [transform update](https://github.com/chromium/chromium/blob/159.0.8154.113/cc/trees/property_tree.cc#L912-L947) and [rounding helper](https://github.com/chromium/chromium/blob/159.0.8154.113/ui/gfx/geometry/transform.cc#L1008-L1018) explain this pattern. The release [sets the flag for a scroll node](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/renderer/platform/graphics/compositing/property_tree_manager.cc#L581-L586). Potential animation, an unsupported transform or a non-invertible ancestor can prevent alignment. This describes screen-space transform alignment, separate from CSS scroll snapping.

Neither binary establishes that one browser displays smaller steps. For our renderer, retain the exact logical endpoint and record the submitted displacement separately. During a slow stop check whether the input was already stepped, whether coverage preserves intermediate positions and whether those particular positions got positive presentation times. Avoid rounding and reusing the rounded value as the next input accumulator.

## Does Chrome synthesize trackpad movement with its touchscreen predictor?

The inspected route has a device gate. Four additional binary checks link the named wheel acknowledgement handler, gesture begin and the prediction path. In the retail framework, the wheel acknowledgement constructs an update with device value 1. The gesture-begin helper sets a boolean by comparing that same field to 2. The synthetic-update code reads the boolean from the predictor before doing any prediction. When false, it returns no event. When allowed, it can reach the method containing the resampling trace label.

The tagged [device enum](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/public/mojom/input/gesture_event.mojom#L7-L12) maps 1 to touchpad and 2 to touchscreen. The [gesture record](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/public/common/input/web_gesture_event.h#L217-L269), [wheel conversion][queue], [scroll begin](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/renderer/platform/widget/input/input_handler_proxy.cc#L1211-L1236), [resampling eligibility][predict] and [synthetic-update guard](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/renderer/platform/widget/input/scroll_predictor.cc#L172-L192) agree. The source also [changes empty-queue policy](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/renderer/platform/widget/input/input_handler_proxy.cc#L1946-L1964) on other devices. This is evidence against applying that predictor to a Mac trackpad. It leaves other compositor policies and the exact runtime event route open.

## How Chrome ends a gesture

A separate inspection of the retail framework follows the wheel state across the phase handler and the wheel acknowledgement path. The probe resolves direct references to input trace labels, verifies the comparisons on the two phase fields and follows the calls reached from those branches. It independently matches the two timer fields in an initializer. This deeper check is pinned to the retail framework UUID. The Chrome for Testing comparison covers the earlier event and rail checks only.

* When finger scrolling ends, Chrome can defer **the end marker** for up to a nominal 100 ms while waiting for momentum. A blocked momentum phase takes the immediate path. A fresh direct begin flushes a pending end. A momentum begin cancels it. No 100 ms delay is added to each position. The [Mac host](https://github.com/chromium/chromium/blob/159.0.8154.113/content/browser/renderer_host/render_widget_host_view_mac.mm#L2217-L2238) suppresses the original direct-end marker after calling the [phase handler](https://github.com/chromium/chromium/blob/159.0.8154.113/content/browser/renderer_host/input/mouse_wheel_phase_handler.cc#L41-L68). A separate [500 ms default](https://github.com/chromium/chromium/blob/159.0.8154.113/content/browser/renderer_host/input/mouse_wheel_phase_handler.h#L19-L22) is for timer-based latching. The [handoff field](https://github.com/chromium/chromium/blob/159.0.8154.113/content/browser/renderer_host/input/mouse_wheel_phase_handler.h#L138-L142) holds the shorter timeout.
* The [phase bits](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/public/common/input/web_mouse_wheel_event.h#L17-L40) identify which field carries inertia. The acknowledgement code gives momentum precedence, stores the two unconstrained components, can zero the component selected by the rail and checks for an end or cancellation on either phase. A signed-product [direction check](https://github.com/chromium/chromium/blob/159.0.8154.113/content/browser/renderer_host/input/mouse_wheel_phase_handler.cc#L227-L244) belongs to timer-based latching after a particular acknowledgement. Applying that rule on every phased trackpad reversal would change the behavior.
* **Source context only.** The release's [compositor input handler](https://github.com/chromium/chromium/blob/159.0.8154.113/cc/input/input_handler.cc#L136-L160) can abort animated scrolling on a precise-pixel begin. The [late-scroll feature defaults](https://github.com/chromium/chromium/blob/159.0.8154.113/cc/base/features.cc#L83-L128) specify a ratio of 0.333. The [dispatch test](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/renderer/platform/widget/input/input_handler_proxy.cc#L265-L300) compares input handling time to the compositor frame's start and interval, with a bypass once the frame is over a period old. This is a scheduling threshold. It does not define a velocity curve, a Metal presentation deadline or the active configuration of a particular browser.

## Momentum and the last few steps

The signed WebKit binary contains a momentum animator with calls from both dispatch routes. The [WebKit preference][pref] defaults on in this release source. The [page proxy][page] and [remote path][remote] can acquire a [device curve][device] or use a fallback. A momentum begin, raw platform delta and a curve are required for the synthetic path. Starting it also depends on display information. The public app cannot assume it has the same private inputs.

1. **Transfer ownership once.** On the eligible path the initiating delta is consumed and dispatched once. WebKit can take over changed momentum events. A fresh direct input, a different page, a new momentum gesture or interruption can end the old animation. A natural end from the system can leave the generated glide running. An end and an interruption have different meanings.
2. **Estimate direction per component.** Direct samples with HID time differences feed two histories with room for nine samples apiece. When estimating gain, an interval over 150 ms contributes 150 ms and cuts off older history. The history also has a 500 ms time bound. The average interval is clamped between 1 and 150 ms. This estimate feeds gain during coasting. It does not instruct the page to smooth every direct delta.
3. **Decay in device space.** The initial raw vector is scaled by the curve dispatch rate divided by 60. For a table step of length `dt = 1/60 s`, speed is the two-dimensional raw vector magnitude divided by `dt`. The base is 0.975 at and above 250 raw units/s and moves linearly toward 0.91 as speed falls to zero. The multiplier is that base raised to `dt / 0.008`. The compiled path contains 250, 0.975, roughly −0.065, an exponent near 2.08333, a magnitude operation and a power call. None of these are coefficients per 120 Hz display refresh.
4. **Apply gain per axis.** The averaged absolute component and the average interval in milliseconds enter a quadratic gain estimate. The loaded coefficients include −955/65536 and 98369/65536. Two acceleration calls use the [device-dependent curve][curve]. This is why copying a decay number onto already accelerated AppKit points cannot reproduce WebKit.
5. **Change scheduling near rest.** Before the tail, elapsed monotonic time selects an interpolated cumulative offset from a 60 Hz reference table. The dispatcher rounds the difference from what it has consumed. When both decayed raw components are below 6 in magnitude, the tail builder scales accelerated increments by 60 divided by the nominal display rate, carries rounding error and quantizes increments. Table construction ends when both raw components are at most 0.5 in magnitude.
6. **Prevent a late burst.** The builder orders the initial nonzero run by magnitude, can insert zero steps so successive gaps on each axis do not shrink, and trims trailing silence. The display callback consumes **one tail entry per matching refresh**. A delayed refresh in the tail need not repay several tiny steps in one jump. The table is precomputed, so this is different from extrapolating unknown future user input.

See the [dispatcher and handoff][dispatcher], [history size][history], [tail construction][tail], [decay and gain][decay], [refresh handling][refresh] and [WebProcess route][process]. Six other checks follow the tail through the binary. They match the two component tests, the subtraction of rounded motion into the next carry, independent maximum-gap updates and inserted pauses, a shared delay field between the builder and consumer, interpolation during the first part, and the single index increment and paired read inside the display-specific path. The source describes scheduling intent. Actual frames still depend on the compositor, display and device. There is no evidence here of a particular browser’s frame-loss rate.

### Why an end marker doesn't always stop movement

Six additional binary checks on **each Mac** follow interruption across the event builder, the running gesture, and dispatch. The factory tests bit 0x10 in the HID momentum flags. It stores end type 1 if set and 2 otherwise on this path. The release [event fields](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/Shared/WebWheelEvent.h#L46-L61) and [factory][web] identify 1 as interrupted and 2 as natural. They also identify 3 as the changed phase and 4 as ended. Missing HID information can leave the end type unknown.

* While a generated gesture is active, the same-page check can skip the stop for a changed momentum event or an ended momentum event with end type 2. The other cases, including renewed direct contact, go through a stop. The branch is before the code that selects direct began and changed packets with raw deltas for the history.
* At takeover the dispatcher adds the initial signed displacement to the consumed position. It sends the event's initial pair with phase 1 and sets a flag to handle the original momentum stream. The platform stream can end and clear that flag while the generated glide is still active.
* A display update can emit phase 3. The stop routine sends a zero pair with phase 4 and stops the display link. No compensating final direct displacement appears in this step. Already submitted pixels elsewhere in the browser pipeline are outside its control.

For our renderer this suggests a specific observation. When a user rests a finger on a coasting trackpad, count any old-direction motion after the first newly sampled contact separately from already queued frames. The public phase fields alone cannot distinguish the underlying HID end reasons.

## Does the fallback match a real trackpad curve?

Yes on this desktop, with a qualification about selection. The installed WebKit code checks whether the native curve returned a value. On the empty branch the page proxy loads **two contiguous four-float vectors** and stores them in the same parameter slot. The inspector reads only those referenced data. The eight values also match the [published fallback and field order](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/Shared/ScrollingAccelerationCurve.h#L76-L122).

We compared those bytes with a [numeric IORegistry sample](data/curve.json). The available trackpad table had ten entries. The system-level scroll comparison point (20,480 in Q16, or 0.3125) lay halfway between indices 0.125 and 0.5. Following the tagged [neighbor selection][device] and [interpolation](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/Shared/ScrollingAccelerationCurve.cpp#L35-L51) yielded an exact match at float32 precision.

| Parameter | Lower Q16 | Upper Q16 | Midpoint and loaded value |
|---|---:|---:|---:|
| Linear gain | 62,259 | 58,982 | 0.9249954223632812 |
| Parabolic gain | 39,322 | 58,982 | 0.75 |
| Cubic and quartic gains | 0 | 0 | 0 each |
| Linear transition | 406,323 | 419,430 | 6.299995422363281 |
| Square-root transition | 786,432 | 786,432 | 12 |

Resolution was 400 after fixed-point conversion. The service dispatch rate was absent in this sample, so the [source default][device] supplies 60. Those two values complete the set. Missing higher-order terms contribute zero. No event sender was observed. A live sender-specific property can differ from the global comparison point, and WebKit may select another path. This comparison uses no generated gesture.

**Why speed changes the feel.** The [coasting input to the curve][decay] depends on both the average absolute raw component and the average interval. With interval `t` in milliseconds and mean magnitude `d`, its scalar argument is `max(1, (2t² − 955t + 98369) d) / 65536`. The [gain function][curve] divides that argument by `resolution / 67`. For the fallback, the low branch at normalized value `x` is `0.92499542236 x + (0.75 x)²`. The next part follows the tangent at the first transition. The last part follows a square root. The result is scaled by `96 / 67` and divided by the original scalar argument before multiplying the current signed component. The number 67 is a normalization constant. It is independent of the reference table frequency, the lookup rate and the actual display cadence.

For a local check, run `python3 physics/device_curves.py build/safari.json` after inspecting Safari. It reads numeric IORegistry properties and never opens an event monitor. Empty results mean unavailable. It prints no serial number, sender identity or raw registry dump. A different result on another machine is valid.

## What happens at a page edge

The macOS retail Chrome binary and the AppKit code WebCore calls have remarkably similar edge mechanics. The inspector associates the two loaded Chrome constants with the time conversion, the exponential import and the neighboring forward and inverse conversions. WebCore calls the AppKit time response twice, once per axis, with negated initial velocity. AppKit reads its own defaults through configuration checks. These defaults could be overridden.

| Operation | Chrome 159 on Mac | Safari 26.4 via WebCore and AppKit |
|---|---|---|
| Convert accumulated excess to stretch, and back | Factors 0.05 and 20, with rounding | Divide by at least one unit of stiffness, multiply back by stiffness. The loaded stiffness default is 20. |
| Rebound | Velocity coefficient 0.31 and exponential time divisor 1.6, originally single precision | Same nominal constants read as doubles. The time function limits the incoming velocity to ±20,000 by default. |
| Quantize | Rounds the stretch vector | Uses an eighth-unit snap band and nearest rounding with half ties toward zero. Completion requires both rounded axes at zero after more than 24 ms. |

In a consistent sign convention the shared shape before rounding is `(initial stretch + 0.31 × outward velocity × t) × exp(−20 × t / 1.6)` for elapsed seconds `t`. In WebCore the velocity sign is converted before the call and the AppKit helper negates its clamped argument inside the equation. This describes a particular edge branch, including its defaults. It cannot explain a change of direction in the middle of a page. The one-dimensional strip in the Metal test wraps around and has no edges.

See Chromium's [exponential path](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/renderer/platform/widget/input/elastic_overscroll_controller_exponential.cc#L11-L69), [controller](https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/renderer/platform/widget/input/elastic_overscroll_controller.cc), WebCore's [edge animation](https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/platform/mac/ScrollAnimationRubberBand.mm#L36-L95) and [scrolling effects][effects]. The Apple configuration defaults are from the local binary. The release source shows the calls out to AppKit.

## What changed on the second Mac

Our [Safari 27.0.1 inspection](data/27.0.1.json) covered the signed app, Safari.framework, WebKit and WebCore at build 22625.1.29.11.28 and AppKit 2775.10.103.1 on macOS 27.0.1 (26A434). A fresh scan matched 70 checks. The [separate device sample](data/curve-27.json) produced the same eight parameters as the desktop. The second app has different code and framework UUIDs. The nearest public WebKit tag used here ends in **11.27**, one revision earlier than the installed build. It is corroborating evidence only.

### A wheel event can select a different curve

The native event constructor zeroes a byte at offset 0x78 in the result. The momentum handler reads the corresponding event byte, compares it to one, and saves the result in its gesture state. If set, both components get a multiplier of **0.9671838283538818** per reference step. That path skips the magnitude calculation, power operation and both gain calls before rejoining the common tail code. The multiplier matches `0.998^(1000/60)` rounded to float32. **Using it to reproduce native trackpad deceleration would pick the other branch.**

The adjacent public tag names source zero [user driven and one automation](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebKit/Shared/WebEvent.h#L49). The [native factory](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebKit/Shared/mac/WebEventFactory.mm#L131-L216) uses the [constructor default](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebKit/Shared/WebWheelEvent.h#L65). Compare [selection](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebKit/WebProcess/WebPage/MomentumEventDispatcher.cpp#L206-L231), the [alternative step](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebKit/WebProcess/WebPage/MomentumEventDispatcher.cpp#L659-L667) and [input conversion](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebKit/Shared/WebEventConversion.cpp#L362-L382). This does not establish the input source of every automation tool. It does explain why an injected gesture cannot validate trackpad feel. The 27 binary retains the sign comparisons, velocity-dependent decay and both carry and spacing tests on the regular path. The compiler inlined several helpers and changed the register assignments.

### A different edge law

WebCore now calls AppKit's hyperbolic conversions. The actual coefficient loads resolve to the AppKit exports named for trackpad (**0.075**) and touch (**0.55**). The load is converted to single precision. The controller selects the latter at input byte value one. This describes the branch and symbol names. The names alone cannot identify an active input device.

For positive viewport extent `L`, coefficient `c` and signed accumulated excess `r`, the forward helper computes

```text
stretch = sign(r) × L × (1 − 1 / (1 + c × |r| / L))
```

The [ordinary per-axis scroll path](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebCore/platform/mac/ScrollingEffectsController.mm#L465-L492) takes the ceiling after this conversion. Its inverse uses `q = |stretch| / L` and the signed magnitude `(L / c) × (1 / (1 − q) − 1)` for `q < 1`. Beyond that domain the code substitutes approximately 999 for the parenthesized term. The forward fallback divides by 20 for a nonpositive extent. The inverse fallback multiplies by 20 when extent or coefficient is nonpositive. The [timed return](https://github.com/WebKit/WebKit/blob/WebKit-7625.1.29.11.27/Source/WebCore/platform/mac/ScrollAnimationRubberBand.mm#L94-L116) still uses the two time-helper calls, quantization and completion guard. Test edge resistance separately from a turn at the center of a document.

On this build `dyld_info` leaves some call sites numeric. [The resolver](apple_stubs.py) only names the relevant selectors and imports. It uses the installed shared cache's read-only file mappings, the published [mapping and slide layouts](https://github.com/apple-oss-distributions/dyld/blob/main/include/mach-o/dyld_cache_format.h) and [shared-cache offset layout](https://github.com/apple-oss-distributions/dyld/blob/main/include/mach-o/fixup-chains.h). For each edge constant the instruction annotation, load address, referenced export and value must agree. No code is injected or executed. No private API is needed by the renderer for this research.

## Implications for this renderer

* Keep direct input on the latest delivered position. Keep signed deltas intact. Do not use a rail’s decayed magnitude as signed scroll velocity. Preserve both components until the scroll container and diagonal policy are known.
* Distinguish a finger reversal, a new contact during a glide, and a natural coast end. Keep a trace of the direction before events are merged. Never replay buffered motion from the old direction after a confirmed catch.
* The current [Glide filter](../src/Glide.h) is causal and limited to native momentum. It bounds lag at 3.5 physical pixels. Resetting it to the accumulated target on a zero-delta recontact could spend that remaining lag in the old direction. This is a **testable risk**. The new probe reports movement from earlier queued packets separately from movement after a contact packet. A confirmed zero-delta catch with the latter movement would justify evaluating a new anchor. Unconditionally dropping the remaining distance would break exact stops.
* Distinguish the spacing of nonzero steps near rest from actual frame losses. Keep fractional positions through coverage and sample once per available frame. Avoid mixing generated inertia with a second native inertia stream. Neither WebKit’s raw thresholds nor Chrome’s wheel-tick conversion are general pixel tuning constants.

## Reproduce the binary inspection

On an Apple silicon Mac with Xcode command line tools, run these commands from the repository. A scan can take a few minutes. Avoid running it during a power benchmark.

```sh
mkdir -p build
codesign --verify --strict --all-architectures /Applications/Safari.app
codesign --verify --strict --all-architectures "/Applications/Google Chrome.app"
python3 physics/inspect_scroll.py --safari --out build/safari.json
python3 physics/points.py --out build/points.json
python3 physics/layers.py --out build/layers.json
python3 physics/inspect_scroll.py --chrome --out build/chrome.json
```

If signing verification fails, exclude that application from the signed evidence. We excluded a second installed Chrome bundle after strict verification reported disallowed file metadata. We did not change it.

Use `--chrome "/path/to/Google Chrome.app"` for an expanded bundle. To inspect the public Stable package without installing, use a fresh directory and check the developer identity first. The download is a moving release.

```sh
dir=$(mktemp -d)
curl -fL https://dl.google.com/chrome/mac/universal/stable/gcem/GoogleChrome.pkg -o "$dir/GoogleChrome.pkg"
shasum -a 256 "$dir/GoogleChrome.pkg"
pkgutil --check-signature "$dir/GoogleChrome.pkg"
```

After confirming the trusted Google LLC package, expand and read it.

```sh
pkgutil --expand-full "$dir/GoogleChrome.pkg" "$dir/stable"
app="$dir/stable/GoogleChrome.pkg/Payload/Google Chrome.app"
codesign --verify --strict --all-architectures "$app"
python3 physics/inspect_scroll.py --chrome "$app" --safari --out "$dir/inspection.json"
```

With the inspected retail version, add `--handoff` to the final command to include all 43 Chrome checks. The extra 32 use the branch layout of that specific release. Keep them off for other builds. The program requires a new output path for each run.

A missing fingerprint exits nonzero. Review the affected function and release source before making a claim about another OS or browser version. The probe never attaches a debugger, hooks input, reads a profile, calls private browser APIs or changes system protections.

Run `python3 physics/audit.py` to check the stored reports and independently recompute the eight coefficients offline. Use `--online` to retrieve and verify the tagged source files against their recorded hashes. This does not rerun binary inspection.

## Get real motion evidence

1. Build the lab or use the Mac kit. Run `./WheelProbe.command --seconds 30` and put the pointer over the lower-right view. After warmup, scroll slowly and then moderately, turn without lifting, catch a coast and reverse, flick several times in one direction, then let one glide end. This only measures the lab window. It writes local relative wheel fields and the associated Metal trace. No global event monitor. The extra field reads are diagnostic work, so leave them off for power comparisons.
2. In [observe.html](observe.html), choose **Go to middle**, then **Start recording**. Use Safari and Chrome separately at the same zoom on the same display. Try the gestures above in **Position only**, then repeat with **Position + passive wheel events**. Use the real trackpad. Keep the tab foreground, avoid edges, leave capture and developer tools off, and alternate browser order. Save each JSON locally if needed. No event synthesis, CSS smooth scrolling, scripted scroll movement or network requests.
3. Inspect `fields-summary.csv` for differences between AppKit and integer CG points, split by count and phase. The four `compatible_` columns compare AppKit on the same event with the two precise point expressions above at an absolute tolerance of 10⁻⁸. `both` and `neither` stay separate. Even a unique match does not identify a live preference. In `turns.csv`, `old_queued_px` came from an earlier packet. `opposed_after_contact_px` came from a sampled contact or later packet. Responses start at delivery of the reversing nonzero delta. The window ends at the next incompatible event, the run end or 150 ms. Ambiguous packet matches and unobserved responses stay in the denominator. `speed.csv` uses complete 100 ms direct-input windows. Empty groups produce no file.
4. The browser page samples [scroll position][top] on [animation callbacks][raf], counts native scroll events and optionally listens for [wheel events][wheel] passively. Each output includes relative timing, CSS positions, optional deltas, viewport dimensions, scale and a summary. Wheel sign turns within 250 ms are inspected for up to 150 ms. Already moving, unresolved and edge cases remain visible. Near-stop gaps cover the preceding 240 ms followed by at least 250 ms quiet. The JSON keeps the count of unchanged position samples between movements. Only windows with at least three nonzero changes in one direction qualify for the shorter-pause count. Listener scheduling or a missing sample can change this count. DOM code cannot identify finger phase, natural momentum end, hardware presentation or photon time. A wheel listener can perturb the path. Do not equate a repeated DOM sample with a dropped drawable.
5. In both tools the descriptive slow and medium cutoffs are 120 and 800 units/s. The native tool bins **input points** and the browser page bins **observed CSS travel**, so compare within one instrument. A human repeating a gesture does not supply identical input. Keep the two modes separate and report the distribution and unresolved cases. If a run is interrupted or the page loses focus, repeat it.

### Which part of a real turn is missing?

A complete turn can start and end at the same position. Counting repeated positions alone cannot distinguish that event from a pause. Both probes can now flag a change of direction inside a sampling interval. They operate at different layers.

* **Native view.** `turn-travel.csv` covers moving intervals between adjacent positive reports inside a single precise direct contact. For each interval the probe sums absolute vertical distances along the delivered Q16 positions, the subset that reached a committed drawable, and the two reported endpoints. It follows the wrap and checks committed positions against the direct target. `before_submission_px` is the first sum minus the second. `after_submission_px` is the second minus the third. Positive values indicate how much path length is missing at each stage. This measures the two legs of a backtrack, so a one-pixel excursion that returns to its start counts as two pixels. The final position can still be correct. `mixed` flags both directions and `returned_to_start` flags complete cancellation. Exclusions include ambiguous packet matches, inconsistent order, target mismatch and long travel that could alias across the wrap. The separate contact and stop tables handle phase boundaries. This measurement starts after AppKit delivery.
* **Browser tab.** In passive mode, the fourth item of each position sample in JSON format 2 is the cumulative wheel listener count. Comparing counts preserves callback order when timestamps tie. `analysis.betweenSamples` records intervals containing vertical pixel wheel movement, both sign totals, their net and the independent CSS position change. Intervals with zoom, nonpixel units or an edge are excluded. Opposite deliveries between samples show that one position difference cannot tell the full wheel history. The browser can move before the listener runs. The page has no access to packets merged before JavaScript, the native phase, the display latch or a physical frame counter. Do not interpret differences between these two probes as relative browser latency.

Neither output uses generated browser gestures. [Native analysis](../lab/wheel_fields.py) · [Browser observer](observe.html)

### Check the observed increments

The page reports the smallest nonzero interior step and counts fractional CSS deltas. It repeats the fractional count after multiplying by the starting `devicePixelRatio`, with a tolerance of 0.00001 in each space. It excludes unchanged samples and movements that touch an edge. Inspect `increments` in the JSON for the whole run, each speed window and each stop. A 0.5 CSS pixel movement at a ratio of two lands on an integer after scaling. These are tests of the reported increments. The page cannot read either engine’s actual layer transform. Keep zoom and display fixed.

### Compare the directions at low speed

Use `point-signs.csv` for repeated input with counts of at least three. It groups precise continuous events by phase class, axis, exact count and absolute nonzero CG point. The two getters must agree. The file retains the two sample counts and signed AppKit means. The sum stays blank if one sign is missing. Zero means symmetry of the means, which can conceal mixed outcomes. The per-event values remain in `fields.csv`. Look at `double_differs` and `compatible_neither` in `fields-summary.csv` before interpreting a difference. The `fixed_` counts are a separate check for sub-unit readings, including nonzero fixed fields on zero point events. The renderer never uses these fields for displacement.

### Read the coast intervals

`coast-gaps.csv` pairs adjacent positive Metal reports in the same coast, including warmup, while both packets are uniquely identifiable. Look at the longest `gap_ms` rows and the corresponding `step_px`.

* `pending` means the image had distance left or the filter still had work. A long interval here deserves a look at the submission and drawable records.
* `new_after_rest` means the previous image reached its target with no pending work. The next target change arrived **after** that report. `before_change_ms` covers the time up to the first new target at the app. `after_change_ms` runs from there to the next reported image. A later packet can supersede an intermediate one.
* `already_due` means a new target had arrived by the earlier report. `unchanged` means there was no new vertical target. `inconsistent_time` marks an event ordered at or beyond its own report. Treat it as a clock or trace issue.

These are intervals between reported images. There is no fixed 120 Hz assumption. AppKit delivery can already include upstream delay or coalescing. An empty interval after rest is different from a missed submission while motion was pending. See [the recorded renderer example](../floor/REPORT.md#can-a-stop-look-uneven-with-no-missing-drawables).

### Read the two end-of-gesture files

* `zero-contact.csv` follows the first precise, zero-displacement `MayBegin` or `Began` within 150 ms of vertical momentum. It retains contacts without a turn. It records whether a `Began` followed, and stops at a fresh displacement, incompatible event, 150 ms or run end. `MayBegin` alone cannot establish finger contact. `old_queued_px` measures forward motion in reports that sampled earlier packets. `continued_px` measures motion in the same direction from reports that already sampled a new packet. `opposite_px` keeps the other direction separate. Missing positive feedback and ambiguous joins get no credit.
* `momentum-end.csv` looks back 240 ms from the last vertical momentum packet with movement, within a single direction and coast. It follows positive reports until the next packet, 250 ms after the end or trace cutoff. It separately reports the largest displacement, the longest interval, steps larger than one physical pixel plus one Q16 unit, backward steps and remaining distance. `last_move_ms` is relative to the last input delivery with displacement. It can be negative if that packet never changes a reported position. A resolved end needs an unambiguous pair, a report matching the end marker and the full quiet interval. An end within one Q16 unit then counts as exact. The table includes unresolved and interrupted observations. A quiet interval cannot prove a natural HID end.

[cocoa]: https://github.com/chromium/chromium/blob/159.0.8154.113/content/app_shim_remote_cocoa/render_widget_host_view_cocoa.mm#L1856-L1936
[build]: https://github.com/chromium/chromium/blob/159.0.8154.113/components/input/web_input_event_builders_mac.mm#L577-L622
[rails]: https://github.com/chromium/chromium/blob/159.0.8154.113/content/browser/renderer_host/input/mouse_wheel_rails_filter_mac.cc#L12-L62
[queue]: https://github.com/chromium/chromium/blob/159.0.8154.113/components/input/mouse_wheel_event_queue.cc#L142-L216
[cc]: https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/common/input/web_mouse_wheel_event.cc#L29-L97
[predict]: https://github.com/chromium/chromium/blob/159.0.8154.113/third_party/blink/renderer/platform/widget/input/scroll_predictor.cc#L75-L95
[web]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/Shared/mac/WebEventFactory.mm#L138-L216
[platform]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/platform/mac/PlatformEventFactoryMac.mm#L679-L691
[eligibility]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/page/WheelEventDeltaFilter.cpp#L56-L77
[filter]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/page/mac/WheelEventDeltaFilterMac.mm#L40-L110
[wc]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/Shared/WebWheelEventCoalescer.cpp#L50-L126
[effects]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebCore/platform/mac/ScrollingEffectsController.mm#L122-L213
[pref]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WTF/Scripts/Preferences/UnifiedWebPreferences.yaml#L5662-L5673
[page]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/UIProcess/WebPageProxy.cpp#L4395-L4436
[remote]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/UIProcess/RemoteLayerTree/mac/RemoteLayerTreeEventDispatcher.mm#L180-L347
[device]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/Shared/mac/ScrollingAccelerationCurveMac.mm
[curve]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/Shared/ScrollingAccelerationCurve.cpp#L87-L113
[dispatcher]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/WebProcess/WebPage/MomentumEventDispatcher.cpp#L56-L237
[history]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/WebProcess/WebPage/MomentumEventDispatcher.h#L147
[tail]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/WebProcess/WebPage/MomentumEventDispatcher.cpp#L414-L547
[decay]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/WebProcess/WebPage/MomentumEventDispatcher.cpp#L568-L646
[refresh]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/WebProcess/WebPage/MomentumEventDispatcher.cpp#L331-L412
[process]: https://github.com/WebKit/WebKit/blob/WebKit-7624.1.16.11.4/Source/WebKit/WebProcess/WebPage/EventDispatcher.cpp
[wheel]: https://developer.mozilla.org/en-US/docs/Web/API/Element/wheel_event
[raf]: https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame
[top]: https://developer.mozilla.org/en-US/docs/Web/API/Element/scrollTop
