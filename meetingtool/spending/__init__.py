"""What the application spends with the person's keys, and the caps it stops
at (WI-3.0.0-4, the 3.0.0 proposal's part C).

Four caps, kept in Settings: one meeting, the automatic reviews of one
meeting, one project in a month, and the whole application in a month. Before
every paid request (gemini.call_checked) a Meter writes down, in the month's
record, the most that request can cost; when the answer comes, what it cost
takes its place. A request that would go over a cap is not sent: the run asks
the person and waits.

What is not known is never counted as nothing: a request that was sent and
had no answer, or whose process died waiting for it, stays at the most it
could cost. A month's record that cannot be read stops what pays, for the
same reason. What is done with the person's ChatGPT has no cost in dollars:
only the meeting is counted.

The record is <data>/spending-YYYY-MM.json, one entry a request; every
change is made holding the data folder's lock (meetingtool.disk).
"""

import dataclasses
import datetime
import json
import math
import re
import secrets
from pathlib import Path

from meetingtool import disk, texts
from meetingtool.reading import gemini

# In US$, as the owner set them (proposal 3.0.0, P4 and P10), in the order Settings shows them.
CAPS = {"meeting": 1.50, "reviews": 0.50, "project": 25.0, "month": 100.0}
CAP_TOP = {"meeting": 5.0, "reviews": 5.0, "project": 10000.0, "month": 10000.0}
_NAME = re.compile(r"spending-\d{4}-\d{2}\.json")
_SLACK = 1e-9  # so that a sum of floats that reaches a cap exactly is not over it


class SpendingError(texts.Failure):
    """A cap that cannot be kept, or a month's record that cannot be read."""


def check_caps(values):
    """The caps a form brings (text or numbers), as numbers of cents."""
    caps = {}
    for name in CAPS:
        value = values.get(name)
        try:
            number = float(value.strip().replace(",", ".")) if isinstance(value, str) else float(value)
        except (TypeError, ValueError):
            number = math.nan
        least = 0.01 if name == "meeting" else 0.0  # nothing is ever done under a meeting's cap of 0
        if isinstance(value, bool) or not least <= number <= CAP_TOP[name]:
            raise SpendingError("spending.bad_cap", cap=texts.Message(CAP_KEYS[name]), least=least, top=CAP_TOP[name])
        caps[name] = round(number, 2)
    return caps


CAP_KEYS = {"meeting": "app.caps.meeting", "reviews": "app.caps.reviews", "project": "app.caps.project",
            "month": "app.caps.month"}


def this_month():
    """The calendar month here, as YYYY-MM."""
    return gemini.today().strftime("%Y-%m")


def _path(data_dir, month):
    return Path(data_dir) / f"spending-{month}.json"


def _amount(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def _read(data_dir, month):
    """The month's record: {"entries": [...], "subscription": {run: project}}."""
    path = _path(data_dir, month)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        entries, subscription = record["entries"], record["subscription"]
        whole = (isinstance(entries, list) and isinstance(subscription, dict)
                 and all(isinstance(project, str) for project in subscription.values())
                 and all(isinstance(entry[name], str) for entry in entries for name in ("id", "project", "run"))
                 and all(_amount(entry["worst"]) and (entry["cost"] is None or _amount(entry["cost"]))
                         for entry in entries))
    except FileNotFoundError:
        record, whole = None, True
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SpendingError("spending.unreadable", path=str(path), detail=texts.outside(error)) from None
    if not whole:
        raise SpendingError("spending.unreadable", path=str(path), detail="")
    if record is not None:
        return record
    first = not any(_NAME.fullmatch(p.name) for p in Path(data_dir).glob("spending-*.json"))
    return {"entries": _before(data_dir, month) if first else [], "subscription": {}}


def _before(data_dir, month):
    """What the runs of this month had spent when the first record is made
    (an earlier version kept each run's cost, and no record of the month)."""
    entries = []
    for path in [*Path(data_dir).glob("*/results/*/run.json"), *Path(data_dir).glob("*/processing/*/kept.json")]:
        project = path.parent.parent.parent
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
            ended = run.get("finished_utc") or run.get("failed_utc") or ""
            day = datetime.datetime.fromisoformat(ended.replace("Z", "+00:00")).astimezone()
            costs = [run.get(name, 0.0) for name in ("cost_usd", "paid_before_usd", "paid_usd")]
        except (OSError, ValueError, AttributeError):
            continue
        cost = round(sum(value for value in costs if _amount(value)), 6)
        if day.strftime("%Y-%m") == month and cost and (project / "project.json").is_file():
            entries.append({"id": f"before-{path.parent.name}", "project": project.name, "run": path.parent.name,
                            "worst": cost, "cost": cost})
    return entries


def _write(data_dir, month, record):
    disk.write_text(_path(data_dir, month), json.dumps(record, ensure_ascii=False, indent=1) + "\n")


def _counted(entry):
    """What an entry counts for the caps: its cost, or the most it can be."""
    return entry["worst"] if entry["cost"] is None else entry["cost"]


def used(record, project=None):
    return sum(_counted(entry) for entry in record["entries"] if project in (None, entry["project"]))


def month(data_dir, when=None):
    """What a month shows: {project: {"paid", "subscription" (meetings of
    each kind), "spent", "unknown" (the part of it that is not known)}}."""
    record = _read(data_dir, when or this_month())
    found = {}

    def row(project):
        return found.setdefault(project, {"paid": set(), "subscription": set(), "spent": 0.0, "unknown": 0.0})

    for entry in record["entries"]:
        line = row(entry["project"])
        line["paid"].add(entry["run"])
        line["spent"] += _counted(entry)
        line["unknown"] += entry["worst"] if entry["cost"] is None else 0.0
    for run, project in record["subscription"].items():
        if run not in row(project)["paid"]:
            row(project)["subscription"].add(run)
    return {project: line | {"paid": len(line["paid"]), "subscription": len(line["subscription"])}
            for project, line in found.items()}


def note_subscription(data_dir, when, project, run):
    """Count a meeting done with the person's ChatGPT. Nothing depends on it:
    a record that cannot be written now does not fail the run."""
    try:
        with disk.locked(data_dir):
            record = _read(data_dir, when)
            record["subscription"][run] = project
            _write(data_dir, when, record)
    except (OSError, texts.Failure):
        pass


@dataclasses.dataclass(frozen=True)
class Over:
    """A cap that a request, or a run, could go over."""
    cap: str  # meeting, project or month
    spent: float
    worst: float
    limit: float

    @property
    def total(self):
        return self.spent + self.worst

    def as_dict(self):
        return {"cap": self.cap, "spent": round(self.spent, 4), "worst": round(self.worst, 4),
                "total": round(self.total, 4), "limit": round(self.limit, 4)}


def _over_the_month(record, caps, project, worst):
    found = [Over("project", used(record, project), worst, caps["project"]),
             Over("month", used(record), worst, caps["month"])]
    return [over for over in found if over.total > over.limit + _SLACK]


def before_a_run(data_dir, caps, project, most):
    """The month's caps that a run costing at most `most` could go over."""
    return _over_the_month(_read(data_dir, this_month()), caps, project, most) if most > 0 else []


class Meter:
    """The caps of one run. `cap` is its meeting's, with what earlier
    attempts paid (`before`) in it; `limit` is that cap, or what the person
    allowed over it; `granted`, up to where this run may go over the month's
    caps, because the person said so. `caps` gives
    the caps as they are now; `ask(overs, worst, what, why)` returns when the
    person allows the request, and raises when they do not."""

    def __init__(self, data_dir, project, run, cap, caps, ask, before=0.0, granted=0.0):
        self.data_dir, self.project, self.run = Path(data_dir), project, run
        self.cap = self.limit = cap
        self.before, self.granted = before, granted
        self.caps, self.ask = caps, ask
        self.month = this_month()  # a run that goes on into the next month counts in the one it began in

    def _over(self, record, spent, worst):
        meeting = Over("meeting", self.before + spent, worst, self.cap)
        found = [meeting] if meeting.total > self.limit + _SLACK else []
        if spent + worst > self.granted + _SLACK:
            found += _over_the_month(record, self.caps(), self.project, worst)
        return found

    def room(self, spent):
        """How far `spent`, this run's, can go without asking."""
        record, caps = _read(self.data_dir, self.month), self.caps()
        left = min(caps["project"] - used(record, self.project), caps["month"] - used(record))
        return min(self.limit - self.before, max(self.granted, spent + left))

    def reserve(self, spent, worst, what, why=""):
        """Write down a request that can cost `worst` before it is sent, and
        return its identifier; ask first if it could go over a cap."""
        while True:
            with disk.locked(self.data_dir):
                record = _read(self.data_dir, self.month)
                over = self._over(record, spent, worst)
                if not over:
                    entry = {"id": secrets.token_hex(8), "project": self.project, "run": self.run,
                             "worst": round(worst, 6), "cost": None}
                    record["entries"].append(entry)
                    _write(self.data_dir, self.month, record)
                    return entry["id"]
            self.ask(over, worst, what, why)
            self.limit = max(self.limit, self.before + spent + worst)
            self.granted = max(self.granted, spent + worst)

    def settle(self, identifier, cost):
        """What a request cost. If it cannot be written, it stays at the most
        it could cost: the answer, already paid, is not lost for that."""
        try:
            with disk.locked(self.data_dir):
                record = _read(self.data_dir, self.month)
                for entry in record["entries"]:
                    if entry["id"] == identifier:
                        entry["cost"] = round(cost, 6)
                record["entries"] = [entry for entry in record["entries"] if entry["id"] != identifier or cost]
                _write(self.data_dir, self.month, record)
        except (OSError, texts.Failure):
            pass
