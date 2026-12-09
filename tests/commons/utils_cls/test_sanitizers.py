"""Tests for the input sanitizers in cubitools.commons.utils_cls.sanitizers."""

import re

import hypothesis as hyp
import hypothesis.strategies as hyp_strat
import pytest

from cubitools.commons.utils_cls.sanitizers import (
    CommaListSanitizer,
    IntSanitizer,
    LiteralSanitizer,
    UserAnswer,
    YesOrNo,
)

LOWER_WORD = r"^[a-z]+$"
LOWER_WORDS = hyp_strat.from_regex(r"[a-z]+", fullmatch=True)
POSITIVE = [name for name, member in YesOrNo.__members__.items() if member.value]
NEGATIVE = [name for name, member in YesOrNo.__members__.items() if not member.value]


@hyp.given(LOWER_WORDS)
def test_literal_sanitizer_accepts_matching_input(word: str) -> None:
    """Input matching the regular expression is returned unchanged."""
    assert LiteralSanitizer(LOWER_WORD).validate(word) == word


@hyp.given(hyp_strat.text())
def test_literal_sanitizer_rejects_other_input(text: str) -> None:
    """Input not matching the regular expression raises a ValueError."""
    # note: '$' also matches right before a trailing newline
    hyp.assume(re.fullmatch(r"[a-z]+\n?", text) is None)
    with pytest.raises(ValueError):
        LiteralSanitizer(LOWER_WORD).validate(text)


@hyp.given(hyp_strat.integers(min_value=0))
def test_int_sanitizer_accepts_non_negative(number: int) -> None:
    """Non-negative integers match and are returned unchanged."""
    assert IntSanitizer(r"^[0-9]+$").validate(number) == number


@hyp.given(hyp_strat.integers(max_value=-1))
def test_int_sanitizer_rejects_negative(number: int) -> None:
    """Negative integers do not match the pattern and raise a ValueError."""
    with pytest.raises(ValueError):
        IntSanitizer(r"^[0-9]+$").validate(number)


@hyp.given(
    words=hyp_strat.lists(LOWER_WORDS, min_size=1),
    padding=hyp_strat.sampled_from(["", " ", "  ", "\t"]),
)
def test_comma_list_sanitizer_splits_and_strips(words: list[str], padding: str) -> None:
    """A comma-separated string is split into its stripped values."""
    user_input = ",".join(f"{padding}{w}{padding}" for w in words)
    assert CommaListSanitizer(LOWER_WORD).validate(user_input) == words


@hyp.given(
    words=hyp_strat.lists(LOWER_WORDS, min_size=1),
    bad_value=hyp_strat.from_regex(r"[0-9]+", fullmatch=True),
    position=hyp_strat.integers(min_value=0),
)
def test_comma_list_sanitizer_rejects_invalid_value(
    words: list[str], bad_value: str, position: int
) -> None:
    """A single invalid value anywhere in the list raises a ValueError."""
    values = list(words)
    values.insert(position % (len(values) + 1), bad_value)
    with pytest.raises(ValueError, match=bad_value):
        CommaListSanitizer(LOWER_WORD).validate(",".join(values))


@pytest.mark.parametrize("answer", POSITIVE)
def test_user_answer_positive(answer: str) -> None:
    """All 'yes' variants are positive answers."""
    assert UserAnswer().is_positive(answer)
    assert not UserAnswer().is_negative(answer)


@pytest.mark.parametrize("answer", NEGATIVE)
def test_user_answer_negative(answer: str) -> None:
    """All 'no' variants are negative answers."""
    assert UserAnswer().is_negative(answer)
    assert not UserAnswer().is_positive(answer)


@hyp.given(
    answer=hyp_strat.sampled_from(POSITIVE + NEGATIVE),
    upper_mask=hyp_strat.lists(hyp_strat.booleans(), min_size=3, max_size=3),
)
def test_user_answer_validate_ignores_case(answer: str, upper_mask: list[bool]) -> None:
    """Validation accepts any capitalization and returns the lower-case answer."""
    # all answers have at most three characters
    mask = upper_mask[: len(answer)]
    mixed = "".join(c.upper() if up else c for c, up in zip(answer, mask, strict=True))
    assert UserAnswer().validate(mixed) == answer


@hyp.given(
    hyp_strat.text().filter(lambda s: s.lower().strip() not in YesOrNo.__members__)
)
def test_user_answer_rejects_other_input(text: str) -> None:
    """Input that is not a yes/no answer raises a ValueError."""
    with pytest.raises(ValueError):
        UserAnswer().validate(text)


def test_user_answer_is_positive_ignores_case() -> None:
    """Upper-case answers are accepted by validate() and should be evaluated."""
    assert UserAnswer().is_positive("YES")


def test_user_answer_rejects_words_starting_with_answer() -> None:
    """Words that merely start with a yes/no answer should be rejected."""
    with pytest.raises(ValueError):
        UserAnswer().validate("yesterday")


@pytest.mark.parametrize(
    ("answer", "positive"),
    [("yes\n", True), (" y", True), ("n\n", False), ("No ", False)],
)
def test_user_answer_ignores_surrounding_whitespace(
    answer: str, positive: bool
) -> None:
    """Leading or trailing whitespace, incl. newlines, is stripped from answers."""
    assert UserAnswer().validate(answer) == answer.lower().strip()
    assert UserAnswer().is_positive(answer) is positive
