"""Stand-in for Kodi's xbmcgui module (tests only).

Dialogs answer with Kodi's "cancelled" values (select -1, input "", yesno
False); tests monkeypatch the methods they need. Windows keep their
properties in a dict, lowercasing names as Kodi does.
"""

from _generic import Stub, fallback

NOTIFICATION_INFO = "info"
NOTIFICATION_WARNING = "warning"
NOTIFICATION_ERROR = "error"

INPUT_ALPHANUM, INPUT_NUMERIC, INPUT_DATE, INPUT_TIME, INPUT_IPADDRESS, INPUT_PASSWORD = 0, 1, 2, 3, 4, 5
PASSWORD_VERIFY, ALPHANUM_HIDE_INPUT = 1, 2
DLG_YESNO_NO_BTN, DLG_YESNO_YES_BTN, DLG_YESNO_CUSTOM_BTN = 10, 11, 12

ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT, ACTION_MOVE_UP, ACTION_MOVE_DOWN = 1, 2, 3, 4
ACTION_PAGE_UP, ACTION_PAGE_DOWN = 5, 6
ACTION_SELECT_ITEM = 7
ACTION_PREVIOUS_MENU = 10
ACTION_PAUSE = 12
ACTION_SHOW_INFO = 11
ACTION_PLAYER_FORWARD, ACTION_PLAYER_REWIND, ACTION_PLAYER_PLAY = 77, 78, 79
ACTION_NAV_BACK = 92
ACTION_MOUSE_LEFT_CLICK = 100
ACTION_CONTEXT_MENU = 117
ACTION_PLAYER_PLAYPAUSE = 229

notifications = []  # (heading, message)


class Dialog(Stub):
    def ok(self, heading, message):
        return True

    def yesno(self, heading, message, nolabel="", yeslabel="", autoclose=0, defaultbutton=0):
        return False

    def yesnocustom(self, heading, message, customlabel, nolabel="", yeslabel="", autoclose=0, defaultbutton=0):
        return -1

    def select(self, heading, list, autoclose=0, preselect=-1, useDetails=False):  # noqa: A002
        return -1

    def multiselect(self, heading, options, autoclose=0, preselect=None, useDetails=False):
        return None

    def contextmenu(self, list):  # noqa: A002
        return -1

    def input(self, heading, defaultt="", type=INPUT_ALPHANUM, option=0, autoclose=0):  # noqa: A002
        return ""

    def numeric(self, type, heading, defaultt="", bHiddenInput=False):  # noqa: A002
        return ""

    def notification(self, heading, message, icon=NOTIFICATION_INFO, time=5000, sound=True):
        notifications.append((heading, message))

    def textviewer(self, heading, text, usemono=False):
        pass

    def browse(self, *args, **kwargs):
        return ""


class DialogProgress(Stub):
    def create(self, heading, message=""):
        self.heading, self.message, self.percent = heading, message, 0

    def update(self, percent, message=""):
        self.percent, self.message = percent, message or getattr(self, "message", "")

    def iscanceled(self):
        return False

    def close(self):
        pass


class DialogProgressBG(DialogProgress):
    def update(self, percent=0, heading="", message=""):
        self.percent = percent

    def isFinished(self):
        return True


class ListItem(Stub):
    def __init__(self, label="", label2="", path="", offscreen=False):
        self._label, self._label2, self._path = label, label2, path
        self._art, self._props = {}, {}

    def getLabel(self):
        return self._label

    def setLabel(self, label):
        self._label = label

    def getLabel2(self):
        return self._label2

    def setLabel2(self, label):
        self._label2 = label

    def getPath(self):
        return self._path

    def setPath(self, path):
        self._path = path

    def setArt(self, values):
        self._art.update(values)

    def getArt(self, key):
        return self._art.get(key, "")

    def setProperty(self, key, value):
        self._props[key.lower()] = value

    def getProperty(self, key):
        return self._props.get(key.lower(), "")

    def setProperties(self, values):
        for k, v in values.items():
            self.setProperty(k, v)


class Control(Stub):
    def __init__(self, *args, **kwargs):
        self._visible, self._label, self._items = True, "", []

    def getId(self):
        return 0

    def setVisible(self, visible):
        self._visible = bool(visible)

    def isVisible(self):
        return self._visible

    def setLabel(self, label="", *args, **kwargs):
        self._label = label

    def getLabel(self):
        return self._label

    def addItem(self, item):
        self._items.append(item)

    def addItems(self, items):
        self._items.extend(items)

    def reset(self):
        self._items = []

    def size(self):
        return len(self._items)

    def getListItem(self, index):
        return self._items[index]

    def getSelectedPosition(self):
        return 0 if self._items else -1

    def getSelectedItem(self):
        return self._items[0] if self._items else None


ControlButton = ControlImage = ControlLabel = ControlList = ControlGroup = ControlProgress = Control
ControlTextBox = ControlFadeLabel = ControlRadioButton = ControlEdit = ControlSlider = Control


class Window(Stub):
    def __init__(self, *args, **kwargs):
        self._props, self._controls, self._focus = {}, {}, 0

    def setProperty(self, key, value):
        self._props[key.lower()] = value

    def getProperty(self, key):
        return self._props.get(key.lower(), "")

    def clearProperty(self, key):
        self._props.pop(key.lower(), None)

    def clearProperties(self):
        self._props.clear()

    def getControl(self, control_id):
        if control_id not in self._controls:
            self._controls[control_id] = Control()
        return self._controls[control_id]

    def getFocusId(self):
        return self._focus

    def setFocusId(self, control_id):
        self._focus = control_id

    def setFocus(self, control):
        pass

    def show(self):
        pass

    def close(self):
        pass

    def doModal(self):
        pass


class WindowDialog(Window):
    pass


class WindowXML(Window):
    pass


class WindowXMLDialog(WindowXML):
    pass


def getCurrentWindowId():
    return 10000


def getCurrentWindowDialogId():
    return 9999


def __getattr__(name):
    return fallback(__name__, name)
