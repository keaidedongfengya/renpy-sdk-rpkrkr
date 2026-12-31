"""Include the optional TJS kernels in an exported Renios project."""

from pathlib import Path
from shutil import copyfile

from layer_pixels_package import _update_options


_LIBRARY = "librpkrkr_tjs.a"
_PLATFORMS = ("iphoneos", "iphonesimulator")
_SYMBOLS = ("rpkrkr_tjs_abi", "rpkrkr_tjs_scan_common")
_OPTIONAL_SYMBOLS = ("rpkrkr_tjs_scan_literals_v2", "rpkrkr_tjs_escape_c", "rpkrkr_tjs_eval_run", "rpkrkr_tjs_vm_packet",
                     "rpkrkr_tjs_host_eval_v1", "rpkrkr_tjs_host_vm_v1", "rpkrkr_tjs_host_vm_v2")


def _link_symbols(source):
    archives = tuple((source / platform / _LIBRARY).read_bytes() for platform in _PLATFORMS)
    return _SYMBOLS + tuple(
        name for name in _OPTIONAL_SYMBOLS
        if all(("_" + name + "\0").encode("ascii") in archive for archive in archives)
    )


def add_ios_host(sdk, project, dist):
    source = Path(sdk) / "rpkrkr_tjs" / "ios"
    module = Path(project) / "game/python-packages/rpkrkr/tjs/source_native.py"
    if not module.is_file() or not all((source / platform / _LIBRARY).is_file() for platform in _PLATFORMS):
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
        destination = xcode_project / "RPKRTJS" / platform / _LIBRARY
        destination.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source / platform / _LIBRARY, destination)

    search_path = ("$(SRCROOT)/RPKRTJS/$(PLATFORM_NAME)",)
    link_symbols = _link_symbols(source)
    flags = ("-lrpkrkr_tjs", "-Wl,-export_dynamic", *("-Wl,-u,_" + symbol for symbol in link_symbols))
    obsolete = tuple("-Wl,-u,_" + symbol for symbol in _OPTIONAL_SYMBOLS if symbol not in link_symbols)
    changed = False
    for target in targets:
        for config in objects[target["buildConfigurationList"]]["buildConfigurations"]:
            settings = objects[config]["buildSettings"]
            for key, options, dropped in (("LIBRARY_SEARCH_PATHS", search_path, ()),
                                           ("OTHER_LDFLAGS", flags, obsolete)):
                for setting in (key, *(name for name in settings if name.startswith(key + "["))):
                    changed |= _update_options(settings, setting, options, dropped)

    if changed:
        pbxproj.write_bytes(xcodeprojer.unparse(root, format="xcode", projectname=pbxproj.parent.stem))
    return True
