"""``/roles``, ``/member`` and ``/audit`` plus the persistent components of the roles area.

Authorization model: gate decides on every call (permissions, role hierarchy and
anti-escalation); the bot offers only what the acting account holds and re-filters every
submitted select (a custom id can be forged). Components (``t12a:rl:...`` for roles,
``t12a:mb:...`` for members):

- role buttons ``list``, ``new`` (modal), ``show``, ``rename`` (modal), ``pos`` (modal),
  ``pub``, ``del`` (confirmation card), ``delyes``; role selects ``open`` and
  ``perm:<role>:<category>``;
- member buttons ``open``, ``audit``, ``cat:<discord id>:<category>`` and
  ``set:<discord id>:<allow|deny|inherit>:<permission>``; member selects ``radd``, ``rdel``,
  ``pcat`` (category) and ``pperm`` (permission, then the three-button choice).
"""

from __future__ import annotations

import functools
import re
from typing import Any, Self, cast

import discord
from discord import app_commands, ui

from tower.intercom.commands import Context
from tower.intercom.handlers import roles as h
from tower.intercom.handlers.team import CATEGORIES
from tower.intercom.i18n import t
from tower.intercom.ui.base import BaseModal, guarded_callback, interaction_locale, run_handler

SAMPLE_CUSTOM_IDS = (
    h.CID_ROLES_LIST,
    h.CID_ROLES_OPEN,
    h.cid_role("show", "1"),
    h.cid_role_perm("11111111-2222-3333-4444-555555555555", "cases"),
    h.cid_member("open", 123456789012345678),
    h.cid_member("pcat", 123456789012345678),
    h.cid_member_pick(123456789012345678, "cases"),
    h.cid_member_set(123456789012345678, "inherit", "permissions:manage_others"),
)
"""One custom id per dynamic item class (and per shape)."""

_ID = r"[0-9A-Za-z_-]+"
_CATEGORY_IDS = "|".join(c.id for c in CATEGORIES)
_ROLE_BUTTON = rf"t12a:rl:(?P<action>list|new|show|rename|pos|pub|del|delyes)(?::(?P<role>{_ID}))?"
_ROLE_SELECT = rf"t12a:rl:(?P<action>open|perm)(?::(?P<role>{_ID}):(?P<category>{_CATEGORY_IDS}))?"
_MEMBER_BUTTON = r"t12a:mb:(?P<action>open|audit|cat|set):(?P<did>\d+)(?::(?P<rest>[a-z_:]+))?"
_MEMBER_SELECT = r"t12a:mb:(?P<action>radd|rdel|pcat|pperm):(?P<did>\d+)"


def _values(interaction: discord.Interaction) -> list[str]:
    data = cast(dict[str, Any], interaction.data or {})
    return [str(v) for v in data.get("values", [])]


def _text_input(**kwargs: Any) -> ui.TextInput[Any]:
    return ui.TextInput(**kwargs)


def _labelled(locale: str, key: str, component: ui.TextInput[Any]) -> ui.Label[Any]:
    return ui.Label(
        text=t(locale, f"roles.modal.{key}")[:45],
        description=t(locale, f"roles.modal.{key}.help")[:100] or None,
        component=component,
    )


@functools.cache
def _kit(ctx: Context) -> tuple[Any, Any, Any, Any, Any, Any]:
    """Dynamic items and modals bound to the gate of ``ctx`` (built once per context)."""
    gate = ctx.gate

    class NewRoleModal(BaseModal):
        def __init__(self, locale: str) -> None:
            super().__init__(title=t(locale, "roles.modal.new.title")[:45])
            self.name = _text_input(max_length=50)
            self.add_item(_labelled(locale, "name", self.name))

        async def on_submit(self, interaction: discord.Interaction) -> None:
            await run_handler(
                interaction,
                lambda loc, uid: h.role_create(gate, uid, loc, self.name.value),
                edit=interaction.message is not None,
            )

    class RenameModal(BaseModal):
        def __init__(self, role_id: str, locale: str) -> None:
            super().__init__(title=t(locale, "roles.modal.rename.title")[:45])
            self.role_id = role_id
            self.name = _text_input(max_length=50)
            self.add_item(_labelled(locale, "name", self.name))

        async def on_submit(self, interaction: discord.Interaction) -> None:
            await run_handler(
                interaction,
                lambda loc, uid: h.role_rename(gate, uid, loc, self.role_id, self.name.value),
                edit=interaction.message is not None,
            )

    class MoveModal(BaseModal):
        def __init__(self, role_id: str, locale: str) -> None:
            super().__init__(title=t(locale, "roles.modal.move.title")[:45])
            self.role_id = role_id
            self.position = _text_input(max_length=6)
            self.add_item(_labelled(locale, "position", self.position))

        async def on_submit(self, interaction: discord.Interaction) -> None:
            await run_handler(
                interaction,
                lambda loc, uid: h.role_move(gate, uid, loc, self.role_id, self.position.value),
                edit=interaction.message is not None,
            )

    class RoleButton(ui.DynamicItem[ui.Button[Any]], template=_ROLE_BUTTON):
        def __init__(self, custom_id: str) -> None:
            super().__init__(ui.Button(custom_id=custom_id, label="-"))

        @classmethod
        async def from_custom_id(
            cls, interaction: discord.Interaction, item: ui.Item[Any], match: re.Match[str], /
        ) -> Self:
            return cls(match.string)

        @guarded_callback
        async def callback(self, interaction: discord.Interaction) -> None:  # type: ignore[override]
            match = re.fullmatch(_ROLE_BUTTON, self.item.custom_id or "")
            if match is None:
                return
            action, role = match["action"], match["role"] or ""
            locale = interaction_locale(interaction)
            if action == "new":
                await interaction.response.send_modal(NewRoleModal(locale))
            elif action == "rename":
                await interaction.response.send_modal(RenameModal(role, locale))
            elif action == "pos":
                await interaction.response.send_modal(MoveModal(role, locale))
            elif action == "show":
                call = lambda loc, uid: h.role_panel(gate, uid, loc, role)  # noqa: E731
                await run_handler(interaction, call, edit=True)
            elif action == "pub":
                call = lambda loc, uid: h.role_toggle_public(gate, uid, loc, role)  # noqa: E731
                await run_handler(interaction, call, edit=True)
            elif action == "del":
                call = lambda loc, uid: h.role_delete_confirm(gate, uid, loc, role)  # noqa: E731
                await run_handler(interaction, call, edit=True)
            elif action == "delyes":
                call = lambda loc, uid: h.role_delete_do(gate, uid, loc, role)  # noqa: E731
                await run_handler(interaction, call, edit=True)
            else:  # list
                call = lambda loc, uid: h.roles_list(gate, uid, loc)  # noqa: E731
                await run_handler(interaction, call, edit=True)

    class RoleSelect(ui.DynamicItem[ui.Select[Any]], template=_ROLE_SELECT):
        def __init__(self, custom_id: str) -> None:
            super().__init__(ui.Select(custom_id=custom_id, min_values=0))

        @classmethod
        async def from_custom_id(
            cls, interaction: discord.Interaction, item: ui.Item[Any], match: re.Match[str], /
        ) -> Self:
            return cls(match.string)

        @guarded_callback
        async def callback(self, interaction: discord.Interaction) -> None:  # type: ignore[override]
            match = re.fullmatch(_ROLE_SELECT, self.item.custom_id or "")
            if match is None:
                return
            values = _values(interaction)
            if match["action"] == "open":
                if values:
                    role = values[0]
                    call = lambda loc, uid: h.role_panel(gate, uid, loc, role)  # noqa: E731
                    await run_handler(interaction, call, edit=True)
                return
            role, cat = match["role"], match["category"]
            await run_handler(
                interaction,
                lambda loc, uid: h.role_set_category(gate, uid, loc, role, cat, values),
                edit=True,
            )

    class MemberButton(ui.DynamicItem[ui.Button[Any]], template=_MEMBER_BUTTON):
        def __init__(self, custom_id: str) -> None:
            super().__init__(ui.Button(custom_id=custom_id, label="-"))

        @classmethod
        async def from_custom_id(
            cls, interaction: discord.Interaction, item: ui.Item[Any], match: re.Match[str], /
        ) -> Self:
            return cls(match.string)

        @guarded_callback
        async def callback(self, interaction: discord.Interaction) -> None:  # type: ignore[override]
            match = re.fullmatch(_MEMBER_BUTTON, self.item.custom_id or "")
            if match is None:
                return
            action, did, rest = match["action"], int(match["did"]), match["rest"] or ""
            if action == "audit":
                call = lambda loc, uid: h.audit_card(gate, uid, loc, did)  # noqa: E731
                await run_handler(interaction, call, edit=True)
            elif action == "cat":
                call = lambda loc, uid: h.member_category(gate, uid, loc, did, rest)  # noqa: E731
                await run_handler(interaction, call, edit=True)
            elif action == "set":
                state, _, permission = rest.partition(":")
                call = lambda loc, uid: h.member_set(  # noqa: E731
                    gate, uid, loc, did, state, permission
                )
                await run_handler(interaction, call, edit=True)
            else:  # open
                call = lambda loc, uid: h.member_panel(gate, uid, loc, did)  # noqa: E731
                await run_handler(interaction, call, edit=True)

    class MemberSelect(ui.DynamicItem[ui.Select[Any]], template=_MEMBER_SELECT):
        def __init__(self, custom_id: str) -> None:
            super().__init__(ui.Select(custom_id=custom_id, min_values=0))

        @classmethod
        async def from_custom_id(
            cls, interaction: discord.Interaction, item: ui.Item[Any], match: re.Match[str], /
        ) -> Self:
            return cls(match.string)

        @guarded_callback
        async def callback(self, interaction: discord.Interaction) -> None:  # type: ignore[override]
            match = re.fullmatch(_MEMBER_SELECT, self.item.custom_id or "")
            values = _values(interaction)
            if match is None or not values:
                return
            action, did = match["action"], int(match["did"])
            if action == "radd":
                call = lambda loc, uid: h.member_roles(  # noqa: E731
                    gate, uid, loc, did, add=values
                )
            elif action == "rdel":
                call = lambda loc, uid: h.member_roles(  # noqa: E731
                    gate, uid, loc, did, remove=values
                )
            elif action == "pcat":
                call = lambda loc, uid: h.member_category(  # noqa: E731
                    gate, uid, loc, did, values[0]
                )
            else:  # pperm
                call = lambda loc, uid: h.member_choice(  # noqa: E731
                    gate, uid, loc, did, values[0]
                )
            await run_handler(interaction, call, edit=True)

    return RoleButton, RoleSelect, MemberButton, MemberSelect, NewRoleModal, RenameModal


def dynamic_items(ctx: Context) -> list[type]:
    return list(_kit(ctx)[:4])


def register(tree: app_commands.CommandTree[Any], ctx: Context) -> None:
    gate = ctx.gate

    @tree.command(name="roles", description="List and edit the roles")
    @app_commands.guild_only()
    async def roles(interaction: discord.Interaction) -> None:
        await run_handler(interaction, lambda loc, uid: h.roles_list(gate, uid, loc))

    @tree.command(name="member", description="Roles and permissions of a member")
    @app_commands.describe(user="Discord user")
    @app_commands.guild_only()
    async def member(interaction: discord.Interaction, user: discord.User) -> None:
        await run_handler(interaction, lambda loc, uid: h.member_panel(gate, uid, loc, user.id))

    @tree.command(name="audit", description="Last audit entries")
    @app_commands.describe(user="Only the entries of this user")
    @app_commands.guild_only()
    async def audit(interaction: discord.Interaction, user: discord.User | None = None) -> None:
        target = user.id if user else None
        await run_handler(interaction, lambda loc, uid: h.audit_card(gate, uid, loc, target))
