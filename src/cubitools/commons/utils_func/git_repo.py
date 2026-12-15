"""Functions to manage local clones of git repositories.

This covers the template repositories for the metadata files and the
workflows that serve as source for the update operations.
The template repositories are configured in the CUBI-Tools config file
(section 'templates'), and their local clones live in the CUBI-Tools
cache folder. Only team developers update the template repositories,
hence the local clones are set up with the git preset of the template.
"""

from cubitools.commons.config import CUBITOOLS_CONFIG as CT_CONFIG
from cubitools.commons.enums import TemplateRepo
from cubitools.commons.env import CUBITOOLS_ENVIRONMENT as CT_ENV
from cubitools.commons.utils_cls.git_repo import GitRepository
from cubitools.commons.utils_cls.logging import MOCK_LOGGER, CubiToolsLogger, MockLogger

TEMPLATES_SUBDIR = "templates"


def create_update_source(
    template: TemplateRepo,
    dry_run: bool = False,
    logger: CubiToolsLogger | MockLogger = MOCK_LOGGER,
) -> GitRepository:
    """Create or update the local clone of a template repository.

    The local clone lives in the 'templates' subfolder of the CUBI-Tools
    cache folder. If the clone does not exist yet, the template repository
    is cloned via SSH from the primary remote of the template's git preset
    and normalized with that preset. Otherwise, the existing clone is
    normalized and updated from the primary remote.
    Requires that the git config was built (see build_git_config).

    Args:
        template: the template repository to clone or update
        dry_run: only report the git commands instead of running them
        logger: logger for status messages

    Raises:
        ValueError: if the template repository is not configured

    Returns:
        GitRepository: the local clone of the template repository
    """
    assert CT_CONFIG.templates is not None, "Git config must be built first"
    try:
        git_template = CT_CONFIG.templates[template.name]
    except KeyError as err:
        err_msg = f"No template repository configured for: {template.name}"
        logger.error(err_msg)
        raise ValueError(err_msg) from err
    preset = git_template.preset
    templates_dir = CT_ENV.cache_dir.joinpath(TEMPLATES_SUBDIR)
    clone_path = templates_dir.joinpath(git_template.repo_name)

    if clone_path.joinpath(".git").is_dir():
        logger.debug(f"Updating local clone of {template.name} template: {clone_path}")
        repo = GitRepository(clone_path, preset, dry_run, logger=logger)
        repo.norm_repo()
        # normalizing replaces the 'origin' remote of the clone and thereby
        # removes the upstream of the current branch; hence, a plain
        # 'git pull' would fail, and the remote must be stated explicitly
        # TODO --- fix this problem
        primary_remote, _ = preset.get_primary_remote()
        branch, _ = repo.git_exec.run(["branch", "--show-current"], force_exec=True)
        repo.git_exec.run(["pull", primary_remote.name, branch.strip()])
    else:
        remote_url = git_template.remote_url
        logger.debug(f"Cloning {template.name} template {remote_url} to {clone_path}")
        if not dry_run:
            templates_dir.mkdir(parents=True, exist_ok=True)
        repo = GitRepository(
            remote_url, preset, dry_run, local_path=templates_dir, logger=logger
        )
        repo.clone_repo()
    return repo
