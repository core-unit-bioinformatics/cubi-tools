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
    normalized and all branches and tags are fetched from its remotes.
    Use checkout_source_version to set the clone to a branch or tag.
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
    templates_dir = CT_ENV.cache_dir.joinpath(TEMPLATES_SUBDIR)
    clone_path = templates_dir.joinpath(git_template.repo_name)

    if clone_path.joinpath(".git").is_dir():
        logger.debug(f"Updating local clone of {template.name} template: {clone_path}")
        repo = GitRepository(clone_path, git_template.preset, dry_run, logger=logger)
        repo.norm_repo()
        # fetch instead of pull: the clone may be set to a tag (detached HEAD),
        # in which case 'git pull' fails; see checkout_source_version
        repo.git_exec.run(["fetch", "--all", "--tags"])
    else:
        logger.debug(f"Cloning {template.name} template to {clone_path}")
        if not dry_run:
            templates_dir.mkdir(parents=True, exist_ok=True)
        repo = GitRepository(
            git_template.remote_url,
            git_template.preset,
            dry_run,
            local_path=templates_dir,
            logger=logger,
        )
        # the clone is up to date, no pull or fetch needed
        repo.clone_repo()
    return repo


def checkout_source_version(
    template_repo: GitRepository,
    branch_or_tag: str = "main",
    logger: CubiToolsLogger | MockLogger = MOCK_LOGGER,
) -> None:
    """Set the local clone of a template repository to a branch or tag.

    A branch takes precedence over a tag of the same name. A branch is
    fast-forwarded to its state on the primary remote of the git preset
    as of the last fetch (see create_update_source). A tag is checked out
    as detached HEAD.

    Args:
        template_repo: local clone of the template repository,
            as returned by create_update_source
        branch_or_tag: name of the branch or tag to check out
        logger: logger for status messages

    Raises:
        ValueError: if neither a branch nor a tag of that name exists
    """
    git_exec = template_repo.git_exec
    if not template_repo.is_git_repo:
        # dry run of a new clone: there are no branches or tags to inspect
        assert git_exec.dry_run, f"Not a git repository: {template_repo.local_path}"
        git_exec.run(["switch", branch_or_tag])
        return None

    prio_remote, _ = template_repo.git_preset.get_primary_remote()
    remote_ref = f"{prio_remote.name}/{branch_or_tag}"
    local_branch = f"refs/heads/{branch_or_tag}"
    remote_branch = f"refs/remotes/{remote_ref}"
    tag = f"refs/tags/{branch_or_tag}"
    # this only reads, hence 'force_exec'
    out, _ = git_exec.run(
        ["for-each-ref", "--format=%(refname)", local_branch, remote_branch, tag],
        force_exec=True,
    )
    existing_refs = set(out.split())

    if local_branch in existing_refs or remote_branch in existing_refs:
        logger.debug(f"Checking out branch {branch_or_tag}: {template_repo.local_path}")
        # if only the remote branch exists, this creates a local branch
        # tracking the primary remote (git config checkout.defaultRemote)
        git_exec.run(["switch", branch_or_tag])
        if remote_branch in existing_refs:
            # explicit remote branch: works even if the upstream is not set
            git_exec.run(["merge", "--ff-only", remote_ref])
    elif tag in existing_refs:
        logger.debug(f"Checking out tag {branch_or_tag}: {template_repo.local_path}")
        git_exec.run(["switch", "--detach", tag])
    else:
        err_msg = (
            f"No branch or tag '{branch_or_tag}' in repository: "
            f"{template_repo.local_path}"
        )
        logger.error(err_msg)
        raise ValueError(err_msg)
    return None
