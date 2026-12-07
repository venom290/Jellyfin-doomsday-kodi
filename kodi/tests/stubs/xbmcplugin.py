"""Stand-in for Kodi's xbmcplugin module (tests only)."""

from _generic import fallback

resolved = []  # (handle, succeeded, listitem)


def setResolvedUrl(handle, succeeded, listitem) -> None:
    resolved.append((handle, succeeded, listitem))


def __getattr__(name):
    return fallback(__name__, name)
