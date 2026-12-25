"""The list of AI models the application may use, and how it is brought up to
date (WI-3.0.0-5).

The list is data: catalog.json, next to this file. It says each model's price,
what it may be used for (a task: the summary, reading the frames, the question
register, reviewing a stretch), through what (the person's key or their ChatGPT subscription) and
whether that was tested; and which one is recommended for each way of paying.
A model enters it after a comparison (tools/compare_models.py) and with the
owner's signature, as any other change of the repository.

The application carries the list of its version and can fetch a newer one from
the repository when the person asks. A fetched list is material from outside:
it is read by check(), which takes ids, names, prices and those choices and
nothing else. No address, no prompt and no code comes from it, and the
providers are the three this program knows. A model a provider offers and the
list does not have is only named (unreviewed()): without its price no cap can
hold, and nobody has looked at what it writes.
"""

import dataclasses
import datetime
import http.client
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

from meetingtool import disk, texts

BUILT_IN = Path(__file__).parent / "catalog.json"
FETCHED_NAME = "models.json"  # in the data folder
SCHEMA = 1
SOURCE = "https://raw.githubusercontent.com/diegomondrik/VisualMeetingTool/main/meetingtool/models/catalog.json"
LIMIT = 256 * 1024
LISTING_LIMIT = 8 * 1024 * 1024
TIMEOUT = 20
MOST_MODELS = 60
TOP_PRICE = 1000.0
LOWEST_PRICE = 0.01
LEAST_OF_OWN = 0.25  # a fetched price under this part of the one this version carries is taken for a mistake

TASKS = ("summary", "reading", "register", "review")
ROUTES = ("key", "chatgpt")
STATES = ("tested", "untested")
PROVIDERS = ("openai", "anthropic", "gemini")
FAMILIES = {"openai": "gpt-", "anthropic": "claude-", "gemini": "gemini-"}  # how each one's ids start
# For each way of paying, how each task is reached, and with which providers ("" is any).
WAYS = {
    "combined": {"summary": ("chatgpt", "openai"), "reading": ("key", "gemini"), "register": ("key", "gemini"),
                 "review": ("chatgpt", "openai")},
    "chatgpt": {task: ("chatgpt", "openai") for task in TASKS},
    "claude": {task: ("key", "anthropic") for task in TASKS},
    "keys": {task: ("key", "") for task in TASKS},
}
_ID = re.compile(r"[a-z0-9][a-z0-9.-]{1,59}")

# Where each provider lists its models, and the ones of general use among them: their version is the two numbers.
LISTINGS = {
    "openai": ("https://api.openai.com/v1/models", re.compile(r"gpt-(\d+)(?:\.(\d+))?(?:-[a-z]+)?")),
    "anthropic": ("https://api.anthropic.com/v1/models?limit=1000",
                  re.compile(r"claude-[a-z]+-(\d+)(?:-(\d{1,2}))?")),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
               re.compile(r"gemini-(\d+)(?:\.(\d+))?-(?:flash|pro)")),
}


class CatalogError(texts.Failure):
    """A list of models that cannot be used; the one before stays."""


@dataclasses.dataclass(frozen=True)
class Entry:
    id: str
    label: str
    provider: str
    prices: tuple  # ((from day, input, output), ...), in order, US$ per million tokens
    tasks: dict  # {task: {route: "tested" or "untested"}}


@dataclasses.dataclass(frozen=True)
class Catalog:
    revision: int
    updated: str
    models: dict  # {id: Entry}
    recommended: dict  # {way: {task: id}}
    successors: dict
    reviewed: dict  # {provider: (major, minor)} of the newest version somebody looked at

    def options(self, way, task):
        """The ids that can do `task` with that way of paying, in the list's order."""
        route, provider = WAYS[way][task]
        return [entry.id for entry in self.models.values()
                if route in entry.tasks.get(task, {}) and provider in ("", entry.provider)]

    def tested(self, way, task, model_id):
        return self.models[model_id].tasks[task][WAYS[way][task][0]] == "tested"

    def ways(self):
        """The ways of paying that can do every task: a list that leaves one
        without a model for something does not offer it."""
        return tuple(way for way in WAYS if way in self.recommended)

    def choice(self, way, task, chosen=None):
        """`chosen`, or the one that took its place, if it can do `task` that
        way; the recommended one otherwise."""
        chosen = self.successors.get(chosen, chosen) if isinstance(chosen, str) else None
        return chosen if chosen in self.options(way, task) else self.recommended[way][task]


def _need(right, what):
    if not right:
        raise CatalogError("models.invalid", what=what)


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _prices(rows, where):
    _need(isinstance(rows, list) and 1 <= len(rows) <= 20, where)
    found = []
    for row in rows:
        _need(isinstance(row, list) and len(row) == 3 and isinstance(row[0], str), where)
        try:
            day = datetime.date.fromisoformat(row[0])
        except ValueError:
            raise CatalogError("models.invalid", what=where) from None
        # Never nothing, or next to it: such a price would let a cap pass without a word.
        _need(all(_number(price) and LOWEST_PRICE <= price <= TOP_PRICE for price in row[1:]), where)
        found.append((day, float(row[1]), float(row[2])))
    _need(found == sorted(found) and len({row[0] for row in found}) == len(found), where)
    return tuple(found)


def _entry(item, number):
    where = f"models[{number}]"
    _need(isinstance(item, dict), where)
    model_id, label, tasks = item.get("id"), item.get("label"), item.get("tasks")
    _need(isinstance(model_id, str) and _ID.fullmatch(model_id), f"{where}.id")
    _need(isinstance(label, str) and 0 < len(label) <= 60 and label.isprintable() and label.strip() == label,
          f"{where}.label")
    _need(item.get("provider") in PROVIDERS and model_id.startswith(FAMILIES[item["provider"]]), f"{where}.provider")
    _need(isinstance(tasks, dict) and tasks, f"{where}.tasks")
    kept = {}
    for task, routes in tasks.items():
        if task not in TASKS:
            continue  # one a later version knows
        _need(isinstance(routes, dict) and routes and all(
            route in ROUTES and state in STATES for route, state in routes.items()), f"{where}.tasks.{task}")
        _need("chatgpt" not in routes or item["provider"] == "openai", f"{where}.tasks.{task}")
        # The frames and the register are not asked of OpenAI with a key: nobody measured what they cost.
        _need("key" not in routes or item["provider"] != "openai" or task in ("summary", "review"),
              f"{where}.tasks.{task}")
        kept[task] = dict(routes)
    return Entry(model_id, label, item["provider"], _prices(item.get("prices"), f"{where}.prices"), kept)


def check(data):
    """The Catalog that `data` (parsed JSON) says, or CatalogError naming what is wrong with it."""
    _need(isinstance(data, dict), "schema")
    if data.get("schema") != SCHEMA:
        raise CatalogError("models.newer")
    revision, updated = data.get("revision"), data.get("updated")
    _need(type(revision) is int and 0 < revision < 10 ** 9, "revision")
    _need(isinstance(updated, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", updated), "updated")
    items = data.get("models")
    _need(isinstance(items, list) and 1 <= len(items) <= MOST_MODELS, "models")
    entries = [_entry(item, number) for number, item in enumerate(items)]
    models = {entry.id: entry for entry in entries}
    _need(len(models) == len(entries), "models")
    successors = data.get("successors", {})
    # Of the same family, which is the same company: another one is the person's to choose.
    _need(isinstance(successors, dict) and all(isinstance(new, str) and new in models and old not in models
                                               and old.split("-")[0] == new.split("-")[0]
                                               for old, new in successors.items()), "successors")
    reviewed = data.get("reviewed")
    _need(isinstance(reviewed, dict) and all(
        isinstance(reviewed.get(name), list) and len(reviewed[name]) == 2
        and all(type(part) is int and part >= 0 for part in reviewed[name]) for name in PROVIDERS), "reviewed")
    wanted = data.get("recommended")
    _need(isinstance(wanted, dict), "recommended")
    catalog = Catalog(revision, updated, models, {}, dict(successors),
                      {name: tuple(reviewed[name]) for name in PROVIDERS})
    for way in WAYS:
        if way not in wanted:
            _need(way not in ("combined", "keys", "chatgpt"), f"recommended.{way}")  # the ones a person may be using
            continue
        chosen = wanted[way]
        for task in TASKS:
            _need(isinstance(chosen, dict) and chosen.get(task) in catalog.options(way, task),
                  f"recommended.{way}.{task}")
        catalog.recommended[way] = {task: chosen[task] for task in TASKS}
    return catalog


def parse(raw):
    if len(raw) > LIMIT:
        raise CatalogError("models.invalid", what="size")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise CatalogError("models.invalid", what="JSON") from None
    return check(data)


def _fetched(raw):
    """A list from outside: check(), and no price far below the one this
    version carries for the same model and day, which the caps would believe."""
    found = parse(raw)

    def on(rows, day):
        return [row for row in rows if row[0] <= day][-1:] or rows[:1]

    for model_id, own in built_in().models.items():
        if model_id in found.models:
            rows = found.models[model_id].prices
            for day in {row[0] for row in (*own.prices, *rows)}:
                (_, *mine), (_, *theirs) = on(own.prices, day)[0], on(rows, day)[0]
                _need(all(new >= old * LEAST_OF_OWN for old, new in zip(mine, theirs)), f"{model_id}.prices")
    return found


def built_in():
    return parse(BUILT_IN.read_bytes())


def load(data_dir):
    """The list in use: the one fetched into the data folder if it can be read
    and is newer than this version's, or this version's."""
    own = built_in()
    try:
        fetched = _fetched((Path(data_dir) / FETCHED_NAME).read_bytes())
    except (OSError, CatalogError):
        return own
    return fetched if fetched.revision > own.revision else own


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """An address that sends to another one is not followed: a key would go along."""

    def redirect_request(self, *_):
        return None


def get(url, headers, limit):
    """The bytes at url, at most `limit`; CatalogError if they cannot be had."""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as response:
            raw = response.read(limit + 1)
    except (OSError, http.client.HTTPException, ValueError):
        raise CatalogError("models.not_fetched") from None
    if len(raw) > limit:
        raise CatalogError("models.not_fetched")
    return raw


def fetch(current, fetcher=get, source=SOURCE):
    """(the published list, its text to be kept) if it is newer than
    `current`; (current, None) if it is not."""
    raw = fetcher(source, {}, LIMIT)
    found = _fetched(raw)
    return (found, raw.decode("utf-8")) if found.revision > current.revision else (current, None)


def keep(data_dir, text):
    """Keep a fetched list, for load()."""
    disk.write_text(Path(data_dir) / FETCHED_NAME, text)


def listed(provider, raw):
    """The ids of a provider's list of models."""
    data = json.loads(raw.decode("utf-8"))
    rows = data["models"] if provider == "gemini" else data["data"]
    return [str(row["name"]).removeprefix("models/") if provider == "gemini" else str(row["id"]) for row in rows]


def unreviewed(catalog, provider, key, fetcher=get):
    """The provider's models of general use with a version later than the
    newest one reviewed. CatalogError if it does not answer something readable."""
    url, family = LISTINGS[provider]
    headers = {"openai": {"Authorization": f"Bearer {key}"},
               "anthropic": {"x-api-key": key, "anthropic-version": "2026-10-21"},
               "gemini": {"x-goog-api-key": key}}[provider]
    try:
        ids = listed(provider, fetcher(url, headers, LISTING_LIMIT))
    except (ValueError, KeyError, TypeError, RecursionError):
        raise CatalogError("models.not_fetched") from None
    found = set()
    for model_id in ids:
        version = family.fullmatch(model_id)
        if version and _ID.fullmatch(model_id) and model_id not in catalog.models \
                and (int(version.group(1)), int(version.group(2) or 0)) > catalog.reviewed[provider]:
            found.add(model_id)
    return sorted(found)
