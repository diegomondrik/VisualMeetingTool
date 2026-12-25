"""Read the extracted frames with Gemini's paid tier (INGOL D-170, D-173).

Ported from the original MeetingTool (tools/gemini_client.py): the vision
instructions and up to 70 frames per request are kept. Three things are
fixed. The answer is checked: it must have finished normally and hold
exactly one [FRAME n] block per frame sent, or it is retried once and then
refused (the original capped output at 4096 tokens, below what 35 frames
already need, and passed a cut answer on). There is no fallback reading: a
busy or rate-limited service is retried twice and then the run fails (the
original fell back to local OCR). The key travels in a header, never in the
URL, so no error message can carry it.

Every run has an estimated spending ceiling (INGOL D-173 set US$0.50 for
the real run): before each attempt, the most that attempt could cost, its
estimated input plus the whole output cap at output prices, is added to what
was already spent, and the attempt is not sent if that could go over the
ceiling. It is an estimate, not a guarantee: it rests on list prices written
in this file, and a request already sent is paid even if its answer is
refused. An attempt that got no answer is counted at its maximum, since it
may have been billed. The model that answered is recorded, so the estimate
can be checked against its price. If an answer cost more than the most its
request was estimated to cost, which with the prices in this file means it
used more tokens than estimated, the answer is kept (it was paid) and the run
sends nothing more, and does not end as done (WI28). Each price carries the
day it holds from (PRICES), and both the estimate and the cost use the price
of the day they are counted on (WI-2.0.0, amendment 1: Google doubles Gemini
Flash on 2027-01-01). A change of price Google makes without this file being
updated is still not noticed.

call_checked also sends the summary to the other providers of
meetingtool.summary.providers, which turn each answer into the shape Gemini
answers in.

Only the standard library is used. The reading is written only once every
request succeeded, but each accepted answer is kept as it arrives, in
KEPT_DIR of the frames folder, so that reading again after a failure pays
only what is missing (WI20). The frames folder must be outside any git work
tree: frames and what they show are client data.
"""

import base64
import dataclasses
import datetime
import hashlib
import http.client
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from meetingtool import disk, texts
from meetingtool.channels import chatgpt
from meetingtool.frames.extract import enclosing_git_work_tree

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"
MODEL = "gemini-flash-latest"
# 70 at once made Gemini say "same as frame n" in place of the figures (WI-3.0.0-2: 40 of 70 frames; with 35 and a
# rule against it, 13; REPAIR_CHUNK reads those again).
CHUNK_SIZE = 35
REPAIR_CHUNK = 12
# What a block read again may add to the text the next stage reads (the longest of the measured ones, rounded up).
REPAIRED_CHARS = 4000
# The least output cap of a request: one crowded screen, with its thinking.
LEAST_OUTPUT_TOKENS = 8000
# 35 frames took up to 30,000 output and thinking tokens in all (WI-3.0.0-2): the cap leaves room and bounds the
# cost of one answer.
MAX_OUTPUT_TOKENS = 49152
# Spend budget. Prices in US$ per million tokens (thinking is billed as output), each with the day it holds
# from: Google's list price of D-169, doubled on 2027-01-01 (aistudio.google.com/docs/pricing, read 2026-11-15).
# Input estimated per frame from the 39510 tokens 35 frames took (1129 each), rounded up. The ceiling of a
# reading run alone is the owner's (D-173); from 2027-01-01 it fits fewer frames, and a long meeting read from the
# command line needs --max-cost (the application's run ceiling counts the frames at the price of the day).
MAX_COST_USD = 0.50
PRICES = ((datetime.date(2000, 1, 1), 0.75, 3.75), (datetime.date(2027, 1, 1), 1.50, 7.50))
# What a channel without a price costs (the person's ChatGPT subscription).
FREE = ((datetime.date(2000, 1, 1), 0.0, 0.0),)
INPUT_TOKENS_PER_FRAME = 1500
PROMPT_TOKENS = 1000
RETRY_DELAYS = (30.0, 60.0)
# 529: Anthropic's "overloaded"; 502 and 504: a gateway in between (the independent review of WI-2.0.0).
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504, 529})
UNKNOWN_STATUS = frozenset({502, 504})  # a gateway gave up waiting: the service may have answered, and billed
TIMEOUT = 300
OUTPUT_NAME = "frames_read.md"
# Where the accepted answers of paid requests are kept, by fingerprint (see call_checked).
KEPT_DIR = "paid-answers"

PROMPT = """You are analysing screenshots from a business meeting recording.
For each image, in order, extract all visible structured information.

Output one block per image, starting with its label exactly as given:

[FRAME n]
- Window/App: <active application or window title>
- Content Type: <slide | spreadsheet | ERP | email | dashboard | code | video-call | other>
- Key Data: <tables, numbers, KPIs, metrics; copy exact values, each with its row and column label>
- Text: <headings, bullet points, labels, code snippets, formulas>
- Notable: <anything highlighted, flagged, referenced or unusual>

Rules:
- Every image gets exactly one block, even if it is uninformative: then write
  "[FRAME n]" and "- Content: uninformative".
- Copy numbers and metrics exactly; never paraphrase them.
- If a value or text is partly visible or unclear, write [ILLEGIBLE] instead
  of guessing or leaving it out.
- Ignore empty participant video panels (plain black or grey rectangles).
- Capture visual signals: elements in red, green or orange (alert states),
  the most prominent element on screen, and any emphasis (bold, large font,
  highlighted cell).
- Every block stands alone: never write "same as frame n"; repeat its figures
  and labels in full.
- Plain text, no markdown headers.
"""

# A label at the start of a line, even if the model wraps it in bold, a list mark or a quote.
_BLOCK = re.compile(r"^[\s*_#>-]*\[FRAME (\d+)\]", re.MULTILINE | re.IGNORECASE)
# A block that sends the reader to another one in place of what its frame shows.
_POINTER = re.compile(r"\b(?:same|identical|unchanged)\b[^\n]{0,60}\bframes?\s*\d+|\bsame\s+as\s+(?:the\s+)?previous"
                      r"|\b(?:as|see)\s+(?:in\s+)?frame\s*\d+", re.IGNORECASE)


class ReadingError(texts.Failure):
    """A reading that could not be completed; nothing was written."""


@dataclasses.dataclass
class ReadingResult:
    frames: int
    requests: int
    attempts: int
    seconds: float
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    output: Path
    estimated_cost_usd: float = 0.0
    model_versions: tuple = ()


def frame_files(frames_dir):
    """The extractor's frames, in their order (frame_NNN_tHH-MM-SS.jpg)."""
    return sorted(Path(frames_dir).glob("frame_*.jpg"))


def today():
    """The day a cost is counted on (replaced in the tests)."""
    return datetime.date.today()


def price_on(prices, day=None):
    """(input, output) in US$ per million tokens: the last of `prices`
    ((from day, input, output), in order) that has begun on `day`."""
    day = day or today()
    current = prices[0]
    for price in prices:
        if price[0] <= day:
            current = price
    return current[1], current[2]


def token_cost(input_tokens, output_tokens, prices=PRICES, day=None):
    price_input, price_output = price_on(prices, day)
    return (input_tokens * price_input + output_tokens * price_output) / 1e6


def listed_output_tokens(frame_count):
    """The output cap for reading frame_count frames: 35 took about 550 output
    and thinking tokens each (D-169), so 1000 each leaves room, and a few
    frames do not reserve what many need (WI14's review: the run must fit
    its budget)."""
    return min(MAX_OUTPUT_TOKENS, max(LEAST_OUTPUT_TOKENS, 2000 + 1000 * frame_count))


def prices_of(channel):
    """What a request through `channel` is paid at: Google's without one, and
    without looking at one that is not paid."""
    return PRICES if channel is None or channel.free else channel.prices


def worst_attempt_cost(frame_count, max_output_tokens=None, day=None, prices=None):
    """The most one attempt for frame_count frames can cost."""
    max_output_tokens = max_output_tokens or listed_output_tokens(frame_count)
    return token_cost(PROMPT_TOKENS + frame_count * INPUT_TOKENS_PER_FRAME, max_output_tokens, prices or PRICES, day)


def _payload(frames, first, max_output_tokens=MAX_OUTPUT_TOKENS):
    parts = [{"text": PROMPT}]
    for offset, path in enumerate(frames):
        parts.append({"text": f"[FRAME {first + offset}] {path.name}"})
        parts.append({"inline_data": {"mime_type": "image/jpeg",
                                      "data": base64.b64encode(path.read_bytes()).decode("ascii")}})
    return {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": max_output_tokens}}


def check_answer(answer, first, count):
    """The answer's text if it is complete for frames first..first+count-1;
    otherwise ReadingError naming what is wrong."""
    try:
        candidate = answer["candidates"][0]
        text = "".join(part.get("text", "") for part in candidate["content"]["parts"])
        finish = candidate.get("finishReason")
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise ReadingError("gemini.no_text", kind=type(error).__name__) from None
    if finish != "STOP":
        raise ReadingError("gemini.unfinished", finish=finish)
    numbers = [int(n) for n in _BLOCK.findall(text)]
    expected = list(range(first, first + count))
    if numbers != expected:
        missing = sorted(set(expected) - set(numbers))
        extra = sorted(set(numbers) - set(expected))
        repeated = sorted({n for n in numbers if numbers.count(n) > 1})
        raise ReadingError("gemini.blocks", first=first, last=first + count - 1, missing=missing,
                           repeated=repeated, extra=extra)
    return text


def post_generate(url, key, payload, headers=None):
    """One request: (status, parsed JSON or None, short reason). The reason
    is a message of the program, or the provider's own words (External).
    `headers` carry the key for another provider; by default, Google's."""
    headers = headers or {"Content-Type": "application/json", "x-goog-api-key": key}
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                                     headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read()
            status = response.status
        try:
            return status, json.loads(raw.decode("utf-8")), ""
        except ValueError:
            return status, None, texts.Message("gemini.reason.not_json")
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        try:
            reason = json.loads(body)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            reason = body
        return error.code, None, texts.External(" ".join(reason.split())[:200])
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as error:
        return None, None, texts.Message("gemini.reason.no_answer", kind=type(error).__name__)


def new_counters():
    """What a run has done, shared by its stages; "overrun" is None until an
    answer cost more than its estimate (see call_checked). "refused",
    "unanswered" and "failed" are the attempts whose answer was not accepted,
    had none (or did not say what it used), or was an error; "unknown" is the
    part of "spent" that is the most those unanswered could cost. "meter" is
    the application's (meetingtool.spending.Meter), which asks the person
    before a cap is passed; without one, a run stops at its budget."""
    return {"attempts": 0, "input": 0, "output": 0, "thinking": 0, "spent": 0.0, "models": set(), "overrun": None,
            "images": 0, "refused": 0, "unanswered": 0, "failed": 0, "unknown": 0.0, "meter": None}


def stop_for_estimate(counters, unsent, refused=""):
    """Fail a run in which an answer used more tokens than its request was
    estimated to use (the price is the one in the code, so more tokens is what
    makes it cost more); `unsent` says where the run stopped."""
    overrun = counters["overrun"]
    raise ReadingError("gemini.estimate_short", unsent=unsent, after=overrun["what"], estimated=overrun["estimated"],
                       cost=overrun["cost"], refused=refused)


def check_estimate(counters):
    """At the end of a stage that pays, before it writes anything: a run in
    which an answer cost more than estimated is not done, even when no request
    came after to be refused (WI28's review, P1-2). What was paid is kept."""
    if counters["overrun"] is not None:
        stop_for_estimate(counters, texts.Message("gemini.estimate_short.end"))


def fingerprint(url, payload):
    """What identifies a request: the model it goes to and everything it
    sends (text, images, settings); not the key, nor the service's address."""
    model = url.rstrip("/").rsplit("/", 1)[-1]
    sent = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(f"{model}\n{sent}".encode("utf-8")).hexdigest()


def _tokens(usage):
    """The tokens an answer says it used (sent, written, thought), or None
    when it does not say it with whole numbers that make sense."""
    if not isinstance(usage, dict) or "promptTokenCount" not in usage:
        return None
    counts = [usage.get(name, 0) for name in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount")]
    return counts if all(type(count) is int and 0 <= count < 10 ** 9 for count in counts) else None


def _kept_answer(path, check):
    """check() of the answer kept at path, or None if there is none or it no
    longer passes the check."""
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        answer = {"candidates": [{"content": {"parts": [{"text": record["answer"]}]}, "finishReason": "STOP"}]}
        return check(answer)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, texts.Failure):
        return None


def call_checked(url, key, payload, check, worst, what, retry_delays, sleep, counters, max_cost_usd, revise=None,
                 keep=None, provider=None, prices=PRICES, check_kept=None, channel=None, optional=False):
    """Send one request and return check(answer), within the budget and after
    the allowed retries: an answer check refuses is retried once; a busy,
    rate-limited or unanswered request twice, after the given pauses; any
    other error ends at once. `worst` is the most one attempt can cost. An
    answer that cost more than `worst` is still checked and, if accepted,
    returned and kept, but marks counters["overrun"]: it used more tokens than
    estimated, so this run, in this stage or a later one, sends nothing more.
    With `revise`, the retry of a refused answer sends revise(payload, error)
    instead, so the request can say what was refused; `worst` must cover it.

    With `keep`, a folder, an accepted answer is kept there under the
    request's fingerprint, and the same request made again (the same model,
    exactly the same content) takes it from there, checked again, without
    paying (WI20: what was paid is never thrown away). Any other request,
    even one differing in a single character, pays. With `check_kept`, a kept
    answer is checked with it instead of `check`: an answer accepted once,
    maybe on the retry, is not refused for what only the first answer is
    refused for.

    With `provider` (meetingtool.summary.providers), the request goes with
    that provider's key header and its answer is turned into Gemini's shape
    before anything reads it; `prices` are that model's.

    With `channel`, the request goes through it, and `url` and `key` are not
    used. The person's subscription (meetingtool.channels) is free: neither
    are `worst` and `prices`. A key's (providers.KeyChannel) is paid at its
    own prices, which `worst` must have been counted at (prices_of).

    With a meter in `counters`, every paid attempt is written down in the
    month's record before it is sent, and one that could go over a cap waits
    for the person; `max_cost_usd` then only stops an `optional` request,
    which is given up and never asked for."""
    free = channel is not None and channel.free
    if channel is not None:
        url, prices = channel.url, FREE if free else channel.prices
        worst = 0.0 if free else worst
    kept = Path(keep) / f"{fingerprint(url, payload)}.json" if keep is not None else None
    if kept is not None:
        found = _kept_answer(kept, check_kept or check)
        if found is not None:
            return found
    spent_before = counters["spent"]
    incomplete_retried = False
    refused = ""  # why the answer before was refused, so a stop by the budget says it (INGOL D-181's run)
    what = what if isinstance(what, texts.Message) else texts.External(what)
    why = ""  # the same, for the question of the meter
    delays = list(retry_delays)
    meter = counters["meter"] if not free else None
    images = sum("inline_data" in part for content in payload.get("contents", ()) for part in content["parts"])
    while True:
        if counters["overrun"] is not None:
            stop_for_estimate(counters, texts.Message("gemini.estimate_short.before", what=what), refused)
        if (meter is None or optional) and counters["spent"] + worst > max_cost_usd:
            raise ReadingError("gemini.over_budget", what=what, worst=float(worst), spent=float(counters["spent"]),
                               budget=float(max_cost_usd), refused=refused)
        reserved = meter.reserve(counters["spent"], worst, what, why) if meter is not None else None
        counters["attempts"] += 1
        counters["images"] += images
        known = 0.0  # what this attempt cost; None when it cannot be known
        if channel is not None:
            status, answer, reason = channel.post(payload)
        else:
            status, answer, reason = post_generate(url, key, payload,
                                                   provider.headers(key) if provider is not None else None)
        if status == 200 and provider is not None:
            answer = provider.normalize(answer)
        if status is None:
            known = None  # no answer: it may have been billed in full
            refused, why = texts.Message("gemini.before.no_answer", reason=reason), reason
        if status == 200:
            tokens = _tokens(answer.get("usageMetadata") if isinstance(answer, dict) else None)
            if tokens is not None:
                sent, written, thought = tokens
                counters["input"] += sent
                counters["output"] += written
                counters["thinking"] += thought
                known = cost = token_cost(sent, written + thought, prices)
                # No tolerance: `worst` and the cost come from the same formula, so an answer that reached
                # its estimate exactly is not an overrun, and one token more is.
                if cost > worst and counters["overrun"] is None:
                    counters["overrun"] = {"what": what, "estimated": float(worst), "cost": float(cost)}
            else:
                known = 0.0 if free else None  # with no usage it is counted at its maximum
            if isinstance(answer, dict) and answer.get("modelVersion"):
                counters["models"].add(str(answer["modelVersion"]))
        elif not free and status in UNKNOWN_STATUS:
            known = None
        counters["spent"] += worst if known is None else known
        if known is None:
            counters["unanswered"] += 1
            counters["unknown"] += worst
        elif status != 200:
            counters["failed"] += 1
        if reserved is not None and known is not None:
            meter.settle(reserved, known)
        if status == 200:
            try:
                value = check(answer)
            except ReadingError as error:
                counters["refused"] += known is not None
                if incomplete_retried:
                    raise
                incomplete_retried = True
                refused, why = texts.Message("gemini.before.refused", error=error.message), error.message
                if revise is not None:
                    payload = revise(payload, error)
                continue
            if kept is not None:
                text = "".join(part.get("text", "") for part in answer["candidates"][0]["content"]["parts"])
                # With what it cost (its retries too): a run cut short still says what it paid (WI20's review, P2-2).
                disk.write_text(kept, json.dumps({"answer": text, "model": answer.get("modelVersion", ""),
                                                  "cost_usd": round(counters["spent"] - spent_before, 6)},
                                                 ensure_ascii=False) + "\n")
            return value
        if free and (status is not None or not delays):
            raise channel.unavailable(reason)  # for the person to decide, as a quota that ran out
        if status is not None and status not in RETRYABLE_STATUS:
            raise ReadingError("gemini.refused", status=status, reason=reason)
        if not delays:
            label = f"HTTP {status}" if status is not None else reason
            raise ReadingError("gemini.no_answer", what=what, retries=len(retry_delays), label=label, reason=reason)
        sleep(delays.pop(0))


def check_key(key):
    if not key.isascii() or not key.isprintable():
        raise ReadingError("gemini.bad_key")


def check_outside_repository(folder):
    work_tree = enclosing_git_work_tree(folder)
    if work_tree is not None:
        raise ReadingError("gemini.inside_repository", folder=str(Path(folder).resolve()), work_tree=str(work_tree))


def model_url(endpoint, model):
    return f"{endpoint.rstrip('/')}/{model}:generateContent"


def _read_chunk(url, key, frames, first, retry_delays, sleep, counters, max_cost_usd,
                max_output_tokens=None, keep=None, channel=None, optional=False):
    """The checked text for one chunk, after the allowed retries and within the budget."""
    max_output_tokens = max_output_tokens or listed_output_tokens(len(frames))
    return call_checked(url, key, _payload(frames, first, max_output_tokens),
                        lambda answer: check_answer(answer, first, len(frames)),
                        worst_attempt_cost(len(frames), max_output_tokens, prices=prices_of(channel)),
                        texts.Message("gemini.what.frames", first=first, last=first + len(frames) - 1),
                        retry_delays, sleep, counters, max_cost_usd, keep=keep, channel=channel, optional=optional)


def split_blocks(text):
    """{n: its block} of a checked reading."""
    found = list(_BLOCK.finditer(text))
    ends = [match.start() for match in found[1:]] + [len(text)]
    return {int(match.group(1)): text[match.start():end].strip() for match, end in zip(found, ends)}


def points(block):
    """True if a frame's block sends the reader to another frame's."""
    return bool(_POINTER.search(block))


def reread_pointing(readings, url, key, paths, retry_delays, sleep, counters, max_cost_usd, reserve=None, keep=None,
                    channel=None):
    """`readings` ({name: block}, numbered in the order of `paths`) with the
    blocks that only point to another frame read again, a few at a time. One that points again, or
    that the budget or the service does not let be read, stays as it was: the
    frame it points to is among the readings.

    `reserve` gives, for the readings as long as they may come to be, what the
    next stage needs of the budget: reading again never uses it."""
    pointing = [path for path in paths if points(readings[path.name])]
    if not pointing:
        return readings
    readings = dict(readings)
    if counters["meter"] is not None and (channel is None or not channel.free):
        max_cost_usd = counters["meter"].room(counters["spent"])
    if reserve is not None:
        max_cost_usd -= reserve({name: block + "x" * REPAIRED_CHARS if points(block) else block
                                 for name, block in readings.items()})
    numbers = {path.name: number for number, path in enumerate(paths, start=1)}
    for start in range(0, len(pointing), REPAIR_CHUNK):
        chunk = pointing[start:start + REPAIR_CHUNK]
        try:
            again = read_listed(url, key, chunk, retry_delays, sleep, counters, max_cost_usd, keep=keep,
                                channel=channel, optional=True)
        except (ReadingError, chatgpt.Unavailable):  # a quota that ran out does pause the run
            break
        readings.update({name: _BLOCK.sub(f"[FRAME {numbers[name]}]", block, count=1)
                         for name, block in again.items() if not points(block)})
    return readings


def read_listed(url, key, frames, retry_delays, sleep, counters, max_cost_usd, chunk_size=CHUNK_SIZE, keep=None,
                channel=None, optional=False):
    """What each of `frames` shows, as {name: its [FRAME n] block}, reading
    only those frames, each chunk checked and within the budget as
    read_frames does (the question-and-answer register reads only the frames
    of the answers that relied on the screen)."""
    readings = {}
    for start in range(0, len(frames), chunk_size):
        chunk = frames[start:start + chunk_size]
        text = _read_chunk(url, key, chunk, start + 1, retry_delays, sleep, counters, max_cost_usd,
                           listed_output_tokens(len(chunk)), keep=keep, channel=channel, optional=optional)
        blocks = split_blocks(text)
        for offset, path in enumerate(chunk):
            readings[path.name] = blocks[start + 1 + offset]
    return readings


def read_frames(frames_dir, key, endpoint=ENDPOINT, model=MODEL, chunk_size=CHUNK_SIZE,
                retry_delays=RETRY_DELAYS, sleep=time.sleep, max_cost_usd=MAX_COST_USD, counters=None, channel=None,
                reserve=None):
    """Read every frame of frames_dir with Gemini and write OUTPUT_NAME next to
    them, only once every request succeeded and without going over the budget.
    `counters` (from new_counters) is shared with the stages of the same run,
    so the budget covers them together; by default the reading has its own.
    With `channel`, the frames are read through it, and `key` is not used.
    `reserve` is reread_pointing's: what the summary needs of the budget."""
    check_key(key)
    frames_dir = Path(frames_dir)
    check_outside_repository(frames_dir)
    frames = frame_files(frames_dir)
    if not frames:
        raise ReadingError("gemini.no_frames", folder=str(frames_dir.resolve()))
    if chunk_size < 1:
        raise ReadingError("gemini.chunk_too_small")
    url = model_url(endpoint, model)
    counters = new_counters() if counters is None else counters
    started = time.monotonic()
    blocks, requests = {}, 0
    for start in range(0, len(frames), chunk_size):
        chunk = frames[start:start + chunk_size]
        blocks.update(split_blocks(_read_chunk(url, key, chunk, start + 1, retry_delays, sleep, counters, max_cost_usd,
                                               keep=frames_dir / KEPT_DIR, channel=channel)))
        requests += 1
    readings = reread_pointing({path.name: blocks[number] for number, path in enumerate(frames, start=1)}, url, key,
                               frames, retry_delays, sleep, counters, max_cost_usd, reserve, frames_dir / KEPT_DIR,
                               channel)
    check_estimate(counters)
    header = [f"# What each frame shows (read by {channel.label if channel else 'Gemini'})", "",
              f"{len(frames)} frames, {requests} request(s), model {channel.model if channel else model}.", ""]
    header += [f"- FRAME {n}: {path.name}" for n, path in enumerate(frames, start=1)] + [""]
    output = frames_dir / OUTPUT_NAME
    disk.write_text(output, "\n".join(header) + "\n" + "\n\n".join(readings[path.name] for path in frames) + "\n")
    return ReadingResult(len(frames), requests, counters["attempts"], time.monotonic() - started,
                         counters["input"], counters["output"], counters["thinking"], output,
                         counters["spent"], tuple(sorted(counters["models"])))
