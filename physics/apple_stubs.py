"""Name the scroll-related numeric calls that dyld_info leaves unresolved on macOS 27.

Read the installed files only. Work in unslid image coordinates. Limit resolution to
the named scroll routines selected by inspect_scroll and the dependencies below.
Format references in physics/README.md.
"""

from pathlib import Path
import re
import struct

CACHE = Path("/System/Volumes/Preboot/Cryptexes/OS/System/Library/dyld")
SELECTORS = frozenset(
    """hasPreciseScrollingDeltas scrollingDeltaX scrollingDeltaY deltaX deltaY
    handleScrollEvent: momentumPhase phase isDirectionInvertedFromDevice
    _unacceleratedScrollingDeltaX _unacceleratedScrollingDeltaY
    filterInputDelta:timestamp:outputDelta:velocity: reset predominantAxisMode
    addDelta:withTimestamp: filteredVelocity
    standardUserDefaults objectForKey: boolForKey: setPosition: _web_setLayerBoundsOrigin:""".split()
)
COEFFICIENT = "_NSScrollingBehaviorHyperbolicCoefficient"
CG = ("CopyIOHIDEvent", "GetDoubleValueField", "GetIntegerValueField")


def dependencies(run, appkit, webcore):
    frameworks = Path("/System/Library/Frameworks")
    sky = Path("/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLight")
    reexports = run(
        "dyld_info", "-exports", frameworks / "CoreGraphics.framework/Versions/A/CoreGraphics"
    )
    aliases = {
        "_SLEvent" + field: "_CGEvent" + field
        for field in CG
        if f"[re-export] _CGEvent{field} (_SLEvent{field} from SkyLight)" in reexports
    }
    imports = {
        sky: set(aliases),
        "/usr/lib/system/libsystem_m.dylib": {"_exp", "_hypotf", "_pow"},
        frameworks / "IOKit.framework/Versions/A/IOKit": {
            "_IOHIDEventGetFloatValue",
            "_IOHIDEventGetScrollMomentum",
            "_IOHIDEventGetTimeStamp",
        },
        frameworks / "JavaScriptCore.framework/Versions/A/JavaScriptCore": {
            "__ZN3WTF13MonotonicTime3nowEv"
        },
        appkit: {
            "__NSHyperbolicElasticDeltaForReboundDelta",
            "__NSHyperbolicReboundDeltaForElasticDelta",
            "__NSElasticDeltaForTimeDelta",
            COEFFICIENT + "Trackpad",
            COEFFICIENT + "Touch",
        },
        webcore: {
            "__ZN7WebCore19getWheelEventDeltasEP7NSEventRfS2_Rb",
            "__ZN7WebCore21WheelEventDeltaFilter28shouldApplyFilteringForEventERKNS_18PlatformWheelEventE",
            "__ZNK7WebCore21WheelEventDeltaFilter27eventCopyWithFilteredDeltasERKNS_18PlatformWheelEventE",
            "__ZNK7WebCore21WheelEventDeltaFilter21eventCopyWithVelocityERKNS_18PlatformWheelEventE",
        },
        "/usr/lib/libc++.1.dylib": {"__ZNSt3__16__sortIRNS_6__lessIffEEPfEEvT0_S5_T_"},
    }
    names = {}
    for binary, symbols in imports.items():
        text = run("dyld_info", "-segments", binary)
        (image,) = re.findall(r"^\s*(0x[0-9a-fA-F]+)\s+__TEXT\s+", text, re.M)
        for line in run("dyld_info", "-exports", binary).splitlines():
            fields = line.split()
            if len(fields) == 2 and fields[0].startswith("0x") and fields[1] in symbols:
                names[int(image, 16) + int(fields[0], 16)] = aliases.get(fields[1], fields[1])
    return names


def mappings():
    for p in sorted(CACHE.glob("dyld_shared_cache_arm64e*")):
        if not re.fullmatch(
            r"dyld_shared_cache_arm64e(?:\.\d+(?:\.dyld(?:data|readonly|linkedit))?)?", p.name
        ):
            continue
        with p.open("rb") as f:
            magic, header_size = struct.unpack("<16sI", f.read(20))
            if magic.rstrip(b"\0") != b"dyld_v1  arm64e" or header_size < 320:
                raise ValueError("Unrecognized dyld header")
            f.seek(312)  # dyld_cache_header.mappingWithSlideOffset and Count
            offset, count = struct.unpack("<II", f.read(8))
            if not 0 < count < 5000:
                raise ValueError("Invalid dyld mapping count")
            f.seek(offset)
            for _ in range(count):
                start, size, pos, slide, length, _, _, _ = struct.unpack("<6Q2I", f.read(56))
                if size:
                    yield start, start + size, p, pos, slide if length >= 24 else None


def read(regions, address, size, pointer=False):
    for low, high, path, offset, slide in regions:
        if low <= address and address + size <= high:
            with path.open("rb") as f:
                f.seek(offset + address - low)
                data = f.read(size)
                if len(data) != size:
                    raise ValueError("Short read in scroll inspection")
                if not pointer:
                    return data
                if slide is None or size != 8 or address % 8:
                    return None
                f.seek(slide)
                version, _, _, _, base = struct.unpack("<IIIIQ", f.read(24))
                if version == 5 and base == min(m[0] for m in regions):
                    # v5 shared-cache pointers put the runtime offset in the low 34 bits.
                    return base + (int.from_bytes(data, "little") & ((1 << 34) - 1))
                return None
    raise ValueError("Scroll reference outside the expected shared cache")


def resolve(regions, target, exports):
    x, y, z, tail = struct.unpack("<4I", read(regions, target, 16))
    reg = x & 31
    if x & 0x9F000000 != 0x90000000 or y & 0xFFC003FF != 0x91000000 | reg << 5 | reg:
        return None
    # Adjacent ADRP and ADD on the same register.
    page = ((x >> 5) & 0x7FFFF) << 2 | ((x >> 29) & 3)
    if page >= 0x100000:
        page -= 0x200000
    address = (target & ~4095) + page * 4096 + ((y >> 10) & 4095)
    if reg == 1 and z & 0xFC000000 == 0x14000000 and tail == 0xD4200020:
        raw = read(regions, address, 96)
        selector = raw.partition(b"\0")[0].decode("ascii", "replace")
        if selector in SELECTORS:
            return "_objc_msgSend$" + selector
    if reg == 17 and z == 0xF9400230 and tail == 0xD71F0A11:
        return exports.get(read(regions, address, 8, pointer=True))
    return None


def resolve_scroll_stubs(files, run, appkit, webcore):
    regions = list(mappings())
    exports = dependencies(run, appkit, webcore)
    cache = {}
    for methods in files:
        for ops in methods.values():
            for index, op in enumerate(ops):
                m = re.fullmatch(r"(bl|b) (0x[0-9a-f]+)", op)
                if m:
                    key = int(m[2], 16)
                    if key not in cache:
                        cache[key] = resolve(regions, key, exports)
                    if cache[key]:
                        ops[index] = m[1] + " " + cache[key]
    return referenced_coefficients(regions, exports, files[3])


def referenced_coefficients(regions, exports, webcore):
    """Require agreement of the load annotation, slot, target export and referenced value."""
    values = {}
    for name, ops in webcore.items():
        if "ScrollingEffectsController16handleWheelEvent" not in name:
            continue
        for op, load in zip(ops, ops[1:]):
            base = re.fullmatch(r"adrp (x\d+), -?\d+ ; (0x[\da-f]+)", op)
            pointer = re.fullmatch(r"ldr (x\d+), \[(x\d+), #(0x[\da-f]+)\] ; (\w+)", load)
            if not (base and pointer and base[1] == pointer[1] == pointer[2]):
                continue
            label = pointer[4]
            if label in (COEFFICIENT + "Trackpad", COEFFICIENT + "Touch"):
                slot = int(base[2], 16) + int(pointer[3], 16)
                data = read(regions, slot, 8, pointer=True)
                if exports.get(data) != label:
                    raise ValueError("AppKit coefficient reference changed")
                values[label[len(COEFFICIENT) :]] = struct.unpack("<d", read(regions, data, 8))[0]
    return values
