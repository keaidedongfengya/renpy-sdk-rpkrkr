"""Install the official KAG3 starter with a size and locale selected in the launcher."""

import json
from pathlib import Path
import re
import shutil

from renpy import exports

KRKRZ_SIZES = ((640, 480), (800, 600))

# These are captions from the pinned official template. Accelerator keys,
# shortcuts and the layout of each menu remain those of the upstream template.
MENU_TEXT = {
    "システム": "System",
    "メッセージを消す": "Hide Text",
    "メッセージ履歴の表示": "History",
    "次の選択肢/未読まで進む": "Skip to Choice or Unread Text",
    "次の選択肢まで進む": "Skip to Next Choice",
    "自動的に読み進む": "Auto-Forward",
    "自動的に読み進むウェイト": "Auto-Forward Delay",
    "短い": "Shortest",
    "やや短い": "Short",
    "普通": "Normal",
    "やや長い": "Long",
    "長い": "Longest",
    "前に戻る": "Go Back",
    "最初に戻る": "Restart",
    "終了": "Quit",
    "文字表示": "Text",
    "表示速度": "Text Speed",
    "ノーウェイト": "Instant",
    "高速": "Fast",
    "遅い": "Slow",
    "ページ末まで一気に": "Show Full Page",
    "一度読んだところは": "Previously Read Text",
    "変えない": "Unchanged",
    "アンチエイリアス": "Antialiasing",
    "フォント": "Font",
    "栞": "Bookmarks",
    "栞をたどる": "Load",
    "栞をはさむ": "Save",
    "画面": "Display",
    "ウィンドウ表示": "Window",
    "フルスクリーン": "Fullscreen",
    "ヘルプ": "Help",
    "目次": "Contents",
    "このソフトについて": "About",
    "デバッグ": "Debug",
    "シナリオの再読込み": "Reload Scenario",
    "コンソール": "Console",
    "コントローラ": "Controller",
}

SYSTEM_TEXT = {
    "MainWindow.tjs": {
        "終了しますか？": "Are you sure you want to quit?",
        "最初に戻ります。よろしいですか ?": "Return to the beginning?",
        "未設定": "Empty",
        "栞": "Bookmark",
        "栞をたどる": "Load",
        "栞をはさむ": "Save",
        "サムネイル画像付き栞データ": "Save with thumbnail",
        "栞データ": "Save file",
        "他のシステムのデータを読み込もうとしました": "This save belongs to another game.",
        "エラー": "Error",
    },
    "HistoryLayer.tjs": {
        "次ページ": "Next Page",
        "前ページ": "Previous Page",
        "メッセージ履歴を閉じる": "Close History",
    },
    "YesNoDialog.tjs": {"はい": "Yes", "いいえ": "No", "確認": "Confirm"},
}

# Compound TJS expressions in the standard save/load/return dialogs.
COMPOUND_TEXT = {
    "MainWindow.tjs": (
        (r'"ファイルに保存できません \(ファイルを開けないか、"\s*"書き込み禁止です\)"', "Could not save the file."),
        (r'"栞を読み込めないか、栞が"\s*"壊れているか、あるいは他の形式の栞データ"\s*"です\("', "Could not read the save."),
    ),
    "Initialize.tjs": (
        (r'"Config.tjs が見つかりません。\\nsystem フォルダにある "\s*"Config.~new ファイルを Config.tjs に改名してください。"', "Rename system/Config.~new to Config.tjs."),
        (r'"Config.tjs が見つかりません。"', "Config.tjs is missing."),
        (r'System\.title \+ "はすでに起動しています"', "Another instance of this game is already running."),
    ),
    "UpdateConfig.tjs": (
        (r'"設定内容を古い Config.tjs から引き継ぎました。\\n"\s*'
         r'"“Config.tjs”ウィンドウ上に表示されている内容でよければ、同ウィンドウ上で\\n"\s*'
         r'"右クリックをして「保存」を選択し、Config.tjs を保存してください。\\n"\s*'
         r'"Config.~new ファイルは削除してかまいません。"', "Review and save the updated Config.tjs."),
    ),
}

# Only string literals in known source files are modified. Text escapes,
# whitespace around a caption, and the Win32 accelerators stay in the script.
_QUOTED = re.compile(r'"([^"\\]*(?:\\.[^"\\]*)*)"')
_ACCELERATOR = re.compile(r"(.*?)(\(&[A-Z0-9]\).*)$")
_SAVE_FILTER = re.compile(r"(.*?)(\(\*\..*\)\|\*.*)$")
_CAPTION_PADDING = re.compile(r"([ ≪≫(]*)(.*?)([ ≪≫)]*)$")


def _quoted(text):
    return json.dumps(text, ensure_ascii=False)


def _translate_literals(source, mapping, translate, suffix):
    def replace(match):
        value = match[1]
        extra = suffix.fullmatch(value)
        body = extra[1] if extra else value
        tail = extra[2] if extra else ""
        if body in mapping:
            return _quoted(translate(mapping[body]))[:-1] + tail + '"'
        padding = _CAPTION_PADDING.fullmatch(body)
        if padding and padding[2] in mapping:
            return _quoted(padding[1] + translate(mapping[padding[2]]) + padding[3])[:-1] + tail + '"'
        return match[0]

    return _QUOTED.sub(replace, source)


def _replace_setting(source, name, expression):
    pattern = r"(?m)^(;" + re.escape(name) + r"\s*=\s*)[^;\r\n]+(;)"
    source, count = re.subn(pattern, lambda match: match[1] + expression + match[2], source)
    if count != 1:
        raise ValueError("Invalid KAG3 setting: {}".format(name))
    return source


def _update_file(path, apply):
    with path.open("r", encoding="utf-8", newline="") as stream:
        source = stream.read()
    result = apply(source)
    if result != source:
        with path.open("w", encoding="utf-8", newline="") as stream:
            stream.write(result)


def install_krkrz_starter(sdk_dir, gamedir, size, name, language):
    """Create editable KAG files. Japanese uses the original KAG text."""

    if size not in KRKRZ_SIZES:
        raise ValueError("Unsupported official KAG3 resolution: {}".format(size))

    root = Path(sdk_dir, "krkrz-template")
    game = Path(gamedir)
    dst = game / "krkr"
    shutil.copytree(root / "data", dst)
    shutil.copy2(root / "KAG3-LICENSE.md", game / "KAG3-LICENSE.md")

    width, height = size
    system = dst / "system"

    def configure(source):
        values = {
            "System.title": _quoted(name),
            "scWidth": str(width),
            "scHeight": str(height),
            "mw": "{}-32".format(width),
            "mh": "{}-32".format(height),
        }
        for key, value in values.items():
            source = _replace_setting(source, key, value)
        return source

    _update_file(system / "Config.tjs", configure)

    if language == "japanese":
        return

    def translate(text):
        # Unlike Ren'Py text, TJS/KAG captions do not consume text tags.
        return exports.filter_text_tags(exports.translate_string(text, language=language), allow=[])

    def scenario(source):
        label = translate("Start").replace("|", " ").replace("\n", " ")
        opening = translate("Hello.").replace("\n", " ")
        if language in ("arabic", "persian"):
            # The ordinary text path feeds KAG one character at a time. Send
            # the phrase through KAG's text tag so the renderer can shape it.
            opening = '[ch text=' + _quoted(opening) + ']'
            eol = "\r\n" if "\r\n" in source else "\n"
            source = source.replace("[cm]", "[cm]" + eol + "[style align=right]")
        else:
            opening = opening.replace("[", "[[")
        return source.replace("*start|スタート", "*start|" + label).replace("こんにちは。", opening)

    _update_file(dst / "scenario" / "first.ks", scenario)
    _update_file(system / "Menus.tjs", lambda text: _translate_literals(text, MENU_TEXT, translate, _ACCELERATOR))
    for file, captions in SYSTEM_TEXT.items():
        _update_file(system / file, lambda text: _translate_literals(text, captions, translate, _SAVE_FILTER))

    for file, captions in COMPOUND_TEXT.items():
        def update(source):
            for expression, label in captions:
                suffix = " (" if label == "Could not read the save." else ""
                source = re.sub(expression, lambda match: _quoted(translate(label) + suffix), source)
            return source
        _update_file(system / file, update)

    def replace_prompt(source, old, translation, fields):
        translated = translate(translation)
        tokens = re.split(r"(\[[a-z_]+\])", translated)
        if set(tokens[1::2]) != set(fields):
            raise ValueError("Invalid placeholders in KAG3 translation: " + translated)
        parts = [fields[piece] if piece in fields else _quoted(piece) for piece in tokens if piece]
        if old not in source:
            raise ValueError("The official KAG3 prompt changed: " + old)
        return source.replace(old, "(" + " + ".join(parts) + ")", 1)

    def main_window(source):
        source = replace_prompt(
            source, '"「"+ historyOfStore[0].core.currentPageName + "」まで戻りますか?"',
            "Return to [page]?", {"[page]": "historyOfStore[0].core.currentPageName"},
        )
        old = 'prompt += "に「"+ pcflags.currentPageName + "」をはさみますか?";'
        replacement = 'prompt = "をはさみますか?";'
        if old not in source:
            raise ValueError("The official KAG3 save prompt changed")
        source = source.replace(old, replacement, 1)
        source = replace_prompt(
            source, '"をはさみますか?"', "Save [page] to [slot]?",
            {"[page]": "pcflags.currentPageName", "[slot]": "prompt"},
        )
        old = 'prompt += "「"+ bookMarkNames[num] + "」をたどりますか?";'
        replacement = 'prompt = "をたどりますか?";'
        if old not in source:
            raise ValueError("The official KAG3 load prompt changed")
        source = source.replace(old, replacement, 1)
        return replace_prompt(
            source, '"をたどりますか?"', "Load [slot] ([page])?",
            {"[page]": "bookMarkNames[num]", "[slot]": "prompt"},
        )

    _update_file(system / "MainWindow.tjs", main_window)

