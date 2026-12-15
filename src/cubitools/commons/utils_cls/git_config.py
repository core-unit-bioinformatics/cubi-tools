import dataclasses as dcl
import typing as typ

import cubitools.commons.utils_cls.sanitizers as sanitizers
from cubitools.commons.enums import TemplateRepo


@dcl.dataclass(frozen=True)
class GitConfigPreset:
    name: str
    remotes: list["GitConfigRemote"]
    remote_handles: list["GitConfigAccountUser | GitConfigAccountOrg"]
    local_user: "GitConfigAccountUser"

    def get_primary_remote(
        self,
    ) -> tuple["GitConfigRemote", "GitConfigAccountUser | GitConfigAccountOrg"]:
        """Get the primary remote of the preset and the matching remote handle.

        The primary remote is the only remote of the preset or, if several
        remotes are configured, the only remote with priority 1.

        Raises:
            ValueError: if the preset has several remotes
                but not exactly one with priority 1

        Returns:
            tuple: the primary remote and the matching remote handle
        """
        if len(self.remotes) == 1:
            return self.remotes[0], self.remote_handles[0]
        prio_idx = [
            idx for idx, rmt in enumerate(self.remotes, start=0) if rmt.priority == 1
        ]
        if len(prio_idx) != 1:
            err_msg = (
                f"Git preset {self.name} has several remotes, but not exactly one "
                "with priority 1, which is required to select the primary remote."
            )
            raise ValueError(err_msg)
        return self.remotes[prio_idx[0]], self.remote_handles[prio_idx[0]]

    @classmethod
    def get_user_queries(
        cls,
    ) -> tuple[str, list[tuple[str, sanitizers.Sanitizer, str]]]:
        opening = (
            "Please provide the following information to configure a new git preset:"
        )
        questions = [
            (
                "Name of the git preset (allowed: a-z and '-'):",
                sanitizers.LiteralSanitizer("^[a-z\\-]+$"),
                "name",
            ),
            (
                "Comma-separated list of git remote names:",
                sanitizers.CommaListSanitizer("^[a-z]$"),
                "remotes",
            ),
            (
                "Comma-separated list of git handles for remotes:",
                sanitizers.CommaListSanitizer("^[a-zA-Z0-9\\-]$"),
                "remote_handles",
            ),
            (
                "Git handle of local user:",
                sanitizers.LiteralSanitizer("^[a-zA-Z0-9\\-]$"),
                "local_user",
            ),
        ]
        return opening, questions


@dcl.dataclass(frozen=True)
class GitConfigRemote:
    name: str
    server: str
    priority: typ.Literal[0, 1] = 1

    def __post_init__(self) -> None:
        if self.priority not in [0, 1]:
            err_msg = (
                f"Invalid priority value: {self.priority} - Priority must be 0 or 1."
            )
            raise ValueError(err_msg)

    def build_ssh_url(
        self, handle: str, repo_name: str, namespaces: list[str] | None = None
    ) -> str:
        """Build the SSH URL of a repository on this remote.

        Args:
            handle: handle of the account (user or organization) owning the repo
            repo_name: name of the repository
            namespaces: GitLab groups between handle and repository name, if any

        Returns:
            str: the SSH URL, e.g., git@github.com:handle/repo_name.git
        """
        path = "/".join([handle, *(namespaces or []), repo_name])
        return f"git@{self.server}:{path}.git"


@dcl.dataclass(frozen=True)
class GitConfigAccountOrg:
    handle: str
    remotes: list[GitConfigRemote]
    category: typ.Literal["org"] = "org"

    def add_remotes(self, remotes: list[GitConfigRemote]) -> None:
        assert all([isinstance(remote, GitConfigRemote) for remote in remotes])
        self.remotes.extend(remotes)
        return


@dcl.dataclass(frozen=True)
class GitConfigAccountUser:
    handle: str
    name: str
    email: str
    remotes: list[GitConfigRemote]
    category: typ.Literal["user"] = "user"

    def add_remotes(self, remotes: list[GitConfigRemote]) -> None:
        assert all([isinstance(remote, GitConfigRemote) for remote in remotes])
        self.remotes.extend(remotes)
        return


@dcl.dataclass(frozen=True)
class GitConfigTemplate:
    template: TemplateRepo
    repo_name: str
    preset: GitConfigPreset

    @property
    def remote_url(self) -> str:
        """SSH URL of the template repository on the primary remote of its preset."""
        remote, remote_handle = self.preset.get_primary_remote()
        return remote.build_ssh_url(remote_handle.handle, self.repo_name)
