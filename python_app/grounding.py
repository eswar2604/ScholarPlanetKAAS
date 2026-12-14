"""Links generated sentences back to the page they came from.

This is plain term matching, not another model call: it is fast, works with any
AI engine, and a small model cannot talk its way past it.
"""
import math
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Set

PAGE = re.compile(r"\[Page (\d+)\]")
WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)?", re.UNICODE)
SENTENCE_END = re.compile(r"(?<=[.!?।])\s+(?=[^a-z])|\n+")
STOPWORDS = set(
    """a about after all also an and any are as at be because been before being between both but by can
    could did do does during each either for from had has have how if in into is it its itself may more
    most much must no not of often on one only or other our out over same should so some such than that
    the their them then there these they this those through to too under up use used very was we were
    what when where which while who why will with would you your called known example following true
    statement best describes describe correct answer text according process term
    happens happen occurs occur takes take place using make makes way called know""".split()
)
# Share of a sentence's distinctive terms that must appear in one passage.
MIN_SUPPORT = 0.5


def stem(word: str) -> str:
    """Fold plurals, verb endings and US/UK spelling so "evaporates" matches "evaporation"."""
    word = word.lower().replace("’", "'").removesuffix("'s")
    word = re.sub(r"(?<=\w\w)our(?=s?$|ed$|ing$|ful$)", "or", word)
    word = re.sub(r"tre(s?)$", r"ter\1", word).replace("ise", "ize") if len(word) > 5 else word
    if word.isdigit() or len(word) <= 4:
        return word.removesuffix("s") if len(word) == 4 and not word.endswith("ss") else word
    for ending in ("ations", "ation", "ating", "ates", "ated", "ingly", "ions", "ies", "ing", "ion", "ate", "ed", "es", "ly", "s", "e"):
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[: -len(ending)]
    return word


def terms(text: str) -> Set[str]:
    return {stem(w) for w in WORD.findall(text) if w.lower() not in STOPWORDS and (len(w) > 1 or w.isdigit())}


def split_pages(content: str) -> List[Dict[str, Any]]:
    """Turn stored text into [{page, text}]. Text without page marks is one page."""
    parts = PAGE.split(content)
    pages = [{"page": int(n), "text": t.strip()} for n, t in zip(parts[1::2], parts[2::2]) if t.strip()]
    if parts[0].strip():
        pages.insert(0, {"page": 1, "text": parts[0].strip()})
    return pages


class SourceIndex:
    """Sentence-level lookup over the chosen sources."""

    def __init__(self, sources: List[Dict[str, Any]]):
        self.passages: List[Dict[str, Any]] = []
        for source in sources:
            for page in split_pages(source["content"]):
                sentences = [s.strip() for s in SENTENCE_END.split(page["text"]) if s and s.strip()]
                for i, sentence in enumerate(sentences):
                    # Generated sentences often merge neighbouring facts, so look at three together.
                    window = " ".join(sentences[i : i + 3])
                    self.passages.append({
                        "source_id": source["id"], "source_title": source["title"], "page": page["page"],
                        "quote": sentence, "terms": terms(sentence), "window": window, "window_terms": terms(window),
                    })
        counts = Counter(t for p in self.passages for t in p["terms"])
        total = max(1, len(self.passages))
        self.weight = {t: 1 + math.log(total / n) for t, n in counts.items()}
        self.unknown_weight = sum(self.weight.values()) / max(1, len(self.weight))

    def _score(self, wanted: Set[str], passage_terms: Set[str]) -> float:
        need = sum(self.weight.get(t, self.unknown_weight) for t in wanted)
        return sum(self.weight[t] for t in wanted & passage_terms) / need if need else 0.0

    def find(self, text: str, minimum: float = MIN_SUPPORT) -> Optional[Dict[str, Any]]:
        """The passage that best supports this sentence, or None if nothing does."""
        wanted = terms(text)
        if not wanted or not self.passages:
            return None
        best, best_key = None, (0.0, 0.0)
        for passage in self.passages:
            key = (self._score(wanted, passage["window_terms"]), self._score(wanted, passage["terms"]))
            if key > best_key:
                best, best_key = passage, key
        if best is None or best_key[0] < minimum:
            return None
        quote = best["quote"] if best_key[1] >= best_key[0] * 0.75 else best["window"]
        return {
            "source_id": best["source_id"], "source_title": best["source_title"],
            "page": best["page"], "quote": quote[:420],
        }

    def supports(self, text: str, ref: Dict[str, Any], minimum: float = 0.6) -> bool:
        """Whether the passage behind a reference, with its neighbours, contains this text."""
        wanted = terms(text)
        if not wanted:  # symbols or single letters: nothing to compare
            return True
        near = set()
        for i, p in enumerate(self.passages):
            if p["source_id"] == ref["source_id"] and p["page"] == ref["page"] and (p["quote"] in ref["quote"] or ref["quote"] in p["window"]):
                near |= p["window_terms"]
        return self._score(wanted, near) >= minimum

    def search(self, query: str, limit: int = 6) -> List[Dict[str, Any]]:
        """Passages worth reading for a question, best first, then in reading order."""
        wanted = terms(query)
        scored = [(self._score(wanted, p["window_terms"]), i) for i, p in enumerate(self.passages)]
        picked: List[int] = []
        for score, i in sorted(scored, key=lambda x: (-x[0], x[1])):
            if score <= 0 or len(picked) >= limit:
                break
            if not {i - 1, i - 2} & set(picked):  # its text is already inside that window
                picked.append(i)
        return [self.passages[i] for i in sorted(picked)]


def condense(content: str, budget: int) -> str:
    """Fit a long source into the prompt by shortening every page, not by dropping the end."""
    if len(content) <= budget:
        return content
    pages = split_pages(content)
    if len(pages) == 1:
        text = pages[0]["text"]
        paragraphs = [p for p in re.split(r"\n+", text) if p.strip()]
        if len(paragraphs) < 4:
            paragraphs = [text[i : i + 1200] for i in range(0, len(text), 1200)]
        pages = [{"page": None, "text": p} for p in paragraphs]
    if len(pages) * 160 > budget:  # too many pages to give each a useful share: take every nth
        step = math.ceil(len(pages) * 160 / budget)
        pages = pages[::step]
    share = budget // len(pages) - 14
    out = []
    for page in pages:
        text = page["text"]
        if len(text) > share:
            cut = text[:share]
            text = cut[: max(cut.rfind(". ") + 1, cut.rfind("\n"))] or cut.rsplit(" ", 1)[0]
        out.append(f"[Page {page['page']}] {text}" if page["page"] else text)
    return "\n\n".join(out)
