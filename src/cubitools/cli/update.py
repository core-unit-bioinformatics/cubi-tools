import argparse as argp


import cubitools.commons.utils_cls.logging as ctlog
import cubitools.commons.utils_func.git_config as gitconfig
from cubitools.commons.config import CUBITOOLS_CONFIG as CT_CONFIG
from cubitools.commons.env import CUBITOOLS_ENVIRONMENT as CT_ENV
from cubitools.commons.utils_cls.git_repo import GitRepository
from cubitools.commons.enums import TemplateRepo


LOGGER_NAME = __name__
LOGGER = ctlog.CubiToolsLogger(LOGGER_NAME)


def get_subcommand_parser(
    subparsers: "argp._SubParsersAction[argp.ArgumentParser]",
) -> tuple[str, str]:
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
            "--git-preset",
            "-gp",
            type=str,
            choices=CT_CONFIG.get_git_preset_names(),
            dest="git_preset",
            default="qb-all",
            help=(
                "Preset for git operations that set or change git remotes. "
                "Git presets can be configured in the CUBI-Tools configuration "
                f"file: {CT_ENV.cfg_file}"
            ),
            required=True,
        )

    return subcmd_name, subcmd_desc


def exec_update_module(args: argp.Namespace) -> int:

    LOGGER.set_debug_logging(args.debug)
    CT_CONFIG.set_logger(LOGGER)

    gitconfig.build_git_config()

    try:
        templ_data = TemplateRepo[args.template]
    except KeyError:
        templ_data = args.template
    if templ_data == TemplateRepo.metadata:
        template_spec = CT_CONFIG["templates"][TemplateRepo.metadata.name]
    elif templ_data == TemplateRepo.snakemake:
        template_spec = None
    else:
        raise NotImplementedError("'all' option not yet implemented")

    return 0



if __name__ == "__main__":
    raise RuntimeError("Not executable as standalone script")
