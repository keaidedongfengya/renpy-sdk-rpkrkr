"""Link the SDK's AlphaMovie static library into a Renios application."""

from pathlib import Path
from shutil import copyfile, copytree, rmtree


def add_ios_host(sdk, project, dist):
    if not (Path(project) / "game/python-packages/rpkrkr/plugins/_alphamovie_decoder.py").is_file():
        return

    import xcodeprojer

    dist = Path(dist)
    xcode_project = dist.parent
    pbxproj, = xcode_project.glob("*.xcodeproj/project.pbxproj")
    root, _ = xcodeprojer.parse(pbxproj.read_text(encoding="utf-8"))
    objects = root["objects"]
    targets = [target for target in objects.values()
               if target.get("productType") == "com.apple.product-type.application"]
    if not targets:
        raise ValueError("Renios Xcode project is missing its application target")

    source = Path(sdk) / "rpkrkr_alphamovie/ios"
    assets = xcode_project / "RPKRAlphaMovie"
    rmtree(assets, ignore_errors=True)
    for platform in ("iphoneos", "iphonesimulator"):
        copytree(source / platform, assets / platform, dirs_exist_ok=True)
    notices = "rpkrkr-alphamovie-notices.txt"
    copyfile(source / notices, dist / "game" / notices)

    symbols = ("open", "close", "get_info", "get_packet", "decode_packet", "error_text")
    flags = ["-lrpkrkr_alphamovie", "-Wl,-export_dynamic",
             *("-Wl,-u,_rpkrkr_amv_" + name for name in symbols)]
    def append_options(settings, key, options):
        value = settings.get(key, ["$(inherited)"])
        if isinstance(value, str):
            settings[key] = value + "".join(" " + option for option in options if option not in value.split())
        else:
            settings[key] = value + [option for option in options if option not in value]

    library_path = "$(SRCROOT)/RPKRAlphaMovie/$(PLATFORM_NAME)"

    def remove_architecture_specific_path(settings, key):
        value = settings.get(key)
        if isinstance(value, str):
            settings[key] = " ".join(
                item for item in value.split()
                if item != "$(SRCROOT)/RPKRAlphaMovie/$(PLATFORM_NAME)-$(CURRENT_ARCH)"
            )
        elif isinstance(value, list):
            settings[key] = [
                item for item in value
                if item != "$(SRCROOT)/RPKRAlphaMovie/$(PLATFORM_NAME)-$(CURRENT_ARCH)"
            ]

    for target in targets:
        for key in objects[target["buildConfigurationList"]]["buildConfigurations"]:
            settings = objects[key]["buildSettings"]
            remove_architecture_specific_path(settings, "LIBRARY_SEARCH_PATHS")
            append_options(settings, "LIBRARY_SEARCH_PATHS", [library_path])
            append_options(settings, "OTHER_LDFLAGS", flags)
            for name in tuple(settings):
                if name.startswith("LIBRARY_SEARCH_PATHS["):
                    remove_architecture_specific_path(settings, name)
                    append_options(settings, name, [library_path])
                elif name.startswith("OTHER_LDFLAGS["):
                    append_options(settings, name, flags)

    pbxproj.write_bytes(xcodeprojer.unparse(root, format="xcode", projectname=pbxproj.parent.stem))
