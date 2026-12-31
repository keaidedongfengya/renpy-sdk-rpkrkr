"""Stage precompiled iOS archives and update Renios build settings."""

from shutil import copyfile

from layer_pixels_package import _update_options


_PLATFORMS = ("iphoneos", "iphonesimulator")


def stage_archives(source, destination, library):
    if not all((source / platform / library).is_file() for platform in _PLATFORMS):
        return False
    for platform in _PLATFORMS:
        output = destination / platform / library
        output.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source / platform / library, output)
    return True


def configure_options(settings, key, options=(), obsolete=()):
    changed = False
    for name in (key, *(name for name in settings if name.startswith(key + "["))):
        if options or name in settings:
            changed |= _update_options(settings, name, options, obsolete)
    return changed
