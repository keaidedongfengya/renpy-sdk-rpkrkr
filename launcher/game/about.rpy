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

screen about():

    frame:
        style_group "l"
        style "l_root"

        window:
            xfill True

            has vbox xfill True

            add "images/logo.png" xalign 0.5 yoffset -5

            null height 15

            text interface.about_version id "rpkrkr_about_version" substitute False xalign 0.5 bold True

            null height 20

            textbutton _("View license") action interface.OpenLicense() xalign 0.5

    textbutton _("Return") action Jump("front_page") style "l_left_button"

label about:
    call screen about

screen rpkrkr_about():

    frame:
        style_group "l"
        style "l_root"

        window:
            has vbox:
                xfill True
                spacing 16

            null height 12

            text _("About rpkrkr") xalign 0.5 size 32

            text _("A plugin that lets KRKR run in Ren'Py."):
                id "rpkrkr_about_description"
                xalign 0.5
                textalign 0.5

            textbutton _("Modified SDK repository"):
                id "rpkrkr_sdk_repo_btn"
                xalign 0.5
                action OpenURL(interface.RPKRKR_SDK_URL)

            textbutton _("rpkrkr repository"):
                id "rpkrkr_plugin_repo_btn"
                xalign 0.5
                action OpenURL(interface.RPKRKR_PLUGIN_URL)

    textbutton _("Return") action Jump("front_page") style "l_left_button"

label rpkrkr_about:
    call screen rpkrkr_about

