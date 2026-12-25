"""The screens of a few minutes of the video (WI-3.0.0-6).

The stretch is looked at twice a second, on this machine, and only the screens
that changed are kept: a warning that lasts two seconds is among them, which
the meeting's own frames (one every three seconds at most, meetingtool.frames)
may miss. What moves all the time (the cameras of who takes part) does not
count as a change.

Times are the meeting's, those of its transcript. Where the recording did not
begin with it, `offset` is what has to be added to reach the video's.
"""

import dataclasses

import av
import numpy as np

from meetingtool import texts
from meetingtool.frames import extract

STEP = 0.5
MOST_SCREENS = 24
SHOWN_EVERY = 45.0  # a stretch where nothing seems to change still shows one screen this often
MOVING_EVERY = 2.0  # while everything moves (a scroll, a change half way), one screen this often
DEFAULT_SECONDS, MOST_SECONDS, LEAST_SECONDS = 180, 300, 10
BEFORE = 60  # of a default stretch, what goes before the moment it is about
_WIDTH, _HEIGHT, _CELL = 320, 180, 10
_DIFFERENT, _LEAST_PIXELS = 25, 46  # how much a grey pixel moves to count, and how many make another screen
_CELL_PIXELS, _BUSY, _BUSY_SAMPLES = 3, 0.3, 20  # a cell that changes in 3 of every 10 looks is a camera


@dataclasses.dataclass(frozen=True)
class Screen:
    second: float  # of the meeting
    jpeg: bytes


def around(second):
    """The stretch looked at by default for a moment."""
    start = max(0, int(second) - BEFORE) // 10 * 10
    return start, start + DEFAULT_SECONDS


def wider(start, end):
    """A stretch around another one, as long as it can be; None if it already is."""
    if end - start >= MOST_SECONDS:
        return None
    begin = max(0, start - (MOST_SECONDS - (end - start)) // 2)
    return begin, begin + MOST_SECONDS


def _open(path):
    try:
        container = av.open(str(path))
    except (av.error.FFmpegError, OSError) as error:
        raise extract.FramesError("frames.cannot_open", path=str(path), detail=texts.External(str(error))) from error
    if not container.streams.video:
        container.close()
        raise extract.FramesError("frames.cannot_open", path=str(path), detail="")
    return container


def _samples(path, start, end, step=STEP):
    """(second of the video, frame) every `step` seconds from start to end:
    what was on at that second, also when its frame came long before (a
    recording may hold one only when something changes)."""
    container = _open(path)
    try:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        container.seek(int(max(0.0, start) / stream.time_base), stream=stream, backward=True)
        due, held, second = start, None, 0.0
        for frame in container.decode(stream):
            if frame.pts is None:
                continue
            second = float(frame.pts * stream.time_base)
            while held is not None and due <= end and due < second - 1e-3:
                yield due, held
                due += step
            if due > end:
                return
            held = frame
        last = max(second, (container.duration or 0) / av.time_base)
        while held is not None and due <= min(end, last):
            yield due, held
            due += step
    except av.error.FFmpegError as error:
        raise extract.FramesError("frames.cannot_decode", path=str(path), detail=texts.External(str(error))) from error
    finally:
        container.close()


def image_at(path, second):
    """The JPEG of what the video shows at a second of it, or None after its end."""
    for _, frame in _samples(path, max(0.0, second), second):
        return extract._jpeg(frame.to_ndarray(format="rgb24"))
    return None


def _grey(frame):
    return frame.reformat(width=_WIDTH, height=_HEIGHT, format="gray", interpolation="AREA").to_ndarray().astype(np.int16)


def _still(greys):
    """Which pixels do not move all the time."""
    if len(greys) < _BUSY_SAMPLES:
        return np.ones((_HEIGHT, _WIDTH), bool)
    counts = np.zeros((_HEIGHT // _CELL, _WIDTH // _CELL))
    for before, now in zip(greys, greys[1:]):
        moved = np.abs(now - before) > _DIFFERENT
        counts += moved.reshape(_HEIGHT // _CELL, _CELL, _WIDTH // _CELL, _CELL).sum(axis=(1, 3)) >= _CELL_PIXELS
    return np.kron(counts / (len(greys) - 1) < _BUSY, np.ones((_CELL, _CELL), bool)).astype(bool)


def changed(seconds, greys):
    """The positions of the looks that show another screen, at most MOST_SCREENS: the ones that changed the most.
    A screen counts once it stands still for a look: one half way through a change says nothing."""
    still, last, moving, found = _still(greys), None, None, []

    def apart(one, other):
        return int(((np.abs(greys[one] - greys[other]) > _DIFFERENT) & still).sum())

    for at in range(len(greys)):
        moved = _WIDTH * _HEIGHT if last is None else apart(at, last)
        since = seconds[at] - seconds[0 if last is None else last]
        settled = at == len(greys) - 1 or apart(at + 1, at) <= _LEAST_PIXELS
        moving = None if settled else seconds[at] if moving is None else moving
        if (moved > _LEAST_PIXELS and (settled or seconds[at] - moving >= MOVING_EVERY)) or since >= SHOWN_EVERY:
            found.append((moved, at))
            last, moving = at, None
    found = sorted(found, key=lambda one: (-one[0], one[1]))[:MOST_SCREENS]
    return sorted(at for _, at in found)


def screens(path, start, end, offset=0):
    """The screens of the meeting from `start` to `end` that differ, as Screen."""
    first, last = max(0.0, start + offset), end + offset
    seconds, greys, before = [], [], None
    for second, frame in _samples(path, first, last):
        seconds.append(second)
        greys.append(greys[-1] if frame is before else _grey(frame))
        before = frame
    if not greys:
        return []
    wanted = {seconds[at] for at in changed(seconds, greys)}
    found = []
    for second, frame in _samples(path, first, last):
        if second in wanted:
            found.append(Screen(second - offset, extract._jpeg(frame.to_ndarray(format="rgb24"))))
    return found
