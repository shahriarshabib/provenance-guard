"""Detection signals for Provenance Guard.

Each signal returns a float in [0, 1] where 1.0 = strongly AI-like and
0.0 = strongly human-like. Signals are intentionally cheap, deterministic,
explainable heuristics (no external model calls) so the pipeline is fast,
auditable, and reproducible in tests.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass

AI_CLICHES = [
    "in conclusion",
    "it's important to note",
    "it is important to note",
    "as an ai language model",
    "delve into",
    "tapestry",
    "boundless",
    "moreover",
    "furthermore",
    "in today's world",
    "navigate the complexities",
    "in the realm of",
    "plays a pivotal role",
    "it is worth noting",
    "underscore the importance",
    "testament to",
    "ever-evolving",
    "in summary",
    "let's dive in",
    "unlock the potential",
]

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[A-Za-z']+")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT_RE.split(text.strip()) if s.strip()]


def _words(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


@dataclass
class SignalResult:
    name: str
    score: float  # 0..1, 1 = AI-like
    detail: str


def burstiness_signal(text: str) -> SignalResult:
    """Human writing varies sentence length more (high burstiness).
    Low variance relative to mean (uniform sentence lengths) leans AI.
    """
    sentences = _sentences(text)
    lengths = [len(_words(s)) for s in sentences if _words(s)]
    if len(lengths) < 2:
        return SignalResult("burstiness", 0.5, "not enough sentences to measure variance")

    mean_len = statistics.mean(lengths)
    stdev_len = statistics.pstdev(lengths)
    cv = stdev_len / mean_len if mean_len else 0.0  # coefficient of variation

    # Empirically: human prose typically has cv > 0.45; very uniform AI
    # paragraphs often sit under 0.25. Map cv -> AI-likeness inversely.
    score = max(0.0, min(1.0, 1.0 - (cv / 0.6)))
    return SignalResult(
        "burstiness",
        round(score, 4),
        f"sentence-length coefficient of variation={cv:.3f} across {len(lengths)} sentences",
    )


def lexical_diversity_signal(text: str) -> SignalResult:
    """Type-token ratio (unique words / total words), windowed for length bias.
    AI text tends toward smoother, less diverse vocabulary at moderate length.
    """
    words = _words(text)
    if len(words) < 20:
        return SignalResult("lexical_diversity", 0.5, "too short to measure vocabulary richness")

    # Use a moving-window average TTR to reduce sensitivity to total length.
    window = 50
    ratios = []
    for i in range(0, len(words), window):
        chunk = words[i : i + window]
        if len(chunk) < 10:
            continue
        ratios.append(len(set(chunk)) / len(chunk))
    ttr = statistics.mean(ratios) if ratios else len(set(words)) / len(words)

    # Human text in this windowed metric commonly lands 0.65-0.85; AI text
    # often clusters tighter around 0.55-0.70. Map lower ttr -> more AI-like.
    score = max(0.0, min(1.0, (0.78 - ttr) / 0.35))
    return SignalResult(
        "lexical_diversity",
        round(score, 4),
        f"windowed type-token ratio={ttr:.3f} over {len(words)} words",
    )


def cliche_density_signal(text: str) -> SignalResult:
    """Counts known LLM stock phrases per 100 words."""
    words = _words(text)
    word_count = max(len(words), 1)
    lowered = text.lower()
    hits = [phrase for phrase in AI_CLICHES if phrase in lowered]
    density = (len(hits) / word_count) * 100

    # Even one hit in a short piece is a strong signal; cap at 1.0.
    score = max(0.0, min(1.0, density * 8))
    if hits:
        score = max(score, 0.6)  # any cliche match is meaningfully suspicious
    detail = f"{len(hits)} cliche phrase(s) found: {hits}" if hits else "no cliche phrases found"
    return SignalResult("cliche_density", round(score, 4), detail)


SIGNAL_FUNCS = [burstiness_signal, lexical_diversity_signal, cliche_density_signal]
