"""Stand-in for Kodi's xbmcvfs module (tests only).

special:// paths map into a temporary Kodi home (KODI_STUB_HOME, created on
first import), laid out like a real one: home/userdata/addon_data, Database, temp.
"""

import os
import shutil
import tempfile

from _generic import Stub, fallback

HOME = os.environ.get("KODI_STUB_HOME") or tempfile.mkdtemp(prefix="kodi-stub-")
os.environ["KODI_STUB_HOME"] = HOME

_SPECIAL = (
    ("special://profile/", os.path.join(HOME, "userdata") + os.sep),
    ("special://masterprofile/", os.path.join(HOME, "userdata") + os.sep),
    ("special://userdata/", os.path.join(HOME, "userdata") + os.sep),
    ("special://database/", os.path.join(HOME, "userdata", "Database") + os.sep),
    ("special://temp/", os.path.join(HOME, "temp") + os.sep),
    ("special://home/", HOME + os.sep),
)


def translatePath(path: str) -> str:
    for prefix, real in _SPECIAL:
        if path.startswith(prefix):
            return real + path[len(prefix):].replace("/", os.sep)
    for prefix, real in _SPECIAL:  # without the trailing slash
        if path == prefix.rstrip("/"):
            return real
    return path


def exists(path: str) -> bool:
    return os.path.exists(translatePath(path))


def mkdir(path: str) -> bool:
    try:
        os.mkdir(translatePath(path))
        return True
    except OSError:
        return False


def mkdirs(path: str) -> bool:
    os.makedirs(translatePath(path), exist_ok=True)
    return True


def delete(path: str) -> bool:
    try:
        os.remove(translatePath(path))
        return True
    except OSError:
        return False


def rmdir(path: str, force: bool = False) -> bool:
    try:
        (shutil.rmtree if force else os.rmdir)(translatePath(path))
        return True
    except OSError:
        return False


def listdir(path: str):
    p = translatePath(path)
    names = os.listdir(p)
    return ([n for n in names if os.path.isdir(os.path.join(p, n))],
            [n for n in names if not os.path.isdir(os.path.join(p, n))])


class File(Stub):
    def __init__(self, path: str, mode: str = "r"):
        self._f = open(translatePath(path), "wb" if "w" in mode else "rb")

    def read(self, n: int = -1) -> str:
        return self._f.read(n).decode("utf-8", "replace")

    def readBytes(self, n: int = -1) -> bytearray:
        return bytearray(self._f.read(n))

    def write(self, data) -> bool:
        self._f.write(data.encode("utf-8") if isinstance(data, str) else bytes(data))
        return True

    def size(self) -> int:
        return os.fstat(self._f.fileno()).st_size

    def close(self) -> None:
        self._f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def __getattr__(name):
    return fallback(__name__, name)
