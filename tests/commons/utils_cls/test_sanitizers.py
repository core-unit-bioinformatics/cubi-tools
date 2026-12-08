"""Tests for the input sanitizers in cubitools.commons.utils_cls.sanitizers."""

import re

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from cubitools.commons.utils_cls.sanitizers import (
    CommaListSanitizer,
    IntSanitizer,
    LiteralSanitizer,
    UserAnswer,
    YesOrNo,
)

LOWER_WORD = r"^[a-z]+$"
LOWER_WORDS = st.from_regex(r"[a-z]+", fullmatch=True)
POSITIVE = [name for name, member in YesOrNo.__members__.items() if member.value]
NEGATIVE = [name for name, member in YesOrNo.__members__.items() if not member.value]


@given(LOWER_WORDS)
def test_literal_sanitizer_accepts_matching_input(word: str) -> None:
    """Input matching the regular expression is returned unchanged."""
    assert LiteralSanitizer(LOWER_WORD).validate(word) == word


@given(st.text())
def test_literal_sanitizer_rejects_other_input(text: str) -> None:
    """Input not matching the regular expression raises a ValueError."""
    # note: '$' also matches right before a trailing newline
    assume(re.fullmatch(r"[a-z]+\n?", text) is None)
    with pytest.raises(ValueError):
        LiteralSanitizer(LOWER_WORD).validate(text)


@given(st.integers(min_value=0))
def test_int_sanitizer_accepts_non_negative(number: int) -> None:
    """Non-negative integers match and are returned unchanged."""
    assert IntSanitizer(r"^[0-9]+$").validate(number) == number


@given(st.integers(max_value=-1))
def test_int_sanitizer_rejects_negative(number: int) -> None:
    """Negative integers do not match the pattern and raise a ValueError."""
    with pytest.raises(ValueError):
        IntSanitizer(r"^[0-9]+$").validate(number)


@given(
    words=st.lists(LOWER_WORDS, min_size=1),
    padding=st.sampled_from(["", " ", "  ", "\t"]),
)
def test_comma_list_sanitizer_splits_and_strips(words: list[str], padding: str) -> None:
    """A comma-separated string is split into its stripped values."""
    user_input = ",".join(f"{padding}{w}{padding}" for w in words)
    assert CommaListSanitizer(LOWER_WORD).validate(user_input) == words


@given(
    words=st.lists(LOWER_WORDS, min_size=1),
    bad_value=st.from_regex(r"[0-9]+", fullmatch=True),
    position=st.integers(min_value=0),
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


@given(
    answer=st.sampled_from(POSITIVE + NEGATIVE),
    upper_mask=st.lists(st.booleans(), min_size=3, max_size=3),
)
def test_user_answer_validate_ignores_case(answer: str, upper_mask: list[bool]) -> None:
    """Validation accepts any capitalization and returns the lower-case answer."""
    # all answers have at most three characters
    mask = upper_mask[: len(answer)]
    mixed = "".join(c.upper() if up else c for c, up in zip(answer, mask, strict=True))
    assert UserAnswer().validate(mixed) == answer


@given(st.text().filter(lambda s: not s.lower().startswith(("y", "n"))))
def test_user_answer_rejects_other_input(text: str) -> None:
    """Input that does not start like a yes/no answer raises a ValueError."""
    with pytest.raises(ValueError):
        UserAnswer().validate(text)


@pytest.mark.xfail(
    strict=True,
    reason="is_positive() looks up the answer without lower-casing it first",
)
def test_user_answer_is_positive_ignores_case() -> None:
    """Upper-case answers are accepted by validate() and should be evaluated."""
    assert UserAnswer().is_positive("YES")


@pytest.mark.xfail(
    strict=True,
    reason="validate() only checks the prefix, e.g. 'yesterday' matches 'y'",
)
def test_user_answer_rejects_words_starting_with_answer() -> None:
    """Words that merely start with a yes/no answer should be rejected."""
    with pytest.raises(ValueError):
        UserAnswer().validate("yesterday")
