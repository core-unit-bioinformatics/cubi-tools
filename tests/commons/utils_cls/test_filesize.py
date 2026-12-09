"""Tests for the FileSize class in cubitools.commons.utils_cls.filesize."""

import math
import sys

import hypothesis as hyp
import hypothesis.strategies as hyp_strat
import pytest

from cubitools.commons.enums import FileSizeUnit
from cubitools.commons.utils_cls.filesize import FileSize

# keep sizes well below sys.maxsize, which FileSize uses as "unlimited"
SIZES = hyp_strat.integers(min_value=0, max_value=2**16)
UNIT_NAMES = hyp_strat.sampled_from(list(FileSizeUnit.__members__))


@hyp.given(SIZES)
def test_init_from_non_negative_int(size: int) -> None:
    """A non-negative integer is used as size in byte."""
    assert FileSize(size).size == size


@hyp.given(hyp_strat.integers(max_value=-1))
def test_init_from_negative_int(size: int) -> None:
    """A negative integer means 'unlimited' and is mapped to sys.maxsize."""
    assert FileSize(size).size == sys.maxsize


@hyp.given(hyp_strat.floats(min_value=0, max_value=2**16, allow_nan=False))
def test_init_from_non_negative_float(size: float) -> None:
    """A non-negative float is rounded to the nearest byte."""
    assert abs(FileSize(size).size - size) <= 0.5


@hyp.given(hyp_strat.floats(max_value=-1e-6, allow_nan=False))
def test_init_from_negative_float(size: float) -> None:
    """A negative float means 'unlimited' and is mapped to sys.maxsize."""
    assert FileSize(size).size == sys.maxsize


def test_init_from_minus_one_string() -> None:
    """The string '-1' means 'unlimited' and is mapped to sys.maxsize."""
    assert FileSize("-1").size == sys.maxsize


@hyp.given(
    number=hyp_strat.integers(min_value=0, max_value=10**6),
    unit=UNIT_NAMES,
    upper=hyp_strat.booleans(),
)
def test_init_from_unit_string(number: int, unit: str, upper: bool) -> None:
    """A unit-suffixed string is converted to byte, ignoring the case."""
    size_string = f"{number}{unit.upper() if upper else unit}"
    expected = number * 1024 ** FileSizeUnit[unit].value
    assert FileSize(size_string).size == expected


@pytest.mark.parametrize(
    ("size_string", "expected"),
    [("1.5k", 1536), ("0.5mb", 524288), ("2G", 2 * 1024**3), ("10byte", 10)],
)
def test_init_from_unit_string_examples(size_string: str, expected: int) -> None:
    """Fractional numbers and unit aliases are converted to byte."""
    assert FileSize(size_string).size == expected


@hyp.given(hyp_strat.integers(min_value=0, max_value=10**18).map(str))
def test_init_from_string_without_unit(size_string: str) -> None:
    """A string without unit suffix cannot be converted."""
    with pytest.raises(ValueError):
        FileSize(size_string)


@pytest.mark.parametrize("bad_input", [None, [1], (1,), {"size": 1}])
def test_init_from_unsupported_type(bad_input: object) -> None:
    """Unsupported input types raise a TypeError."""
    with pytest.raises(TypeError):
        FileSize(bad_input)  # type: ignore[arg-type]


@hyp.given(SIZES)
def test_init_from_file_size(size: int) -> None:
    """Creating a FileSize from another FileSize copies the size."""
    assert FileSize(FileSize(size)).size == size


@hyp.given(SIZES)
def test_string_representation(size: int) -> None:
    """The string representation is the size in byte."""
    assert str(FileSize(size)) == str(size)
    assert repr(FileSize(size)) == str(size)


@hyp.given(SIZES)
def test_unit_attributes(size: int) -> None:
    """The unit attributes hold the size in that unit, rounded as documented."""
    file_size = FileSize(size)
    for unit in FileSizeUnit:
        exact = size / math.pow(1024, unit.value)
        digits = 3 if exact < 1 else 1
        assert getattr(file_size, unit.name) == round(exact, digits)


@hyp.given(SIZES)
def test_unit_attributes_decrease_with_unit(size: int) -> None:
    """Larger units never yield a larger number."""
    file_size = FileSize(size)
    values = [file_size.b, file_size.kb, file_size.mb, file_size.gb, file_size.tb]
    assert values == sorted(values, reverse=True)


@hyp.given(SIZES, SIZES)
def test_comparisons_match_int_comparisons(a: int, b: int) -> None:
    """Comparing two FileSize objects behaves like comparing their sizes."""
    fa, fb = FileSize(a), FileSize(b)
    assert (fa == fb) == (a == b)
    assert (fa != fb) == (a != b)
    assert (fa < fb) == (a < b)
    assert (fa <= fb) == (a <= b)
    assert (fa > fb) == (a > b)
    assert (fa >= fb) == (a >= b)


@hyp.given(SIZES, SIZES)
def test_comparisons_with_int(a: int, b: int) -> None:
    """A FileSize can be compared to a plain integer."""
    fa = FileSize(a)
    assert (fa == b) == (a == b)
    assert (fa < b) == (a < b)
    assert (fa >= b) == (a >= b)


@hyp.given(SIZES, SIZES)
def test_add_file_sizes(a: int, b: int) -> None:
    """Adding two FileSize objects yields a FileSize of the summed size."""
    total = FileSize(a) + FileSize(b)
    assert isinstance(total, FileSize)
    assert total.size == a + b


@hyp.given(SIZES, SIZES)
def test_add_int(a: int, b: int) -> None:
    """Adding an integer to a FileSize yields a plain integer."""
    total = FileSize(a) + b
    assert isinstance(total, int)
    assert total == a + b


@hyp.given(SIZES, SIZES)
def test_add_is_commutative(a: int, b: int) -> None:
    """The order of addition does not matter."""
    assert (FileSize(a) + FileSize(b)).size == (FileSize(b) + FileSize(a)).size


@hyp.given(SIZES, hyp_strat.integers(min_value=0, max_value=1024))
def test_multiply_by_int(a: int, factor: int) -> None:
    """Multiplying by a non-negative integer yields a FileSize."""
    product = FileSize(a) * factor
    assert isinstance(product, FileSize)
    assert product.size == a * factor


@hyp.given(SIZES, hyp_strat.floats(min_value=0, max_value=1024, allow_nan=False))
def test_multiply_by_float(a: int, factor: float) -> None:
    """Multiplying by a float yields a plain float."""
    product = FileSize(a) * factor
    assert isinstance(product, float)
    assert product == a * factor


@hyp.given(SIZES, hyp_strat.integers(min_value=1, max_value=2**50))
def test_true_division(a: int, b: int) -> None:
    """Dividing by a FileSize or a number divides the size in byte."""
    assert FileSize(a) / FileSize(b) == a / b
    assert FileSize(a) / b == a / b


def test_multiply_by_unsupported_type() -> None:
    """Multiplying by an unsupported type raises a TypeError."""
    with pytest.raises(TypeError):
        _ = FileSize(1) * "2"  # type: ignore[operator]
