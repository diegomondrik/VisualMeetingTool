"""A meeting's video and images, on this machine (WI-3.0.0-3).

The video is never copied: the person picks it in Windows' own dialog, which
gives the program its path (a browser's page never learns one), and the
meeting's record keeps where it is, with its size and its date to notice a
different file put in its place. The page is given an identifier of what was
picked, and sends that back: no request carries a path. Nothing here, nor in
the rest of the application, writes to the video or deletes it.

The images are the frames kept in the meeting's own folder. The person can
delete them; the Word report has its own copies inside and is not touched.
"""

import os
import secrets
import threading
from pathlib import Path

from meetingtool import texts
from meetingtool.app import library
from meetingtool.projects import store

VIDEO_SUFFIXES = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".wmv", ".m4v")
# How long a screen waits for the disk that holds a video: a network folder that is not there can take a minute.
LOOK_WAIT = 3.0
PICKED_LIMIT = 50
UPLOADS_DIR = ".meetingtool-uploads"  # in the data folder, cleared at every start


class MediaError(texts.Failure):
    """The video or the images could not be handled as asked."""


def signature(path):
    """{"size", "modified_ns"} of a file, or None if it is not there."""
    try:
        path = Path(path)
        found = path.stat()
        return {"size": found.st_size, "modified_ns": found.st_mtime_ns} if path.is_file() else None
    except (OSError, ValueError):
        return None


_looking, _looking_lock = {}, threading.Lock()  # one look at a time for each path, however many screens ask


def look(path):
    """signature(), or None when the disk does not answer within LOOK_WAIT seconds."""
    key = str(path)

    def ask(found):
        try:
            found.append(signature(path))
        finally:
            with _looking_lock:
                _looking.pop(key, None)

    with _looking_lock:
        if key not in _looking:
            found = []
            _looking[key] = (threading.Thread(target=ask, args=(found,), daemon=True), found)
            _looking[key][0].start()
        looking, found = _looking[key]
    looking.join(LOOK_WAIT)
    return found[0] if found else None


def check_place(data_dir, path):
    """MediaError for a video inside the folders the application works in and
    clears (its uploads, the runs being processed and their results): it
    would be deleted. The path is judged as it is written and as the disk
    resolves it, so ask only after look() found it."""
    for place, root in ((os.path.abspath(path), os.path.abspath(data_dir)),
                        (os.path.realpath(path), os.path.realpath(data_dir))):
        try:
            inside = Path(place).relative_to(root).parts
        except ValueError:
            continue
        folders = [part.casefold() for part in inside[:-1]]
        if folders[:1] == [UPLOADS_DIR] or folders[1:2] in ([library.PROCESSING_DIR], [library.RESULTS_DIR]):
            raise MediaError("app.video.working_folder")


def video(record):
    """What a meeting's screen says of its video: {"state", "path"}, the
    state being unknown (nobody said where it is), missing, changed (another
    file is there) or there."""
    path = record.get("recording")
    if not isinstance(path, str) or not path:
        return {"state": "unknown", "path": ""}
    found, used = look(path), record.get("recording_file")
    if found is None:
        state = "missing"
    elif isinstance(used, dict) and used != found:
        state = "changed"
    else:
        state = "there"
    return {"state": state, "path": path}


class Videos:
    """The videos picked in this session, by identifier."""

    def __init__(self, data_dir, choose=None):
        self.data_dir = data_dir
        self.choose = choose or choose_with_the_system
        self.picked = {}
        self.dialog = threading.Lock()

    def pick(self, title):
        """The path the person picks in the system's dialog, or None if they
        cancel. One dialog at a time."""
        if not self.dialog.acquire(blocking=False):
            raise MediaError("app.video.dialog_open")
        try:
            chosen = self.choose(title)
        finally:
            self.dialog.release()
        if not chosen:
            return None
        path = Path(chosen)
        if path.suffix.lower() not in VIDEO_SUFFIXES:
            raise MediaError("app.refused.bad_file", kinds=", ".join(VIDEO_SUFFIXES))
        if look(path) is None:
            raise MediaError("app.request.video_gone")
        check_place(self.data_dir, path)
        return path

    def add(self, path):
        identifier = secrets.token_hex(12)
        self.picked[identifier] = Path(path)
        while len(self.picked) > PICKED_LIMIT:
            self.picked.pop(next(iter(self.picked)))
        return identifier

    def get(self, identifier):
        return self.picked.get(identifier)


def set_video(data_dir, project_id, meeting_id, path):
    """Record where a meeting's video is now. If its size is not that of the
    file named when the meeting was processed, the record keeps what that one
    was, so that the screen says it is another until the person says it is the
    same. One named later by hand is only the person's word: another replaces it."""
    record = library.meeting_record(data_dir, project_id, meeting_id)
    found, used = look(path), record.get("recording_file")
    if found is None:
        raise MediaError("app.request.video_gone")
    by_hand = not isinstance(used, dict) or record.get("recording_by_hand") is True
    if not by_hand and used.get("size") != found["size"]:
        found = used
    store.change_meeting(data_dir, project_id, meeting_id, recording=str(path), recording_file=found,
                         recording_by_hand=by_hand)


def accept_video(data_dir, project_id, meeting_id):
    """The person says the file in the video's place is the same video."""
    record = library.meeting_record(data_dir, project_id, meeting_id)
    found = look(record["recording"]) if isinstance(record.get("recording"), str) and record["recording"] else None
    if found is None:
        raise MediaError("app.request.video_gone")
    store.change_meeting(data_dir, project_id, meeting_id, recording_file=found)


def delete_images(data_dir, project_id, meeting_ids):
    """Delete the frames kept of those meetings, and only them; every meeting
    is found before anything is deleted. MediaError if some file could not be
    deleted (it can be asked again)."""
    if not isinstance(meeting_ids, list) or not meeting_ids or not all(isinstance(one, str) for one in meeting_ids):
        raise MediaError("app.images.none_chosen")
    folders = {}
    for meeting_id in meeting_ids:
        folder = library.meeting_folder(data_dir, project_id,
                                        library.meeting_record(data_dir, project_id, meeting_id))
        if folder is None:
            raise library.NotFound(meeting_id)
        folders[meeting_id] = folder
    left = 0
    for meeting_id, folder in folders.items():
        # What a review of a stretch shows is an image of the video too (meetingtool.review.proposal).
        failed, images = 0, [*library.images(folder), *(folder / "reviews").glob("*.jpg")]
        if images:  # said first: a record that cannot be written leaves every image, and while any is left it is shown
            store.change_meeting(data_dir, project_id, meeting_id, images_deleted_utc=store._now_utc())
        for image in images:
            try:
                image.unlink(missing_ok=True)
            except OSError:
                failed += 1
        left += failed
    if left:
        raise MediaError("app.images.not_all", left=left)


def choose_with_the_system(title):
    """Windows' dialog to open a file, for the kinds of video the program
    reads; the path picked, or None."""
    if os.name != "nt":
        raise MediaError("app.video.windows_only")
    import ctypes
    from ctypes import wintypes

    class OpenFileName(ctypes.Structure):
        _fields_ = [("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hInstance", wintypes.HINSTANCE),
                    ("lpstrFilter", ctypes.c_void_p), ("lpstrCustomFilter", ctypes.c_void_p),
                    ("nMaxCustFilter", wintypes.DWORD), ("nFilterIndex", wintypes.DWORD),
                    ("lpstrFile", ctypes.c_void_p), ("nMaxFile", wintypes.DWORD), ("lpstrFileTitle", ctypes.c_void_p),
                    ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", wintypes.LPCWSTR),
                    ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD), ("nFileOffset", wintypes.WORD),
                    ("nFileExtension", wintypes.WORD), ("lpstrDefExt", wintypes.LPCWSTR),
                    ("lCustData", wintypes.LPARAM), ("lpfnHook", ctypes.c_void_p),
                    ("lpTemplateName", wintypes.LPCWSTR), ("pvReserved", ctypes.c_void_p),
                    ("dwReserved", wintypes.DWORD), ("FlagsEx", wintypes.DWORD)]

    user32, dialogs = ctypes.WinDLL("user32"), ctypes.WinDLL("comdlg32")
    ole32 = ctypes.WinDLL("ole32")
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                       *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE,
                                       wintypes.LPVOID]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    dialogs.GetOpenFileNameW.argtypes = [ctypes.POINTER(OpenFileName)]
    patterns = ";".join(f"*{suffix}" for suffix in VIDEO_SUFFIXES)
    kinds = ctypes.create_unicode_buffer(f"{patterns}\0{patterns}\0")
    chosen = ctypes.create_unicode_buffer(32768)
    folder = os.getcwd()  # the dialog may change the program's
    com = ole32.CoInitializeEx(None, 0x2)  # the dialog's own needs: an apartment of this thread
    # An unseen window always on top owns the dialog, so that it never opens behind the application's.
    owner = user32.CreateWindowExW(0x8, "STATIC", title, 0x80000000, 0, 0, 0, 0, None, None, None, None)
    try:
        user32.SetForegroundWindow(owner)
        asked = OpenFileName(lStructSize=ctypes.sizeof(OpenFileName), hwndOwner=owner,
                             lpstrFilter=ctypes.addressof(kinds), nFilterIndex=1,
                             lpstrFile=ctypes.addressof(chosen), nMaxFile=len(chosen), lpstrTitle=title,
                             # explorer, file and path must exist, keep the folder, no read-only box
                             Flags=0x80000 | 0x1000 | 0x800 | 0x8 | 0x4)
        if dialogs.GetOpenFileNameW(ctypes.byref(asked)):
            return chosen.value
        failed = dialogs.CommDlgExtendedError()  # 0: the person cancelled
        if failed:
            raise MediaError("app.video.dialog_failed", code=failed)
        return None
    finally:
        user32.DestroyWindow(owner)
        if com in (0, 1):
            ole32.CoUninitialize()
        os.chdir(folder)
