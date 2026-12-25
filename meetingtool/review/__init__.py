"""Reviewing a stretch of a meeting and correcting its report (WI-3.0.0-6, the
3.0.0 proposal's part B).

- search: finds, on this machine and with no AI, when a meeting speaks of
  something, and which part of the report it belongs to.
- stretch: the screens that change in a few minutes of the video.
- proposal: asks a model about that stretch, checks what it answers, and keeps
  it apart until the person accepts it.
- versions: the report's versions, its sections, and the Word made again.

Nothing here changes a report by itself: only what the person accepts or
writes becomes a new version, and the one before is kept.
"""

from meetingtool import texts


class ReviewError(texts.Failure):
    """A review or a correction that cannot be done; the report is as it was."""
