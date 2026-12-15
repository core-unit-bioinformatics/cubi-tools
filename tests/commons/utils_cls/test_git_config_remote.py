"""Tests for the git config dataclasses in cubitools.commons.utils_cls.git_config."""

import typing as typ

import pytest

from cubitools.commons.utils_cls.git_config import (
    GitConfigAccountOrg,
    GitConfigAccountUser,
    GitConfigPreset,
    GitConfigRemote,
)


@pytest.mark.parametrize(
    ("namespaces", "expected"),
    [
        (None, "git@git.hhu.de:cubi/my-repo.git"),
        ([], "git@git.hhu.de:cubi/my-repo.git"),
        (["group"], "git@git.hhu.de:cubi/group/my-repo.git"),
        (["group", "subgroup"], "git@git.hhu.de:cubi/group/subgroup/my-repo.git"),
    ],
    ids=["none", "empty", "one-group", "two-groups"],
)
def test_build_ssh_url(namespaces: list[str] | None, expected: str) -> None:
    """GitLab groups, if any, are placed between handle and repository name."""
    remote = GitConfigRemote(name="githhu", server="git.hhu.de", priority=0)
    assert remote.build_ssh_url("cubi", "my-repo", namespaces) == expected


def build_preset(priorities: list[typ.Literal[0, 1]]) -> GitConfigPreset:
    """Build a git preset with one remote and org handle per priority value.

    Args:
        priorities: the priority (0 or 1) of each remote

    Returns:
        GitConfigPreset: preset with remotes 'remote0', 'remote1', ...
    """
    remotes = [
        GitConfigRemote(name=f"remote{idx}", server=f"server{idx}.org", priority=prio)
        for idx, prio in enumerate(priorities)
    ]
    handles: list[GitConfigAccountUser | GitConfigAccountOrg] = [
        GitConfigAccountOrg(handle=f"org{idx}", remotes=[remote])
        for idx, remote in enumerate(remotes)
    ]
    user = GitConfigAccountUser(handle="u", name="U", email="u@x.org", remotes=[])
    return GitConfigPreset(
        name="test", remotes=remotes, remote_handles=handles, local_user=user
    )


@pytest.mark.parametrize(
    ("priorities", "primary_idx"),
    [([0], 0), ([1], 0), ([1, 0], 0), ([0, 1], 1), ([0, 0, 1], 2)],
)
def test_primary_remote(priorities: list[typ.Literal[0, 1]], primary_idx: int) -> None:
    """The only remote or the only remote with priority 1 is the primary one."""
    preset = build_preset(priorities)
    remote, handle = preset.get_primary_remote()
    assert remote is preset.remotes[primary_idx]
    assert handle is preset.remote_handles[primary_idx]


@pytest.mark.parametrize("priorities", [[0, 0], [1, 1], [1, 0, 1]])
def test_no_unique_primary_remote(priorities: list[typ.Literal[0, 1]]) -> None:
    """Several remotes need exactly one remote with priority 1."""
    with pytest.raises(ValueError, match="not exactly one with priority 1"):
        build_preset(priorities).get_primary_remote()
