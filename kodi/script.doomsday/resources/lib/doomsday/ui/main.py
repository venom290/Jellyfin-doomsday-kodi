"""Top-level flow. Early builds open a small menu; the map UI plugs in here."""

from typing import List

import xbmcgui

from ..kodi import util


def run(argv: List[str]) -> None:
    from . import check, updates
    updates.check_in_background()
    while True:
        choice = xbmcgui.Dialog().select(
            "Doomsday {}".format(util.VERSION),
            ["Connection check", "Check for a new build", "Close"])
        if choice == 0:
            check.run()
        elif choice == 1:
            updates.check_now()
        else:
            break
