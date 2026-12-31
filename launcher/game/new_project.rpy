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

init python:

    def _new_project_name():
        name = ""

        while True:
            name = interface.input(
                _("PROJECT NAME"),
                _("Please enter the name of your project:"),
                allow=interface.PROJECT_LETTERS,
                filename=True,
                cancel=Jump("front_page"),
                default=name,
            ).strip()

            if not name:
                interface.error(_("The project name may not be empty."), label=None)
                continue

            reserved = ("CON", "PRN", "AUX", "NUL", *("COM" + v for v in "123456789"), *("LPT" + v for v in "123456789"))
            if name.upper() in reserved:
                interface.error(_("Please choose a project name that can also be used as a folder name."), label=None)
                continue

            path = os.path.join(persistent.projects_directory, name)

            if project.manager.get(name) is not None:
                interface.error(_("[project_name!q] already exists. Please choose a different project name."), project_name=name, label=None)
                continue

            if os.path.lexists(path):
                interface.error(_("[project_dir!q] already exists. Please choose a different project name."), project_dir=path, label=None)
                continue

            return name, path

    def _new_krkrz_game_title():
        while True:
            title = interface.input(
                _("GAME NAME"),
                _("Enter the name of your game."),
                sanitize=False,
                cancel=Jump("front_page"),
            )
            if title.strip():
                return title
            interface.error(_("The game name may not be empty."), label=None)


label new_project:

    $ new_project_kind = interface.choice(
        _("What would you like to create?"),
        [
            ("import", _("Import a KRKR game")),
            ("krkrz", _("Create a new KRKRZ project")),
            ("renpy", _("Create a new Ren'Py project")),
        ],
        None,
        cancel=Jump("front_page"),
    )

    if persistent.projects_directory is None:
        call choose_projects_directory

    if persistent.projects_directory is None:
        $ interface.error(_("The projects directory could not be set. Giving up."))

    if new_project_kind == "import":
        jump new_krkr_import_project

    if new_project_kind == "krkrz":
        jump new_krkrz_project

    python:
        new_project_language = __("{#language name and font}")
        gui_kind = "new_gui_project"

        # When translating this, feel free to replace [new_project_language] with the translation of your language.
        interface.info(_("You will be creating an [new_project_language]{#this substitution may be localized} language project. Change the launcher language in preferences to create a project in another language."), cancel=Jump("front_page"))

        if project.manager.templates:
            gui_kind, gui_template_path = interface.choice(
                _("Please select a template project to use."),
                [ ( ("new_gui_project", None), _("Do not use a template project.") ) ] +
                [ ( ("new_template_project", p.path ), p.name) for p in project.manager.templates ],
                ("new_gui_project", None),
                cancel=Jump("front_page"),
            )

        project_name, project_dir = _new_project_name()

    jump expression gui_kind
