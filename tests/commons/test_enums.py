"""Tests for the enums and enum-like dataclasses in cubitools.commons.enums."""

import dataclasses

from cubitools.commons.enums import Checksum, ChecksumLength, FileSizeUnit
from cubitools.commons.utils_cls.filesize import FileSize


def test_file_size_unit_canonical_values() -> None:
    """The canonical units cover the powers 0 to 4 of 1024 without gaps."""
    assert sorted(unit.value for unit in FileSizeUnit) == [0, 1, 2, 3, 4]


def test_file_size_unit_aliases() -> None:
    """Unit aliases resolve to the same power as their canonical unit."""
    aliases = {"byte": "b", "k": "kb", "m": "mb", "g": "gb", "t": "tb"}
    for alias, canonical in aliases.items():
        assert FileSizeUnit[alias] is FileSizeUnit[canonical]


def test_file_size_unit_names_match_file_size_slots() -> None:
    """FileSize sets one attribute per canonical unit, so the names must exist."""
    for unit in FileSizeUnit:
        assert unit.name in FileSize.__slots__


def test_checksum_length_order() -> None:
    """Checksums are ordered by increasing length of their hex digest."""
    assert ChecksumLength.get_length_order() == [
        (32, "md5"),
        (40, "sha1"),
        (64, "sha256"),
    ]


def test_checksum_length_covers_all_checksums() -> None:
    """Every checksum type has a defined length and vice versa."""
    length_names = {field.name for field in dataclasses.fields(ChecksumLength)}
    assert length_names == set(Checksum.__members__)
