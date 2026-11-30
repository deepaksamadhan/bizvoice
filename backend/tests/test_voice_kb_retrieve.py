"""Unit tests for thresholded voice KB retrieval (no live DB required)."""

from __future__ import annotations

from app.knowledge.search import (
    _keywords,
    embed_hit_passes,
    keyword_hit_passes,
)


def test_keyword_min_score_accepts_title_hit():
    assert keyword_hit_passes({"score": 3.0}, min_score=3.0)
    assert keyword_hit_passes({"distance": 3.0}, min_score=3.0)  # legacy shape


def test_keyword_min_score_rejects_weak_body_hit():
    assert not keyword_hit_passes({"score": 1.0}, min_score=3.0)
    assert not keyword_hit_passes({"score": 2.0}, min_score=3.0)


def test_embed_max_distance_gate():
    assert embed_hit_passes({"distance": 0.30}, max_distance=0.45)
    assert embed_hit_passes({"distance": 0.45}, max_distance=0.45)
    assert not embed_hit_passes({"distance": 0.46}, max_distance=0.45)
    assert not embed_hit_passes({"distance": None}, max_distance=0.45)


def test_aliases_expand_hindi_membership_and_pmegp():
    keys = _keywords("सदस्यता की फीस कितनी है")
    assert "membership" in keys
    keys2 = _keywords("pm us scheme kya hai")
    assert "pmegp" in keys2
    keys3 = _keywords("प्रोजेक्ट रिपोर्ट चाहिए")
    assert "project" in keys3 or "dpr" in keys3 or "report" in keys3
