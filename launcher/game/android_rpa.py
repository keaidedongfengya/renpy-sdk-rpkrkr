"""Build size-aware Ren'Py RPA shards for Android distributions."""

import json
import os


RPA_TARGET_BYTES = 2 * 1024 * 1024 * 1024
FAST_FOLLOW_LIMIT_BYTES = 1_500_000_000
FAST_FOLLOW_INDEX_RESERVE_BYTES = 32 * 1024 * 1024


def _game_files(game_directory):
    files = []
    source_scripts = []

    for directory, subdirectories, filenames in os.walk(game_directory):
        subdirectories.sort()

        for filename in sorted(filenames):
            path = os.path.join(directory, filename)
            relative_path = os.path.relpath(path, game_directory).replace(os.sep, "/")
            extension = os.path.splitext(filename)[1].lower()
            if filename.casefold() in ("_krkr_backend.log", "krkr.console.log"):
                continue

            if extension == ".rpy":
                source_scripts.append(path)
                continue

            # Ren'Py indexes existing archives by their filesystem path. Keep
            # them as top-level archives instead of nesting an archive inside
            # another one.
            if extension in (".rpa", ".rpi"):
                continue

            # These files may need a filesystem path for native loading or
            # startup handling. Ren'Py's desktop archiver makes the same
            # distinction for executable files and presplash images.
            if extension in (".dll", ".dylib", ".exe", ".pyd", ".so"):
                continue
            lower_path = relative_path.lower()
            is_root_presplash = "/" not in lower_path and lower_path.startswith("presplash") and "." in lower_path
            if lower_path.startswith("rpkrkr_ruffle/") or is_root_presplash:
                continue

            # Keep startup code and its package data in the base app. An
            # archive in a resource pack may not be indexed when imports begin.
            if lower_path.startswith("python-packages/") or extension in (".py", ".pyc", ".rpyc", ".rpymc"):
                continue

            files.append((relative_path, path, os.path.getsize(path)))

    return files, source_scripts


def _partition_files(files, bundle):
    main_files = []
    tail_files = []

    if bundle:
        # Keep any indivisible file that cannot fit in a fast-follow RPA in
        # the main archive. The RPA size follows file boundaries.
        tail_target = FAST_FOLLOW_LIMIT_BYTES - FAST_FOLLOW_INDEX_RESERVE_BYTES
        main_files = [file for file in files if file[2] > tail_target]
        main_names = {file[0] for file in main_files}
    else:
        main_names = set()

    main_size = sum(file[2] for file in main_files)

    for file in files:
        if file[0] in main_names:
            continue

        fits_main_archive = main_size + file[2] <= RPA_TARGET_BYTES
        first_oversized_apk_file = (
            not bundle and not main_files and file[2] > RPA_TARGET_BYTES
        )
        if fits_main_archive or first_oversized_apk_file:
            main_files.append(file)
            main_size += file[2]
        else:
            tail_files.append(file)

    if bundle:
        # Leave room for the RPA index and header, so the final archive also
        # stays under the strict delivery limit.
        tail_target = FAST_FOLLOW_LIMIT_BYTES - FAST_FOLLOW_INDEX_RESERVE_BYTES
    else:
        tail_target = RPA_TARGET_BYTES

    groups = []
    current = []
    current_size = 0

    for file in tail_files:
        if bundle and file[2] > tail_target:
            raise ValueError("A fast-follow RPA contains a file too large to fit: " + file[0])

        if current and current_size + file[2] > tail_target:
            groups.append(current)
            current = []
            current_size = 0

        current.append(file)
        current_size += file[2]

    if current:
        groups.append(current)

    if bundle:
        main_groups = _group_files(main_files, RPA_TARGET_BYTES)
        if not main_groups:
            main_groups = [[]]
    else:
        main_groups = [main_files]

    return main_groups + groups, len(main_groups)


def _partition_tail_files(files, bundle):
    if bundle:
        tail_target = FAST_FOLLOW_LIMIT_BYTES - FAST_FOLLOW_INDEX_RESERVE_BYTES
    else:
        tail_target = RPA_TARGET_BYTES

    groups = []
    current = []
    current_size = 0

    for file in files:
        if bundle and file[2] > tail_target:
            raise ValueError(
                "An existing data.rpa prevents placing this file in a compliant fast-follow RPA: "
                + file[0]
            )

        if current and current_size + file[2] > tail_target:
            groups.append(current)
            current = []
            current_size = 0

        current.append(file)
        current_size += file[2]

    if current:
        groups.append(current)

    return groups


def _group_files(files, target_size):
    groups = []
    current = []
    current_size = 0

    for file in files:
        if current and current_size + file[2] > target_size:
            groups.append(current)
            current = []
            current_size = 0

        current.append(file)
        current_size += file[2]

    if current:
        groups.append(current)

    return groups


def _archive_name(order):
    if order == 0:
        return "data.rpa"
    return "{}data.rpa".format(order)


def _canonicalize_existing_data_archive(game_directory):
    matches = [filename for filename in os.listdir(game_directory) if filename.casefold() == "data.rpa"]
    if len(matches) > 1:
        raise ValueError("Multiple files named data.rpa differ only by case in the Android game directory.")

    if not matches:
        return None

    filename = matches[0]

    source = os.path.join(game_directory, filename)
    if not os.path.isfile(source):
        raise ValueError("A non-file path named data.rpa already exists in the Android game directory.")

    destination = os.path.join(game_directory, "data.rpa")
    if filename != "data.rpa":
        temporary = os.path.join(game_directory, ".android-data-rpa-case-tmp")
        if os.path.exists(temporary):
            raise ValueError("Cannot normalize the existing data.rpa filename safely.")
        os.replace(source, temporary)
        os.replace(temporary, destination)

    return destination


def _available_archive_names(game_directory, count, first_order):
    reserved = {name.casefold() for name in os.listdir(game_directory)}
    names = []
    order = first_order

    while len(names) < count:
        name = _archive_name(order)
        order += 1
        if name.casefold() in reserved:
            continue

        names.append(name)
        reserved.add(name.casefold())

    return names


def _split_group(group):
    if len(group) < 2:
        raise ValueError("An RPA entry cannot be split while respecting the file boundary: " + group[0][0])

    total_size = sum(file[2] for file in group)
    halfway = total_size // 2
    accumulated = 0

    for index, file in enumerate(group[:-1], 1):
        accumulated += file[2]
        if accumulated >= halfway:
            return group[:index], group[index:]

    return group[:-1], group[-1:]


def _write_archive(archive_class, destination, files, reporter, progress_message):
    temporary = destination + ".android-rpa-tmp"
    archive = archive_class(temporary)

    try:
        for index, (name, source, _size) in enumerate(files):
            if reporter is not None:
                reporter.progress(progress_message, index, len(files))
            archive.add(name, source)

        archive.close()
        os.replace(temporary, destination)
    except Exception:
        try:
            archive.f.close()
        except Exception:
            pass
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise


def archive_game(distribution_directory, bundle, archive_class, reporter=None, progress_message="Archiving files..."):
    """Archive Android game resources in ``distribution_directory/game``.

    The generated manifest is consumed by RAPT to route data.rpa to the main
    package and later RPAs to extension APKs or fast-follow packs. Files that
    cannot fit in an AAB fast-follow pack remain archived in install-time assets.
    """
    game_directory = os.path.join(distribution_directory, "game")
    if not os.path.isdir(game_directory):
        raise ValueError("The Android distribution does not contain a game directory.")

    files, source_scripts = _game_files(game_directory)
    existing_data_archive = _canonicalize_existing_data_archive(game_directory)
    if existing_data_archive is None:
        file_groups, main_group_count = _partition_files(files, bundle)
        deliveries = ["main"] * main_group_count + [
            "fast-follow" if bundle else "apk-extension"
        ] * (len(file_groups) - main_group_count)
        first_order = 0
    else:
        if bundle:
            tail_target = FAST_FOLLOW_LIMIT_BYTES - FAST_FOLLOW_INDEX_RESERVE_BYTES
            # An indivisible file that cannot fit in a fast-follow archive
            # stays in the AAB's install-time assets, archived separately.
            base_files = [file for file in files if file[2] > tail_target]
            tail_files = [file for file in files if file[2] <= tail_target]
            base_groups = _group_files(base_files, RPA_TARGET_BYTES)
            tail_groups = _partition_tail_files(tail_files, True)
            file_groups = base_groups + tail_groups
            deliveries = ["main"] * len(base_groups) + ["fast-follow"] * len(tail_groups)
        else:
            file_groups = _partition_tail_files(files, False)
            deliveries = ["apk-extension"] * len(file_groups)
        first_order = 1

    manifest_path = os.path.join(distribution_directory, "rpa-shards.json")

    outputs = []
    committed = False
    try:
        while True:
            archive_names = _available_archive_names(game_directory, len(file_groups), first_order)

            try:
                for order, (name, group) in enumerate(zip(archive_names, file_groups)):
                    destination = os.path.join(game_directory, name)
                    _write_archive(archive_class, destination, group, reporter, progress_message)
                    outputs.append((order, name, destination, os.path.getsize(destination)))
            except Exception:
                for _order, _name, path, _size in outputs:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                outputs.clear()
                raise

            if reporter is not None:
                reporter.progress_done()

            if not bundle:
                break

            oversized_order = next(
                (order for order, _name, _path, size in outputs
                 if deliveries[order] == "fast-follow" and size >= FAST_FOLLOW_LIMIT_BYTES),
                None,
            )
            if oversized_order is None:
                break

            for _order, _name, path, _size in outputs:
                os.remove(path)
            outputs.clear()
            file_groups[oversized_order:oversized_order + 1] = _split_group(file_groups[oversized_order])
            deliveries.insert(oversized_order + 1, deliveries[oversized_order])

        manifest_files = []
        if existing_data_archive is not None:
            manifest_files.append({
                "order": 0,
                "name": "data.rpa",
                "path": "data.rpa",
                "size_bytes": os.path.getsize(existing_data_archive),
                "delivery": "main",
                "generated": False,
            })

        delivery_start = 1 if existing_data_archive is not None else 0
        for order, (_group_order, name, _path, size) in enumerate(outputs, delivery_start):
            manifest_files.append({
                "order": order,
                "name": name,
                "path": name,
                "size_bytes": size,
                "delivery": deliveries[order - delivery_start],
                "generated": True,
            })

        manifest = {
            "version": 1,
            "rpa_target_bytes": RPA_TARGET_BYTES,
            "fast_follow_limit_bytes": FAST_FOLLOW_LIMIT_BYTES if bundle else None,
            "files": manifest_files,
        }

        temporary_manifest = manifest_path + ".tmp"
        with open(temporary_manifest, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(temporary_manifest, manifest_path)
        committed = True

        for _name, path, _size in files:
            os.remove(path)

        for path in source_scripts:
            os.remove(path)

    except Exception:
        if not committed:
            for _order, _name, path, _size in outputs:
                try:
                    os.remove(path)
                except OSError:
                    pass
        for path in (manifest_path + ".tmp",):
            try:
                os.remove(path)
            except OSError:
                pass
        raise

    return manifest
