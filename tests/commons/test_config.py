"""Tests for the CubiToolsConfig class in cubitools.commons.config.

All config files are written to the test root directory set up in conftest.py.
"""

import logging
import pathlib as pl
import typing as typ

import hypothesis as hyp
import hypothesis.strategies as hyp_strat
import tomlkit

from cubitools import __package__ as CT_PACKAGE
from cubitools import __version__ as CT_VERSION
from cubitools.commons.config import CubiToolsConfig
from cubitools.commons.env import CUBITOOLS_ENVIRONMENT as CT_ENV
from cubitools.commons.utils_func.payloads import get_payload_config_path

LOGGER = logging.getLogger("cubitools-testing")
DEFAULT_PRESET_NAMES = ["qb-github", "qb-githhu", "qb-all"]

PRESET_NAMES = hyp_strat.lists(
    hyp_strat.from_regex(r"[a-z][a-z\-]{0,15}", fullmatch=True), unique=True
)
TOML_KEYS = hyp_strat.from_regex(r"[a-z_]{1,12}", fullmatch=True).filter(
    lambda key: key != CT_PACKAGE
)
TOML_VALUES = hyp_strat.one_of(
    hyp_strat.booleans(),
    hyp_strat.integers(min_value=-(2**31), max_value=2**31 - 1),
    hyp_strat.text(
        alphabet=hyp_strat.characters(codec="utf-8", exclude_categories=["Cc", "Cs"])
    ),
)


def write_toml(toml_file: pl.Path, content: dict) -> pl.Path:
    """Write a dictionary as TOML file.

    Args:
        toml_file: path to the output file
        content: the TOML content

    Returns:
        pl.Path: path to the output file
    """
    toml_file.write_text(tomlkit.dumps(content), encoding="utf-8")
    return toml_file


def load_plain_config(config_file: pl.Path) -> dict[str, typ.Any]:
    """Load a config file with CubiToolsConfig and return it as plain dict.

    Args:
        config_file: path to the config file

    Returns:
        dict[str, typ.Any]: the config without TOML formatting information
    """
    config = CubiToolsConfig(config_file, LOGGER).get_plain_config()
    if isinstance(config, tomlkit.TOMLDocument):
        return config.unwrap()
    return config


def test_environment_uses_test_root(test_root: pl.Path) -> None:
    """The global environment must not point to the user's home directory."""
    assert CT_ENV.cfg_file.is_relative_to(test_root)
    assert CT_ENV.config_dir.is_relative_to(test_root)
    assert CT_ENV.state_dir.is_relative_to(test_root)


def test_default_config_is_valid_toml() -> None:
    """The default config shipped with the package can be parsed."""
    default_config = tomlkit.parse(get_payload_config_path().read_text())
    assert "git" in default_config
    assert "templates" in default_config


def test_load_existing_config(default_config_file: pl.Path) -> None:
    """An existing config file is loaded and extended by the package version."""
    file_content = default_config_file.read_text()
    config = load_plain_config(default_config_file)

    expected = tomlkit.parse(file_content).unwrap()
    expected[CT_PACKAGE] = {"version": f"v{CT_VERSION}"}
    assert config == expected
    # loading the config must not change the file
    assert default_config_file.read_text() == file_content


def test_missing_config_deploys_default(config_dir: pl.Path) -> None:
    """A missing config file is replaced by a copy of the default config."""
    config_file = config_dir / "not" / "yet" / "existing" / "ct-cfg.toml"
    config = CubiToolsConfig(config_file, LOGGER)
    assert config_file.is_file()
    assert config_file.read_text() == get_payload_config_path().read_text()
    assert config.get_git_preset_names() == DEFAULT_PRESET_NAMES


def test_undeployable_config_gives_empty_config(config_dir: pl.Path) -> None:
    """If the default config cannot be deployed, the config is empty."""
    blocking_file = config_dir / "blocking_file"
    blocking_file.write_text("this is a file, not a directory")
    config = CubiToolsConfig(blocking_file / "ct-cfg.toml", LOGGER)
    assert config.get_plain_config() == {}
    assert config.get_git_preset_names() == ["ERROR_NO_PRESETS"]


def test_git_preset_names_of_default_config(default_config_file: pl.Path) -> None:
    """The preset names are read from the config in their original order."""
    config = CubiToolsConfig(default_config_file, LOGGER)
    assert config.get_git_preset_names() == DEFAULT_PRESET_NAMES


def test_git_preset_names_missing_section(config_dir: pl.Path) -> None:
    """A config without git presets yields an error placeholder."""
    config_file = write_toml(config_dir / "ct-cfg.toml", {"templates": {}})
    config = CubiToolsConfig(config_file, LOGGER)
    assert config.get_git_preset_names() == ["ERROR_NO_PRESETS"]


def test_set_git_config_without_values_keeps_state(
    default_config_file: pl.Path,
) -> None:
    """Calling set_git_config without arguments changes nothing."""
    config = CubiToolsConfig(default_config_file, LOGGER)
    config.set_git_config()
    assert config.git_remotes is None
    assert config.git_accounts is None
    assert config.git_presets is None


def test_set_logger(default_config_file: pl.Path) -> None:
    """The logger can be replaced after initialization."""
    config = CubiToolsConfig(default_config_file, LOGGER)
    new_logger = logging.getLogger("cubitools-testing-replacement")
    config.set_logger(new_logger)  # type: ignore[arg-type]
    assert config.logger is new_logger


@hyp.given(preset_names=PRESET_NAMES)
def test_git_preset_names_roundtrip(
    config_scratch_dir: pl.Path, preset_names: list[str]
) -> None:
    """Any list of preset names written to the config is read back unchanged."""
    content = {"git": {"preset": [{"name": name} for name in preset_names]}}
    config_file = write_toml(config_scratch_dir / "preset-names.toml", content)
    config = CubiToolsConfig(config_file, LOGGER)
    assert config.get_git_preset_names() == preset_names


@hyp.given(content=hyp_strat.dictionaries(TOML_KEYS, TOML_VALUES))
def test_config_content_roundtrip(
    config_scratch_dir: pl.Path, content: dict[str, bool | int | str]
) -> None:
    """Any TOML content is loaded unchanged, plus the package version entry."""
    config_file = write_toml(config_scratch_dir / "content.toml", content)
    config = load_plain_config(config_file)
    assert config.pop(CT_PACKAGE) == {"version": f"v{CT_VERSION}"}
    assert config == content
