"""Tests for the resume/posting comparison."""
import pytest

from app.keywords import compare, meaningful_terms, stem


def test_identical_text_scores_full_marks():
    text = "Python developer with Docker and SQL"
    assert compare(text, text).score == 100


def test_missing_terms_are_reported():
    result = compare("Python Docker Kubernetes", "Python Docker")
    assert "kubernetes" in result.missing
    assert "kubernetes" not in result.matched


def test_stopwords_are_ignored():
    # "We are looking for a" carries no signal and must not count towards the score.
    assert compare("We are looking for a Python developer", "Python developer").score == 100


def test_punctuation_does_not_leak_into_terms():
    # A trailing full stop must not create a separate term.
    assert "python." not in meaningful_terms("We use Python.")
    assert "python" in meaningful_terms("We use Python.")


def test_display_form_keeps_original_spelling():
    # Matching happens on a stem, but the user must see the real word.
    result = compare("Kubernetes experience required", "nothing relevant here")
    assert result.missing == ["kubernetes"]


@pytest.mark.parametrize(
    ("written", "canonical"),
    [
        ("js", "javascript"),
        ("postgres", "postgresql"),
        ("testing", "test"),
        ("apis", "api"),
    ],
)
def test_aliases_fold_onto_one_form(written, canonical):
    assert stem(written) == canonical


def test_alias_counts_as_a_match():
    # The posting says "JS", the resume says "JavaScript". That is a match.
    assert compare("JS required", "JavaScript developer").score == 100


def test_empty_posting_scores_zero_without_crashing():
    result = compare("", "Python developer")
    assert result.score == 0
    assert result.matched == []


def test_verdict_bands():
    assert compare("python", "python").verdict == "Strong match"
    assert compare("python docker sql rust", "python").verdict.startswith("Weak")
