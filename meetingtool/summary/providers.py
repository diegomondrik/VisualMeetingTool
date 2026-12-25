"""The models that can write the summary, and how each provider is spoken to
(WI-2.0.0, amendment 1, approved by the owner on 2026-11-16).

Three rounds of the real presales meeting did not reach the nine points with
Gemini Flash, and a blind comparison judged by two models of different
companies put it last (docs/evidence/01M7B76KPE7XJMKQ2820C15Z9H/
model-comparison.md). The owner chose GPT-6.1 Sol, with the model left to
choose: "usemos sol pero podamos configurarlo para otro modelo".

The list is closed (meetingtool.models, since WI-3.0.0-5), so that the
spending ceiling can reserve the worst case of every attempt at that model's
price (gemini.call_checked). Each price carries the day it holds from, and a
cost is counted at the price of the day it is paid (Gemini Flash doubles on
2027-01-01).

Every provider is reached the way Gemini already was: plain HTTP with the
standard library, the key in a header and never in the URL. Each answer is
turned into the shape Gemini answers in (candidates, finishReason,
usageMetadata, modelVersion), so the spending meter, the retry, the paid
answers kept and the summary's checks are the same for every model. The
frames and the question register, written for Gemini, reach another provider
through a KeyChannel or the ChatGPT subscription (WI-3.0.0-5).
"""

import dataclasses

from meetingtool import models
from meetingtool.reading import gemini


@dataclasses.dataclass(frozen=True)
class Provider:
    """How one provider is spoken to: where, with which header, what the
    request holds, and how its answer becomes Gemini's shape."""
    name: str
    label: str
    key_name: str
    endpoint: str

    def url(self, endpoint, model):
        if self.name == "gemini":
            return gemini.model_url(endpoint, model)
        return endpoint

    def headers(self, key):
        if self.name == "openai":
            return {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
        if self.name == "anthropic":
            return {"Content-Type": "application/json", "x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
        return {"Content-Type": "application/json", "x-goog-api-key": key}

    def payload(self, model, text, max_output_tokens):
        if self.name == "openai":
            # store false: the Responses API keeps a stored response for 30 days; abuse logs are kept anyway.
            return {"model": model, "input": text, "max_output_tokens": max_output_tokens,
                    "reasoning": {"effort": "medium"}, "store": False}
        if self.name == "anthropic":
            # No temperature: the current API version refuses sampling settings.
            return {"model": model, "max_tokens": max_output_tokens, "output_config": {"effort": "medium"},
                    "messages": [{"role": "user", "content": text}]}
        return {"contents": [{"role": "user", "parts": [{"text": text}]}],
                "generationConfig": {"temperature": 0.3, "maxOutputTokens": max_output_tokens}}

    def prompt_of(self, payload):
        if self.name == "openai":
            return payload["input"]
        if self.name == "anthropic":
            return payload["messages"][0]["content"]
        return payload["contents"][0]["parts"][0]["text"]

    def with_prompt(self, payload, text):
        """A copy of payload with its text replaced (the retry's note)."""
        if self.name == "openai":
            return {**payload, "input": text}
        if self.name == "anthropic":
            return {**payload, "messages": [{"role": "user", "content": text}]}
        contents = [{**payload["contents"][0], "parts": [{**payload["contents"][0]["parts"][0], "text": text}]}]
        return {**payload, "contents": contents}

    def from_gemini(self, model, payload):
        """A request in Gemini's shape (text, and images among it) as this
        provider takes it."""
        if self.name == "gemini":
            return payload
        if self.name == "openai":
            content = [{"type": "input_text", "text": part["text"]} if "text" in part else
                       {"type": "input_image", "detail": "high", "image_url":
                        f"data:{part['inline_data']['mime_type']};base64,{part['inline_data']['data']}"}
                       for part in payload["contents"][0]["parts"]]
            return {"model": model, "input": [{"role": "user", "content": content}],
                    "max_output_tokens": payload["generationConfig"]["maxOutputTokens"],
                    "reasoning": {"effort": "medium"}, "store": False}
        content = []
        for part in payload["contents"][0]["parts"]:
            if "text" in part:
                content.append({"type": "text", "text": part["text"]})
            else:
                content.append({"type": "image", "source": {
                    "type": "base64", "media_type": part["inline_data"]["mime_type"],
                    "data": part["inline_data"]["data"]}})
        return {"model": model, "max_tokens": payload["generationConfig"]["maxOutputTokens"],
                "output_config": {"effort": "medium"}, "messages": [{"role": "user", "content": content}]}

    def normalize(self, answer):
        """The answer in Gemini's shape. Whatever does not have the
        expected form is passed on as it is, for the check to refuse."""
        if self.name == "gemini" or not isinstance(answer, dict):
            return answer
        if self.name == "openai":
            return _from_openai(answer)
        return _from_anthropic(answer)


ANTHROPIC_VERSION = "2026-10-21"

OPENAI = Provider("openai", "OpenAI", "VisualMeetingTool/openai", "https://api.openai.com/v1/responses")
ANTHROPIC = Provider("anthropic", "Anthropic", "VisualMeetingTool/anthropic", "https://api.anthropic.com/v1/messages")
GEMINI = Provider("gemini", "Google", "VisualMeetingTool/gemini", gemini.ENDPOINT)
PROVIDERS = {provider.name: provider for provider in (OPENAI, ANTHROPIC, GEMINI)}


@dataclasses.dataclass(frozen=True)
class Model:
    id: str
    label: str
    provider: Provider
    prices: tuple
    # Run through the application (its API, its checks and its retry) on the real meeting: only those.
    tested: bool


# The list in use, and what is read from it: replaced whole by use(), never changed.
CATALOG = MODELS = DEFAULT_MODEL = None


def use(catalog):
    """Put a list of models (meetingtool.models) in use in this process."""
    global CATALOG, MODELS, DEFAULT_MODEL
    CATALOG = catalog
    MODELS = {entry.id: Model(entry.id, entry.label, PROVIDERS[entry.provider], entry.prices,
                              entry.tasks.get("summary", {}).get("key") == "tested")
              for entry in catalog.models.values()}
    DEFAULT_MODEL = catalog.recommended["keys"]["summary"]


use(models.built_in())

@dataclasses.dataclass(frozen=True)
class KeyChannel:
    """One model reached with the person's key, for the requests written in
    Gemini's shape: the frames and the register (WI-3.0.0-5). Unlike the
    subscription's, it is paid: gemini.call_checked counts and caps it."""
    model: str
    label: str
    provider: Provider
    prices: tuple
    key: str = dataclasses.field(repr=False)
    endpoint: str
    free = False

    @property
    def url(self):
        """What tells its kept answers from the ones of another model. Google's
        is the address it always was: what an earlier version paid for and
        kept is found, and not paid again."""
        if self.provider is GEMINI:
            return gemini.model_url(self.endpoint, self.model)
        return f"{self.provider.name}/{self.model}"

    def post(self, payload):
        status, answer, reason = gemini.post_generate(
            self.provider.url(self.endpoint, self.model), self.key, self.provider.from_gemini(self.model, payload),
            self.provider.headers(self.key))
        return status, self.provider.normalize(answer) if status == 200 else answer, reason


def key_channel(model_id, key, endpoint=None):
    spec = model(model_id)
    return KeyChannel(spec.id, spec.label, spec.provider, spec.prices, key, endpoint or spec.provider.endpoint)


# What a summary request of a meeting like the test one weighs, to show its cost in Settings: 47,000 tokens in
# and 15,000 out (the 2026-11-15 rounds). The ceiling's minimum reserves more: two attempts at the whole output
# cap of a request of REFERENCE_INPUT_TOKENS, plus reading 70 frames.
SHOWN_INPUT_TOKENS = 47000
SHOWN_OUTPUT_TOKENS = 15000
REFERENCE_INPUT_TOKENS = 60000


def model(model_id):
    """The model of the list with that id; ReadingError for any other, before
    anything is sent."""
    try:
        return MODELS[model_id]
    except (KeyError, TypeError):
        raise gemini.ReadingError("summary.unknown_model", model=str(model_id)[:80],
                                  options=", ".join(MODELS)) from None


def shown_cost(model_id, day=None):
    """The estimated cost of one summary of a meeting like the test one, in
    one attempt, at today's price (or `day`'s)."""
    return gemini.token_cost(SHOWN_INPUT_TOKENS, SHOWN_OUTPUT_TOKENS, model(model_id).prices, day)


def _tenths_up(amount):
    """amount rounded up to the next ten cents (in whole cents first, so 1.0 stays 1.0)."""
    return -(-round(amount * 100) // 10) / 10


def summary_ceiling(model_id, max_output_tokens, day=None, floor=0.50):
    """The summary's own ceiling by default (the command line, and a summary
    written alone): two attempts at the worst case of a request of
    REFERENCE_INPUT_TOKENS, rounded up to ten cents, never under `floor` (the
    US$0.50 it always was)."""
    worst = gemini.token_cost(REFERENCE_INPUT_TOKENS, max_output_tokens, model(model_id).prices, day)
    return max(floor, _tenths_up(2 * worst))


def _from_openai(answer):
    """A Responses API answer in Gemini's shape. Text is in the output items of
    type "message", in their content of type "output_text"; a refusal is its
    own content type. status "completed" is a finished answer; "incomplete"
    (cut at max_output_tokens, for one) is not. Reasoning tokens are part of
    output_tokens and are reported apart."""
    parts, refused = [], False
    for item in answer.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if isinstance(content, dict) and content.get("type") == "output_text":
                parts.append({"text": str(content.get("text", ""))})
            elif isinstance(content, dict) and content.get("type") == "refusal":
                refused = True
    status = answer.get("status")
    if refused:
        finish = "REFUSAL"
    elif status == "completed":
        finish = "STOP"
    else:
        details = answer.get("incomplete_details")
        reason = details.get("reason") if isinstance(details, dict) else None
        finish = f"{status}: {reason}" if reason else str(status)
    shaped = {"candidates": [{"content": {"parts": parts}, "finishReason": finish}]}
    usage = answer.get("usage")
    if isinstance(usage, dict) and "input_tokens" in usage:
        details = usage.get("output_tokens_details")
        reasoning = details.get("reasoning_tokens", 0) if isinstance(details, dict) else 0
        output = usage.get("output_tokens")  # not a number: None, and its cost is not known (gemini._tokens)
        whole = type(output) is int and type(reasoning) is int
        shaped["usageMetadata"] = {"promptTokenCount": usage.get("input_tokens", 0),
                                   "candidatesTokenCount": max(0, output - reasoning) if whole else None,
                                   "thoughtsTokenCount": reasoning}
    if answer.get("model"):
        shaped["modelVersion"] = answer["model"]
    return shaped


def _from_anthropic(answer):
    """A Messages API answer in Gemini's shape. Text is in the content blocks
    of type "text" (thinking blocks are left out); stop_reason "end_turn" or
    "stop_sequence" is a finished answer. output_tokens counts the thinking
    too, which this API does not report apart."""
    parts = [{"text": str(block.get("text", ""))} for block in answer.get("content") or []
             if isinstance(block, dict) and block.get("type") == "text"]
    stop = answer.get("stop_reason")
    finish = "STOP" if stop in ("end_turn", "stop_sequence") else str(stop).upper()
    shaped = {"candidates": [{"content": {"parts": parts}, "finishReason": finish}]}
    usage = answer.get("usage")
    if isinstance(usage, dict) and "input_tokens" in usage:
        shaped["usageMetadata"] = {"promptTokenCount": usage.get("input_tokens", 0),
                                   "candidatesTokenCount": usage.get("output_tokens"), "thoughtsTokenCount": 0}
    if answer.get("model"):
        shaped["modelVersion"] = answer["model"]
    return shaped
