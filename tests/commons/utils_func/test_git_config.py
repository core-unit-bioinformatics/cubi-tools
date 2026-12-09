"""Tests for building the typed git config in cubitools.commons.utils_func.git_config.

All config files are written to the test root directory set up in conftest.py.
The module-global config object is temporarily replaced by a config object
that is loaded from the test config file.
"""

import logging
import pathlib as pl
import typing as typ
import unittest.mock as mock

import hypothesis as hyp
import hypothesis.strategies as hyp_strat
import pytest
import tomlkit

import cubitools.commons.utils_func.git_config as git_config
from cubitools.commons.config import CubiToolsConfig
from cubitools.commons.utils_cls.git_config import (
    GitConfigAccountOrg,
    GitConfigAccountUser,
)

LOGGER = logging.getLogger("cubitools-testing")

REMOTE_NAMES = hyp_strat.from_regex(r"[a-z][a-z0-9]{0,11}", fullmatch=True)
SERVER_NAMES = hyp_strat.from_regex(r"[a-z]{1,10}\.[a-z]{2,4}", fullmatch=True)


def build_from_file(config_file: pl.Path) -> CubiToolsConfig:
    """Load the config file and build the typed git config from it.

    Args:
        config_file: path to the CUBI-Tools config file

    Returns:
        CubiToolsConfig: the config object with the git config set
    """
    config = CubiToolsConfig(config_file, LOGGER)
    with mock.patch.object(git_config, "CT_CONFIG", config):
        git_config.build_git_config()
    return config


def modify_config(config_file: pl.Path, modify: typ.Callable[[dict], None]) -> None:
    """Apply a modification to a config file in place.

    Args:
        config_file: path to the config file
        modify: function that changes the parsed config in place
    """
    content = tomlkit.parse(config_file.read_text()).unwrap()
    modify(content)
    config_file.write_text(tomlkit.dumps(content))
    return None


def test_build_default_git_config(default_config_file: pl.Path) -> None:
    """The default config yields the expected remotes, accounts and presets."""
    config = build_from_file(default_config_file)
    assert config.git_remotes is not None
    assert config.git_accounts is not None
    assert config.git_presets is not None

    assert {name: r.server for name, r in config.git_remotes.items()} == {
        "github": "github.com",
        "githhu": "git.hhu.de",
    }
    assert set(config.git_accounts) == {"UNSET", "cubi", "core-unit-bioinformatics"}
    assert isinstance(config.git_accounts["UNSET"], GitConfigAccountUser)
    assert isinstance(config.git_accounts["cubi"], GitConfigAccountOrg)
    assert list(config.git_presets) == ["qb-github", "qb-githhu", "qb-all"]


def test_accounts_with_same_handle_are_merged(default_config_file: pl.Path) -> None:
    """The default config has two user accounts 'UNSET' for different remotes."""
    config = build_from_file(default_config_file)
    assert config.git_accounts is not None
    user_remotes = [r.name for r in config.git_accounts["UNSET"].remotes]
    assert set(user_remotes) == {"github", "githhu"}


def test_preset_references_typed_objects(default_config_file: pl.Path) -> None:
    """Presets reference the typed remote and account objects."""
    config = build_from_file(default_config_file)
    assert config.git_remotes is not None
    assert config.git_accounts is not None
    assert config.git_presets is not None
    preset = config.git_presets["qb-all"]
    remotes = config.git_remotes
    assert preset.remotes == [remotes["github"], remotes["githhu"]]
    assert [a.handle for a in preset.remote_handles] == [
        "core-unit-bioinformatics",
        "cubi",
    ]
    assert preset.local_user is config.git_accounts["UNSET"]


def test_preset_names_after_build(default_config_file: pl.Path) -> None:
    """After building, the preset names are taken from the typed presets."""
    config = build_from_file(default_config_file)
    config.config["git"]["preset"] = []  # type: ignore[index]
    assert config.get_git_preset_names() == ["qb-github", "qb-githhu", "qb-all"]


@pytest.mark.parametrize("section", ["remote", "account", "preset"])
def test_missing_git_section(default_config_file: pl.Path, section: str) -> None:
    """A missing section of the git config is not (yet) handled."""
    modify_config(default_config_file, lambda cfg: cfg["git"].pop(section))
    with pytest.raises(NotImplementedError):
        build_from_file(default_config_file)


def test_account_with_unknown_remote(default_config_file: pl.Path) -> None:
    """An account referring to an unknown remote is not (yet) handled."""

    def add_unknown_remote(cfg: dict) -> None:
        cfg["git"]["account"][0]["remotes"].append("unknown")

    modify_config(default_config_file, add_unknown_remote)
    with pytest.raises(NotImplementedError):
        build_from_file(default_config_file)


def test_duplicate_remote_name(default_config_file: pl.Path) -> None:
    """Two remotes with the same name are rejected."""

    def duplicate_remote(cfg: dict) -> None:
        cfg["git"]["remote"].append(dict(cfg["git"]["remote"][0]))

    modify_config(default_config_file, duplicate_remote)
    with pytest.raises(AssertionError, match="Duplicate git remote name"):
        build_from_file(default_config_file)


def test_preset_with_mismatching_handles(default_config_file: pl.Path) -> None:
    """A preset needs exactly one handle per remote."""

    def drop_handle(cfg: dict) -> None:
        cfg["git"]["preset"][2]["remote_handles"].pop()

    modify_config(default_config_file, drop_handle)
    with pytest.raises(ValueError, match="one git handle per git remote"):
        build_from_file(default_config_file)


def test_preset_with_org_as_local_user(default_config_file: pl.Path) -> None:
    """An organization account cannot be the local user of a preset."""

    def set_org_as_user(cfg: dict) -> None:
        cfg["git"]["preset"][0]["local_user"] = "cubi"

    modify_config(default_config_file, set_org_as_user)
    with pytest.raises(ValueError, match="local user is not a regular user"):
        build_from_file(default_config_file)


def test_unknown_account_category(default_config_file: pl.Path) -> None:
    """Accounts must be of category 'user' or 'org'."""

    def set_category(cfg: dict) -> None:
        cfg["git"]["account"][2]["category"] = "team"

    modify_config(default_config_file, set_category)
    with pytest.raises(ValueError):
        build_from_file(default_config_file)


@hyp.given(
    remotes=hyp_strat.dictionaries(
        REMOTE_NAMES,
        hyp_strat.tuples(SERVER_NAMES, hyp_strat.sampled_from([0, 1])),
        max_size=5,
    )
)
def test_remotes_roundtrip(
    config_scratch_dir: pl.Path, remotes: dict[str, tuple[str, int]]
) -> None:
    """Any set of uniquely named remotes is turned into typed remotes."""
    content = {
        "git": {
            "remote": [
                {"name": name, "server": server, "priority": priority}
                for name, (server, priority) in remotes.items()
            ],
            "account": [],
            "preset": [],
        }
    }
    config_file = config_scratch_dir / "remotes.toml"
    config_file.write_text(tomlkit.dumps(content))
    config = build_from_file(config_file)
    assert config.git_remotes is not None
    built = {
        name: (remote.server, remote.priority)
        for name, remote in config.git_remotes.items()
    }
    assert built == remotes


@hyp.given(
    priority=hyp_strat.integers(min_value=-(2**63), max_value=2**63 - 1).filter(
        lambda p: p not in (0, 1)
    )
)
def test_invalid_remote_priority(config_scratch_dir: pl.Path, priority: int) -> None:
    """Remote priorities other than 0 and 1 are rejected."""
    content = {
        "git": {
            "remote": [{"name": "remote", "server": "a.b", "priority": priority}],
            "account": [],
            "preset": [],
        }
    }
    config_file = config_scratch_dir / "priority.toml"
    config_file.write_text(tomlkit.dumps(content))
    with pytest.raises(ValueError, match="Invalid priority value"):
        build_from_file(config_file)
