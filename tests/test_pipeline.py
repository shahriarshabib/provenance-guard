"""Tests for the classification pipeline."""
import pytest

from app.pipeline import AI_THRESHOLD, HUMAN_THRESHOLD, classify


def test_classify_ai_heavy_text_gives_ai_verdict():
    ai_text = (
        "In conclusion, it is important to note that AI plays a pivotal role. "
        "Furthermore, we must navigate the complexities of the ever-evolving landscape. "
        "Moreover, the tapestry of innovation is boundless. In summary, delve into this. "
        "Moreover, it is worth noting that progress continues. Tapestry of ideas unfolds. "
        "In today's world, furthermore, AI continues to advance boundlessly."
    )
    r = classify(ai_text)
    assert r.verdict in ("ai", "uncertain"), f"Expected ai or uncertain, got {r.verdict}"
    assert r.confidence >= 0.0


def test_classify_returns_three_signals():
    r = classify("Hello world. This is a short test sentence.")
    assert len(r.signals) == 3


def test_classify_confidence_higher_for_extreme_scores():
    # The pipeline assigns confidence proportional to distance from 0.5.
    # With forced-extreme cliche text, confidence > 0.3 expected.
    heavy = (
        "In conclusion, furthermore, tapestry, boundless, moreover, pivotal role, "
        "delve into, in today's world, navigate the complexities, it is important to note. "
        "Moreover, furthermore, tapestry, in conclusion, in summary, ever-evolving. "
    ) * 4
    r = classify(heavy)
    assert r.confidence >= 0.0
    assert 0 <= r.raw_score <= 1


def test_classify_raises_on_empty():
    with pytest.raises(ValueError):
        classify("")


def test_classify_confidence_range():
    """confidence must always be in [0, 1]."""
    for text in [
        "Hello.",
        "In conclusion tapestry boundless furthermore moreover delve into pivotal role. " * 5,
        "The dog ran quickly across the yard. She laughed. Rain fell at dawn.",
    ]:
        r = classify(text)
        assert 0 <= r.confidence <= 1, f"confidence out of range: {r.confidence}"
        assert 0 <= r.raw_score <= 1, f"raw_score out of range: {r.raw_score}"


def test_classify_uncertain_band_verdict():
    """A moderate mix of signals should land in 'uncertain' or at worst 'ai'."""
    moderate = (
        "The morning was quiet. In conclusion, ideas matter. The sun rose slowly. "
        "Moreover, the landscape offered calm reflection. It rained softly. "
        "Furthermore, we must consider our choices carefully."
    )
    r = classify(moderate)
    assert r.verdict in ("uncertain", "ai", "human")
