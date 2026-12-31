"""Include the SDK's pinned Ruffle release in KiriKiri game distributions."""

from pathlib import Path
from shutil import copy2


def _has_krflash(project):
    return (Path(project) / "game/python-packages/rpkrkr/plugins/krflash.py").is_file()


def _files(sdk, target):
    root = Path(sdk) / "rpkrkr_ruffle" / target
    files = [(source.relative_to(root).as_posix(), source)
             for source in sorted(root.rglob("*")) if source.is_file()]
    if not files:
        raise FileNotFoundError("Ruffle SDK component is missing: " + str(root))
    return files


def add_native_files(sdk, project, file_lists, add_file):
    if not _has_krflash(project):
        return
    targets = (
        ("windows", "windows", "game/rpkrkr_ruffle/windows"),
        ("windows", "windows-host", "game/rpkrkr_ruffle/windows-host"),
        ("windows", "web", "game/rpkrkr_ruffle/web"),
        ("linux", "linux-x86_64", "game/rpkrkr_ruffle/linux-x86_64"),
        ("linux_arm", "linux-aarch64", "game/rpkrkr_ruffle/linux-aarch64"),
        ("linux", "web", "game/rpkrkr_ruffle/web"),
        ("linux_arm", "web", "game/rpkrkr_ruffle/web"),
        ("mac", "macos", "game/rpkrkr_ruffle/macos"),
        ("mac", "macos-python", "game/rpkrkr_ruffle/macos-python"),
        ("mac", "web", "game/rpkrkr_ruffle/web"),
        ("android", "web", "android-rpkrkr-ruffle"),
        ("ios", "web", "game/rpkrkr_ruffle/web"),
    )
    for file_list, target, destination in targets:
        if file_list not in file_lists:
            continue
        for relative, source in _files(sdk, target):
            if source.suffix == ".cs":
                continue
            executable = (source.suffix == ".exe" or source.name in ("ruffle", "chrome-headless-shell")
                          or "/MacOS/" in relative)
            add_file(file_list, destination + "/" + relative, str(source), executable=executable)


def add_web_files(sdk, project, destination, html):
    if not _has_krflash(project):
        return html
    target = Path(destination) / "rpkrkr-ruffle"
    for relative, source in _files(sdk, "web"):
        if relative in ("native.html", "native.js"):
            continue
        output = target / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        copy2(source, output)
    end_head = html.lower().find("</head>")
    if end_head < 0:
        raise ValueError("Ren'Py Web template is missing </head>.")
    return (html[:end_head] + '<script src="./rpkrkr-ruffle/ruffle.js"></script>\n' + html[end_head:])


def add_ios_host(sdk, project, xcode_project):
    if not _has_krflash(project):
        return
    xcode_project = Path(xcode_project)
    # VideoPlayer.m is an existing translation unit in Renios.
    player = xcode_project / "VideoPlayer.m"
    if not player.is_file():
        raise FileNotFoundError("Renios is missing VideoPlayer.m: " + str(player))
    bridge = "RPKRRuffle.inc"
    copy2(Path(sdk) / "rpkrkr_ruffle" / "ios-host" / bridge, xcode_project / bridge)
    include = ('\n#import "' + bridge + '"\n').encode("ascii")
    content = player.read_bytes()
    if include.strip() not in content:
        with player.open("ab") as stream:
            stream.write(include)
