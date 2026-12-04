"""Case discussions (use cases): messages, replies, mentions, reactions, moderation,
closure and account restriction."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from tower.core.db.database import Database
from tower.core.domain import discussions as dd
from tower.core.domain.errors import (
    Conflict,
    InvalidInput,
    NotFound,
    PermissionDenied,
    Unauthenticated,
)
from tower.core.domain.security import Actor, Permission
from tower.core.models.auth import Account
from tower.core.models.cases import Case
from tower.core.models.events import Event
from tower.core.usecases import accounts as accounts_uc
from tower.core.usecases import discussions as uc

from .actors import person
from .test_case_instruction import (
    CONTRIBUTOR,
    CONTRIBUTOR_ID,
    EDITOR,
    INVESTIGATOR,
    OTHER_REVIEWER,
    SERVICE,
    make_case,
)


async def post(db: Database, actor: Actor, case: uuid.UUID, **kw: object) -> str:
    args: dict[str, object] = {"body": "Which series?", "lang": "en", **kw}
    async with db.transaction() as s:
        message = await uc.post_message(s, actor, case, **args)  # type: ignore[arg-type]
        return str(message.public_id)


async def thread(db: Database, actor: Actor, case: uuid.UUID, **kw: object) -> uc.ThreadView:
    async with db.session() as s:
        return await uc.get_thread(s, actor, case, **kw)  # type: ignore[arg-type]


async def topics(db: Database) -> list[str]:
    async with db.session() as s:
        rows = await s.scalars(
            select(Event.topic).where(Event.topic.like("discussion.%")).order_by(Event.id)
        )
        return list(rows)


def test_mentions_and_emoji_rules() -> None:
    body = "Hi <@12> and <@12>, see <#AbCd1234> and <#abcd1234>, not <@x> nor <#zz>"
    assert dd.account_mentions(body) == [12] and dd.case_mentions(body) == ["abcd1234"]
    for ok in (
        "\U0001f44d",
        "\U0001f44d\U0001f3fd",
        "\u2764\ufe0f",
        ":eyes:",
        "\U0001f1eb\U0001f1f7",
    ):
        assert dd.clean_emoji(ok) == ok
    for bad in ("", "ok", "\U0001f44d \U0001f44d", "a" * 20, ":Bad:", "1"):
        with pytest.raises(InvalidInput):
            dd.clean_emoji(bad)


async def test_post_reply_and_read(db: Database) -> None:
    case = await make_case(db)
    root = await post(db, CONTRIBUTOR, case)
    reply = await post(db, INVESTIGATOR, case, body="INSEE", parent_id=root)
    nested = await post(db, CONTRIBUTOR, case, body="Thanks", parent_id=reply)
    view = await thread(db, OTHER_REVIEWER, case)
    by_id = {m.id: m for m in view.messages}
    assert [m.id for m in view.messages] == [root, reply, nested]
    assert by_id[reply].parent_id == root and by_id[nested].parent_id == root  # one level
    after = await thread(db, OTHER_REVIEWER, case, after=root)
    assert [m.id for m in after.messages] == [reply, nested]
    assert await topics(db) == ["discussion.message_posted"] * 3


async def test_mentions_keep_only_what_exists(db: Database) -> None:
    case = await make_case(db)
    other = await make_case(db)
    async with db.session() as s:
        short = await s.scalar(select(Case.short_id).where(Case.public_id == other))
    assert short is not None
    body = f"<@{CONTRIBUTOR_ID}> <@999999> look at <#{short}> and <#ffffffff>"
    await post(db, INVESTIGATOR, case, body=body)
    message = (await thread(db, OTHER_REVIEWER, case)).messages[0]
    assert message.mentions == [str(CONTRIBUTOR_ID)] and message.case_mentions == [short]
    assert message.body == body  # stored as written (Markdown rendered by the clients)


async def test_reading_follows_case_visibility(db: Database) -> None:
    case = await make_case(db)
    await post(db, CONTRIBUTOR, case)
    with pytest.raises(NotFound) as exc:  # an open case is not public
        await thread(db, Actor.anonymous(), case)
    assert exc.value.code == "TWR-DOS-001"
    published = await make_case(db, status="published")
    assert (await thread(db, Actor.anonymous(), published)).messages == []


async def test_writing_needs_an_account_and_valid_input(db: Database) -> None:
    case = await make_case(db)
    with pytest.raises(Unauthenticated):
        await post(db, SERVICE, case)
    with pytest.raises(PermissionDenied):
        await post(db, Actor.anonymous(), case)
    for bad in ({"body": "  "}, {"lang": "french"}, {"body": "x" * 4001}):
        with pytest.raises(InvalidInput) as exc:
            await post(db, CONTRIBUTOR, case, **bad)
        assert exc.value.code == "TWR-DSC-001"
    foreign = await post(db, CONTRIBUTOR, await make_case(db))
    with pytest.raises(InvalidInput) as exc:
        await post(db, CONTRIBUTOR, case, parent_id=foreign)
    assert exc.value.code == "TWR-DSC-005"


async def test_reactions(db: Database) -> None:
    case = await make_case(db)
    mid = await post(db, CONTRIBUTOR, case)
    async with db.transaction() as s:
        await uc.react(s, INVESTIGATOR, mid, "\U0001f44d")
    async with db.transaction() as s:
        await uc.react(s, INVESTIGATOR, mid, "\U0001f44d")  # idempotent
    async with db.transaction() as s:
        out = await uc.react(s, CONTRIBUTOR, mid, "\U0001f44d")
    assert [(r.emoji, r.count, r.mine) for r in out] == [("\U0001f44d", 2, True)]
    with pytest.raises(Unauthenticated):
        async with db.transaction() as s:
            await uc.react(s, SERVICE, mid, ":eyes:")
    for i in range(dd.MAX_REACTIONS_PER_MESSAGE - 1):
        async with db.transaction() as s:
            await uc.react(s, INVESTIGATOR, mid, f":r{i}:")
    with pytest.raises(Conflict) as exc:
        async with db.transaction() as s:
            await uc.react(s, INVESTIGATOR, mid, ":one_more:")
    assert exc.value.code == "TWR-DSC-014"
    async with db.transaction() as s:
        out = await uc.unreact(s, CONTRIBUTOR, mid, "\U0001f44d")
    assert out[0].count == 1 and not out[0].mine
    assert (await topics(db)).count("discussion.reaction_added") == 2 + 19
    assert (await topics(db)).count("discussion.reaction_removed") == 1


async def test_hide_and_restore(db: Database) -> None:
    case = await make_case(db)
    mid = await post(db, CONTRIBUTOR, case, body="You are all biased")
    async with db.transaction() as s:
        await uc.react(s, INVESTIGATOR, mid, ":eyes:")
    with pytest.raises(PermissionDenied):
        async with db.transaction() as s:
            await uc.hide_message(s, OTHER_REVIEWER, mid, reason="attack")
    async with db.transaction() as s:
        await uc.hide_message(s, EDITOR, mid, reason="Attack against the team")
    seen = (await thread(db, OTHER_REVIEWER, case)).messages[0]
    assert seen.status == "hidden" and seen.body is None and seen.reactions == []
    assert seen.moderation_reason == "Attack against the team"
    assert (await thread(db, EDITOR, case)).messages[0].body == "You are all biased"
    with pytest.raises(InvalidInput):  # no reply to a hidden message
        await post(db, CONTRIBUTOR, case, parent_id=mid)
    with pytest.raises(NotFound):  # no reaction to a hidden message
        async with db.transaction() as s:
            await uc.react(s, CONTRIBUTOR, mid, ":eyes:")
    async with db.transaction() as s:
        await uc.restore_message(s, EDITOR, mid)
    assert (await thread(db, OTHER_REVIEWER, case)).messages[0].body == "You are all biased"


async def test_closure(db: Database) -> None:
    case = await make_case(db)
    with pytest.raises(PermissionDenied):
        async with db.transaction() as s:
            await uc.set_closed(s, OTHER_REVIEWER, case, closed=True)
    async with db.transaction() as s:
        await uc.set_closed(s, EDITOR, case, closed=True, reason="Flooded")
    with pytest.raises(Conflict) as exc:
        await post(db, CONTRIBUTOR, case)
    assert exc.value.code == "TWR-DSC-003"
    await post(db, EDITOR, case)  # moderators still write
    view = await thread(db, CONTRIBUTOR, case)
    assert view.closed and view.closed_until is None and view.reason == "Flooded"
    soon = datetime.now(UTC) + timedelta(days=1)
    async with db.transaction() as s:
        await uc.set_closed(s, EDITOR, case, closed=True, until=soon)
    assert (await thread(db, CONTRIBUTOR, case)).closed_until == soon
    with pytest.raises(InvalidInput):
        async with db.transaction() as s:
            await uc.set_closed(s, EDITOR, case, closed=True, until=soon + timedelta(days=400))
    async with db.transaction() as s:
        await uc.set_closed(s, EDITOR, case, closed=False)
    await post(db, CONTRIBUTOR, case)
    assert {"discussion.closed", "discussion.reopened"} <= set(await topics(db))


async def test_restricted_account_cannot_write(db: Database) -> None:
    await make_case(db)  # creates the test accounts
    async with db.transaction() as s:
        target = await s.get(Account, CONTRIBUTOR_ID)
        assert target is not None
    admin = person(1001, "editor", extra=frozenset({Permission.USERS_RESTRICT}))
    until = datetime.now(UTC) + timedelta(days=2)
    async with db.transaction() as s:
        with pytest.raises(InvalidInput):  # an end date only for a restriction
            await accounts_uc.set_account_status(
                s, admin, CONTRIBUTOR_ID, "active", reason="x", admin_ids=(), until=until
            )
    async with db.transaction() as s:
        view = await accounts_uc.set_account_status(
            s, admin, CONTRIBUTOR_ID, "restricted", reason="Insults", admin_ids=(), until=until
        )
    assert view.restricted_until == until
    assert "discussions:post" not in view.effective and "discussions:read" in view.effective
    async with db.transaction() as s:
        account = await s.get(Account, CONTRIBUTOR_ID)
        assert account is not None
        account.restricted_until = datetime.now(UTC) - timedelta(seconds=1)
    async with db.session() as s:
        account = await s.get(Account, CONTRIBUTOR_ID)
        assert account is not None
        expired = await accounts_uc.account_view(s, account, ())
    assert "discussions:post" in expired.effective  # the restriction ended
