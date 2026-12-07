"""The title sheet (NodeCard.svelte): script-doomsday-detail.xml, a WindowXMLDialog.

The dialog only shows a bind.DetailModel and reports what was chosen; the home
window does the playing, so playback has one owner.
"""

import os
from typing import List, Optional, Sequence

import xbmc
import xbmcgui

from ..kodi import util
from . import bind, ids

XML = "script-doomsday-detail.xml"

PLAY = "play"
EPISODES = "episodes"

PLAY_WORDS = {"watch": "Watch", "resume": "Resume", "again": "Watch again"}


def skin_file(name: str) -> str:
    return os.path.join(util.ADDON_PATH, "resources", "skins", "Default", "1080i", name)


# -- character faces (chapter lists, this dialog) ----------------------------------------


def face_item(f: bind.Face) -> xbmcgui.ListItem:
    # Not offscreen: these items live in our own containers and change in place on refresh.
    li = xbmcgui.ListItem(label=f.name, label2=f.title)
    update_face_item(li, f)
    return li


def update_face_item(li: xbmcgui.ListItem, f: bind.Face) -> None:
    li.setLabel(f.name)
    li.setLabel2(f.title)
    li.setArt({"thumb": f.photo, "name": f.name_tex})
    li.setProperty(ids.FACE_STATE, f.state)
    li.setProperty(ids.FACE_INITIALS, f.initials)
    li.setProperty(ids.FACE_KEY, f.key)


def face_items(faces: Sequence[bind.Face]) -> List[xbmcgui.ListItem]:
    return [face_item(f) for f in faces]


# -- the dialog ------------------------------------------------------------------------------


class DetailDialog(xbmcgui.WindowXMLDialog):
    """Construct with (XML, util.ADDON_PATH, "Default", "1080i"), then setup(model)."""

    def setup(self, model: bind.DetailModel) -> None:
        self.model = model
        self.choice = None  # type: Optional[str]
        self._inited = False

    def onInit(self) -> None:
        if self._inited:
            return
        self._inited = True
        m = self.model
        for k, v in m.props.items():
            self.setProperty(k, v)
        if m.props.get(ids.D_EPSTEXT):
            try:
                self.getControl(ids.D_EPS).setPercent(m.eps_percent)
            except (RuntimeError, TypeError):
                pass
        if m.faces:
            try:
                ctl = self.getControl(ids.D_FACES)
                ctl.reset()
                ctl.addItems(face_items(m.faces))
            except (RuntimeError, TypeError):
                pass
        if m.props.get(ids.D_PLAY_LABEL):
            target = ids.D_PLAY
        elif m.props.get(ids.D_TV):
            target = ids.D_EPISODES
        else:
            target = ids.D_CLOSE
        focus_control(self, target)

    def onClick(self, control_id: int) -> None:
        if control_id == ids.D_PLAY:
            self.choice = PLAY
            self.close()
        elif control_id == ids.D_EPISODES:
            self.choice = EPISODES
            self.close()
        elif control_id == ids.D_CLOSE:
            self.close()
        # D_FACES: every face here debuts in this very title; nothing more to open.

    def onAction(self, action) -> None:
        if action.getId() in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK):
            self.close()


def focus_control(win, control_id: int, tries: int = 10) -> bool:
    """setFocusId, retried briefly: a control whose visibility depends on a
    property we just set can't take focus until the GUI has re-evaluated it."""
    for _ in range(tries):
        try:
            win.setFocusId(control_id)
            if win.getFocusId() == control_id:
                return True
        except (RuntimeError, TypeError):
            pass
        xbmc.sleep(30)
    return False


def show(model: bind.DetailModel) -> Optional[str]:
    """Open the sheet for a title; returns PLAY, EPISODES or None."""
    if not os.path.exists(skin_file(XML)):
        return _fallback(model)
    dlg = DetailDialog(XML, util.ADDON_PATH, "Default", "1080i")
    dlg.setup(model)
    dlg.doModal()
    choice = dlg.choice
    del dlg
    return choice


def _fallback(model: bind.DetailModel) -> Optional[str]:
    """A plain list when this build has no sheet XML."""
    p = model.props
    options, choices = [], []
    if p.get(ids.D_PLAY_LABEL):
        options.append(PLAY_WORDS.get(p[ids.D_PLAY_LABEL], "Watch"))
        choices.append(PLAY)
    if p.get(ids.D_TV):
        options.append("Episodes")
        choices.append(EPISODES)
    options.append("Close")
    choices.append(None)
    heading = "{}  ·  {}".format(model.node.title, p.get(ids.D_STATUSLINE, ""))
    i = xbmcgui.Dialog().select(heading, options)
    return choices[i] if 0 <= i < len(choices) else None
