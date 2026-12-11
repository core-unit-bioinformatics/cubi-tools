"""Functions to manage local clones of git repositories.

This covers the template repositories for the metadata files and the
Snakemake workflows that serve as source for the update operations.
The template repositories are configured in the CUBI-Tools config file
(section 'templates'), and their local clones live in the CUBI-Tools
cache folder. Only team developers update the template repositories,
hence the local clones are set up with a git preset from the config.
"""

from cubitools.commons.config import CUBITOOLS_CONFIG as CT_CONFIG
from cubitools.commons.enums import TemplateData
from cubitools.commons.env import CUBITOOLS_ENVIRONMENT as CT_ENV
from cubitools.commons.utils_cls.git_config import GitConfigPreset
from cubitools.commons.utils_cls.git_repo import GitRepository
from cubitools.commons.utils_cls.logging import MOCK_LOGGER, CubiToolsLogger, MockLogger

TEMPLATES_SUBDIR = "templates"


def create_update_source(
    template: TemplateData,
    dry_run: bool = False,
    logger: CubiToolsLogger | MockLogger = MOCK_LOGGER,
) -> GitRepository:
    """Create or update the local clone of a template repository.

    The local clone lives in the 'templates' subfolder of the CUBI-Tools
    cache folder. If the clone does not exist yet, the template repository
    is cloned via SSH and normalized with the git preset that matches the
    template's remote and remote user in the config. Otherwise, the existing
    clone is normalized and updated from the remote of that git preset.
    Requires that the git config was built (see build_git_config).

    Args:
        template: the template repository to clone or update
        dry_run: only report the git commands instead of running them
        logger: logger for status messages

    Returns:
        GitRepository: the local clone of the template repository
    """
    templates = CT_CONFIG.get_plain_config()["templates"]
    if template == TemplateData.metadata:
        template_spec = templates["metadata"]
    else:
        workflows = {wf["name"]: wf for wf in templates["workflow"]}
        template_spec = workflows[template.name]
    preset = _get_template_preset(template_spec["remote"], template_spec["remote_user"])
    remote = preset.remotes[0]
    templates_dir = CT_ENV.cache_dir.joinpath(TEMPLATES_SUBDIR)
    clone_path = templates_dir.joinpath(template_spec["repo"])

    if clone_path.joinpath(".git").is_dir():
        logger.debug(f"Updating local clone of {template.name} template: {clone_path}")
        repo = GitRepository(clone_path, preset, dry_run, logger=logger)
        repo.norm_repo()
        # normalizing replaces the 'origin' remote of the clone and thereby
        # removes the upstream of the current branch; hence, a plain
        # 'git pull' would fail, and the remote must be stated explicitly
        branch, _ = repo.git_exec.run(["branch", "--show-current"], force_exec=True)
        repo.git_exec.run(["pull", remote.name, branch.strip()])
    else:
        handle = preset.remote_handles[0].handle
        remote_url = f"git@{remote.server}:{handle}/{template_spec['repo']}.git"
        logger.debug(f"Cloning {template.name} template {remote_url} to {clone_path}")
        if not dry_run:
            templates_dir.mkdir(parents=True, exist_ok=True)
        repo = GitRepository(
            remote_url, preset, dry_run, local_path=templates_dir, logger=logger
        )
        repo.clone_repo()
    return repo


def _get_template_preset(remote_name: str, remote_user: str) -> GitConfigPreset:
    """Get the git preset with the template's remote as its only remote.

    Args:
        remote_name: name of the git remote hosting the template repository
        remote_user: handle of the account owning the template repository

    Raises:
        ValueError: if no matching git preset exists or if the
            local user of the git preset is not configured

    Returns:
        GitConfigPreset: the first matching git preset
    """
    assert CT_CONFIG.git_presets is not None, "Git config must be built first"
    for preset in CT_CONFIG.git_presets.values():
        remotes = [remote.name for remote in preset.remotes]
        handles = [account.handle for account in preset.remote_handles]
        if remotes == [remote_name] and handles == [remote_user]:
            break
    else:
        err_msg = (
            "No git preset configured with the single remote "
            f"{remote_name} and remote handle {remote_user}"
        )
        raise ValueError(err_msg)
    if "UNSET" in (preset.local_user.name, preset.local_user.email):
        err_msg = (
            f"Local user of git preset {preset.name} is not configured; "
            "please set name and email of the git user in the config file: "
            f"{CT_CONFIG.config_file}"
        )
        raise ValueError(err_msg)
    return preset
