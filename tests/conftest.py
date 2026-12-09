"""Shared test setup and fixtures.

For details about the conftest.py file, see the pytest documentation:
https://docs.pytest.org/en/stable/reference/fixtures.html#conftest-py-sharing-fixtures-across-multiple-files

Importing cubitools.commons.env or cubitools.commons.config builds the CUBI-Tools
environment and loads (or deploys) the CUBI-Tools config file as a side effect.
To never touch the files in the user's home directory, this module redirects the
XDG base directories to TEST_ROOT *before* any test module imports these modules,
and aborts the test run if the environment still points somewhere else.
"""

import collections.abc as colabc
import os
import pathlib as pl
import shutil
import sys
import tempfile

import pytest

TEST_ROOT = pl.Path("/tmp/cubi-tools-testing")

_XDG_DIRS = {
    "XDG_CONFIG_HOME": TEST_ROOT / "xdg" / "config",
    "XDG_STATE_HOME": TEST_ROOT / "xdg" / "state",
    "XDG_CACHE_HOME": TEST_ROOT / "xdg" / "cache",
}


def _redirect_cubitools_environment() -> None:
    """Point all CUBI-Tools environment locations to TEST_ROOT.

    Raises:
        RuntimeError: if the environment was built before the redirection,
            or if any location still points outside of TEST_ROOT
    """
    if "cubitools.commons.env" in sys.modules:
        raise RuntimeError(
            "cubitools.commons.env was imported before the test environment "
            "was set up; refusing to run tests against the user's environment."
        )
    if TEST_ROOT.exists():
        shutil.rmtree(TEST_ROOT)
    for env_key, env_dir in _XDG_DIRS.items():
        # the dirs must exist, otherwise the env builder uses the defaults in HOME
        env_dir.mkdir(parents=True)
        os.environ[env_key] = str(env_dir)
    # a custom env file could point anywhere, so it must not be used here
    os.environ.pop("CUBI_TOOLS_ENV", None)

    from cubitools.commons.env import CUBITOOLS_ENVIRONMENT as CT_ENV

    env_paths = [
        CT_ENV.config_dir,
        CT_ENV.state_dir,
        CT_ENV.cache_dir,
        CT_ENV.cfg_file,
        CT_ENV.env_file,
        CT_ENV.log_file,
    ]
    for env_path in env_paths:
        if not env_path.is_relative_to(TEST_ROOT):
            raise RuntimeError(
                f"CUBI-Tools environment path outside of {TEST_ROOT}: {env_path}"
            )
    return None


_redirect_cubitools_environment()


def pytest_unconfigure(config: pytest.Config) -> None:
    """Remove all files written during the test run."""
    shutil.rmtree(TEST_ROOT, ignore_errors=True)
    return None


@pytest.fixture(scope="session")
def test_root() -> pl.Path:
    """Root directory for all files written during the test run.

    Returns:
        pl.Path: the test root directory
    """
    return TEST_ROOT


@pytest.fixture(scope="session")
def config_scratch_dir() -> pl.Path:
    """Session-wide directory for config files written by Hypothesis tests.

    Hypothesis does not reset function-scoped fixtures between the generated
    examples of one test, hence tests using @hyp.given write their files here.

    Returns:
        pl.Path: the scratch directory
    """
    scratch_dir = TEST_ROOT / "scratch"
    scratch_dir.mkdir(parents=True, exist_ok=True)
    return scratch_dir


@pytest.fixture
def config_dir() -> colabc.Iterator[pl.Path]:
    """Fresh and empty directory under TEST_ROOT for a single test.

    Yields:
        pl.Path: the empty directory; removed after the test
    """
    base_dir = TEST_ROOT / "configs"
    base_dir.mkdir(parents=True, exist_ok=True)
    test_dir = pl.Path(tempfile.mkdtemp(dir=base_dir))
    yield test_dir
    shutil.rmtree(test_dir, ignore_errors=True)


@pytest.fixture
def default_config_file(config_dir: pl.Path) -> pl.Path:
    """Write the default CUBI-Tools config file shipped with the package.

    Args:
        config_dir: fresh directory under TEST_ROOT

    Returns:
        pl.Path: path to the copy of the default config file
    """
    from cubitools.commons.constants import CUBITOOLS_CONSTANTS as CT_CONST
    from cubitools.commons.utils_func.payloads import get_payload_config_path

    config_file = config_dir / CT_CONST.cfg_file_name
    shutil.copy(get_payload_config_path(), config_file)
    return config_file
