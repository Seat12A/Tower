"""Case discussions (use cases): posting, replies, responses, moderation, transfer,
reports, slow mode, closure and account restriction."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from tower.core.db.database import Database
from tower.core.domain.errors import (
    Conflict,
    InvalidInput,
    NotFound,
    PermissionDenied,
    QuotaExceeded,
    Unauthenticated,
)
from tower.core.domain.security import Actor, Permission
from tower.core.models.auth import Account, AccountLink
from tower.core.models.cases import Case, CaseEvidence
from tower.core.models.events import Event
from tower.core.models.ingestion import ContentItem, PlatformAccount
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

OBJECTION = {"kind": "method_objection", "body": "The base year is cherry-picked", "lang": "en"}


async def post(db: Database, actor: Actor, case: uuid.UUID, **kw: object) -> str:
    async with db.transaction() as s:
        message = await uc.post_message(s, actor, case, **{**OBJECTION, **kw})  # type: ignore[arg-type]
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


async def test_post_reply_and_read(db: Database) -> None:
    case = await make_case(db)
    root = await post(db, CONTRIBUTOR, case, kind="question", body="Which series?")
    reply = await post(db, INVESTIGATOR, case, kind="comment", body="INSEE", parent_id=root)
    nested = await post(db, CONTRIBUTOR, case, kind="comment", body="Thanks", parent_id=reply)
    view = await thread(db, OTHER_REVIEWER, case)
    by_id = {m.id: m for m in view.messages}
    assert [m.id for m in view.messages] == [root, reply, nested]
    assert by_id[reply].parent_id == root and by_id[nested].parent_id == root  # one level
    assert by_id[reply].team and not by_id[root].team
    assert by_id[root].response is None and view.pending == 0
    assert [m.id for m in (await thread(db, OTHER_REVIEWER, case, after=root)).messages] == [
        reply,
        nested,
    ]
    assert len((await thread(db, OTHER_REVIEWER, case, kind="question")).messages) == 1
    assert await topics(db) == ["discussion.message_posted"] * 3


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
    for bad in ({"kind": "vote"}, {"body": "  "}, {"lang": "french"}, {"source_url": "ftp://x"}):
        with pytest.raises(InvalidInput) as exc:
            await post(db, CONTRIBUTOR, case, **bad)
        assert exc.value.code == "TWR-DSC-001"
    other = await make_case(db)
    foreign = await post(db, CONTRIBUTOR, other)
    with pytest.raises(InvalidInput) as exc:
        await post(db, CONTRIBUTOR, case, parent_id=foreign)
    assert exc.value.code == "TWR-DSC-005"


async def test_objection_needs_a_reasoned_response(db: Database) -> None:
    case = await make_case(db)
    mid = await post(db, CONTRIBUTOR, case)
    assert (await thread(db, OTHER_REVIEWER, case)).pending == 1
    with pytest.raises(PermissionDenied):  # cases:respond
        async with db.transaction() as s:
            await uc.respond(s, CONTRIBUTOR, mid, decision="rejected", text="No")
    with pytest.raises(InvalidInput):
        async with db.transaction() as s:
            await uc.respond(s, OTHER_REVIEWER, mid, decision="rejected", text=" ")
    async with db.transaction() as s:
        await uc.respond(s, OTHER_REVIEWER, mid, decision="rejected", text="Same base as INSEE")
    view = await thread(db, CONTRIBUTOR, case)
    assert (view.pending, view.handled) == (0, 1)
    assert view.messages[0].response == "rejected"
    question = await post(db, CONTRIBUTOR, case, kind="question")
    with pytest.raises(Conflict) as exc:
        async with db.transaction() as s:
            await uc.respond(s, OTHER_REVIEWER, question, decision="accepted", text="ok")
    assert exc.value.code == "TWR-DSC-006"
    own = await post(db, OTHER_REVIEWER, case, kind="correction_request")
    with pytest.raises(PermissionDenied) as exc2:
        async with db.transaction() as s:
            await uc.respond(s, OTHER_REVIEWER, own, decision="accepted", text="ok")
    assert exc2.value.code == "TWR-DSC-007"


async def test_hide_and_restore(db: Database) -> None:
    case = await make_case(db)
    mid = await post(db, CONTRIBUTOR, case, kind="comment", body="You are all biased")
    with pytest.raises(PermissionDenied):
        async with db.transaction() as s:
            await uc.hide_message(s, OTHER_REVIEWER, mid, reason="attack")
    async with db.transaction() as s:
        await uc.hide_message(s, EDITOR, mid, reason="Attack against the team")
    seen = (await thread(db, OTHER_REVIEWER, case)).messages[0]
    assert seen.status == "hidden" and seen.body is None
    assert seen.moderation_reason == "Attack against the team"
    assert (await thread(db, EDITOR, case)).messages[0].body == "You are all biased"
    with pytest.raises(InvalidInput) as exc:  # no reply to a hidden message
        await post(db, CONTRIBUTOR, case, parent_id=mid)
    assert exc.value.code == "TWR-DSC-005"
    async with db.transaction() as s:
        await uc.restore_message(s, EDITOR, mid)
    assert (await thread(db, OTHER_REVIEWER, case)).messages[0].body == "You are all biased"


async def test_closure_keeps_correction_requests_open(db: Database) -> None:
    case = await make_case(db)
    until = datetime.now(UTC) + timedelta(days=1)
    with pytest.raises(InvalidInput):  # a reason is required
        async with db.transaction() as s:
            await uc.update_settings(s, EDITOR, case, closed=True, closed_until=until)
    with pytest.raises(InvalidInput):  # at most 30 days
        async with db.transaction() as s:
            await uc.update_settings(
                s, EDITOR, case, closed=True, closed_until=until + timedelta(days=40), reason="x"
            )
    async with db.transaction() as s:
        await uc.update_settings(s, EDITOR, case, closed=True, closed_until=until, reason="Flooded")
    with pytest.raises(Conflict) as exc:
        await post(db, CONTRIBUTOR, case, kind="comment")
    assert exc.value.code == "TWR-DSC-003"
    await post(db, CONTRIBUTOR, case, kind="correction_request")
    await post(db, EDITOR, case, kind="comment")  # moderators still write
    view = await thread(db, CONTRIBUTOR, case)
    assert view.closed and view.closed_until is not None and view.reason == "Flooded"
    async with db.transaction() as s:
        await uc.update_settings(s, EDITOR, case, closed=False)
    await post(db, CONTRIBUTOR, case, kind="comment")


async def test_slow_mode(db: Database) -> None:
    case = await make_case(db)
    async with db.transaction() as s:
        await uc.update_settings(s, EDITOR, case, slow_mode_s=600)
    await post(db, CONTRIBUTOR, case, kind="comment")
    with pytest.raises(QuotaExceeded) as exc:
        await post(db, CONTRIBUTOR, case, kind="comment")
    assert (
        exc.value.code == "TWR-DSC-004" and 0 < int(str(exc.value.details["retry_after_s"])) <= 600
    )
    await post(db, OTHER_REVIEWER, case, kind="comment")
    await post(db, OTHER_REVIEWER, case, kind="comment")  # team members are not slowed
    with pytest.raises(InvalidInput):
        async with db.transaction() as s:
            await uc.update_settings(s, EDITOR, case, slow_mode_s=7200)


async def test_report_and_uphold(db: Database) -> None:
    case = await make_case(db)
    mid = await post(db, OTHER_REVIEWER, case, kind="comment", body="Off topic")
    async with db.transaction() as s:
        await uc.report_message(s, CONTRIBUTOR, mid, reason="off_topic")
    with pytest.raises(Conflict) as exc:
        async with db.transaction() as s:
            await uc.report_message(s, CONTRIBUTOR, mid, reason="spam")
    assert exc.value.code == "TWR-DSC-009"
    async with db.transaction() as s:
        await uc.report_message(s, INVESTIGATOR, mid, reason="spam", note="Again")
    with pytest.raises(PermissionDenied):
        async with db.transaction() as s:
            await uc.report_message(s, OTHER_REVIEWER, mid, reason="spam")
    async with db.session() as s:
        reports = await uc.list_reports(s, EDITOR)
    assert [r.reports for r in reports] == [2, 2] and reports[0].message_id == mid
    async with db.transaction() as s:
        closed = await uc.handle_report(s, EDITOR, reports[0].id, decision="upheld")
    assert closed == 2
    seen = (await thread(db, CONTRIBUTOR, case)).messages[0]
    assert seen.status == "hidden" and seen.moderation_reason == "report: off_topic"
    async with db.session() as s:
        assert await uc.list_reports(s, EDITOR) == []
    assert "discussion.report_handled" in await topics(db)


async def test_transfer_to_the_case(db: Database) -> None:
    case = await make_case(db)
    unsourced = await post(db, CONTRIBUTOR, case, kind="refutes", body="It did not double")
    with pytest.raises(Conflict) as exc:
        async with db.transaction() as s:
            await uc.transfer_to_case(s, CONTRIBUTOR, unsourced, source_rank="primary")
    assert exc.value.code == "TWR-DSC-008"
    sourced = await post(
        db,
        CONTRIBUTOR,
        case,
        kind="refutes",
        body="INSEE reports a stable 7.3 percent rate",
        source_url="https://www.insee.example/chomage",
    )
    with pytest.raises(PermissionDenied):  # someone else's message needs cases:review
        async with db.transaction() as s:
            await uc.transfer_to_case(s, person(2999, via=SERVICE), sourced, source_rank="primary")
    async with db.transaction() as s:
        evidence = await uc.transfer_to_case(s, CONTRIBUTOR, sourced, source_rank="primary")
        assert evidence.status == "proposed" and evidence.side == "refutes"
        assert evidence.contributor_account_id == CONTRIBUTOR_ID
    view = await thread(db, CONTRIBUTOR, case)
    assert view.messages[1].evidence_id is not None
    with pytest.raises(Conflict):  # once only
        async with db.transaction() as s:
            await uc.transfer_to_case(s, CONTRIBUTOR, sourced, source_rank="primary")
    async with db.session() as s:
        assert len((await s.scalars(select(CaseEvidence))).all()) == 1


async def test_right_of_reply_of_the_post_author(db: Database) -> None:
    case = await make_case(db)
    async with db.transaction() as s:
        author = PlatformAccount(platform="x", external_id="777", handle="author")
        s.add(author)
        await s.flush()
        content = ContentItem(
            platform="x",
            external_id="1850000000000000042",
            author_account_id=author.id,
            text="Unemployment doubled",
            lang="en",
            lang_confidence=0.99,
            useful_words=2,
            content_hash=bytes(32),
            simhash=1,
        )
        s.add(content)
        await s.flush()
        row = await s.scalar(select(Case).where(Case.public_id == case))
        assert row is not None
        row.content_id = content.id
        s.add(AccountLink(account_id=CONTRIBUTOR_ID, provider="x", external_id=777))
    await post(db, CONTRIBUTOR, case, kind="comment", body="I wrote this post")
    await post(db, OTHER_REVIEWER, case, kind="comment")
    flags = [m.post_author for m in (await thread(db, EDITOR, case)).messages]
    assert flags == [True, False]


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
