"""CUBI-Tools subcommand to update git repositories with
current template metadata or workflow files.
"""

import argparse as argp

import tomlkit

import cubitools.commons.utils_cls.logging as ctlog
import cubitools.commons.utils_func.git_config as gitconfig
from cubitools.commons.config import CUBITOOLS_CONFIG as CT_CONFIG
from cubitools.commons.enums import TemplateRepo, Checksum
from cubitools.commons.utils_cls.io_path import IOPath
from cubitools.commons.utils_cls.git_repo import GitRepository
from cubitools.commons.utils_cls.filecollector import FileCollector
from cubitools.commons.utils_func.git_repo import (
    checkout_source_version,
    create_update_source,
)
from cubitools.commons.utils_func.checksums import add_checksums_to_files


LOGGER_NAME = __name__
LOGGER = ctlog.CubiToolsLogger(LOGGER_NAME)


def get_subcommand_parser(
    subparsers: "argp._SubParsersAction[argp.ArgumentParser]",
) -> tuple[str, str]:
    """Add the parser of the 'update' subcommand.

    Args:
        subparsers: the subparsers of the main CUBI-Tools parser

    Returns:
        tuple[str, str]: name and description of the subcommand
    """
    subcmd_name = "update"
    subcmd_desc = (
        "CUBI-Tools subcommand to update git repositories with "
        "current template metadata or workflow files."
    )

    parser = subparsers.add_parser(
        subcmd_name,
        description=subcmd_desc,
    )

    parser.add_argument(
        "--target",
        "-t",
        type=IOPath.input_dir,
        dest="target",
        required=True,
    )

    mutex = parser.add_mutually_exclusive_group(required=True)

    mutex.add_argument(
        "--metadata",
        "-m",
        action="store_true",
        default=False
    )

    mutex.add_argument(
        "--snakemake",
        "-s",
        action="store_true",
        default=False
    )

    parser.add_argument(
        "--branch-or-tag",
        "-b",
        type=str,
        default="main",
        dest="branch_or_tag",
        help=(
            "Branch or tag of the template repository to use as source "
            "for the update. Default: main (= branch)"
        ),
    )

    parser.add_argument(
        "--auto-safe-yes",
        "-a",
        action="store_true",
        default=False,
        dest="auto_safe_yes",
        help="Auto-accept 'yes' for safe/default updates."
    )

    parser.set_defaults(exec=exec_update_module)

    return subcmd_name, subcmd_desc


def check_update_rules(template, template_repo):
    """Check the pyproject.toml of the source/template
    repo for update rules, e.g., to exclude certain folders.
    """
    pyproject_file = template_repo.local_path / "pyproject.toml"
    LOGGER.debug(f"Reading potential update rules from: {pyproject_file}")
    toml = tomlkit.parse(pyproject_file.read_text()).unwrap()
    try:
        update_rules = toml["cubi"][template.name]["update"]
    except KeyError:
        update_rules = None
    return update_rules


def determine_update_operations(template_files, target_files, upd_rules, auto_yes):
    pass






def exec_update_module(args: argp.Namespace) -> int:
    """Execute the 'update' subcommand.

    Args:
        args: the parsed command line arguments

    Returns:
        int: exit code
    """
    LOGGER.set_debug_logging(args.debug)
    CT_CONFIG.set_logger(LOGGER)

    gitconfig.build_git_config()

    if args.metadata:
        template = TemplateRepo.metadata
    elif args.snakemake:
        template = TemplateRepo.snakemake
    else:
        raise RuntimeError

    template_repo = create_update_source(template, args.dry_run, LOGGER)
    checkout_source_version(template_repo, args.branch_or_tag, LOGGER)

    update_rules = check_update_rules(template, template_repo)
    if update_rules is None:
        LOGGER.debug("No update rules found in template pyproject.toml")
        # no rules means always ask for confirmation
        # no matter what the user wanted
        args.auto_safe_yes = False
        exclude_dir = [".git"]  # never-ever update the git folder
    else:
        exclude_dir = sorted(set(update_rules["exclude"] + [".git"]))
    LOGGER.debug(f"Skipping over sub-directories in template repo: {exclude_dir}")

    target_repo = GitRepository(args.target, None, False, None, LOGGER)

    fcollect = FileCollector(
        exclude_dir=exclude_dir, exclude_file=None,
        include_dir=None, include_file=None
    )
    template_files = fcollect.collect_files(template_repo.local_path)[0]
    add_checksums_to_files(template_files, [Checksum.sha1], 1, LOGGER)

    target_files = fcollect.collect_files(target_repo.local_path)[0]
    add_checksums_to_files(target_files, [Checksum.sha1], 1, LOGGER)

    return 0


if __name__ == "__main__":
    raise RuntimeError("Not executable as standalone script")
