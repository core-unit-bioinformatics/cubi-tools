"""This module is in principle a candidate
to be turned into a class (GitConfig), but
the functionality is in essence just converting
primitives into datastructures. All the config
information of a CUBI Tools run should be contained
in the CubiToolsConfig object to simply dumping
the current config to a single config file.
"""

import typing as typ

from cubitools.commons.config import CUBITOOLS_CONFIG as CT_CONFIG
from cubitools.commons.enums import TemplateRepo
from cubitools.commons.utils_cls.git_config import (
    GitConfigAccountOrg,
    GitConfigAccountUser,
    GitConfigPreset,
    GitConfigRemote,
    GitConfigTemplate,
)


def build_git_config() -> None:
    """This is a convenience function to trigger
    the typed built of the git configuration that
    is loaded by default when the CUBITOOLS config
    object is initialized.
    This functions has only the side-effect of setting
    the git config objects in the CT_CONFIG.
    """
    plain_config = CT_CONFIG.get_plain_config()
    try:
        git_remotes_spec = plain_config["git"]["remote"]
    except KeyError as err:
        # TODO - query user
        raise NotImplementedError("user query missing") from err
    git_remotes = _build_git_remotes(git_remotes_spec)

    try:
        git_accounts_spec = plain_config["git"]["account"]
    except KeyError as err:
        # TODO - query user
        raise NotImplementedError("user query missing") from err
    git_accounts = _build_git_accounts(git_accounts_spec, git_remotes)

    try:
        git_presets_spec = plain_config["git"]["preset"]
    except KeyError as err:
        # TODO - query user
        raise NotImplementedError("user query missing") from err
    git_presets = _build_git_presets(git_presets_spec, git_remotes, git_accounts)

    try:
        git_templates_spec = plain_config["templates"]
    except KeyError as err:
        # TODO - query user
        raise NotImplementedError("user query missing") from err
    git_templates = _build_git_templates(git_templates_spec, git_presets)

    CT_CONFIG.set_git_config(git_remotes, git_accounts, git_presets, git_templates)
    return None


def _build_git_remotes(git_remotes_spec) -> dict[str, GitConfigRemote]:
    """build_git_remotes _summary_"""
    git_remotes = dict()
    for remote in git_remotes_spec:
        assert remote["name"] not in git_remotes, (
            f"Duplicate git remote name: {remote['name']}"
        )
        remote_struct = GitConfigRemote(**remote)
        git_remotes[remote_struct.name] = remote_struct
    return git_remotes


def _build_git_accounts(
    git_accounts_spec, git_remotes: dict[str, GitConfigRemote]
) -> dict[str, GitConfigAccountUser | GitConfigAccountOrg]:
    """build_git_accounts
    Args:
        git_accounts_spec (_type_): _description_
        git_remotes (_type_): _description_
    """
    git_accounts: dict[str, GitConfigAccountUser | GitConfigAccountOrg] = dict()
    for account in git_accounts_spec:
        set_remotes: list[GitConfigRemote] = []
        for remote in account["remotes"]:
            try:
                git_remote = git_remotes[remote]
            except KeyError as err:
                # TODO - query user
                raise NotImplementedError("user query missing") from err
            set_remotes.append(git_remote)
        acc_values: dict[str, typ.Any] = dict(account)
        # check that all are 'SET' (not UNSET); skip 'remotes',
        # which is a list, not a string
        if not all(
            v.strip().lower() not in ("", "unset")
            for k, v in acc_values.items()
            if k != "remotes"
        ):
            raise ValueError(f"Invalid Git account config (UNSET): {acc_values}")
        acc_values["remotes"] = set_remotes
        acc_struct: GitConfigAccountUser | GitConfigAccountOrg
        if account["category"] == "user":
            acc_struct = GitConfigAccountUser(**acc_values)
        elif account["category"] == "org":
            acc_struct = GitConfigAccountOrg(**acc_values)
        else:
            raise ValueError
        if acc_struct.handle in git_accounts:
            # this silently sweeps over the issue in the user
            # config that the same user handle is used for
            # several remotes which are configured individually
            git_accounts[acc_struct.handle].add_remotes(acc_struct.remotes)
        else:
            git_accounts[acc_struct.handle] = acc_struct

    return git_accounts


def _build_git_presets(
    git_presets_spec,
    git_remotes: dict[str, GitConfigRemote],
    git_accounts: dict[str, GitConfigAccountUser | GitConfigAccountOrg],
) -> dict[str, GitConfigPreset]:
    """build_git_presets

    Args:
        git_presets_spec (_type_): _description_
        git_remotes (_type_): _description_
        git_accounts (_type_): _description_
    """
    git_presets = dict()
    for preset in git_presets_spec:
        remotes = preset["remotes"]
        remote_handles = preset["remote_handles"]
        if len(remotes) != len(remote_handles):
            err_msg = (
                "You need to configure one git handle "
                f"per git remote. Remotes: {remotes} "
                f"/ Handles {remote_handles}"
            )
            raise ValueError(err_msg)
        try:
            set_remotes = [git_remotes[remote] for remote in remotes]
            set_remote_handles = [git_accounts[handle] for handle in remote_handles]
            local_user = git_accounts[preset["local_user"]]
        except KeyError:
            # TODO - query user
            raise
        if not isinstance(local_user, GitConfigAccountUser):
            err_msg = (
                f"In git preset {preset['name']}, the local user is "
                f"not a regular user account: {preset['local_user']}. "
                "Group/organization accounts cannot be set as local user."
            )
            raise ValueError(err_msg)

        preset_struct = GitConfigPreset(
            **{
                "name": preset["name"],
                "remotes": set_remotes,
                "remote_handles": set_remote_handles,
                "local_user": local_user,
            }
        )
        git_presets[preset_struct.name] = preset_struct

    return git_presets


def _build_git_templates(
    git_templates_spec: typ.Mapping[str, typ.Any],
    git_presets: dict[str, GitConfigPreset],
) -> dict[str, GitConfigTemplate]:
    """Build the template repositories from the 'templates' config section.

    A single table, e.g. [templates.metadata], is named after its key;
    a list of tables, e.g. [[templates.workflow]], has a name per entry.
    Each name must be a member of the TemplateRepo enum.

    Args:
        git_templates_spec: the 'templates' section of the config
        git_presets: the typed git presets

    Raises:
        ValueError: for unknown or duplicate template names, for unknown
            git presets, and for git presets without a primary remote
            (see GitConfigPreset.get_primary_remote)

    Returns:
        dict[str, GitConfigTemplate]: the templates keyed by TemplateRepo name
    """
    named_specs: list[tuple[str, typ.Any]] = []
    for key, value in git_templates_spec.items():
        if isinstance(value, list):
            named_specs.extend((entry["name"], entry) for entry in value)
        else:
            named_specs.append((key, value))

    git_templates: dict[str, GitConfigTemplate] = dict()
    for name, spec in named_specs:
        try:
            template = TemplateRepo[name]
        except KeyError as err:
            known = ", ".join(TemplateRepo.__members__)
            raise ValueError(
                f"Unknown template repository: {name} (known: {known})"
            ) from err
        if template.name in git_templates:
            raise ValueError(f"Duplicate template repository: {name}")
        preset_name = spec.get("preset")
        if preset_name not in git_presets:
            raise ValueError(
                f"Unknown or missing git preset for template repository {name}: "
                f"{preset_name}"
            )
        preset = git_presets[preset_name]
        # fail early if the primary remote of the preset cannot be determined;
        # the template's remote URL is derived from it on demand
        _ = preset.get_primary_remote()
        git_templates[template.name] = GitConfigTemplate(
            template=template,
            repo_name=str(spec["repo"]),
            preset=preset,
        )
    return git_templates
