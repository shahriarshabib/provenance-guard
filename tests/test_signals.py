"""Tests for individual detection signals."""
import pytest

from app.signals import burstiness_signal, cliche_density_signal, lexical_diversity_signal

AI_PARA = (
    "In conclusion, it is important to note that artificial intelligence "
    "plays a pivotal role in today's world. Furthermore, we must navigate "
    "the complexities of the ever-evolving technological landscape. "
    "Moreover, the tapestry of innovation continues to unfold. "
    "Moreover, it is worth noting that AI continues to advance. "
    "In summary, boundless opportunities await those who delve into this field."
)

HUMAN_PARA = (
    "It rained all morning. I made coffee and sat by the window, watching the drops "
    "slide down the glass in crooked lines. My cat jumped onto the sill and pressed "
    "her nose against the pane -- she hates the rain but can't look away from it. "
    "Eventually I got up and rinsed my mug; there was a chip on the rim I'd never noticed before. "
    "Funny the things you see when you're not going anywhere."
)


def test_cliche_density_high_for_ai_text():
    r = cliche_density_signal(AI_PARA)
    assert r.score > 0.6, f"Expected high cliche score for AI text, got {r.score}"


def test_cliche_density_low_for_human_text():
    r = cliche_density_signal(HUMAN_PARA)
    assert r.score < 0.4, f"Expected low cliche score for human text, got {r.score}"


def test_burstiness_uniform_text_scores_higher():
    """Uniform short sentences (AI-like) should score higher than varied human text."""
    uniform = " ".join(["This is one sentence."] * 10)
    human_varied = HUMAN_PARA
    r_uniform = burstiness_signal(uniform)
    r_human = burstiness_signal(human_varied)
    assert r_uniform.score >= r_human.score, (
        f"Uniform text should score >= varied text: {r_uniform.score} vs {r_human.score}"
    )


def test_burstiness_short_text_returns_neutral():
    r = burstiness_signal("Hello world.")
    assert r.score == 0.5


def test_lexical_diversity_short_returns_neutral():
    r = lexical_diversity_signal("Short.")
    assert r.score == 0.5


def test_lexical_diversity_repeated_words_scores_higher():
    """Text with very low vocabulary diversity should lean AI."""
    repeated = "The cat sat on the mat. The cat sat on the mat. The cat sat on the mat. " * 3
    varied = HUMAN_PARA * 2
    r_rep = lexical_diversity_signal(repeated)
    r_var = lexical_diversity_signal(varied)
    assert r_rep.score >= r_var.score
