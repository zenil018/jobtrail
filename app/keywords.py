"""Compare a job posting against resume text and report keyword overlap.

The goal is not clever NLP. It is the same thing an applicant tracking system
does crudely: pull the meaningful words out of a posting and check whether the
resume actually contains them.
"""
import re
from dataclasses import dataclass

# Words that carry no signal when matching a posting to a resume.
_STOPWORD_TEXT = """
a abilities ability able about across after all also an and any applicant applicants apply
applying are as at based be because been before being both business businesses but by
candidate candidates companies company contact cover day days description diversity during
duties each either else environment environments equal etc ever every excellent experience
experienced few first for from full get give go good great had has have here high hire
hiring how ideal if in include including inclusive into is it its job join joining just
know letter like look looking made make many may might month months more most much must
need new now of off often on once one only opportunity or other our ours out over overview
own part per place please plus position positions preferred required requirement
requirements responsibilities responsibility resume role roles same see seek seeking
several should since skill skills so some start strong successful such take team teams than
that the their them then there these they this those through time to too tools type under
until up use used using very want was we week weeks well were what when where which while
who whom why will with within without work working would year years you your yours
"""

STOPWORDS = frozenset(_STOPWORD_TEXT.split())

# Different spellings of the same thing. Left side is normalised to right side.
ALIASES = {
    "js": "javascript",
    "ts": "typescript",
    "py": "python",
    "postgres": "postgresql",
    "psql": "postgresql",
    "k8s": "kubernetes",
    "ms": "microsoft",
    "oop": "object-oriented",
    "ci/cd": "cicd",
    "ci": "cicd",
    "cd": "cicd",
    "db": "database",
    "dbs": "database",
    "databases": "database",
    "apis": "api",
    "containers": "container",
    "containerization": "container",
    "containerisation": "container",
    "tests": "test",
    "testing": "test",
    "scripts": "script",
    "scripting": "script",
    "windows10": "windows",
    "windows11": "windows",
}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#./-]*")


def tokenize(text: str) -> list[str]:
    """Lowercase the text and pull out word-like tokens, without stray punctuation."""
    return [tok.strip(".-/") for tok in TOKEN_RE.findall(text.lower()) if tok.strip(".-/")]


def stem(token: str) -> str:
    """Fold a token onto a canonical form used only for comparison.

    The stem is never shown to the user. "kubernetes" stems to "kubernete",
    which is ugly but harmless, because the original spelling is what gets
    displayed. Stemming only has to be consistent, not pretty.
    """
    token = ALIASES.get(token, token)
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        singular = token[:-1]
        token = ALIASES.get(singular, singular)
    return token


def meaningful_terms(text: str) -> dict[str, str]:
    """Map each comparable stem to the spelling it first appeared as.

    Returning a mapping lets matching happen on stems while the interface
    shows real words.
    """
    terms: dict[str, str] = {}
    for raw in tokenize(text):
        if raw in STOPWORDS or raw.isdigit() or len(raw) < 2:
            continue
        key = stem(raw)
        if key in STOPWORDS or len(key) < 2:
            continue
        terms.setdefault(key, raw)
    return terms


@dataclass(frozen=True)
class MatchResult:
    """Outcome of comparing one posting against one resume."""

    score: int
    matched: list[str]
    missing: list[str]

    @property
    def verdict(self) -> str:
        if self.score >= 75:
            return "Strong match"
        if self.score >= 50:
            return "Worth applying, add some missing terms"
        return "Weak match, tailor the resume first"


def compare(job_description: str, resume_text: str, limit: int = 40) -> MatchResult:
    """Score how well a resume covers the terms in a job description.

    The score is the share of the posting's meaningful terms that also appear
    in the resume, as a whole percentage.
    """
    posting_terms = meaningful_terms(job_description)
    resume_terms = meaningful_terms(resume_text)

    if not posting_terms:
        return MatchResult(score=0, matched=[], missing=[])

    hit = posting_terms.keys() & resume_terms.keys()
    gap = posting_terms.keys() - resume_terms.keys()

    matched = sorted(posting_terms[k] for k in hit)
    missing = sorted(posting_terms[k] for k in gap)
    score = round(len(hit) / len(posting_terms) * 100)

    return MatchResult(score=score, matched=matched[:limit], missing=missing[:limit])
