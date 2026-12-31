"""Link the SDK's pinned SQLite build into the Renios Xcode project."""

from pathlib import Path
from shutil import copy2
from zipfile import ZipFile

from ios_native_package import configure_options, stage_archives


_LIBRARY = "librpkrkr_sqlite3.a"
_LIBRARY_PATH = "$(SRCROOT)/RPKRSQLite/$(PLATFORM_NAME)"
_LINK_FLAGS = ("-lrpkrkr_sqlite3", "-Wl,-u,_rpkrkr_sqlite_symbol")


def add_ios_host(sdk, project, xcode_project):
    if not (Path(project) / "game/python-packages/rpkrkr/plugins/legacy_sqlite.py").is_file():
        return

    import xcodeprojer

    xcode_project = Path(xcode_project)
    main = xcode_project / "main.c"
    pbxproj, = xcode_project.glob("*.xcodeproj/project.pbxproj")
    source = Path(sdk) / "rpkrkr_sqlite/ios"
    bridge = "RPKRSQLite.inc"

    root, _ = xcodeprojer.parse(pbxproj.read_text(encoding="utf-8"))
    objects = root["objects"]
    targets = [item for item in objects.values()
               if item.get("productType") == "com.apple.product-type.application"]
    if not targets:
        raise ValueError("Renios Xcode project is missing its application target")
    prebuilt = stage_archives(source, xcode_project / "RPKRSQLite", _LIBRARY)

    changed = False
    for target in targets:
        for config in objects[target["buildConfigurationList"]]["buildConfigurations"]:
            settings = objects[config]["buildSettings"]
            if prebuilt:
                changed |= configure_options(settings, "LIBRARY_SEARCH_PATHS", (_LIBRARY_PATH,))
                changed |= configure_options(settings, "OTHER_LDFLAGS", ("-Wl,-export_dynamic", *_LINK_FLAGS))
            else:
                changed |= configure_options(settings, "LIBRARY_SEARCH_PATHS", obsolete=(_LIBRARY_PATH,))
                changed |= configure_options(settings, "OTHER_LDFLAGS", ("-Wl,-export_dynamic",), _LINK_FLAGS)

    content = main.read_bytes()
    include = f'#include "{bridge}"'.encode("ascii")
    lines = content.splitlines(keepends=True)
    if prebuilt:
        updated = b"".join(line for line in lines if line.strip() != include)
    else:
        with ZipFile(source / "sqlite-amalgamation-3500400.zip") as archive:
            sqlite = archive.read("sqlite-amalgamation-3500400/sqlite3.c")
        (xcode_project / "RPKRSQLite3.c").write_bytes(sqlite)
        copy2(source / bridge, xcode_project / bridge)
        updated = content if any(line.strip() == include for line in lines) else content + b"\n" + include + b"\n"
    if updated != content:
        main.write_bytes(updated)
    if changed:
        pbxproj.write_bytes(xcodeprojer.unparse(root, format="xcode", projectname=pbxproj.parent.stem))
