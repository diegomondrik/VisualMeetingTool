"""When a meeting speaks of something, found on this machine from its
transcript, with no AI and at no cost (WI-3.0.0-6)."""

import bisect
import dataclasses
import math

from meetingtool.summary import qa

MOST = 5
WINDOW = 30  # seconds to each side of a turn that count as the same moment
APART = 90  # two moments nearer than this are one
STEM = 5  # "validación" and "validar" are the same word from here on
_COMMON = frozenset("""
a al algo and are as at be by como con cual cuales cuando de del desde detalla detallame detalle did do does donde
el ella ellos en entre es esa ese eso esta estan este esto expand explain fue for from ha hay how in is it la las lo
los mas me mejor mi more muy no nos o of on or para pero por porque que quien quiero reunion se ser si sin sobre son su sus
tambien tell than that the their there they this to un una uno was we were what when where which who why with y ya
you your
""".split())


@dataclasses.dataclass(frozen=True)
class Moment:
    second: int
    speaker: str
    quote: str


def words(text):
    return {word if len(word) <= STEM else word[:STEM] for word in qa.plain_words(text) if word not in _COMMON}


def _weights(asked, texts):
    """How much each word asked for says: more, the fewer texts have it."""
    found = {}
    for word in asked:
        having = sum(word in text for text in texts)
        if having:
            found[word] = math.log(1 + len(texts) / having)
    return found


def moments(turns, question):
    """The moments of the meeting (Moment, in time order) that speak the most of `question`."""
    asked, said = words(question), [words(text) for _, _, text in turns]
    weights = _weights(asked, said)
    if not weights:
        return []
    order = sorted(range(len(turns)), key=lambda at: turns[at][0])
    starts, scored = [turns[at][0] for at in order], []
    for at, (start, speaker, text) in enumerate(turns):
        own = sum(weights[word] for word in weights if word in said[at])
        if not own:
            continue
        near = set().union(*(said[other] for other in order[bisect.bisect_left(starts, start - WINDOW):
                                                            bisect.bisect_right(starts, start + WINDOW)]))
        scored.append((sum(weights[word] for word in weights if word in near) + own / 2, at))
    best, found = max(score for score, _ in scored), []
    for score, at in sorted(scored, key=lambda one: (-one[0], one[1])):
        if score < best / 2 or len(found) == MOST:
            break
        if all(abs(turns[at][0] - turns[other][0]) >= APART for other in found):
            found.append(at)
    return [Moment(int(turns[at][0]), turns[at][1], " ".join(turns[at][2].split())) for at in sorted(found)]


def section(sections, *about):
    """The position of the section that speaks the most of `about` (texts,
    the first one the most important); 0 if none does."""
    said = [words(f"{one.heading} {one.body}") for one in sections]
    total = [0.0] * len(sections)
    for rank, text in enumerate(about):
        weights = _weights(words(text), said)
        for at, one in enumerate(said):
            total[at] += sum(weight for word, weight in weights.items() if word in one) / (4 ** rank)
    return max(range(len(sections)), key=lambda at: (total[at], -at)) if sections else 0
