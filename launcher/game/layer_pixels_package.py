"""Include the optional exact pixel kernels in an exported Renios project."""

from pathlib import Path
import re
from shutil import copyfile


_LIBRARY = "librpkrkr_layer_pixels.a"
_PLATFORMS = ("iphoneos", "iphonesimulator")
_SYMBOLS = (
    "abi", "rgb", "opaque_over", "alpha", "nearest", "box_blur",
)
_OPTIONAL_SYMBOLS = ("additive", "affine", "photoshop", "photoshop_soft_light", "grayscale", "gamma", "fill",
                     "mask", "box_blur_workspace", "bilinear", "over", "weighted", "glyph_paint", "glyph_shadow",
                     "alpha_box_u8", "png_unfilter", "bmp_dither",
                     "layer_alpha_over_fixed", "convert_alpha", "flip_horizontal", "nine_patch", "straight_alpha_for_blit",
                     "mapped_lerp",
                     "extrans_spans", "extrans_ripple", "color_key", "diff_rgba", "fast_shrink", "lightness_rgb", "stretch_copy_aa", "perspective_spans", "shrink_copy", "modulate_rgba", "btoa_rect", "ooze_color", "draw_bitmap_rgba", "weighted_resample")


def _update_options(settings, key, options, obsolete=()):
    value = settings.get(key, ["$(inherited)"])
    if isinstance(value, str):
        original = value
        for option in obsolete:
            value = re.sub(r"(?<!\S)" + re.escape(option) + r"(?=\s|$)[ \t]*", "", value)
        if value != original:
            value = value.rstrip()
        merged = value + "".join(" " + option for option in options if option not in value.split())
    else:
        value = [option for option in value if option not in obsolete]
        merged = value + [option for option in options if option not in value]
    changed = settings.get(key) != merged
    settings[key] = merged
    return changed


def _link_symbols(source):
    archives = tuple((source / platform / _LIBRARY).read_bytes() for platform in _PLATFORMS)
    optional = tuple(name for name in _OPTIONAL_SYMBOLS
                     if all(("_rpkrkr_pixels_" + name + "\0").encode("ascii") in archive
                            for archive in archives))
    return _SYMBOLS + optional


def add_ios_host(sdk, project, dist):
    source = Path(sdk) / "rpkrkr_layer_pixels" / "ios"
    module = Path(project) / "game/python-packages/rpkrkr/tjs/layer_pixels_native.py"
    if not module.is_file() or not all((source / platform / _LIBRARY).is_file()
                                           for platform in _PLATFORMS):
        return False

    import xcodeprojer

    xcode_project = Path(dist).parent
    pbxproj, = xcode_project.glob("*.xcodeproj/project.pbxproj")
    root, _ = xcodeprojer.parse(pbxproj.read_text(encoding="utf-8"))
    objects = root["objects"]
    targets = [target for target in objects.values()
               if target.get("productType") == "com.apple.product-type.application"]
    if not targets:
        raise ValueError("Renios Xcode project is missing its application target")

    for platform in _PLATFORMS:
        destination = xcode_project / "RPKRLayerPixels" / platform / _LIBRARY
        destination.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source / platform / _LIBRARY, destination)

    search_path = ("$(SRCROOT)/RPKRLayerPixels/$(PLATFORM_NAME)",)
    symbols = _link_symbols(source)
    flags = ("-lrpkrkr_layer_pixels", "-Wl,-export_dynamic",
             *("-Wl,-u,_rpkrkr_pixels_" + name for name in symbols))
    obsolete = ("-Wl,-u,_rpkrkr_pixels_layer_alpha_over",
                *("-Wl,-u,_rpkrkr_pixels_" + name for name in _OPTIONAL_SYMBOLS if name not in symbols))
    changed = False
    for target in targets:
        for config in objects[target["buildConfigurationList"]]["buildConfigurations"]:
            settings = objects[config]["buildSettings"]
            changed |= _update_options(settings, "LIBRARY_SEARCH_PATHS", search_path)
            changed |= _update_options(settings, "OTHER_LDFLAGS", flags, obsolete)
            # A conditional setting may replace the unconditional one.
            for name in tuple(settings):
                if name.startswith("LIBRARY_SEARCH_PATHS["):
                    changed |= _update_options(settings, name, search_path)
                elif name.startswith("OTHER_LDFLAGS["):
                    changed |= _update_options(settings, name, flags, obsolete)

    if changed:
        pbxproj.write_bytes(xcodeprojer.unparse(root, format="xcode", projectname=pbxproj.parent.stem))
    return True
