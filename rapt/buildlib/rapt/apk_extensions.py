"""Build no-launcher APK modules for additional Android RPA archives."""

import html
import json
import os
import re
import shutil

import jinja2

from . import plat


_MODULE_PREFIX = "rpkrkrRpaExt"
_SETTINGS_BEGIN = "// rpkrkr APK resource extension modules begin"
_SETTINGS_END = "// rpkrkr APK resource extension modules end"
_MANIFEST_BEGIN = "<!-- rpkrkr APK resource extension packages begin -->"
_MANIFEST_END = "<!-- rpkrkr APK resource extension packages end -->"
_CONSTANTS_BEGIN = "    // rpkrkr APK resource extension packages begin"
_CONSTANTS_END = "    // rpkrkr APK resource extension packages end"


def _render(template_name, values):
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(plat.path("")),
        autoescape=lambda filename: filename.endswith(".xml"),
    )
    return environment.get_template(template_name).render(**values)


def _gradle_string(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\r", "\\r").replace("\n", "\\n")


def _shards(directory):
    manifest_path = os.path.join(directory, "rpa-shards.json")
    if not os.path.isfile(manifest_path):
        return []

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    files = manifest.get("files")
    if manifest.get("version") != 1 or not isinstance(files, list) or any(not isinstance(item, dict) for item in files):
        raise ValueError("Unsupported Android RPA shard manifest")

    ordered = sorted(files, key=lambda item: item.get("order", -1))
    if [item.get("order") for item in ordered] != list(range(len(ordered))):
        raise ValueError("Android RPA shard order must be contiguous from zero")

    main = [item for item in ordered if item.get("delivery") == "main"]
    if len(main) != 1 or main[0].get("name") != "data.rpa" or main[0].get("path") != "data.rpa":
        raise ValueError("The main Android package must contain data.rpa")
    if any(item.get("delivery") not in ("main", "apk-extension") for item in ordered):
        raise ValueError("This APK build contains a non-APK RPA delivery type")

    result = []
    for shard in ordered:
        if shard.get("delivery") != "apk-extension":
            continue

        relative = shard.get("path")
        if not isinstance(relative, str) or not relative or os.path.isabs(relative):
            raise ValueError("Invalid Android RPA extension path")

        normalized = relative.replace("\\", "/")
        parts = normalized.split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise ValueError("Invalid Android RPA extension path")

        source = os.path.realpath(os.path.join(directory, "game", *parts))
        game_root = os.path.realpath(os.path.join(directory, "game"))
        if os.path.commonpath((game_root, source)) != game_root or not os.path.isfile(source):
            raise ValueError("Android RPA extension is missing or outside the game directory: " + relative)

        if not normalized.lower().endswith(".rpa"):
            raise ValueError("Android resource extensions must be RPA files: " + relative)

        size = os.path.getsize(source)
        if type(shard.get("size_bytes")) is not int or shard["size_bytes"] != size:
            raise ValueError("Android RPA extension size changed: " + relative)

        result.append({
            "name": shard.get("name") or os.path.basename(normalized),
            "path": normalized,
            "source": source,
        })

    return result


def _write_settings_includes(settings_path, modules):
    with open(settings_path, "r", encoding="utf-8") as f:
        text = f.read()

    marker = re.compile(
        rf"(?ms)^\s*{re.escape(_SETTINGS_BEGIN)}\s*$.*?^\s*{re.escape(_SETTINGS_END)}\s*$\s*"
    )
    text = marker.sub("", text)

    if modules:
        include_names = ", ".join("':" + module + "'" for module in modules)
        block = f"\n{_SETTINGS_BEGIN}\ninclude {include_names}\n{_SETTINGS_END}\n"
        text = text.rstrip() + "\n" + block

    with open(settings_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _write_manifest_queries(manifest_path, packages):
    with open(manifest_path, "r", encoding="utf-8") as f:
        text = f.read()

    marker = re.compile(
        rf"(?ms)^\s*{re.escape(_MANIFEST_BEGIN)}\s*<queries>.*?</queries>\s*{re.escape(_MANIFEST_END)}\s*"
    )
    text = marker.sub("", text)

    if packages:
        package_lines = "\n".join(
            f'    <package android:name="{html.escape(package, quote=True)}" />'
            for package in packages
        )
        block = f"\n  {_MANIFEST_BEGIN}\n  <queries>\n{package_lines}\n  </queries>\n  {_MANIFEST_END}\n"
        opening = re.search(r"<manifest\b[^>]*>", text)
        if opening is None:
            raise ValueError("Android app manifest has no manifest root element")
        text = text[:opening.end()] + block + text[opening.end():]

    with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _write_constants(constants_path, packages):
    with open(constants_path, "r", encoding="utf-8") as f:
        text = f.read()

    marker = re.compile(
        rf"(?ms)^\s*{re.escape(_CONSTANTS_BEGIN)}\s*$.*?^\s*{re.escape(_CONSTANTS_END)}\s*$\s*"
    )
    text = marker.sub("", text)
    text = re.sub(
        r"(?m)^\s*public static String\[\] rpaExtensionPackages\s*=\s*\{[^\n]*\};\s*\n?",
        "",
        text,
    )

    values = ", ".join('"' + package.replace('\\', '\\\\').replace('"', '\\"') + '"'
                        for package in packages)
    block = (
        f"{_CONSTANTS_BEGIN}\n"
        f"    public static String[] rpaExtensionPackages = {{ {values} }};\n"
        f"{_CONSTANTS_END}\n"
    )

    closing = text.rfind("}")
    if closing < 0:
        raise ValueError("Generated Android Constants.java has no class body")

    text = text[:closing].rstrip() + "\n\n" + block + text[closing:]
    with open(constants_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def prepare_apk_extension_modules(directory, config):
    """Create one signed, no-launcher Gradle app module for each APK extension RPA.

    `directory` is the assets directory returned by RAPT's `split_renpy`.
    Its shard manifest is `rpa-shards.json`, and each RPA path is relative to
    `game/`. The returned records describe the generated package and APK paths.
    """

    extensions = _shards(directory)
    project_root = plat.path("project")

    for name in os.listdir(project_root):
        if re.fullmatch(_MODULE_PREFIX + r"\d+", name):
            module_path = os.path.realpath(os.path.join(project_root, name))
            if os.path.commonpath((os.path.realpath(project_root), module_path)) == os.path.realpath(project_root):
                shutil.rmtree(module_path)

    modules = []
    packages = []
    records = []

    for index, shard in enumerate(extensions, 1):
        module = _MODULE_PREFIX + str(index)
        package = config.package + ".rpkrkr.rpa" + str(index)
        if len(package) > 255 or any(len(part) > 63 for part in package.split(".")):
            raise ValueError("Android package name is too long for RPA extension APKs")

        module_path = os.path.join(project_root, module)
        assets_path = os.path.join(module_path, "src", "main", "assets", "game", *shard["path"].split("/"))
        os.makedirs(os.path.dirname(assets_path), 0o777, exist_ok=True)
        shutil.copy2(shard["source"], assets_path)

        label = f"{config.name} Resources {index}"
        values = {
            "package": package,
            "version_code": int(config.numeric_version),
            "version_name": _gradle_string(config.version),
            "label": label,
        }
        os.makedirs(os.path.join(module_path, "src", "main"), 0o777, exist_ok=True)
        with open(os.path.join(module_path, "build.gradle"), "w", encoding="utf-8", newline="\n") as f:
            f.write(_render("templates/apk-extension-build.gradle", values))
        with open(os.path.join(module_path, "src", "main", "AndroidManifest.xml"), "w", encoding="utf-8", newline="\n") as f:
            f.write(_render("templates/apk-extension-AndroidManifest.xml", values))

        modules.append(module)
        packages.append(package)
        records.append({
            "index": index,
            "module": module,
            "package": package,
            "rpa_name": shard["name"],
            "apk_path": os.path.join("project", module, "build", "outputs", "apk", "release", module + "-release.apk"),
        })

    _write_settings_includes(plat.path("project/settings.gradle"), modules)
    _write_manifest_queries(plat.path("project/app/src/main/AndroidManifest.xml"), packages)
    _write_constants(plat.path("project/renpyandroid/src/main/java/org/renpy/android/Constants.java"), packages)

    return records
