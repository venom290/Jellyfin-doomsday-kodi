"""Playback through Jellyfin for Kodi's synced library.

Jellyfin for Kodi keeps a mapping from Jellyfin item ids to Kodi library ids in
special://database/jellyfin.db (table `jellyfin`). We open it read-only, find
the Kodi movie or episode id, and play that library item with Player.Open, so
Jellyfin for Kodi reports progress and watched state exactly as when you play
from the library. Titles that are not synced are handed to Jellyfin for Kodi's
own play route (plugin://plugin.video.jellyfin/?mode=play&id=...).
"""

import os
import sqlite3
from typing import Optional, Tuple

JF4K_ID = "plugin.video.jellyfin"


def normalize_id(item_id: str) -> str:
    """Jellyfin's API writes ids without dashes; the plugin's JSON writes GUIDs
    with them. Jellyfin for Kodi stores the dashless form."""
    return (item_id or "").replace("-", "").lower()


def lookup(db_path: str, item_id: str) -> Optional[Tuple[str, int]]:
    """(media_type, kodi_id) for a Jellyfin item, or None if it isn't synced."""
    if not item_id or not os.path.exists(db_path):
        return None
    uri = "file:{}?mode=ro".format(db_path.replace("?", "%3f").replace("#", "%23"))
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=2)
    except sqlite3.Error:
        return None
    try:
        nid = normalize_id(item_id)
        row = conn.execute(
            "SELECT media_type, kodi_id FROM jellyfin WHERE jellyfin_id = ? OR jellyfin_id = ? LIMIT 1",
            (nid, item_id)).fetchone()
        if row and row[1] is not None:
            return str(row[0]), int(row[1])
        return None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def count_synced(db_path: str) -> Optional[int]:
    """Number of mapped items, for the connection check."""
    if not os.path.exists(db_path):
        return None
    try:
        conn = sqlite3.connect("file:{}?mode=ro".format(db_path), uri=True, timeout=2)
        try:
            return int(conn.execute("SELECT COUNT(*) FROM jellyfin").fetchone()[0])
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def player_item(media_type: str, kodi_id: int) -> Optional[dict]:
    if media_type == "movie":
        return {"movieid": kodi_id}
    if media_type == "episode":
        return {"episodeid": kodi_id}
    return None


def plugin_url(item_id: str) -> str:
    return "plugin://{}/?mode=play&id={}".format(JF4K_ID, normalize_id(item_id))
