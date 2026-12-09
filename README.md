# CUBI tools

This repository is a collection of helper tools and useful scipts for internal and
external use. The CUBI Tools are implemented with minimal dependencies outside of the
Python standard library (Python v3.13). Currently, the only non-standard packages are
`toml` (transitional/deprecated), `tomlkit` and `semver`, which must be available
to execute any CUBI tool.

# Installation

The CUBI Tools do not work as standalone Python scripts. Please follow the below
instructions to install the CUBI Tools inside a dedicated Conda environment.

## For (CUBI) developers

0. Clone the repository and change into the repository root directory.
1. Create the Conda environment specified in `envs/conda/cubi-tools-dev.yaml`:
    - `conda env create -f envs/conda/cubi-tools-dev.yaml`
2. Activate the environment:
    - `conda activate cubi-tools-dev`
3. Install the CUBI tools:
    - `pip install --editable .`


## For users

0. Clone the repository and change into the repository root directory.
1. Create the Conda environment specified in `envs/conda/cubi-tools.yaml`:
    - `conda env create -f envs/conda/cubi-tools.yaml`
2. Activate the environment:
    - `conda activate cubi-tools`
3. Install the CUBI tools:
    - `pip install .`


## Alternative: build the container

```bash
# check out repository as above
# the current container build is limited to the
# latest release from the "dev" branch
$ apptainer build cubitools.sif container/cubitools.def

# run as follows:
$ apptainer run cubitools.sif --help
$ ./cubitools arch --help  # arch subcommand
$ ./cubitools.sif --help
$ apptainer exec cubitools.sif cubitools --help
```

# CLI tools available after installation

For details, please refer to the command line help of each tool (`--help`).

- `cubitools arch`: create tar archives for cold data, with optional size limiting and file manifest creation -> [cubitools arch docs](docs/tools/arch.md)
- `cubitools git`: automate initializing, cloning and normalizing git repositories -> [cubitools git docs](docs/tools/git.md)
- `ct-upd-md`: creates or updates metadata files in a CUBI repository -> [ct-upd-md docs](docs/tools/update_metadata.md)
- `ct-upd-wf`: creates or updates the CUBI (Snakemake) workflow template in a CUBI repository -> [ct-upd-wf docs](docs/tools/update_workflow.md)
- `ct-hpc`: collect infos about the cluster/machine configuration (ONLY WORKS WITH PBS Pro) -> [ct-hpc docs](docs/tools/cluster_info.md)

# Usage examples

## Initializing a new Snakemake workflow repository

This example specifies the metadata and workflow template versions
explicitly (latest versions at the time of writing).

```
$ cubitools git --init workflow-smk-foobar --init-preset qb-all
$ ct-upd-md --target-dir workflow-smk-foobar/ --git-branch v1.8.0
$ ct-upd-wf --workflow-target workflow-smk-foobar/ --branch v1.6.0
```

# Developer info for the CUBI Tools package

All tool configurations for code formatting, linting, type checking
and so on are part of the `pyproject.toml`. Apply the following process
when adding changing or adding code:

## Formatting Python code with Ruff

Ruff is part of the `cubi-tools-dev` environment and reads its settings from the
`[tool.ruff]` sections in `pyproject.toml`. Run the following commands from the
repository root directory:

1. Sort the imports (`ruff format` does not sort imports):
    - `ruff check --select I --fix src/ tests/`
2. Format the source code:
    - `ruff format src/ tests/`
3. Optional: check whether all files are formatted without changing them:
    - `ruff format --check src/ tests/`

## Linting Python code with Ruff and Pylint

Ruff and Pylint are part of the `cubi-tools-dev` environment and read their settings
from the `[tool.ruff.lint]` and `[tool.pylint.*]` sections in `pyproject.toml`.
Ruff performs the regular linting; Pylint is limited to the two checks that Ruff does
not cover: duplicate code and circular imports. Run the following commands from the
repository root directory:

1. Lint the source code with Ruff:
    - `ruff check src/ tests/`
2. Optional: let Ruff fix the findings that can be fixed automatically
(findings of the `B` rules always need to be fixed manually):
    - `ruff check --fix src/ tests/`
3. Check for duplicate code and circular imports with Pylint. Pylint must
analyze the whole package in one run to detect these, so do not run it on
single files:
    - `pylint src/cubitools/`

## Type checking Python code with mypy

Mypy is part of the `cubi-tools-dev` environment and reads its settings from the
`[tool.mypy]` section in `pyproject.toml`. The configuration already specifies which
files to check (`src/cubitools` and `tests`) and excludes the scripts that are not (yet)
maintained as part of the package (`cluster_info.py`, `update_metadata.py` and
`update_workflow.py`). Run the following commands from the repository root directory:

1. Type check the source code (without arguments, mypy uses the files
listed in `pyproject.toml`):
    - `mypy`
2. Optional: type check only a single file, e.g., while working on it:
    - `mypy src/cubitools/cli/arch.py`

## Testing Python code with pytest and Hypothesis

Pytest and Hypothesis are part of the `cubi-tools-dev` environment; pytest reads its
settings from the `[tool.pytest.ini_options]` section in `pyproject.toml`. The tests
are located in the `tests/` directory, which mirrors the structure of the package
in `src/cubitools/` (e.g., the tests for `src/cubitools/commons/utils_cls/filesize.py`
are in `tests/commons/utils_cls/test_filesize.py`). Hypothesis is used for
property-based tests, i.e., tests that check a property of a function for many
automatically generated inputs. Tests that need the CUBI-Tools config never use the
config in your home directory: `tests/conftest.py` redirects all CUBI-Tools
directories to `/tmp/cubi-tools-testing`, writes test config files there and
deletes the directory after the test run. The tests run against the installed
package, so install it in editable mode first. Run the following commands from the repository
root directory:

1. Install the package in editable mode (only required once):
    - `pip install --no-deps -e .`
2. Run all tests:
    - `pytest`
3. Optional: run only the tests of a single file, e.g., while working on it:
    - `pytest tests/commons/utils_cls/test_filesize.py`


# Citation

If not indicated otherwise above, please follow [these instructions](CITATION.md) to cite this repository in your own work.
