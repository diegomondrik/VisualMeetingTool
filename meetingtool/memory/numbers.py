"""Numbers, dates and times said in words, written with digits (WI-3.0.0-7).

A transcript says "quince mil" and a finding "USD 15.000", or the other way
round: digits() writes both in the same way, so that one can be checked
against the other. Spanish and English.
"""

import dataclasses
import functools
import re
import unicodedata
from decimal import Decimal

from meetingtool.review import proposal
from meetingtool.summary import qa


_ZERO = ("cero", "zero")


@dataclasses.dataclass(frozen=True)
class _Words:
    small: dict  # below 30 in Spanish and 20 in English, one word each
    tens: dict
    hundreds: dict  # one word each
    hundred: str  # what multiplies the one before it, in English
    ones: tuple  # an article too: a number only before a scale or after another number
    thousand: str
    million: tuple
    joins: str
    half: tuple
    point: tuple
    ordinals: dict

    @functools.cached_property
    def starts(self):
        """The words a number may begin with."""
        return {*self.small, *self.tens, *self.hundreds, *self.ones, self.thousand, *self.half, *self.ordinals, *_ZERO}


def _numbered(words, start, step=1):
    return {word: start + step * at for at, word in enumerate(words.split())}


_ES = _Words(
    small=_numbered("dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete "
                    "dieciocho diecinueve", 2)
    | _numbered("veintiuno veintidos veintitres veinticuatro veinticinco veintiseis veintisiete veintiocho veintinueve", 21)
    | {"veintiun": 21, "veintiuna": 21},
    tens=_numbered("veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa", 20, 10),
    hundreds={"cien": 100, "ciento": 100}
    | {stem + end: value for stem, value in _numbered(
        "doscient trescient cuatrocient quinient seiscient setecient ochocient novecient", 200, 100).items()
       for end in ("os", "as")},
    hundred="", ones=("un", "uno", "una"), thousand="mil", million=("millon", "millones"), joins="y",
    half=("medio", "media"), point=("coma", "punto"), ordinals={"primero": 1, "primer": 1})
_EN = _Words(
    small=_numbered("two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                    "seventeen eighteen nineteen", 2),
    tens=_numbered("twenty thirty forty fifty sixty seventy eighty ninety", 20, 10),
    hundreds={}, hundred="hundred", ones=("one", "a"), thousand="thousand", million=("million", "millions"), joins="and",
    half=("half",), point=("point",),
    ordinals=_numbered("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
                       "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth", 1) | {"thirtieth": 30})
_LANGUAGES = {"es": _ES, "en": _EN}
_HOUR = {"es": ("las", "la"), "en": ("at", "by", "until", "till", "before", "after", "from")}
_MONTHS = set("enero febrero marzo abril mayo junio julio agosto septiembre setiembre octubre noviembre diciembre january "
              "february march april may june july august september october november december".split())
_WORD = re.compile(r"[^\W\d_]+|\d+(?:[.,:]\d+)*|[^\w\s-]")
_CLOCK = re.compile(r"(?<![\d:.,])(\d{1,2}):(\d{2})(?!\d)")
_DOTTED = re.compile(r"\b(las|la|at|by) (\d{1,2})\.([0-5]\d)(?![\d.,]*\d|\s*(?:%|por ciento|per ?cent|mil))", re.I)
# An hour said with no minutes: "a las 20", "8 pm"; and two of them: "de 8 a 5".
_WHOLE_HOUR = re.compile(r"\b(?:(?:a|desde|hasta|para|de) las?|at|until) (\d{1,2})(?![\d:.,]*\d)"
                         r"(?=\s*(?:$|[.,;:?!)\n»]|(?:de la|del|horas|hs|am|pm|a\.m|p\.m|o'clock|y|o|a|and|or|to|on|in|every|each|"
                         r"los|el|cada|todos|hasta|until|sharp|en punto)\b))|"
                         r"(?<![\d:.,])(\d{1,2}) ?(?:am|pm|a\.m\.|p\.m\.|o'clock)", re.I)
_BETWEEN = re.compile(r"\b(?:de|from) (\d{1,2}) (?:a|to) (\d{1,2})(?![\d:.,]*\d)", re.I)
# An amount stuck to its currency, "USD15.000", which figures_in would take for a code.
_CURRENCY = re.compile(r"(?<![^\W_])(usd|u\$[sd]|us\$|ars|ar\$|eur|mxn|clp|cop|uyu|pen|brl|gbp)(?=\d)"
                       r"|(?<![\w$])([^\W\d_]+\$?)(?=\d{1,3}(?:[.,]\d{3})+(?!\w))", re.I)
_FRACTIONS = {"½": "5", "¼": "25", "¾": "75"}  # "1½ millones", "½ millón"
# What is counted with a half said after it: "dos años y medio".
_UNITS = set("ano anos mes meses semana semanas dia dias hora horas minuto minutos punto puntos metro metros kilo kilos "
             "year years month months week weeks day days hour hours minute minutes point points".split())


def _plain(word):
    """A word in lower case, with no accents."""
    word = word.casefold()
    return word if word.isascii() else "".join(
        char for char in unicodedata.normalize("NFKD", word) if not unicodedata.combining(char))


class _Reader:
    """The numbers of a list of words (lower case, with no accents)."""

    def __init__(self, words, language):
        self.words, self.of = words, _LANGUAGES[language]

    def at(self, place):
        return self.words[place] if place < len(self.words) else ""

    def _tens(self, at):
        """(value, next place) of a number below 100, or (None, at)."""
        words, word = self.of, self.at(at)
        if word in words.tens:
            value, at = words.tens[word], at + 1
            unit = at + 1 if words.joins == "y" and self.at(at) == "y" else at if words.joins != "y" else None
            if unit is not None:
                more = 1 if self.at(unit) in words.ones and self.at(unit) != "a" else words.small.get(self.at(unit), 10)
                if more < 10:
                    return value + more, unit + 1
            return value, at
        return (words.small[word], at + 1) if word in words.small else (None, at)

    def _group(self, at):
        """The same below 1000."""
        words, start = self.of, at
        value = words.hundreds.get(self.at(at))
        if value is not None:
            at += 1
        elif words.hundred:
            value, after = self._tens(at)
            if value is None and self.at(at) in words.ones:
                value, after = 1, at + 1
            if value is None or self.at(after) != words.hundred:
                return self._tens(start)
            value, at = value * 100, after + 1
        if value is None:
            return self._tens(at)
        rest = at + (words.joins == "and" and self.at(at) == "and")
        more, after = self._tens(rest)
        if more is None and self.at(rest) in ("uno", "un", "una", "one"):
            more, after = 1, rest + 1
        return (value, at) if more is None else (value + more, after)

    def _half(self, at):
        """The place after "y medio" or "and a half", or None."""
        words = self.of
        if self.at(at) == words.joins:
            at += 1 + (self.at(at + 1) == "a")
            if self.at(at) in words.half:
                return at + 1
        return None

    def _decimals(self, at):
        """(the digits said after the point, next place)."""
        digits = ""
        while True:
            value, after = self._tens(at)
            if value is None and self.at(at) in ("uno", "one", "cero", "zero"):
                value, after = int(self.at(at) in ("uno", "one")), at + 1
            if value is None:
                return digits, at
            if len(digits) > 6:
                return "", at
            digits, at = digits + str(value), after

    def _thousands(self, at):
        """The same below a million, with its half or its decimals."""
        words, start = self.of, at
        value, at = self._group(at)
        if value is None:
            word, scales = self.at(at), (words.thousand, *words.million)
            if word in words.ones and (self.at(at + 1) in (*scales, *words.point) or self._half(at + 1)):
                value, at = 1, at + 1
            elif word in _ZERO:
                value, at = 0, at + 1
            elif (re.fullmatch(r"\d+(?:[.,]\d+)*", word) and self.at(at + 1) in scales  # "15 mil", and not "en 2026 mil"
                  and (self.at(at + 1) != words.thousand or qa.number(word) < 1000)):
                value, at = qa.number(word), at + 1
        if value is not None:
            if self.at(at) in words.point:
                digits, after = self._decimals(at + 1)
                if digits:
                    value, at = Decimal(f"{value}.{digits}"), after
            elif self._half(at):
                value, at = value + Decimal("0.5"), self._half(at)
        if self.at(at) != words.thousand:
            return (value, at) if value is not None else (None, start)
        value, at = (1 if value is None else value) * 1000, at + 1
        if self._half(at):
            return value + 500, self._half(at)
        rest = at + (words.joins == "and" and self.at(at) == "and")
        more, after = self._group(rest)
        if more is None and re.fullmatch(r"[1-9]\d\d", self.at(at)):  # "15 mil 500"
            more, after = int(self.at(at)), at + 1
        return (value, at) if more is None else (value + more, after)

    def number(self, at):
        """(the number said from a place on, next place), or (None, at)."""
        words, start = self.of, at
        if self.at(at) in words.half:  # "medio millón", "half a million"
            after = at + 1 + (self.at(at + 1) == "a")
            return (500_000, after + 1) if self.at(after) in words.million else (None, start)
        value, at = self._thousands(at)
        if value is None:
            return None, start
        if self.at(at) in words.million:
            value, at = value * 1_000_000, at + 1
            if self._half(at):
                return value + 500_000, self._half(at)
            more, after = self._thousands(at + (words.joins == "and" and self.at(at) == "and"))
            return (value, at) if more is None else (value + more, after)
        if value in (19, 20) and words is _EN and at == start + 1:  # "twenty twenty-seven"
            more, after = self._tens(at)
            if more is not None and more >= 10:
                return value * 100 + more, after
        return value, at


def _written(value):
    said = f"{Decimal(value).normalize():f}"
    return said + "0" if re.search(r"\.\d{3}$", said) else said  # "1.125" would be read as a thousand


def _clock(reader, at, language):
    """("8:30", next place) of the hour that begins at a place, or None."""
    hour, after = reader._tens(at)
    if hour is None and reader.at(at) in ("una", "one"):
        hour, after = 1, at + 1
    if hour is None and re.fullmatch(r"\d{1,2}", reader.at(at)):
        hour, after = int(reader.at(at)), at + 1
    if hour is None or hour > 24 or language == "en" and hour in (19, 20):  # "by twenty twenty-seven" is a year
        return None
    if language == "es" and reader.at(after) in ("y", "menos"):
        less, word = reader.at(after) == "menos", reader.at(after + 1)
        minutes, end = (30, after + 2) if word == "media" else (15, after + 2) if word == "cuarto" else reader._tens(after + 1)
        if minutes is None or minutes > 59 or less and minutes == 30:
            return None
        return (f"{hour - 1 or 12}:{60 - minutes}" if less else f"{hour}:{minutes:02d}"), end
    if language == "en":
        minutes, end = reader._tens(after)
        if minutes is not None and 10 <= minutes < 60:
            return f"{hour}:{minutes}", end
    return None


def _with_half(reader, at):
    """(2.5, "años", next place) of "dos años y medio", or None."""
    word = reader.at(at)
    value, after = reader.number(at)
    if value is None and (word in reader.of.ones or re.fullmatch(r"\d{1,3}", word)):
        value, after = int(word) if word.isdigit() else 1, at + 1
    if value is None or reader.at(after) not in _UNITS or not reader._half(after + 1):
        return None
    return Decimal(value) + Decimal("0.5"), after, reader._half(after + 1)


def digits(text, language):
    """A text with its numbers, its dates and its times said in words written
    with digits. "un" and "one" alone are left: they are mostly an article."""
    text = _CURRENCY.sub(lambda one: one.group() + " ", unicodedata.normalize("NFC", text))
    text = re.sub(r"((?<![\d.,])\d{1,3} ?)?([½¼¾])",
                  lambda one: f"{(one.group(1) or ' 0').rstrip()}.{_FRACTIONS[one.group(2)]}", text)
    found = list(_WORD.finditer(text))
    words = [_plain(one.group()) for one in found]
    reader, parts, copied, at = _Reader(words, language), [], 0, 0
    while at < len(words):
        if words[at] not in reader.of.starts and not words[at][:1].isdigit():
            at += 1
            continue
        said, after = None, at
        clock = _clock(reader, at, language) if at and words[at - 1] in _HOUR[language] else None
        halved = None if clock else _with_half(reader, at)
        if clock:
            said, after = clock
        elif halved:
            said, after = f"{_written(halved[0])} {found[halved[1]].group()}", halved[2]
        elif words[at] in reader.of.ordinals and (
                {reader.at(at - 1) if at else "", reader.at(at + 1), reader.at(at + 2) if reader.at(at + 1) in ("de", "of") else ""}
                & _MONTHS):
            said, after = str(reader.of.ordinals[words[at]]), at + 1
        elif not (at and words[at - 1] == "por" and words[at] == "ciento"):
            value, after = reader.number(at)
            said = None if value is None else _written(value)
            if (said is not None and language == "en" and value in (20, 30) and reader.at(after) in reader.of.ordinals
                    and reader.of.ordinals[reader.at(after)] < 10):  # "March twenty-first"
                said, after = str(int(value) + reader.of.ordinals[reader.at(after)]), after + 1
        if said is None:
            at += 1
            continue
        parts += [text[copied:found[at].start()], said]
        copied, at = found[after - 1].end(), after
    return _DOTTED.sub(r"\1 \2:\3", "".join([*parts, text[copied:]]))


def _times(text):
    """{(hour of a clock of twelve, minutes)} written "8:30"."""
    return {(int(hour) % 12, int(minutes)) for hour, minutes in _CLOCK.findall(text)}


class Source:
    """What some texts say, to check another against it."""

    def __init__(self, *said):
        # a line ends a number or not: it may be another person's, or the same one going on
        lines = [text for one in said for text in ((one, one.replace("\n", " ; ")) if "\n" in one.strip() else (one,))]
        every = [*said, *(digits(text, language) for text in lines for language in _LANGUAGES)]
        read = proposal._supported(*every)
        hours = {int(hour) for text in every for pattern in (_WHOLE_HOUR, _BETWEEN)
                 for found in pattern.findall(text) for hour in found if hour and int(hour) <= 24}
        self.times = set().union(*map(_times, every)) | {(hour % 12, 0) for hour in hours}
        whole = {Decimal(hour) for text in every for hour, minutes in _CLOCK.findall(text) if minutes == "00"}
        one = {Decimal(1)} if any(re.search(r"\b(?:una?|uno|one)\b", text, re.I) for text in said) else set()
        self.read = dataclasses.replace(read, figures=read.figures | whole | one)

    def lacks(self, text, language):
        """The figures, dates and times of a text that these ones do not say, as written with digits."""
        text = _WHOLE_HOUR.sub(lambda one: " " if (int(one.group(1) or one.group(2)) % 12, 0) in self.times else one.group(),
                               digits(text, language))
        lacking = [one for one in proposal._unsupported(text, self.read)  # "dos mil" is a year too: 2000
                   if not (re.fullmatch(r"\d{4}", one) and Decimal(one) in self.read.figures)]
        return list(dict.fromkeys(lacking + [
            one.group() for one in _CLOCK.finditer(text) if not _times(one.group()) <= self.times]))
