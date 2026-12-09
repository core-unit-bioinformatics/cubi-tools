"""Tests for computing file checksums in cubitools.commons.utils_func.checksums.

The checksums are computed by the coreutils executables md5sum, sha1sum and
sha256sum in worker processes; the tests compare the results with hashlib.
All test files are written to the test root directory set up in conftest.py.
"""

import collections.abc as colabc
import hashlib
import pathlib as pl

import pytest

from cubitools.commons.enums import Checksum
from cubitools.commons.utils_cls.file import File
from cubitools.commons.utils_cls.logging import MOCK_LOGGER
from cubitools.commons.utils_func.checksums import add_checksums_to_files

JOBS = pytest.mark.parametrize("jobs", [1, 2], ids=["1job", "2jobs"])
CHECKSUMS = pytest.mark.parametrize(
    "checksums",
    [[Checksum.md5], [Checksum.sha256], list(Checksum)],
    ids=["md5", "sha256", "all"],
)
INPUT_TYPE = pytest.mark.parametrize("as_iterator", [False, True], ids=["list", "iter"])
# poll the worker results more often than the default of 1 s to keep the tests fast
T_SLEEP = 0.01


def as_input(files: list[File], as_iterator: bool) -> colabc.Iterable[File]:
    """Pass the files either as list or as one-time iterator.

    Args:
        files: the file objects
        as_iterator: return an iterator instead of the list

    Returns:
        colabc.Iterable[File]: the list or an iterator over it
    """
    return iter(files) if as_iterator else files


@JOBS
@INPUT_TYPE
def test_empty_input(jobs: int, as_iterator: bool) -> None:
    """Without files, there is nothing to compute."""
    with pytest.raises(RuntimeError, match="No checksums to compute"):
        add_checksums_to_files(
            as_input([], as_iterator), [Checksum.md5], jobs, MOCK_LOGGER, T_SLEEP
        )


@JOBS
@CHECKSUMS
@INPUT_TYPE
def test_checksums_match_hashlib(
    text_files: list[pl.Path],
    jobs: int,
    checksums: list[Checksum],
    as_iterator: bool,
) -> None:
    """All requested checksums are set and match the hashlib results."""
    files = [File(abs_path=path) for path in text_files]
    add_checksums_to_files(
        as_input(files, as_iterator), checksums, jobs, MOCK_LOGGER, T_SLEEP
    )

    for file, path in zip(files, text_files, strict=True):
        content = path.read_bytes()
        for checksum in Checksum:
            computed = getattr(file, checksum.name)
            if checksum in checksums:
                expected = hashlib.new(checksum.name, content).hexdigest()
                assert computed == expected, f"{checksum.name} of {path}"
            else:
                assert computed is None, f"unrequested {checksum.name} of {path}"


@JOBS
def test_file_content_differs(text_files: list[pl.Path], jobs: int) -> None:
    """Files with different content get different checksums."""
    text_files[1].write_text(text_files[0].read_text() + "x")
    files = [File(abs_path=path) for path in text_files[:2]]
    add_checksums_to_files(files, [Checksum.sha256], jobs, MOCK_LOGGER, T_SLEEP)
    assert files[0].sha256 != files[1].sha256
