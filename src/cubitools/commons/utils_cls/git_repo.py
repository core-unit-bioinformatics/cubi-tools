import pathlib as pl
import urllib.parse as urlp

from cubitools.commons.config import CUBITOOLS_CONFIG as CT_CONFIG
from cubitools.commons.constants import CUBITOOLS_CONSTANTS as CT_CONST
from cubitools.commons.enums import GitAuth
from cubitools.commons.utils_cls.git_config import (
    GitConfigAccountOrg,
    GitConfigAccountUser,
    GitConfigPreset,
    GitConfigRemote,
)
from cubitools.commons.utils_cls.logging import MOCK_LOGGER, CubiToolsLogger, MockLogger
from cubitools.commons.utils_cls.syscall import SysCallInterface


class GitRepository:
    def __init__(
        self,
        repo_uri: pl.Path | str,
        git_preset: GitConfigPreset | None,
        dry_run: bool,
        local_path: pl.Path | str | None = None,
        logger: CubiToolsLogger | MockLogger = MOCK_LOGGER,
    ) -> None:
        self.logger = logger

        if isinstance(repo_uri, str):
            if git_preset is None:
                raise ValueError("Cannot clone git w/o valid git preset")
            # this is the 'clone' operation, which means
            # repo_uri is the remote URL
            server, _, namespaces, repo_name = self._parse_git_remote_url(repo_uri)
            if local_path is not None:
                self.local_path = pl.Path(local_path).resolve().joinpath(repo_name)
            else:
                self.local_path = pl.Path.cwd().joinpath(repo_name)
            self.repo_name = repo_name
            # namespace = just exist on GitLab,
            # see _parse_git_remote_url
            self.server_namespaces: dict[str | None, list[str]] | None = {
                server: namespaces
            }
            self.remote_source: str | None = repo_uri
        elif isinstance(repo_uri, pl.Path):
            self.local_path = repo_uri.resolve()
            self.repo_name = self.local_path.name
            self.server_namespaces = None
            self.remote_source = None
        else:
            raise TypeError(
                f"Unexpected type for local_repo_path: {type(repo_uri)} / {repo_uri}"
            )
        if self.local_path.is_dir():
            wd = self.local_path
            self.is_git_repo = wd.joinpath(".git").is_dir()
        elif local_path is None:
            wd = pl.Path.cwd()
            self.is_git_repo = False
        else:
            wd = pl.Path(local_path).resolve()
            self.is_git_repo = False

        self.git_exec = SysCallInterface(
            working_dir=wd, executable="git", dry_run=dry_run, logger=logger
        )
        _major, _minor, _patch = self.git_exec.exec_version.split(".")
        if int(_major) < 2 and int(_minor) < 24:
            err_msg = (
                f"Git version {self.git_exec.exec_version} is too old for "
                "cubitools - please upgrade to git v2.24 or higher"
            )
            self.logger.error(err_msg)
            raise RuntimeError(err_msg)

        # for a local repo, it can be acceptable to init w/o
        # preset as long as the preset has been stored in the
        # git config
        if git_preset is None:
            git_preset = self.get_recorded_preset()

        self.git_preset = git_preset
        self.user_name = git_preset.local_user.name
        self.user_email = git_preset.local_user.email
        if self.is_git_repo:
            try:
                self.active_remotes: dict[str, str] | None
                self.active_remotes, self.server_namespaces = self._parse_remotes()
            except Exception:
                # this should be more specific - subprocess.CalledProcessError
                self.active_remotes = None
                self.server_namespaces = None
        else:
            self.active_remotes = None
            self.server_namespaces = None
        return None

    def _parse_git_remote_url(
        self, remote_url: str
    ) -> tuple[str | None, str, list[str], str]:
        """_parse_git_remote_url _summary_

        Args:
            remote_url (_type_): _description_
        """
        if remote_url.startswith("git@"):
            # ssh url
            auth_type = GitAuth.ssh
            # mock the url to correct form
            parse_this = remote_url.replace(":", "/").replace("git@", "https://")
            parsed = urlp.urlparse(parse_this)
        else:
            # assume https url
            auth_type = GitAuth.https
            parsed = urlp.urlparse(remote_url)
            if parsed.scheme != GitAuth.https.name:
                raise ValueError(
                    f"Unexpected URL scheme in git remote URL: {remote_url}"
                )

        server = parsed.hostname
        handle = parsed.path.strip("/").split("/")[0]
        if not parsed.path.endswith(".git"):
            raise ValueError(f"Remote URL is not a git repo: {remote_url}")
        repo_name = parsed.path.split("/")[-1].rsplit(".", 1)[0]

        # this is a fix just for GitLab, which supports 'groups' or
        # simply 'namespaces' to further group repositories. A repo URL
        # from GitLab can thus contain an arbitrary number of path
        # components that we need to keep here in order to form
        # a valid URL later.
        namespaces = parsed.path.strip("/").split("/")[1:-1]

        if auth_type == GitAuth.https:
            self.logger.warning(
                "Remote URL uses HTTPS authentication, "
                f"which is discouraged for development work: {remote_url}"
            )

        return server, handle, namespaces, repo_name

    def _build_git_remote_url(
        self,
        remote: GitConfigRemote,
        account: GitConfigAccountUser | GitConfigAccountOrg,
    ) -> str:
        """Build the SSH URL of this repository on a remote.

        Args:
            remote: the git remote (server)
            account: the account (user or organization) owning the repo

        Returns:
            str: the SSH URL, including the GitLab groups known for the server
        """
        namespaces = (self.server_namespaces or {}).get(remote.server)
        remote_url = remote.build_ssh_url(account.handle, self.repo_name, namespaces)
        return remote_url

    def _set_user_config(self) -> None:
        """Set the git user name and email from the
        git preset in the local repository config.

        Asserts that git config is actually executed in the
        expected (git) repository path.
        """
        self.logger.debug(f"Setting git user config: {self.local_path}")
        if not self.git_exec.dry_run:
            assert self.git_exec.wd == self.local_path, (
                f"{self.git_exec.wd} != {self.local_path}"
            )
            assert self.local_path.joinpath(".git").is_dir()
        # NB: the following call to git config does not need the values
        # for name and email to be quoted ("...") because the call is
        # not executed with shell=True in the SysCallInterface class.
        self.git_exec.run(["config", "user.name", self.user_name])
        self.git_exec.run(["config", "user.email", self.user_email])
        self.logger.debug("Setting git user config - done")
        return None

    def _set_preset_config(self) -> None:
        """Record the name of the git preset in the local repository config.

        The preset name is stored under a custom key (see CubiToolsConstants:
        ct_git_cfg_section and ct_git_cfg_preset), which allows to identify
        the preset that was used to initialize or normalize the repository.
        """
        preset_key = f"{CT_CONST.ct_git_cfg_section}.{CT_CONST.ct_git_cfg_preset}"
        self.logger.debug(
            f"Recording git preset '{self.git_preset.name}' in repo config: "
            f"{self.local_path}"
        )
        self.git_exec.run(["config", preset_key, self.git_preset.name])
        return None

    def get_recorded_preset(self) -> GitConfigPreset:
        """Get the git preset recorded in the local repository config.

        The preset name is read from the local repository config (see
        _set_preset_config) and looked up in the git presets of the
        CUBI-Tools config. Requires that the git config was built
        (see utils_func.git_config.build_git_config).

        Raises:
            RuntimeError: if the path is not a git repository
            ValueError: if no preset is recorded in the repository,
                or if the recorded preset is not part of the CUBI-Tools config

        Returns:
            GitConfigPreset: the git preset recorded in the repository
        """
        if not self.is_git_repo:
            err_msg = (
                "Cannot read git preset in path because it is not a "
                f"git repository: {self.local_path}"
            )
            self.logger.error(err_msg)
            raise RuntimeError(err_msg)
        assert CT_CONFIG.git_presets is not None, "Git config must be built first"

        preset_key = f"{CT_CONST.ct_git_cfg_section}.{CT_CONST.ct_git_cfg_preset}"
        # '--default' avoids exit code 1 if the key is not set;
        # this only reads, hence 'force_exec'
        out, _ = self.git_exec.run(
            ["config", "--local", "--default", "", "--get", preset_key],
            force_exec=True,
        )
        preset_name = out.strip()
        norm_advice = (
            "You are advised to normalize the repository with one of the "
            "git presets of your CUBI-Tools config, e.g.: "
            f"cubitools git --norm {self.local_path} --git-preset PRESET"
        )
        if not preset_name:
            err_msg = f"No git preset recorded in repository: {self.local_path}"
        elif preset_name not in CT_CONFIG.git_presets:
            err_msg = (
                f"The git preset '{preset_name}' recorded in repository "
                f"{self.local_path} is not part of your CUBI-Tools config "
                f"(known presets: {CT_CONFIG.get_git_preset_names()})"
            )
        else:
            return CT_CONFIG.git_presets[preset_name]
        err_msg += f"\n{norm_advice}"
        self.logger.error(err_msg)
        raise ValueError(err_msg)

    def _remove_remote(self, remote_name: str) -> None:
        """_remove_remote _summary_

        Args:
            remote_name (_type_): _description_
        """
        self.logger.debug(f"Removing remote '{remote_name}' from repo {self.repo_name}")
        self.git_exec.run(["remote", "remove", remote_name])
        return None

    def _rename_remote(self, old_name: str, new_name: str) -> None:
        """Rename a remote of the repository.

        Contrary to removing and re-adding a remote, renaming keeps
        the upstream (tracking) configuration of the local branches.

        Args:
            old_name: current name of the remote
            new_name: new name of the remote; must not exist yet
        """
        self.logger.debug(
            f"Renaming remote '{old_name}' to '{new_name}' in repo {self.repo_name}"
        )
        self.git_exec.run(["remote", "rename", old_name, new_name])
        return None

    def _seturl_remote(self, remote_name: str, remote_url: str) -> None:
        """Change the URL of a remote of the repository.

        Contrary to removing and re-adding a remote, changing the URL
        keeps the upstream (tracking) configuration of the local branches.

        Args:
            remote_name: name of the remote
            remote_url: new URL of the remote
        """
        self.logger.debug(
            f"Setting URL of remote '{remote_name}' to {remote_url} "
            f"in repo {self.repo_name}"
        )
        self.git_exec.run(["remote", "set-url", remote_name, remote_url])
        return None

    def _parse_remotes(self) -> tuple[dict[str, str], dict[str | None, list[str]]]:
        """_parse_remotes"""
        # this only reads, hence 'force_exec'
        out, _ = self.git_exec.run(["remote", "-v"], force_exec=True)
        active_remotes = dict()
        server_namespaces = dict()
        for line in out.split("\n"):
            if not line.strip():
                continue
            content = [char for char in line.strip().split() if char != ""]
            assert len(content) == 3, content
            remote_name, remote_url, _ = content
            try:
                server, _, namespaces, _ = self._parse_git_remote_url(remote_url)
                if namespaces:
                    server_namespaces[server] = namespaces
            except ValueError:
                # hard call here but during object creation, the remotes
                # may be unset if we are initiliazing a new repo.
                # Hence, be silent about this if no logger is configured
                # (the default MockLogger discards the warning).
                self.logger.warning(
                    f"Parsing error for remote URL: {remote_url} --- ignoring..."
                )
            active_remotes[remote_name] = remote_url
        return active_remotes, server_namespaces

    def _set_remotes(self) -> None:
        """Set the remotes of the git preset for the repository.

        To keep the upstream (tracking) configuration of the local branches,
        remotes are not removed and re-added if avoidable:
        an active remote of the same name but with a different URL gets
        the URL of the preset, and an active remote that is not part of the
        preset but has the URL of a preset remote (e.g., 'origin' after
        cloning) is renamed. All other active remotes not part of the preset
        are removed. If several remotes are set, a virtual 'all' remote
        is added that fetches from the primary remote and pushes to all.
        The primary remote is set as the default remote for checking out
        remote branches (git config checkout.defaultRemote).

        Raises:
            ValueError: if the preset has several remotes
                but not exactly one with priority 1
        """
        self.logger.debug(f"Setting remotes for repo: {self.local_path}")

        # determine the primary remote before any remote is changed
        # so that an invalid preset leaves the repository untouched
        try:
            prio_remote, _ = self.git_preset.get_primary_remote()
        except ValueError as verr:
            self.logger.error(str(verr))
            raise

        remotes = self.git_preset.remotes
        remote_accounts = self.git_preset.remote_handles
        preset_remote_names = {remote.name for remote in remotes}
        # local copy, updated if remotes are renamed
        active_remotes = dict(self.active_remotes or {})
        set_remotes = dict()

        for remote, account in zip(remotes, remote_accounts, strict=True):
            remote_url = self._build_git_remote_url(remote, account)
            active_remote_url = active_remotes.get(remote.name)
            if active_remote_url == remote_url:
                self.logger.debug(
                    f"Remote '{remote.name}' already set for repo: {self.repo_name}"
                )
            elif active_remote_url is not None:
                self._seturl_remote(remote.name, remote_url)
            else:
                # 'all' is excluded: it fetches from the primary remote,
                # but is (re-)created below if applicable
                rename_candidates = [
                    name
                    for name, url in active_remotes.items()
                    if url == remote_url
                    and name not in preset_remote_names
                    and name != "all"
                ]
                if rename_candidates:
                    old_name = rename_candidates[0]
                    self._rename_remote(old_name, remote.name)
                    active_remotes[remote.name] = active_remotes.pop(old_name)
                else:
                    self.git_exec.run(["remote", "add", remote.name, remote_url])
            set_remotes[remote.name] = remote_url

        # with several remotes, an active 'all' remote is updated in place
        # (see _set_all_target) to keep the upstream configuration of branches
        # that track 'all'; with a single remote, 'all' is removed
        keep_all = len(set_remotes) > 1
        for active_remote_name in active_remotes.keys():
            if active_remote_name in set_remotes:
                continue
            if active_remote_name == "all" and keep_all:
                continue
            self._remove_remote(active_remote_name)

        if keep_all:
            # set virtual all remote, targeting primary remote
            prio_remote_url = set_remotes[prio_remote.name]
            self._set_all_target(prio_remote, prio_remote_url, set_remotes)

        # with several remotes, a remote branch can exist under the name of
        # several remotes; this makes 'git checkout <branch>' create a local
        # branch that tracks the primary remote
        self.git_exec.run(["config", "checkout.defaultRemote", prio_remote.name])
        return None

    def _set_all_target(
        self,
        prio_remote: GitConfigRemote,
        prio_remote_url: str,
        remote_urls: dict[str, str],
    ) -> None:
        """Set the virtual 'all' remote: fetch from primary remote, push to all.

        An existing 'all' remote is updated in place (and not removed and
        re-added) to keep the upstream configuration of branches that
        track 'all'. The URLs are always (re-)written, i.e., the result
        is the same for repeated calls with the same remotes.
        The 'all' remote is also set as default push remote
        (git config remote.pushDefault), i.e., a plain 'git push'
        pushes to all remotes, while 'git pull' pulls from the remote
        that the branch tracks (usually the primary remote).

        Args:
            prio_remote: the primary remote of the preset
            prio_remote_url: the URL of the primary remote
            remote_urls: the URLs of all remotes of the preset, by name
        """
        self.logger.debug(f"Setting 'all' target to primary remote: {prio_remote.name}")
        if self.active_remotes is not None and "all" in self.active_remotes:
            self._seturl_remote("all", prio_remote_url)
        else:
            self.git_exec.run(["remote", "add", "all", prio_remote_url])

        # '--replace-all' replaces all existing push URLs by the first one,
        # and simply adds it if no push URL is set; the remaining push URLs
        # are then added one by one, which preserves the order of the preset
        push_urls = list(remote_urls.items())
        for idx, (remote_name, remote_url) in enumerate(push_urls):
            self.logger.debug(
                f"Adding remote push target for 'all': {remote_name} / {remote_url}"
            )
            if idx == 0:
                self.git_exec.run(
                    ["config", "--replace-all", "remote.all.pushurl", remote_url]
                )
            else:
                self.git_exec.run(
                    ["remote", "set-url", "--add", "--push", "all", remote_url]
                )
        self.git_exec.run(["config", "remote.pushDefault", "all"])

        # this is safe to set here
        self.remote_source = prio_remote_url
        return None

    def init_repo(self) -> None:
        """init_repo"""
        self.logger.debug(f"Initializing new repo: {self.local_path}")
        try:
            if not self.git_exec.dry_run:
                self.local_path.mkdir(exist_ok=False, parents=True)
        except FileExistsError as ferr:
            err_msg = (
                "Cannot initialize new git repository for existing path: "
                f"{self.local_path}"
            )
            ferr.add_note(err_msg)
            raise ferr
        self.git_exec.set_wd(self.local_path)
        self.git_exec.run(["init", "--initial-branch=main"])
        self._set_user_config()
        self._set_remotes()
        self._set_preset_config()
        if not self.git_exec.dry_run:
            self.is_git_repo = True
            self.active_remotes, self.server_namespaces = self._parse_remotes()

        self.logger.debug("Initializing new repo - done")
        return None

    def norm_repo(self) -> None:
        """norm_repo _summary_"""
        if not self.is_git_repo:
            err_msg = (
                "Cannot normalize git information in path because it is not a "
                f"git repository: {self.local_path}"
            )
            self.logger.error(err_msg)
            raise RuntimeError(err_msg)
        self._set_user_config()
        self.active_remotes, self.server_namespaces = self._parse_remotes()
        self._set_remotes()
        self._set_preset_config()
        self.active_remotes, self.server_namespaces = self._parse_remotes()
        self.logger.debug("Normalizing existing repo - done")
        return None

    def set_user(self) -> None:
        """set_user _summary_"""
        if not self.is_git_repo:
            err_msg = (
                "Cannot normalize git information in path because it is not a "
                f"git repository: {self.local_path}"
            )
            self.logger.error(err_msg)
            raise RuntimeError(err_msg)
        self._set_user_config()
        self.logger.debug("Setting user config for existing repo - done")
        return None

    def clone_repo(self) -> None:
        """clone_repo _summary_"""
        self.logger.debug(f"Cloning new repo into: {self.local_path}")
        if self.is_git_repo:
            err_msg = (
                "Cannot clone git repository because path already exists and is a "
                f"git repository: {self.local_path}"
            )
            self.logger.error(err_msg)
            raise RuntimeError(err_msg)
        assert self.remote_source is not None, (
            "Remote source URL must be set to clone repository"
        )
        try:
            prio_remote, _ = self.git_preset.get_primary_remote()
        except ValueError as verr:
            self.logger.error(str(verr))
            raise
        # name the remote of the clone after the primary remote instead
        # of 'origin'; the cloned branch then tracks the primary remote
        self.git_exec.run(
            [
                "clone",
                "--origin",
                prio_remote.name,
                self.remote_source,
                str(self.local_path),
            ]
        )
        if not self.git_exec.dry_run:
            # we encapsulate all of this because
            # the necessary change in the 'wd' of
            # git_exec
            self.git_exec.set_wd(self.local_path)
            self.is_git_repo = True
            self.norm_repo()

        self.logger.debug("Cloning of repo - done")
        return None
