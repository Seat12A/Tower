"""Roles area: ``/roles``, ``/member`` and ``/audit`` cards.

Pure logic (no discord import). Gate is the only authority for hierarchy and
anti-escalation (``TWR-ACC-*``, ``TWR-STF-006``): the bot only offers the permissions the
acting account holds and shows gate's error messages. Before acting on a Discord user the
handlers call ``ensure_discord_account`` to get the account id.
"""

from __future__ import annotations

import asyncio
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from tower.intercom.gate_client import GateClient, GateError
from tower.intercom.handlers import (
    Button,
    Field,
    Option,
    Reply,
    Select,
    card,
    code,
    error_card,
    fmt_dt,
    guarded,
    listing,
    success,
)
from tower.intercom.handlers.team import (
    ALL_PERMISSIONS,
    CATEGORIES,
    Category,
    category,
    editable_permissions,
    new_permissions,
)
from tower.intercom.i18n import has, t
from tower.intercom.ui import emojis

__all__ = [
    "CID_ROLES_LIST",
    "CID_ROLES_NEW",
    "CID_ROLES_OPEN",
    "audit_card",
    "cid_member",
    "cid_member_pick",
    "cid_member_set",
    "cid_role",
    "cid_role_perm",
    "member_category",
    "member_choice",
    "member_panel",
    "member_roles",
    "member_set",
    "role_create",
    "role_delete_confirm",
    "role_delete_do",
    "role_move",
    "role_panel",
    "role_rename",
    "role_set_category",
    "role_toggle_public",
    "roles_list",
]

CID_ROLES_LIST = "t12a:rl:list"
CID_ROLES_NEW = "t12a:rl:new"
CID_ROLES_OPEN = "t12a:rl:open"

STATES = ("allow", "deny", "inherit")
"""The three personal states of a permission (``inherit`` sends ``null`` to gate)."""
_MAX_ROLE_OPTIONS = 25


def cid_role(action: str, role_id: str) -> str:
    """``action``: ``show``, ``rename``, ``pos``, ``pub``, ``del``, ``delyes``."""
    return f"t12a:rl:{action}:{role_id}"


def cid_role_perm(role_id: str, category_id: str) -> str:
    return f"t12a:rl:perm:{role_id}:{category_id}"


def cid_member(action: str, discord_id: int | str) -> str:
    """``action``: ``open`` (panel), ``audit``, ``radd`` / ``rdel`` / ``pcat`` / ``pperm``
    (selects of the panel and of the category card)."""
    return f"t12a:mb:{action}:{discord_id}"


def cid_member_pick(discord_id: int | str, category_id: str) -> str:
    """Button that opens the permission card of a category."""
    return f"t12a:mb:cat:{discord_id}:{category_id}"


def cid_member_set(discord_id: int | str, state: str, permission: str) -> str:
    """``state``: ``allow``, ``deny`` or ``inherit``."""
    return f"t12a:mb:set:{discord_id}:{state}:{permission}"


# --- Helpers ----------------------------------------------------------------------
def _perm_label(locale: str, permission: str) -> str:
    key = f"team.perm.{permission}.label"
    return t(locale, key) if has(locale, key) else permission


def _labels(locale: str, permissions: Collection[str]) -> str:
    return ", ".join(_perm_label(locale, p) for p in sorted(permissions)) or "-"


def _holds(me: Mapping[str, Any], permission: str) -> bool:
    return permission in me.get("actor_permissions", ())


def _name(locale: str, account: Mapping[str, Any]) -> str:
    return str(account.get("display_name") or t(locale, "team.unnamed"))


def _mention(discord_id: int | str) -> str:
    return f"<@{discord_id}>"


def _roles_by_rank(roles: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(roles, key=lambda r: (-int(r.get("position", 0)), str(r.get("name", ""))))


async def _find_role(gate: GateClient, acting: int, role_id: str) -> Mapping[str, Any]:
    for role in await gate.list_roles(acting):
        if str(role["id"]) == role_id:
            return role
    raise GateError(404, "TWR-ACC-004", "Role not found")


def _forged(locale: str) -> Reply:
    return error_card(t(locale, "perm.title"), t(locale, "perm.forged"), severity="warning")


# --- /roles -----------------------------------------------------------------------
def _role_line(locale: str, role: Mapping[str, Any]) -> str:
    kind = str(role.get("kind", "custom"))
    parts = [
        f"**{role['name']}**",
        t(locale, "roles.position", position=role.get("position", 0)),
        t(locale, "roles.members", count=role.get("members", 0)),
        t(locale, "roles.public" if role.get("public") else "roles.private"),
    ]
    if kind != "custom":
        parts.append(t(locale, f"roles.kind.{kind}"))
    return " · ".join(parts)


async def _list_card(gate: GateClient, acting: int, locale: str, notice: str = "") -> Reply:
    roles = _roles_by_rank(await gate.list_roles(acting))
    items, more = listing(locale, [_role_line(locale, r) for r in roles])
    options = tuple(
        Option(
            str(r["id"]),
            str(r["name"]),
            description=t(locale, "roles.option", count=len(r.get("permissions", ()))),
        )
        for r in roles[:_MAX_ROLE_OPTIONS]
        if r.get("kind") == "custom"
    )
    fields = (
        (
            Field(
                "",
                Select(
                    CID_ROLES_OPEN,
                    placeholder=t(locale, "roles.select.placeholder"),
                    options=options,
                ),
            ),
        )
        if options
        else ()
    )
    return card(
        t(locale, "roles.title"),
        icon=emojis.GROUPS,
        items=items,
        more=more,
        fields=fields,
        footer=notice,
        buttons=(Button(t(locale, "roles.new"), CID_ROLES_NEW, icon=emojis.ADD, style="primary"),),
    )


@guarded
async def roles_list(gate: GateClient, acting: int, locale: str, notice: str = "") -> Reply:
    return await _list_card(gate, acting, locale, notice)


def _role_card(locale: str, me: Mapping[str, Any], role: Mapping[str, Any], notice: str) -> Reply:
    role_id = str(role["id"])
    custom = role.get("kind") == "custom"
    can_edit = _holds(me, "roles:manage")
    actor_perms: Collection[str] = me.get("actor_permissions", ())
    is_owner = bool(me.get("is_owner"))
    granted = frozenset(role.get("permissions", ())) & ALL_PERMISSIONS
    fields: list[Field] = []
    for cat in CATEGORIES:
        offered = editable_permissions(actor_perms, is_owner, cat) if can_edit else cat.permissions
        locked = [p for p in cat.permissions if p in granted and p not in offered]
        if not offered:
            continue
        options = tuple(
            Option(
                p,
                _perm_label(locale, p),
                description=t(locale, f"team.perm.{p}.desc"),
                default=p in granted,
            )
            for p in offered
        )
        fields.append(
            Field(
                f"{cat.icon} {t(locale, f'team.cat.{cat.id}')}".strip(),
                Select(
                    cid_role_perm(role_id, cat.id),
                    placeholder=t(locale, "perm.select.placeholder"),
                    options=options,
                    min_values=0,
                    max_values=len(options),
                    disabled=not can_edit,
                ),
                help=t(locale, "perm.locked", labels=_labels(locale, locked)) if locked else "",
            )
        )
    visibility = t(locale, "roles.public" if role.get("public") else "roles.private")
    return card(
        str(role["name"]),
        icon=emojis.PERMISSIONS,
        details=(
            (t(locale, "roles.position.label"), code(role.get("position", 0))),
            (t(locale, "roles.members.label"), code(role.get("members", 0))),
            (t(locale, "roles.visibility"), visibility),
            (t(locale, "perm.granted"), code(f"{len(granted)}/{len(ALL_PERMISSIONS)}")),
        ),
        fields=tuple(fields),
        footer=notice if notice else ("" if can_edit else t(locale, "perm.readonly")),
        buttons=(
            Button(t(locale, "nav.back"), CID_ROLES_LIST, icon=emojis.BACK),
            Button(
                t(locale, "roles.rename"),
                cid_role("rename", role_id),
                icon=emojis.EDIT,
                disabled=not (can_edit and custom),
            ),
            Button(
                t(locale, "roles.move"),
                cid_role("pos", role_id),
                icon=emojis.SYNC,
                disabled=not (can_edit and custom),
            ),
            Button(
                t(locale, "roles.toggle_public"),
                cid_role("pub", role_id),
                icon=emojis.TOGGLE_ON if role.get("public") else emojis.TOGGLE_OFF,
                disabled=not (can_edit and custom),
            ),
            Button(
                t(locale, "roles.delete"),
                cid_role("del", role_id),
                icon=emojis.DELETE,
                style="danger",
                disabled=not (can_edit and custom),
            ),
        ),
    )


@guarded
async def role_panel(
    gate: GateClient, acting: int, locale: str, role_id: str, notice: str = ""
) -> Reply:
    me, role = await asyncio.gather(gate.me(acting), _find_role(gate, acting, role_id))
    return _role_card(locale, me, role, notice)


@guarded
async def role_set_category(
    gate: GateClient,
    acting: int,
    locale: str,
    role_id: str,
    category_id: str,
    selected: Sequence[str],
) -> Reply:
    """A category select was submitted: ``new = (current - offered) | selected``."""
    cat = category(category_id)
    if cat is None:
        return _forged(locale)
    me, role = await asyncio.gather(gate.me(acting), _find_role(gate, acting, role_id))
    offered = editable_permissions(me.get("actor_permissions", ()), bool(me.get("is_owner")), cat)
    current = frozenset(role.get("permissions", ()))
    new = new_permissions(current, offered, selected)
    notice = ""
    if new != current:
        role = await gate.update_role(acting, role_id, permissions=sorted(new))
        notice = t(locale, "perm.saved")
    return _role_card(locale, me, role, notice)


@guarded
async def role_create(gate: GateClient, acting: int, locale: str, name: str) -> Reply:
    role = await gate.create_role(acting, name.strip(), permissions=(), public=False)
    return success(
        t(locale, "roles.created.title"),
        t(locale, "roles.created.body", name=code(role["name"])),
        buttons=(
            Button(
                t(locale, "roles.open"),
                cid_role("show", str(role["id"])),
                icon=emojis.PERMISSIONS,
            ),
            Button(t(locale, "nav.back"), CID_ROLES_LIST, icon=emojis.BACK),
        ),
    )


async def _edit(gate: GateClient, acting: int, locale: str, role_id: str, **changes: Any) -> Reply:
    role = await gate.update_role(acting, role_id, **changes)
    me = await gate.me(acting)
    return _role_card(locale, me, role, t(locale, "perm.saved"))


@guarded
async def role_rename(gate: GateClient, acting: int, locale: str, role_id: str, name: str) -> Reply:
    return await _edit(gate, acting, locale, role_id, name=name.strip())


@guarded
async def role_move(
    gate: GateClient, acting: int, locale: str, role_id: str, position: str
) -> Reply:
    text = position.strip()
    if not text.lstrip("-").isdigit():
        return error_card(
            t(locale, "roles.title"), t(locale, "roles.position.invalid"), severity="warning"
        )
    return await _edit(gate, acting, locale, role_id, position=int(text))


@guarded
async def role_toggle_public(gate: GateClient, acting: int, locale: str, role_id: str) -> Reply:
    role = await _find_role(gate, acting, role_id)
    return await _edit(gate, acting, locale, role_id, public=not role.get("public"))


@guarded
async def role_delete_confirm(gate: GateClient, acting: int, locale: str, role_id: str) -> Reply:
    role = await _find_role(gate, acting, role_id)
    return card(
        t(locale, "roles.delete.title"),
        t(
            locale,
            "roles.delete.body",
            name=code(role["name"]),
            count=role.get("members", 0),
        ),
        icon=emojis.WARNING,
        accent="warning",
        buttons=(
            Button(
                t(locale, "roles.delete.yes"),
                cid_role("delyes", role_id),
                icon=emojis.DELETE,
                style="danger",
            ),
            Button(t(locale, "roles.delete.no"), cid_role("show", role_id), icon=emojis.UNDONE),
        ),
    )


@guarded
async def role_delete_do(gate: GateClient, acting: int, locale: str, role_id: str) -> Reply:
    await gate.delete_role(acting, role_id)
    return await _list_card(gate, acting, locale, t(locale, "roles.deleted"))


# --- /member ----------------------------------------------------------------------
def _state_of(account: Mapping[str, Any], permission: str) -> str:
    if permission in account.get("denied", ()):
        return "deny"
    if permission in account.get("allowed", ()):
        return "allow"
    return "inherit"


def _state_text(locale: str, account: Mapping[str, Any], permission: str) -> str:
    state = _state_of(account, permission)
    if state != "inherit":
        return t(locale, f"member.state.{state}")
    granted = permission in account.get("effective_permissions", ())
    return t(locale, "member.state.inherit.on" if granted else "member.state.inherit.off")


def _header(locale: str, account: Mapping[str, Any], discord_id: int | str) -> str:
    owner = f"{emojis.OWNER} " if account.get("is_owner") else ""
    return f"{owner}{_mention(discord_id)} · **{_name(locale, account)}**"


async def _fetch(
    gate: GateClient, acting: int, discord_id: int
) -> tuple[Mapping[str, Any], Mapping[str, Any]]:
    me, account = await asyncio.gather(
        gate.me(acting), gate.ensure_discord_account(acting, discord_id)
    )
    return me, account


async def _all_roles(gate: GateClient, acting: int) -> list[Mapping[str, Any]]:
    """Roles gate lets the member see; none when the right is missing (read-only panel)."""
    try:
        return _roles_by_rank(await gate.list_roles(acting))
    except GateError as exc:
        if exc.status == 403:
            return []
        raise


def _member_card(
    locale: str,
    me: Mapping[str, Any],
    account: Mapping[str, Any],
    discord_id: int,
    roles: Sequence[Mapping[str, Any]],
    notice: str,
) -> Reply:
    held = {str(r["id"]) for r in account.get("roles", ())}
    addable = tuple(
        Option(str(r["id"]), str(r["name"]))
        for r in roles
        if r.get("kind") == "custom" and str(r["id"]) not in held
    )[:_MAX_ROLE_OPTIONS]
    removable = tuple(Option(str(r["id"]), str(r["name"])) for r in account.get("roles", ()))[
        :_MAX_ROLE_OPTIONS
    ]
    can_roles = _holds(me, "roles:manage")
    can_perms = _holds(
        me,
        "permissions:manage_self"
        if str(account.get("discord_id")) == str(me.get("discord_id"))
        else "permissions:manage_others",
    )
    fields: list[Field] = []
    if addable:
        fields.append(
            Field(
                t(locale, "member.roles.add"),
                Select(
                    cid_member("radd", discord_id),
                    placeholder=t(locale, "member.roles.placeholder"),
                    options=addable,
                    max_values=len(addable),
                    disabled=not can_roles,
                ),
            )
        )
    if removable:
        fields.append(
            Field(
                t(locale, "member.roles.remove"),
                Select(
                    cid_member("rdel", discord_id),
                    placeholder=t(locale, "member.roles.placeholder"),
                    options=removable,
                    max_values=len(removable),
                    disabled=not can_roles,
                ),
            )
        )
    fields.append(
        Field(
            t(locale, "member.perms.field"),
            Select(
                cid_member("pcat", discord_id),
                placeholder=t(locale, "member.perms.placeholder"),
                options=tuple(
                    Option(c.id, t(locale, f"team.cat.{c.id}"), icon=c.icon) for c in CATEGORIES
                ),
                disabled=not can_perms,
            ),
        )
    )
    effective = frozenset(account.get("effective_permissions", ())) & ALL_PERMISSIONS
    role_names = ", ".join(str(r["name"]) for r in account.get("roles", ())) or "-"
    return card(
        t(locale, "member.title"),
        _header(locale, account, discord_id),
        icon=emojis.PERMISSIONS,
        details=(
            (t(locale, "member.status"), code(account.get("status", "-"))),
            (t(locale, "member.roles"), role_names),
            (t(locale, "member.allowed"), _labels(locale, account.get("allowed", ()))),
            (t(locale, "member.denied"), _labels(locale, account.get("denied", ()))),
            (t(locale, "member.effective"), code(f"{len(effective)}/{len(ALL_PERMISSIONS)}")),
        ),
        fields=tuple(fields),
        footer=notice if notice else (t(locale, "member.owner") if account.get("is_owner") else ""),
        buttons=(
            Button(t(locale, "member.refresh"), cid_member("open", discord_id), icon=emojis.SYNC),
            Button(t(locale, "member.audit"), cid_member("audit", discord_id), icon=emojis.HISTORY),
        ),
    )


@guarded
async def member_panel(
    gate: GateClient, acting: int, locale: str, discord_id: int, notice: str = ""
) -> Reply:
    me, account = await _fetch(gate, acting, discord_id)
    roles = await _all_roles(gate, acting)
    return _member_card(locale, me, account, discord_id, roles, notice)


@guarded
async def member_roles(
    gate: GateClient,
    acting: int,
    locale: str,
    discord_id: int,
    *,
    add: Sequence[str] = (),
    remove: Sequence[str] = (),
) -> Reply:
    account = await gate.ensure_discord_account(acting, discord_id)
    account = await gate.change_account_roles(acting, str(account["id"]), add=add, remove=remove)
    me = await gate.me(acting)
    roles = await _all_roles(gate, acting)
    return _member_card(locale, me, account, discord_id, roles, t(locale, "member.saved"))


def _category_card(
    locale: str,
    me: Mapping[str, Any],
    account: Mapping[str, Any],
    discord_id: int,
    cat: Category,
    notice: str,
) -> Reply:
    manage = (
        "permissions:manage_self"
        if str(account.get("discord_id")) == str(me.get("discord_id"))
        else "permissions:manage_others"
    )
    offered = (
        editable_permissions(me.get("actor_permissions", ()), bool(me.get("is_owner")), cat)
        if _holds(me, manage)
        else ()
    )
    effective = account.get("effective_permissions", ())

    def line(p: str) -> str:
        icon = emojis.GREEN_STATUS if p in effective else emojis.RED_STATUS
        return f"{icon} **{_perm_label(locale, p)}** · {_state_text(locale, account, p)}"

    fields = (
        (
            Field(
                "",
                Select(
                    cid_member("pperm", discord_id),
                    placeholder=t(locale, "member.perm.placeholder"),
                    options=tuple(
                        Option(
                            p,
                            _perm_label(locale, p),
                            description=_state_text(locale, account, p),
                            icon=emojis.GREEN_STATUS if p in effective else emojis.RED_STATUS,
                        )
                        for p in offered
                    ),
                ),
            ),
        )
        if offered
        else ()
    )
    return card(
        f"{cat.icon} {t(locale, f'team.cat.{cat.id}')}".strip(),
        icon=emojis.PERMISSIONS,
        breadcrumb=(t(locale, "member.title"), _name(locale, account)),
        items=tuple(line(p) for p in cat.permissions),
        fields=fields,
        footer=notice if notice else ("" if offered else t(locale, "perm.readonly")),
        buttons=(Button(t(locale, "nav.back"), cid_member("open", discord_id), icon=emojis.BACK),),
    )


@guarded
async def member_category(
    gate: GateClient, acting: int, locale: str, discord_id: int, category_id: str
) -> Reply:
    cat = category(category_id)
    if cat is None:
        return _forged(locale)
    me, account = await _fetch(gate, acting, discord_id)
    return _category_card(locale, me, account, discord_id, cat, "")


def _category_of(permission: str) -> Category | None:
    return next((c for c in CATEGORIES if permission in c.permissions), None)


@guarded
async def member_choice(
    gate: GateClient, acting: int, locale: str, discord_id: int, permission: str
) -> Reply:
    """The three-button choice (allow / deny / inherited) for one permission."""
    cat = _category_of(permission)
    if cat is None:
        return _forged(locale)
    me, account = await _fetch(gate, acting, discord_id)
    offered = editable_permissions(me.get("actor_permissions", ()), bool(me.get("is_owner")), cat)
    if permission not in offered:
        return _forged(locale)
    current = _state_of(account, permission)
    styles = {"allow": "success", "deny": "danger", "inherit": "secondary"}
    icons = {"allow": emojis.DONE, "deny": emojis.BLACKLIST, "inherit": emojis.UNDONE}
    return card(
        _perm_label(locale, permission),
        t(
            locale,
            "member.choice.body",
            mention=_mention(discord_id),
            description=t(locale, f"team.perm.{permission}.desc"),
            state=_state_text(locale, account, permission),
        ),
        icon=emojis.PERMISSIONS,
        breadcrumb=(t(locale, "member.title"), _name(locale, account)),
        buttons=(
            *(
                Button(
                    t(locale, f"member.choice.{state}"),
                    cid_member_set(discord_id, state, permission),
                    icon=icons[state],
                    style=styles[state],  # type: ignore[arg-type]
                    disabled=state == current,
                )
                for state in STATES
            ),
            Button(t(locale, "nav.back"), cid_member_pick(discord_id, cat.id), icon=emojis.BACK),
        ),
    )


@guarded
async def member_set(
    gate: GateClient, acting: int, locale: str, discord_id: int, state: str, permission: str
) -> Reply:
    cat = _category_of(permission)
    if cat is None or state not in STATES:
        return _forged(locale)
    account = await gate.ensure_discord_account(acting, discord_id)
    account = await gate.change_account_permissions(
        acting, str(account["id"]), {permission: None if state == "inherit" else state}
    )
    me = await gate.me(acting)
    return _category_card(locale, me, account, discord_id, cat, t(locale, "member.saved"))


# --- /audit -----------------------------------------------------------------------
def _actor(raw: object) -> str:
    """``account:<id>@intercom`` -> ``account:<id>`` (the channel adds no information)."""
    return code(str(raw or "-").split("@", 1)[0][:40])


def _audit_line(entry: Mapping[str, Any]) -> str:
    target = ""
    if entry.get("target_type"):
        target = f" · {entry['target_type']}:{str(entry.get('target_id') or '')[:12]}"
    flag = f"{emojis.WARNING} " if entry.get("critical") else ""
    return (
        f"{flag}{fmt_dt(entry.get('created_at'))} · **{entry.get('action', '?')}** · "
        f"{entry.get('outcome', '?')} · {_actor(entry.get('actor'))}{target}"
    )


@guarded
async def audit_card(
    gate: GateClient, acting: int, locale: str, discord_id: int | None = None
) -> Reply:
    """The last 10 audit entries, of one Discord user's account or of everybody."""
    account: Mapping[str, Any] | None = None
    if discord_id is not None:
        account = await gate.ensure_discord_account(acting, discord_id)
    body = await gate.list_audit(
        acting, account_id=str(account["id"]) if account else None, limit=10
    )
    entries = body.get("items", [])
    title = t(locale, "audit.title")
    if not entries:
        return card(title, t(locale, "audit.empty"), icon=emojis.HISTORY, accent="neutral")
    items, more = listing(locale, [_audit_line(e) for e in entries[:10]], limit=10)
    return card(
        title,
        _header(locale, account, discord_id) if account and discord_id is not None else "",
        icon=emojis.HISTORY,
        items=items,
        more=more,
    )
