"""Check a drafted answer against the passages it cites, using plain code and no second model.

The check is deliberately simple enough to explain on a call:
* a citation must point to a passage that was actually retrieved;
* every number and every name in a sentence must appear in the passages that sentence cites;
* most of the sentence's meaningful words must appear there too.

Small models often state the right fact and point to the wrong passage. If another retrieved passage passes
the same check, the citation is moved there and the user is told so. If none does, the statement is marked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..retrieval.index import words
from ..retrieval.search import Hit

CITATION = re.compile(r"\[(\d+(?:\s*[,;&-]\s*\d+)*)\]")
MIN_OVERLAP = 0.5         # below this share of shared words a statement does not count as supported
MOVE_OVERLAP = 0.6        # a citation is only moved to another passage if that one fits clearly
STOP = set("""a an and are as at be been but by can do does for from had has have he her his i if in into is it its
may must not of on or our shall she should so such than that the their them then there these they this those to under
was we were what when where which who whose will with would you your also any each both all more most other per only
following according document curriculum mentions mentioned states stated includes include including based listed given
provided interpretation however therefore while between within course answer question value two one""".split())
NUMBER = re.compile(r"\d+(?:\.\d+)?")


# "The document does not say ..." is a refusal, not a fact.
SAYS_NOTHING = re.compile(
    r"\b(passages?|document|text|information|curriculum|context|it)\b.{0,60}\b(do(es)? not|don't|doesn't|did not|no|not)\b"
    r".{0,40}\b(state|mention|specif|provide|contain|include|give|list|say|directly|explicit|information|confirm)"
    r"|\bnot (directly |explicitly )?(stated|mentioned|specified|provided|given|listed|found)\b"
    r"|\bno (specific )?(information|mention|details?)\b", re.I)
# "... does not state this value consistently" is a finding about the document, not a refusal.
COMPARES = re.compile(r"\b(in)?consisten\w*|\b(the same|equal|identical|match(es)?|agrees?|disagrees?|differ\w*|conflict\w*)\b", re.I)
CONCLUDES = re.compile(r"^(therefore|thus|hence|so|as a result|comparing)\b", re.I)
# "Passage [2]" and "(Passage [2])" are only another way to write [2].
NAMED_MARK = re.compile(r"\(?\bpassages?\s*((?:\[[\d,;& -]+\](?:\s*(?:,|and|&)\s*)?)+)\)?", re.I)
# Talk about the sources that adds nothing for the reader.
LEAD_IN = re.compile(r"^(based on|according to) (the )?(provided |given )?(passages?|information|document|text)[^,:]{0,30}[,:]\s*", re.I)
ABOUT_SOURCES = re.compile(r"^this (is|information|value|can|was)\b.{0,40}\b(stated|mentioned|found|listed|based|given|seen)\b", re.I)


@dataclass
class Sentence:
    text: str
    cited: list[int]                         # passage numbers, valid ones only
    supported: bool
    line: int = 0                            # line of the answer it stands on
    fact: bool = True                        # False: a lead-in or a "Not stated" remark, kept but not judged
    says_nothing: bool = False
    added_by_checker: bool = False           # no citation, or one that does not hold; the checker found the right one
    missing: list[str] = field(default_factory=list)      # numbers and names the cited passage does not contain
    interpretation: bool = False
    inline: str = ""                         # the words with the citations where the model put them


@dataclass
class Review:
    parts: list[Sentence]
    invalid_citations: list[int]

    @property
    def sentences(self) -> list[Sentence]:
        return [p for p in self.parts if p.fact]

    @property
    def cited(self) -> list[int]:
        return list(dict.fromkeys(n for s in self.sentences for n in s.cited))

    @property
    def supported(self) -> int:
        return sum(s.supported for s in self.sentences)

    @property
    def refuses(self) -> bool:
        """The answer opens with, or consists of, "the document does not say"."""
        said = self.sentences
        return bool(said) and (said[0].says_nothing or (
            any(s.says_nothing for s in said) and not any(s.supported for s in said)))

    @property
    def only_interprets(self) -> bool:
        """Nothing in the answer is direct evidence. Such an answer is a guess in good clothes."""
        good = [s for s in self.sentences if s.supported]
        return bool(good) and all(s.interpretation for s in good)

    def text(self) -> str:
        """The answer as shown: the model's words, with citations that passed the check."""
        lines: dict[int, list[str]] = {}
        for part in self.parts:
            marks = "".join(f"[{n}]" for n in part.cited)
            # A citation can be part of the sentence ("stated as 55 in [1]"), so it stays where it was.
            lines.setdefault(part.line, []).append(part.inline or f"{part.text} {marks}".strip())
        return "\n".join(" ".join(parts) for parts in lines.values())


def parse_citations(text: str) -> list[int]:
    found = []
    for group in CITATION.findall(text):
        parts = re.split(r"\s*[,;&]\s*", group)
        for part in parts:
            if "-" in part:
                low, high = (int(x) for x in re.split(r"\s*-\s*", part)[:2])
                found += range(low, high + 1) if 0 <= high - low < 10 else [low, high]
            else:
                found.append(int(part))
    return found


def _split(text: str) -> list[tuple[int, str]]:
    """Sentences and list items with their line. A citation after the full stop stays with its sentence."""
    out: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines()):
        line = re.sub(r"\*\*|__", "", line).strip()
        if not line:
            continue
        # "Prof. Uday B. Desai" is one name, not three sentences.
        line = re.sub(r"\b(Prof|Dr|Mr|Mrs|Ms|Col|No|Dept|Ed|Vol|B|M|[A-Z])\.\s+(?=[A-Z])", "\\1.\u00a0", line)
        pieces = re.split(r"(?<=[.!?]) +(?=[A-Z\"“(])|(?<=\. \[\d\]) +|(?<=\]) +(?=[A-Z])", line)
        pieces = [p.replace("\u00a0", " ") for p in pieces if p]
        for piece in (p.strip() for p in pieces if p and p.strip()):
            only_marks = re.fullmatch(r"(\[[\d,;& -]+\]\s*)+\.?", piece)
            if only_marks and out and out[-1][0] == number:
                out[-1] = (number, f"{out[-1][1]} {piece}")
            else:
                out.append((number, piece))
    # "[1] First item" or "1. [4] First item": the mark was meant for the words that follow it.
    joined: list[tuple[int, str]] = []
    for number, piece in out:
        if joined and joined[-1][0] == number and re.fullmatch(r"(\d+[.)]\s*)?(\[[\d,;& -]+\]\s*)*", joined[-1][1]):
            joined[-1] = (number, f"{joined[-1][1]} {piece}")
        else:
            joined.append((number, piece))
    return joined


def _content(text: str) -> list[str]:
    return [w for w in words(CITATION.sub(" ", text)) if w not in STOP and len(w) > 1 and not NUMBER.fullmatch(w)]


def _numbers(text: str) -> list[str]:
    text = re.sub(r"^\s*(\d+[.)]|[-*•])\s+", "", CITATION.sub(" ", text))      # list markers are not facts
    return [n.rstrip("0").rstrip(".") if "." in n else n for n in NUMBER.findall(text)]


def _names(text: str) -> list[str]:
    """Words written like a name: capitals inside a sentence, and abbreviations such as IIT or MD5."""
    text = re.sub(r"^\W*(?:\d+[.)]\s*)?(?:interpretation:\s*)?", "", CITATION.sub(" ", text), flags=re.I)
    found = []
    for i, token in enumerate(re.findall(r"[A-Za-z][\w.&/+-]*", text)):
        bare = token.strip(".-&/+")
        abbreviation = sum(c.isupper() for c in bare) >= 2
        if len(bare) > 1 and (abbreviation or (i > 0 and bare[0].isupper())) and bare.lower() not in STOP:
            found.append(bare)
    return found


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _support(sentence: str, evidence: str, question: str, document: str = "") -> tuple[bool, float, list[str]]:
    have_words, have_numbers = set(words(evidence)), set(_numbers(evidence))
    asked, squeezed = set(_numbers(question)), _compact(evidence) + " " + _compact(document)
    missing = [n for n in _numbers(sentence) if n not in have_numbers and n not in asked]
    missing += [n for n in _names(sentence) if _compact(n) not in squeezed and _compact(n).rstrip("s") not in squeezed]
    content = _content(sentence)
    overlap = sum(w in have_words for w in content) / len(content) if content else 1.0
    return not missing and overlap >= MIN_OVERLAP, overlap, missing


def _tidy(text: str) -> str:
    """The model's own sentence with uniform citation marks: "[1, 2]" becomes "[1][2]"."""
    text = CITATION.sub(lambda m: "".join(f"[{n}]" for n in dict.fromkeys(parse_citations(m[0]))), text)
    text = LEAD_IN.sub("", re.sub(r" +([.,;:])", r"\1", re.sub(r"\s{2,}", " ", text)).strip())
    return text if text.startswith(("-", "*", "•", "[")) else text[0].upper() + text[1:]


def review(answer: str, hits: list[Hit], question: str) -> Review:
    evidence = {n: f"{h.chunk.section}\n{h.chunk.text}" for n, h in enumerate(hits, 1)}
    document = hits[0].chunk.document if hits else ""
    parts, invalid = [], []
    pieces = _split(NAMED_MARK.sub(r"\1", answer))
    for i, (line, text) in enumerate(pieces):
        numbers = parse_citations(text)
        invalid += [n for n in numbers if n not in evidence]
        cited = list(dict.fromkeys(n for n in numbers if n in evidence))
        bare = re.sub(r" +([.,;:])", r"\1", re.sub(r"\s{2,}", " ", CITATION.sub("", text))).strip()
        bare = LEAD_IN.sub("", bare)
        if not re.search(r"[A-Za-z0-9]", bare) or ABOUT_SOURCES.match(bare):
            continue
        bare = bare if bare.startswith(("-", "*", "•")) else bare[0].upper() + bare[1:]
        if re.match(r"not stated:\W*(none|nothing|n/?a)\W*$", bare, re.I):
            continue
        if re.match(r"not stated:", bare, re.I) or (bare.endswith(":") and not cited and i + 1 < len(pieces)):
            parts.append(Sentence(bare, [], True, line, fact=False))
            continue
        if SAYS_NOTHING.search(bare) and not COMPARES.search(bare):
            parts.append(Sentence(bare, [], False, line, says_nothing=True))
            continue
        added = False
        ok, _, missing = _support(text, "\n".join(evidence[n] for n in cited), question, document) if cited else (False, 0.0, [])
        if not ok and evidence:
            ranked = sorted(((*_support(text, body, question, document), n) for n, body in evidence.items()),
                            key=lambda r: (not r[0], len(r[2]), -r[1]))
            other_ok, overlap, other_missing, best = ranked[0]
            if other_ok and overlap >= MOVE_OVERLAP:
                ok, missing, cited, added = True, other_missing, [best], True
            elif not cited:
                missing = other_missing
                if CONCLUDES.match(bare) and not missing and any(p.supported and p.fact for p in parts):
                    # A conclusion without new numbers or names, drawn from statements that were checked.
                    parts.append(Sentence(bare, [], True, line, interpretation=True))
                    continue
        leading = re.match(r"\W*(\d+[.)]\s*)?\[\d", text)      # "1. [2] Item": better at the end
        inline = "" if added or leading or len(cited) != len(set(numbers)) else _tidy(text)
        parts.append(Sentence(bare, cited, ok, line, added_by_checker=added, missing=missing, inline=inline,
                              interpretation=bare.lower().startswith("interpretation:")))
    return Review(parts, sorted(set(invalid)))


def supporting_lines(hit: Hit, sentences: list[str], limit: int = 4) -> list[int]:
    """Which lines of the passage carry the evidence? Used to highlight the page."""
    wanted, numbers = set(), set()
    for s in sentences:
        wanted |= set(_content(s))
        numbers |= set(_numbers(s))
    scored = []
    for i, (text, *_box) in enumerate(hit.chunk.lines):
        found = set(words(text))
        score = len(found & wanted) + 1.5 * len(set(_numbers(text)) & numbers)
        if score:
            scored.append((score / (len(found) ** 0.35 or 1), i))
    if not scored:
        return []
    best = max(scored)[0]
    return sorted(i for s, i in sorted(scored, reverse=True)[:limit] if s >= 0.55 * best)
