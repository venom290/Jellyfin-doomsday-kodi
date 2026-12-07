"""Who we talk to the server as.

Preferred: borrow Jellyfin for Kodi's sign-in (plugin.video.jellyfin). It keeps
its server and token in addon_data/plugin.video.jellyfin/data.json. That file
is not a public interface, so everything here is defensive and read-only: we
never write to it, and if its shape changes we fall back to our own sign-in.

Fallback: our own session (Quick Connect or password), stored in this add-on's
profile as session.json.
"""

import json
import os
import uuid
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

JF4K_ID = "plugin.video.jellyfin"


@dataclass
class Session:
    server: str           # base URL, no trailing slash
    user_id: str
    token: str
    source: str           # "jf4k" (borrowed) or "own"
    user_name: str = ""
    server_name: str = ""
    server_id: str = ""

    @property
    def borrowed(self) -> bool:
        return self.source == "jf4k"

    def public(self) -> Dict[str, str]:
        """Safe to log or show: everything but the token."""
        d = asdict(self)
        d.pop("token", None)
        return d


def _date_key(server: Dict[str, Any]) -> str:
    # ISO-8601 strings sort chronologically; missing dates sort first.
    return str(server.get("DateLastAccessed") or "")


def server_address(server: Dict[str, Any]) -> str:
    """Address as Jellyfin for Kodi resolves it (it migrated ManualAddress and
    LocalAddress into a single `address` key; older files still have them)."""
    for k in ("address", "ManualAddress", "LocalAddress"):
        v = server.get(k)
        if v:
            return str(v).rstrip("/")
    return ""


def parse_jf4k(data: Dict[str, Any]) -> List[Session]:
    """Every signed-in server in a data.json, most recently used first."""
    out = []
    servers = data.get("Servers") or []
    for s in sorted(servers, key=_date_key, reverse=True):
        token = s.get("AccessToken")
        user = s.get("UserId")
        addr = server_address(s)
        if not (token and user and addr):
            continue
        name = ""
        for u in s.get("Users") or []:
            if u.get("Id") == user:
                name = u.get("Name") or ""
        out.append(Session(server=addr, user_id=str(user), token=str(token), source="jf4k", user_name=name,
                           server_name=str(s.get("Name") or ""), server_id=str(s.get("Id") or "")))
    return out


def load_jf4k(addon_data_root: str) -> List[Session]:
    """addon_data_root: the translated special://profile/addon_data/ folder."""
    path = os.path.join(addon_data_root, JF4K_ID, "data.json")
    try:
        with open(path, "rb") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict):
        return []
    return parse_jf4k(data)


def load_own(profile: str) -> Optional[Session]:
    try:
        with open(os.path.join(profile, "session.json"), "r", encoding="utf-8") as f:
            d = json.load(f)
        return Session(server=d["server"], user_id=d["user_id"], token=d["token"], source="own",
                       user_name=d.get("user_name", ""), server_name=d.get("server_name", ""),
                       server_id=d.get("server_id", ""))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_own(profile: str, session: Session) -> None:
    os.makedirs(profile, exist_ok=True)
    path = os.path.join(profile, "session.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(asdict(session), f)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def clear_own(profile: str) -> None:
    try:
        os.remove(os.path.join(profile, "session.json"))
    except OSError:
        pass


def device_id(profile: str) -> str:
    """Our own stable device id (used only for our own sessions)."""
    path = os.path.join(profile, "device_id")
    try:
        with open(path, "r") as f:
            v = f.read().strip()
            if v:
                return v
    except OSError:
        pass
    v = uuid.uuid4().hex
    os.makedirs(profile, exist_ok=True)
    with open(path, "w") as f:
        f.write(v)
    return v
