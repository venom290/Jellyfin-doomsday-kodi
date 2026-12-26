"""Doomsday's background service (xbmc.service, started at login).

It keeps widgets up to date. When a video stops or ends, the widget cache is
marked stale and, a few seconds later (once Jellyfin has the new watched
state), Window(Home).Property(Doomsday.Updated) is set to the time. Skins that
put that property in a widget path reload the widget when it changes. The same
happens, debounced, after Kodi's video library changes (Jellyfin for Kodi
syncing watched states) and once at midnight (the countdown moves on).

Nothing here touches the network, and the main loop wakes every TICK_S only to
notice a new day.
"""

import datetime as _dt
import threading
import time
from typing import Callable, List, Sequence

import xbmc
import xbmcgui

TICK_S = 900.0                        # 15 minutes
REFRESH_AFTER_STOP_S = (3.0, 10.0)    # Jellyfin for Kodi reports the stop; the server catches up
HOLD_AFTER_STOP_S = 3.0               # widget data fetched before the first refresh is not cached
LIBRARY_SETTLE_S = 10.0               # after the last video-library update of a burst
PROPERTY = "Doomsday.Updated"
HOME = 10000
LIBRARY_EVENTS = ("VideoLibrary.OnUpdate", "VideoLibrary.OnRemove", "VideoLibrary.OnScanFinished",
                  "VideoLibrary.OnCleanFinished")


class Debounce:
    """Run `fn` after each of `delays`; a new trigger replaces pending runs."""

    def __init__(self, fn: Callable[[], None], delays: Sequence[float],
                 timer: Callable[..., threading.Timer] = threading.Timer):
        self.fn = fn
        self.delays = tuple(delays)
        self.timer = timer
        self._lock = threading.Lock()
        self._pending: List[threading.Timer] = []

    def trigger(self) -> None:
        with self._lock:
            for t in self._pending:
                t.cancel()
            self._pending = []
            for d in self.delays:
                t = self.timer(d, self.fn)
                t.daemon = True
                self._pending.append(t)
                t.start()

    def cancel(self) -> None:
        with self._lock:
            for t in self._pending:
                t.cancel()
            self._pending = []


class Refresher:
    """Marks widget data stale and tells skins (Window(Home).Property(Doomsday.Updated))."""

    def __init__(self, invalidate: Callable[[float], None], set_property: Callable[[str], None],
                 clock: Callable[[], float] = time.time):
        self.invalidate = invalidate
        self.set_property = set_property
        self.clock = clock
        self.after_stop = Debounce(self.refresh, REFRESH_AFTER_STOP_S)
        self.after_library = Debounce(self.refresh, (LIBRARY_SETTLE_S,))

    def refresh(self) -> None:
        self.invalidate(0.0)
        self.set_property(str(int(self.clock())))

    def playback_stopped(self) -> None:
        # Right away: what widgets fetch in the next seconds may predate the
        # new watched state, so it isn't cached. Then refresh twice.
        self.invalidate(HOLD_AFTER_STOP_S)
        self.after_stop.trigger()

    def library_changed(self) -> None:
        self.after_library.trigger()

    def stop(self) -> None:
        self.after_stop.cancel()
        self.after_library.cancel()


class _Player(xbmc.Player):
    def __init__(self, on_stop: Callable[[], None]):
        super().__init__()
        self.on_stop = on_stop
        self.video = False

    def onAVStarted(self) -> None:
        try:
            self.video = self.isPlayingVideo()
        except RuntimeError:
            self.video = False

    def _stopped(self) -> None:
        if self.video:
            self.video = False
            self.on_stop()

    def onPlayBackStopped(self) -> None:
        self._stopped()

    def onPlayBackEnded(self) -> None:
        self._stopped()

    def onPlayBackError(self) -> None:   # the server may have saved a position before the error
        self._stopped()


class _Monitor(xbmc.Monitor):
    def __init__(self, on_library: Callable[[], None]):
        super().__init__()
        self.on_library = on_library

    def onNotification(self, sender: str, method: str, data: str) -> None:
        if method in LIBRARY_EVENTS:
            self.on_library()


def _invalidate(hold: float) -> None:
    from . import widgets
    widgets.make_cache().invalidate(hold)


def _set_home_property(value: str) -> None:
    xbmcgui.Window(HOME).setProperty(PROPERTY, value)


def run() -> None:
    from .kodi import util
    refresher = Refresher(_invalidate, _set_home_property)
    monitor = _Monitor(refresher.library_changed)
    player = _Player(refresher.playback_stopped)   # Kodi calls it for as long as it exists
    util.debug("service started")
    try:
        day = _dt.date.today()
        while not monitor.waitForAbort(TICK_S):
            if _dt.date.today() != day:
                day = _dt.date.today()
                refresher.refresh()  # the countdown moved on
    finally:
        refresher.stop()
        del player
        util.debug("service stopped")
