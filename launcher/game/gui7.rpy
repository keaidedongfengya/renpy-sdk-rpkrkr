# Copyright 2004-2026 Tom Rothamel <pytom@bishoujo.us>
#
# Permission is hereby granted, free of charge, to any person
# obtaining a copy of this software and associated documentation files
# (the "Software"), to deal in the Software without restriction,
# including without limitation the rights to use, copy, modify, merge,
# publish, distribute, sublicense, and/or sell copies of the Software,
# and to permit persons to whom the Software is furnished to do so,
# subject to the following conditions:
#
# The above copyright notice and this permission notice shall be
# included in all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
# EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
# MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
# NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
# LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
# OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
# WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

define gui.project_system_font = None
define gui.asian = False

# This is set in new_project before new_template_project is called,
# and provides the full path to the template project.
default gui_template_path = None

define LIBS_TXT = _("""\
The game/libs/ directory is meant for third-party libraries that ask to be
put in game/libs.

When this file (game/libs/libs.txt) is present, Ren'Py will load all files
in libs before any other file in game/, and will ignore the first directory
name under game/libs when determining the order to load files.
""")

init -1 python:

    import gui7
    from gui7 import translate_define, translate_copy, translate_code

    import os

    from store import config

    #: 上一次 _krkr_ask_xp3 的失败原因（诊断用）。
    #: 用 dict 存：gui7.rpy 顶层 init python 的赋值会进 store，
    #: 裸变量在多处读写时容易丢，dict 稳定。
    _krkr_xp3_status = dict(error=None)

    def _krkr_ask_xp3():
        """
        打开系统文件对话框，供用户选择 KiriKiri 游戏的 EXE 或 XP3。

        取消 / 失败时返回 None。

        实现优先用 Win32 的 GetOpenFileNameW：
          * 不依赖 renpy.tfd —— 官方文档把 tfd 标为 undocumented，且计划
            2027 年中移除，不宜作为长期依赖。
          * 直接用 comdlg32，任何 Windows 版本都可用。

        非 Windows 平台才回退 renpy.tfd（它编译进 librenpython.dll，
        __file__ == "built-in"，裸 Python import 不到）。

        自动化测试用 KRRR_TEST_NO_XP3_DIALOG=1 跳过弹窗。
        """
        _krkr_xp3_status["error"] = None
        if os.environ.get("KRRR_TEST_NO_XP3_DIALOG"):
            return None

        title = __("Select a KRKR Game EXE or XP3")
        desc = __("KRKR Game Files (EXE, XP3)")

        if renpy.windows:
            path, err = _krkr_win_open_dialog(title, desc)
            if path:
                _krkr_xp3_status["error"] = None
                return path
            _krkr_xp3_status["error"] = err
            # 用户主动取消（CommDlgExtendedError 为 0）时不要再尝试别的对话框
            if err == "cancelled":
                return None

        # 非 Windows，或 Win32 调用本身失败（不是取消）
        path, err = _krkr_tfd_open_dialog(title, desc)
        if path:
            _krkr_xp3_status["error"] = None
            return path
        if _krkr_xp3_status["error"] is None:
            _krkr_xp3_status["error"] = err
        return None

    def _krkr_win_open_dialog(title, desc):
        """
        用 comdlg32!GetOpenFileNameW 选 EXE 或 XP3。

        返回 (path, error)：
          * 成功      -> (路径, None)
          * 用户取消  -> (None, "cancelled")
          * 调用失败  -> (None, "win32: <说明>")

        结构体必须和 Windows 的 OPENFILENAMEW 逐字段对齐 —— x64 上是 152 字节。
        少写 hInstance / pvReserved / dwReserved / FlagsEx 会变成 128 字节，
        GetOpenFileNameW 直接返回 0，CommDlgExtendedError() 给 0x1
        (CDERR_STRUCTSIZE)，对话框根本不出现且没有任何提示。
        """

        try:
            import ctypes
            from ctypes import wintypes
        except Exception as e:
            return None, "ctypes: %r" % (e,)

        class OPENFILENAMEW(ctypes.Structure):
            _fields_ = [
                ("lStructSize", wintypes.DWORD),
                ("hwndOwner", wintypes.HWND),
                ("hInstance", wintypes.HINSTANCE),
                ("lpstrFilter", wintypes.LPCWSTR),
                ("lpstrCustomFilter", wintypes.LPWSTR),
                ("nMaxCustFilter", wintypes.DWORD),
                ("nFilterIndex", wintypes.DWORD),
                ("lpstrFile", wintypes.LPWSTR),
                ("nMaxFile", wintypes.DWORD),
                ("lpstrFileTitle", wintypes.LPWSTR),
                ("nMaxFileTitle", wintypes.DWORD),
                ("lpstrInitialDir", wintypes.LPCWSTR),
                ("lpstrTitle", wintypes.LPCWSTR),
                ("Flags", wintypes.DWORD),
                ("nFileOffset", wintypes.WORD),
                ("nFileExtension", wintypes.WORD),
                ("lpstrDefExt", wintypes.LPCWSTR),
                ("lCustData", wintypes.LPARAM),
                ("lpfnHook", ctypes.c_void_p),
                ("lpTemplateName", wintypes.LPCWSTR),
                ("pvReserved", ctypes.c_void_p),
                ("dwReserved", wintypes.DWORD),
                ("FlagsEx", wintypes.DWORD),
            ]

        try:
            comdlg32 = ctypes.WinDLL("comdlg32")
            fn = comdlg32.GetOpenFileNameW
            fn.argtypes = [ctypes.POINTER(OPENFILENAMEW)]
            fn.restype = wintypes.BOOL
        except Exception as e:
            return None, "load comdlg32: %r" % (e,)

        # 32KB 足够长路径（含长文件名）；lpstrFile 必须可写
        buf = ctypes.create_unicode_buffer(32768)

        # 过滤器串：每个过滤器是「描述\0模式\0」，整组以额外的 \0 收尾。
        # 描述里绝不能含 \0 或 %，所以这里直接拼，不再走 __() 二次替换。
        filter_parts = []
        for d, pattern in ((desc, "*.exe;*.xp3"), (__("All Files"), "*.*")):
            d = str(d).replace("\x00", "") or "Files"
            filter_parts.append(d)
            filter_parts.append(pattern)
        filter_str = "\x00".join(filter_parts) + "\x00\x00"

        ofn = OPENFILENAMEW()
        ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
        ofn.hwndOwner = None
        ofn.lpstrFilter = filter_str
        ofn.nFilterIndex = 1
        ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
        ofn.nMaxFile = 32768
        ofn.lpstrFileTitle = None
        ofn.nMaxFileTitle = 0
        ofn.lpstrInitialDir = None
        ofn.lpstrTitle = title
        # 文件必须已存在 / 路径必须有效 / 不改变进程当前目录 / 资源管理器样式
        ofn.Flags = 0x00001000 | 0x00000800 | 0x00000008 | 0x00080000
        ofn.lpstrDefExt = "xp3"

        try:
            ok = fn(ctypes.byref(ofn))
        except Exception as e:
            return None, "GetOpenFileNameW: %r" % (e,)

        if ok:
            path = buf.value
            if path and os.path.isfile(path):
                return path, None
            return None, "win32: 返回了无效路径 %r" % (path,)

        err = 0
        try:
            err = comdlg32.CommDlgExtendedError()
        except Exception:
            err = -1

        if not err:
            # 没有扩展错误 = 用户按了取消/关闭
            return None, "cancelled"

        return None, "win32: CommDlgExtendedError=0x%X" % (err,)

    def _krkr_tfd_open_dialog(title, desc):
        """
        非 Windows 的回退路径：renpy.tfd（built-in 模块）。

        两个坑：
          1. filters 是扁平的 glob 列表（["*.exe", "*.xp3"]）；
             传 [[...]] 会得到 AttributeError: 'RevertableList' has no 'encode'。
          2. 返回值是**路径列表**（多选）或 None（取消），不是字符串。

        返回 (path, error)，语义同 _krkr_win_open_dialog。
        """

        try:
            import renpy.tfd as tfd
        except Exception as e:
            return None, "no tfd: %r" % (e,)

        try:
            picked = tfd.openFileDialog(title, None, ["*.exe", "*.xp3"], desc, False)
        except Exception as e:
            return None, "tfd: %r" % (e,)

        if not picked:
            return None, "cancelled"

        if isinstance(picked, str):
            picked = [picked]

        try:
            candidates = list(picked)
        except Exception:
            return None, "tfd: 无法解析返回值 %r" % (picked,)

        for path in candidates:
            try:
                if isinstance(path, bytes):
                    path = path.decode("utf-8", "replace")
                if path and os.path.isfile(path):
                    return path, None
            except Exception:
                continue

        return None, "tfd: 没有有效路径 %r" % (picked,)

    def _krkr_choose_import_source(path):
        from rpkrkr.pipeline import AmbiguousEmbeddedStartup, resolve_xp3_source

        try:
            return str(resolve_xp3_source(path))
        except AmbiguousEmbeddedStartup as error:
            choices = [(str(candidate), str(candidate).replace("[", "[[").replace("{", "{{"))
                       for candidate in error.candidates]
            choices.append((path, _("Import Only the Selected XP3")))
            return interface.choice(
                _("Several nearby EXE files contain startup scripts. Choose which game to import."),
                choices, None, cancel=Return(None),
            )

    def _krkr_import_report_lines(report):
        if report.tlg_refs_updated:
            yield __("Updated TLG image references in scripts.")
        if report.video_changed_scripts:
            yield __("Video references updated: %d.") % sum(count for _, count in report.video_changed_scripts)
            replacements = sorted((old, new) for old, new in report.renamed.items() if new.endswith(".webm"))
            for old, new in replacements[:20]:
                yield "  {} → {}".format(old, new)
            if len(replacements) > 20:
                yield __("Other video replacements: %d.") % (len(replacements) - 20)
            for path, count in sorted(report.video_changed_scripts)[:20]:
                yield "  {} ({})".format(path, count)
            if len(report.video_changed_scripts) > 20:
                yield __("Other scripts updated: %d.") % (len(report.video_changed_scripts) - 20)
        if report.video_restored_scripts:
            yield __("Original video extensions restored: %d.") % sum(count for _, count in report.video_restored_scripts)
        if report.skipped_files:
            yield __("Scripts skipped because their original format could not be preserved: %d.") % len(report.skipped_files)


    def _krkr_import_xp3(xp3_path, gamedir, *, primary=None, show_summary=False):
        from rpkrkr.pipeline import import_xp3
        from rpkrkr.utils.xp3_layout import ARCHIVE_PATHS_VERSION

        runtime_layout = os.path.join(gamedir, "python-packages", "rpkrkr", "utils", "xp3_layout.py")
        supports_archive_paths = True
        if show_summary:
            # Supplemental imports use the project's own copy of the runtime.
            import re
            try:
                with open(runtime_layout, encoding="utf-8") as stream:
                    match = re.search(r"^ARCHIVE_PATHS_VERSION\s*=\s*(\d+)", stream.read(), re.MULTILINE)
                supports_archive_paths = bool(match and int(match[1]) >= ARCHIVE_PATHS_VERSION)
            except (OSError, UnicodeError):
                supports_archive_paths = False

        def progress(done, total, message):
            if done == total or done % 10 == 0:
                interface.processing(
                    _("Extracting XP3…"),
                    submessage="[entry!q]",
                    entry=message,
                    complete=done,
                    total=total,
                )

        result = import_xp3(xp3_path, os.path.join(gamedir, "krkr"), progress=progress, primary=primary,
                            associate_exe=False, supports_archive_paths=supports_archive_paths)
        if result.patches:
            renpy.write_log("KRKR: imported patches %s", " → ".join(result.patches))
        for warning in result.warnings:
            renpy.write_log("KRKR: %s", warning)

        report = result.script_report
        if show_summary or result.warnings or (report and (report.has_changes or report.skipped_files)):
            details = [__("Files written: %d.") % result.written_files]
            if len(result.archives) > 1:
                details.append(__("Imported archives: %s") % ", ".join(result.archives))
            if result.patches:
                details.append(__("Imported patches: %s") % ", ".join(result.patches))
            for warning in result.patch_warnings:
                if warning.detail is None:
                    details.append(__("Skipped an empty patch: %s") % warning.archive)
                else:
                    details.append(__("Skipped patch %s.") % warning.archive + "\n" + warning.detail)
            if show_summary and not os.path.isfile(runtime_layout):
                details.append(__("This project may use an older compatibility layer. Update it to read resources in the new archive layout."))
            if report and (report.has_changes or report.skipped_files):
                details.extend(_krkr_import_report_lines(report))
            interface.info(
                _("Imported [archive!q]"),
                "[details!q]",
                archive=os.path.basename(xp3_path),
                details="\n\n".join(details),
                scroll_submessage=True,
            )
        return result

    def translate_font(language, font):
        """
        Selects the font file that is used when translating `language`.

        `font`
            The name of the font file used by the launcher and the generated
            Ren'Py GUI. KRKR uses separate fonts for its overlays and game text.
        """

        project_font = font
        project_font_path = "sdk-fonts/" + font

        def callback():
            gui.REGULAR_FONT = font
            gui.LIGHT_FONT = font
            gui.REGULAR_BOLD = True

            style._default.font = font
            style.default.font = font

            gui.system_font = font
            gui.project_system_font = project_font

        config.language_callbacks[language].append(callback)

        def s(s):
            return '"' + s + '"'

        gui7.translate_copy(language, project_font_path, project_font)
        gui7.translate_define(language, "gui.text_font", s(project_font))
        gui7.translate_define(language, "gui.name_text_font", s(project_font))
        gui7.translate_define(language, "gui.interface_text_font", s(project_font))


    for fn in [ "gui.rpy", "options.rpy", "screens.rpy" ]:
        fn = os.path.join(config.renpy_base, "gui-renpy", "game", fn)
        if os.path.exists(fn):
            config.translate_files.append(fn)

    config.translate_comments = config.translate_files


    DARK_COLORS = [
        "#0099cc",
        "#99ccff",
        "#66cc00",
        "#cccc00",
        "#cc6600",
        # "#cc3300",

        "#0066cc",
        "#9933ff",
        "#00cc99",
        "#cc0066",
        "#cc0000",
    ]

    LIGHT_COLORS = [
        "#003366", # Dark Blue
        "#0099ff", # Light Blue
        "#336600", # Green
        "#000000", # Black
        "#cc6600", # Orange

        "#000066", # Darkest Blue
        "#660066", # Purple
        "#006666", # Dark Green
        "#cc0066", # Pinkish
        "#990000", # Red
    ]


    # LIGHT_COLORS = DARK_COLORS

    COLOR_OPTIONS = [
        (i, "#000000", False) for i in DARK_COLORS
    ] + [
        (i, "#ffffff", True) for i in LIGHT_COLORS
    ]


screen gui_swatches():

    grid 5 4:

        for accent, bg, light in COLOR_OPTIONS:

            frame:
                style "empty"
                xysize (85, 60)

                add Color(accent).replace_hsv_saturation(.25).replace_value(.5)

                if light:
                    add Color(bg).opacity(.9)
                else:
                    add Color(bg).opacity(.8)

                button:
                    style "empty"

                    if light:
                        selected_background "#000"
                    else:
                        selected_background "#fff"

                    xpadding 3
                    ypadding 3
                    xmargin 10
                    ymargin 10

                    action SetVariable("gui_color", (accent, bg, light))

                    idle_child Solid(accent)
                    hover_child Solid(Color(accent).tint(.6))

screen gui_demo(accent, boring, light, display):

    $ p = gui7.GuiParameters(
        "-",
        "-",
        1280,
        720,
        accent,
        boring,
        light,
        None,
        False,
        False,
        False,
        "-"
    )

    frame:
        style "empty"

        add p.menu_color

        if light:
            add Solid(p.boring_color.opacity(.9))
        else:
            add Solid(p.boring_color.opacity(.8))


        frame:
            style "empty"

            xpadding 10
            ypadding 10

            has vbox

            text _("Display"):
                style "empty"
                font (gui.system_font or "DejaVuSans.ttf")
                color p.accent_color
                size 24

            for i in [ _("Window"), _("Fullscreen"), _("Planetarium") ]:

                textbutton i:
                    action (None if i == "Planetarium" else SetScreenVariable("display", i))
                    style "empty"

                    text_style "empty"
                    text_font (gui.system_font or "DejaVuSans.ttf")
                    text_size 24

                    text_color p.idle_color
                    text_hover_color p.hover_color
                    text_selected_color p.selected_color
                    text_insensitive_color p.insensitive_color

                    xmargin 4
                    ymargin 4
                    left_padding 21

                    selected_background Solid(p.accent_color, xsize=5)

            null height 30

            text _("Text Speed"):
                style "empty"
                color p.accent_color
                size 24
                font (gui.system_font or "DejaVuSans.ttf")

            bar:
                value ScreenVariableValue("value", 1.0)
                style "empty"
                base_bar Solid(p.muted_color)
                hover_base_bar Solid(p.hover_muted_color)

                thumb Solid(p.accent_color, xsize=10)
                hover_thumb Solid(p.hover_color, xsize=10)

                ysize 30


screen choose_gui_color():

    default display = "Window"
    default value = 0.5

    frame:
        style_group "l"
        style "l_root"

        window:
            has vbox

            label _("Select Accent and Background Colors")

            frame:
                style "l_indent"

                has hbox:
                    yfill True

                frame:
                    style "l_default"
                    xsize 425

                    has vbox

                    text _("Please click on the color scheme you wish to use, then click Continue. These colors can be changed and customized later.")

                    add SPACER

                    use gui_swatches()


                # Preview
                frame:
                    xsize 350

                    style "l_default"
                    background Frame(PATTERN, 0, 0, tile=True)
                    xpadding 5
                    ypadding 5

                    xfill True
                    yfill True
                    xmargin 20
                    bottom_margin 6

                    use gui_demo(gui_color[0], gui_color[1], gui_color[2], display)

    textbutton _("Return") action Jump("front_page") style "l_left_button"

    if gui_color:
        textbutton _("Continue") action Return(True) style "l_right_button"
        key "input_enter" action Return(True)


label krkr_import_project_xp3:

    python hide:
        try:
            xp3_path = _krkr_ask_xp3()
            if xp3_path:
                gamedir = project.current.gamedir
                krkr_dir = os.path.join(gamedir, "krkr")
                from rpkrkr.utils.xp3_layout import STARTUP_SCRIPTS

                legacy_flat = (xp3_path.lower().endswith(".xp3") and os.path.basename(xp3_path).lower() != "data.xp3"
                               and any(os.path.isfile(os.path.join(krkr_dir, candidate))
                                       for name in STARTUP_SCRIPTS for candidate in (name, name.lower())))
                _krkr_import_xp3(xp3_path, gamedir, primary=False if legacy_flat else None, show_summary=True)
            elif _krkr_xp3_status["error"] not in (None, "cancelled"):
                interface.error(_("Could not open the game file picker."), "[details!q]", details=_krkr_xp3_status["error"], label=None)
        except Exception as e:
            renpy.write_log("KRKR: import failed %s\n%s", xp3_path, e)
            interface.error(_("Could not import the game resources."), "[details!q]", details=str(e), label=None)

    jump front_page


label change_gui:

    python:

        gui_new = False
        gui_project_kind = "krkr" if gui7.is_krkr_game(project.current.gamedir) else "renpy"
        gui_replace_images = True
        gui_update_code = True
        gui_replace_code = False

        project.current.update_dump(True)
        gui_size = tuple(project.current.dump["size"])

        project_dir = project.current.path
        project_name = project.current.name

        mode = interface.choice(
            __("{b}Warning{/b}\nContinuing will overwrite customized bar, button, save slot, scrollbar, and slider images.\n\nWhat would you like to do?") +
            __("{size=-4}\n\nThis will not overwrite gui/main_menu.png, gui/game_menu.png, and gui/window_icon.png, but will create files that do not exist.{/size}"),
            [
                ("change", _("Choose new colors, then regenerate image files.")),
                ("regenerate",  _("Regenerate the image files using the colors in gui.rpy.")),
            ],
            None,
            cancel=Jump("front_page"),
        )

    if mode == "change":
        jump gui_project_common
    else:
        jump gui_generate_images

label new_krkr_import_project:

    python:
        gui_xp3_path = None
        try:
            chosen = _krkr_ask_xp3()
            if not chosen and _krkr_xp3_status["error"] not in (None, "cancelled"):
                interface.error(_("Could not open the game file picker."), "[details!q]", details=_krkr_xp3_status["error"])
            if chosen:
                gui_xp3_path = _krkr_choose_import_source(chosen)
        except Exception as error:
            renpy.write_log("KRKR: could not select import source: %r", error)
            interface.error(_("Could not select a KRKR game."), "[details!q]", details=str(error))

    if not gui_xp3_path:
        jump front_page

    python:
        gui_project_kind = "import"
        project_name, project_dir = _new_project_name()
        gui_size = None
        try:
            from rpkrkr.pipeline import read_xp3_config
            config_info = read_xp3_config(gui_xp3_path, associate_exe=False, include_patches=False)
            if config_info is not None and not config_info.is_fallback():
                gui_size = config_info.resolution
        except Exception as error:
            renpy.write_log("KRKR: could not read import configuration: %r", error)

    jump new_gui_project


label new_krkrz_project:

    python:
        gui_project_kind = "krkrz"
        project_name, project_dir = _new_project_name()
        gui_size = interface.choice(
            _("Choose a resolution for the official KAG3 template."),
            [(size, "{}×{}".format(*size)) for size in gui7.KRKRZ_SIZES],
            gui7.KRKRZ_SIZES[0],
            cancel=Jump("front_page"),
        )
        gui_krkrz_game_title = _new_krkrz_game_title()

    jump new_gui_project


label new_gui_project:

    python:
        if new_project_kind == "renpy":
            gui_project_kind = "renpy"
            gui_size = None

        gui_new = True
        gui_replace_images = True
        gui_replace_code = True
        gui_update_code = True

    if gui_size is not None:
        jump gui_project_common


label gui_project_size:

    python:
        default_size = (1920, 1080)

        gui_size = interface.choice(
            _("What resolution should the project use? Although Ren'Py can scale the window up and down, this is the initial size of the window, the size at which assets should be drawn, and the size at which the assets will be at their sharpest.\n\nThe default of [default_size[0]]x[default_size[1]] is a reasonable compromise."),
            [
                ((1280, 720), "1280x720"),
                ((1920, 1080), "1920x1080"),
                ((2560, 1440), "2560x1440"),
                ((3840, 2160), "3840x2160"),
                ("custom", _("Custom. The GUI is optimized for a 16:9 aspect ratio.")),
            ],
            default_size,
            cancel=Jump("front_page"),
        )

        if gui_size == "custom":

            gui_width = ""
            while True:
                gui_width = interface.input(
                    _("WIDTH"),
                    _("Please enter the width of your game, in pixels."),
                    cancel=Jump("front_page"),
                    allow=interface.DIGITS_LETTERS,
                )

                try:
                    gui_width = int(gui_width)
                except Exception:
                    interface.error(_("The width must be a number."), label=None)
                    continue
                break

            gui_height = ""
            while True:
                gui_height = interface.input(
                    _("HEIGHT"),
                    _("Please enter the height of your game, in pixels."),
                    cancel=Jump("front_page"),
                    allow=interface.DIGITS_LETTERS,
                )

                try:
                    gui_height = int(gui_height)
                except Exception:
                    interface.error(_("The height must be a number."), label=None)
                    continue
                break

            gui_size = (gui_width, gui_height)


label gui_project_common:

    if gui_new and gui_project_kind != "renpy":
        $ gui_color = (LIGHT_COLORS[0], "#ffffff", True)
    else:
        $ gui_color = (DARK_COLORS[0], "#000000", False)
        call screen choose_gui_color

    python hide:
        import tempfile

        width, height = gui_size
        accent, boring, light = gui_color
        project_language = _preferences.language
        template_name = "gui-renpy" if gui_project_kind == "renpy" else "gui"
        template = os.path.join(config.renpy_base, template_name, "game")

        def generate(prefix, width, height, title):
            krkrz_starter = gui_new and gui_project_kind == "krkrz"
            krkr_import = gui_new and gui_project_kind == "import"
            p = gui7.GuiParameters(
                prefix, template, width, height, accent, boring, light,
                project_language, gui_replace_images, gui_replace_code, gui_update_code, title,
                krkrz_starter=krkrz_starter,
                project_name=project_name if krkrz_starter or krkr_import else None,
                krkr_import=krkr_import,
            )
            gui7.generate_gui(p, include_runtime=gui_new)

        interface.processing(_("Creating the new project...") if gui_new else _("Updating the project..."))

        if gui_new and gui_project_kind != "renpy":
            with interface.error_handling(_("creating a new project")):
                # Keep the project list clean if importing or generating the template fails.
                with tempfile.TemporaryDirectory(prefix=".rpkrkr-project-", dir=persistent.projects_directory) as staging:
                    staged_project = os.path.join(staging, "project")
                    prefix = os.path.join(staged_project, "game")
                    title = project_name

                    if gui_project_kind == "import":
                        cfg = _krkr_import_xp3(gui_xp3_path, prefix).config
                        if cfg is not None:
                            if not cfg.is_fallback():
                                width, height = cfg.resolution
                            title = cfg.title or title
                    else:
                        title = gui_krkrz_game_title
                        gui7.install_krkrz_starter(config.renpy_base, prefix, gui_size, title, project_language)

                    interface.processing(_("Creating the new project..."))
                    generate(prefix, width, height, title)
                    if os.path.lexists(project_dir):
                        raise FileExistsError(project_dir)
                    os.rename(staged_project, project_dir)
        else:
            with interface.error_handling(_("creating a new project")):
                generate(os.path.join(project_dir, "game"), width, height, project_name)

        with interface.error_handling(_("activating the new project")):
            project.manager.scan()
            project.Select(project.manager.get(project_name))()

    if gui_new:

        call update_renpy_strings_common

        python hide:
            system_font = gui.project_system_font
            if gui_project_kind != "renpy" and system_font == "SourceHanSansLite.ttf":
                system_font = "SourceHanSansSC-Regular.otf"
            if system_font:
                with open(os.path.join(project.current.gamedir, "tl/None/common.rpym"), "ab") as f:
                    f.write("define gui.system_font = {!r}\r\n".format(system_font).encode("utf-8"))

label gui_generate_images:

    python:

        interface.processing(_("Updating the project..."))
        project.current.launch([ 'gui_images' ], env={ "RENPY_VARIANT" : "small phone" }, wait=True)
        project.current.launch([ 'gui_images' ], wait=True)

    jump front_page

label new_template_project:

    # Unused in new_template_project.
    $ store.gui_size = (1920, 1080)
    $ store.gui_color = (DARK_COLORS[0], "#000000", False)

    python hide:

        width, height = store.gui_size
        accent, boring, light = store.gui_color

        prefix = os.path.join(project_dir, "game")
        template = os.path.join(gui_template_path, "game")

        # Most of this isn't actually used.
        p = gui7.GuiParameters(
            prefix,
            template,
            width,
            height,
            accent,
            boring,
            light,
            _preferences.language,
            False,
            True,
            True,
            project_name,
            )

        interface.processing(_("Creating the new project..."))

        with interface.error_handling(_("creating a new project")):
            gui7.generate_minimal(p)

        # Activate the project.
        with interface.error_handling(_("activating the new project")):
            project.manager.scan()
            project.Select(project.manager.get(project_name))()

    call update_renpy_strings_common

    python hide:
        if gui.project_system_font:
            with open(os.path.join(project.current.gamedir, "tl/None/common.rpym"), "ab") as f:
                f.write("define gui.system_font = {!r}\r\n".format(gui.project_system_font).encode("utf-8"))

    jump front_page
