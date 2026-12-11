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
    remote: GitConfigRemote
    remote_handle: GitConfigAccountUser | GitConfigAccountOrg
    local_user: GitConfigAccountUser
