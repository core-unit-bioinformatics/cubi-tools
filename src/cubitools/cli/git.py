import argparse as argp
import collections as col
import pathlib as pl
import subprocess as sp
import sys

import cubitools.commons.utils_cls.logging as ctlog
import cubitools.commons.utils_func.git_config as gitconfig
from cubitools.commons.config import CUBITOOLS_CONFIG as CT_CONFIG
from cubitools.commons.env import CUBITOOLS_ENVIRONMENT as CT_ENV
from cubitools.commons.utils_cls.git_repo import GitRepository
from cubitools.commons.utils_cls.io_path import IOPath

LOGGER_NAME = __name__
LOGGER = ctlog.CubiToolsLogger(LOGGER_NAME)


def get_subcommand_parser(
    subparsers: "argp._SubParsersAction[argp.ArgumentParser]",
) -> tuple[str, str]:
    subcmd_name = "git"
    subcmd_desc = (
        "CUBI-Tools subcommand to initialize, clone or "
        "normalize git repositories following CUBI standards."
    )

    parser = subparsers.add_parser(
        subcmd_name,
        description=subcmd_desc,
    )

    mutex = parser.add_mutually_exclusive_group(required=False)

    mutex.add_argument(
        "--init",
        "-i",
        type=IOPath.output_dir,
        default=None,
        dest="init",
        help=(
            "Path to the new repository to initialize. "
            "Example: "
            "cubitools git --init PATH-TO-NEW-REPO [must not exist] --git-preset PRESET"
        ),
    )

    mutex.add_argument(
        "--norm",
        "-n",
        type=IOPath.input_dir,
        default=None,
        dest="norm",
        help=(
            "Normalize git remotes and user for existing repositories. "
            "Example: "
            "cubitools git --norm PATH-TO-EXISTING-REPO --git-preset PRESET"
        ),
    )

    mutex.add_argument(
        "--clone",
        "-c",
        type=str,
        default=None,
        dest="clone",
        help=(
            "Full (remote) git path to clone in the form of: git@<remote>:<user-or-org>/<repo>.git "
            "Example: auto_git.py --clone git@github.com:core-unit-bioinformatics/cubi-tools.git"
        ),
    )

    parser.add_argument(
        "--git-preset",
        "-gp",
        type=str,
        choices=CT_CONFIG.get_git_preset_names(),
        dest="git_preset",
        help=(
            "Preset for git operations that set or change git remotes. "
            "Git presets can be configured in the CUBI-Tools configuration "
            f"file: {CT_ENV.cfg_file}"
        ),
        required=True,
    )

    parser.add_argument(
        "--only-user-cfg",
        "-u",
        action="store_true",
        default=False,
        dest="only_user_cfg",
        help=(
            "For the '--norm' operation, only set the user config "
            "(name and email) according to the preset but do not "
            "change the remotes. Is ignored for all other operations. "
            "Default: False"
        ),
    )

    parser.add_argument(
        "--no-usage-hints",
        "-noh",
        action="store_true",
        default=False,
        dest="no_usage_hints",
        help="If set, do not print usage hints to stdout at the end.",
    )

    parser.set_defaults(exec=exec_git_module)

    return subcmd_name, subcmd_desc


def exec_git_module(args: argp.Namespace) -> int:
    LOGGER.set_debug_logging(args.debug)
    CT_CONFIG.set_logger(LOGGER)

    gitconfig.build_git_config()

    if args.init is not None:
        repo = GitRepository(
            args.init,
            CT_CONFIG.git_presets[args.git_preset],  # type: ignore
            args.dry_run,
            logger=LOGGER,
        )
        repo.init_repo()
    elif args.norm is not None and args.only_user_cfg:
        repo = GitRepository(
            args.norm,
            CT_CONFIG.git_presets[args.git_preset],  # type: ignore
            args.dry_run,
            logger=LOGGER,
        )
        repo.set_user()
    elif args.norm is not None:
        repo = GitRepository(
            args.norm,
            CT_CONFIG.git_presets[args.git_preset],  # type: ignore
            args.dry_run,
            logger=LOGGER,
        )
        repo.norm_repo()
    elif args.clone is not None:
        repo = GitRepository(
            args.clone,
            CT_CONFIG.git_presets[args.git_preset],  # type: ignore
            args.dry_run,
            logger=LOGGER,
        )
        repo.clone_repo()
    else:
        raise ValueError("No action specified")

    if not args.no_usage_hints:
        hints = (
            "\n\n=====\n"
            "Usage hints:\n"
            "(1) If you just configured a new repo involving the GitHub remote,\n"
            "do not forget to create an empty repo with the same name on github.com\n"
            "to be able to push the new repo to the remote.\n"
            "(2) If you just configured a new repo or created a new branch w/o\n"
            "counterpart in the remote(s), remeber to 'push' with the option\n"
            "'-u/--set-upstream' for every new (!) branch:\n"
            "'git push -u REMOTE-NAME BRANCH-NAME'\n"
            "For example:\n"
            "git push -u all main\n"
            "git push -u github dev\n"
            "=====\n\n"
        )
        LOGGER.debug("Dumping usage hints to stdout...")
        sys.stdout.write(hints)

    return 0


if __name__ == "__main__":
    raise RuntimeError("Not executable as standalone script")
