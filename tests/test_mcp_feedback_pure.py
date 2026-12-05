"""Pure tests of the second MCP feedback batch (no database): note lint, orientation
answers, X links, PDF reading."""

from __future__ import annotations

import io

import pytest

from tower.core.adapters.x_client import parse_post
from tower.core.domain.errors import InvalidInput
from tower.core.domain.ingestion import MAX_LINKS, LinkInput, clean_links
from tower.core.domain.methodology import lint_note, parse_orientation_notes
from tower.gate.mcp.citations import _pdf_date, pdf_text_and_dates

GOOD = "Le chiffre est établi : l'INSEE donne 7,3 % de chômage au 2e trimestre 2026."


def test_lint_note_clean_note() -> None:
    out = lint_note(GOOD, "fr", certainty="established", links=["https://insee.fr/x"])
    assert out["ok"] is True and out["errors"] == [] and out["warnings"] == []


def test_lint_note_errors_and_warnings() -> None:
    long = "x" * 300 + " https://example.org/" + "y" * 50  # the link is not counted
    out = lint_note(long, "fr", links=["ftp://bad"])
    assert out["ok"] is False and out["length"] == 300
    assert len(out["errors"]) == 2  # length, link scheme
    vague = lint_note(
        "Il semble que ce soit peut-être faux, selon certains complotistes, en 2026.",
        "fr",
        links=["https://a.example"],
    )
    text = " ".join(vague["warnings"])
    assert "il semble" in text and "selon certains" in text
    assert "peut-être" in text and "Judgement" not in text  # "complotistes" ≠ the label
    assert lint_note("Propagande pure en 2026 https://a.example", "fr")["warnings"]


def test_lint_note_certainty_scale() -> None:
    very = "Très probable en 2026 https://a.example"
    assert lint_note(very, "fr", certainty="very_likely")["warnings"] == []
    wrong = lint_note(very, "fr", certainty="established")["warnings"]
    assert wrong and "very_likely" in wrong[0]
    unverifiable = lint_note(
        "It is established in 2026 https://a.example", "en", veracity="unverifiable"
    )
    assert any("unverifiable" in w for w in unverifiable["warnings"])
    nodate = lint_note("Faux https://a.example", "fr")["warnings"]
    assert nodate == ["No date: say when the note is true (a figure can change)"]
    other = lint_note("Falso en 2026 https://a.example", "es")["warnings"]
    assert other == ["Wording rules are only checked in fr and en, not es"]


def test_parse_orientation_notes() -> None:
    assert parse_orientation_notes({"scope": "  checked the whole thread ", "mirror": ""}) == {
        "scope": "checked the whole thread"
    }
    with pytest.raises(InvalidInput):
        parse_orientation_notes({"nope": "x"})
    with pytest.raises(InvalidInput):
        parse_orientation_notes({"scope": "x" * 1001})


def test_clean_links_keeps_http_only_and_bounds() -> None:
    links = tuple(
        LinkInput(url=f"https://t.co/{i}", expanded_url=f"https://site.example/{i}")
        for i in range(12)
    )
    bad = LinkInput(url="https://t.co/z", expanded_url="javascript:alert(1)")
    out = clean_links((bad, *links))
    assert len(out) == MAX_LINKS - 1  # the bad one counts in the bound, then is dropped
    assert out[0] == {
        "url": "https://t.co/0",
        "expanded_url": "https://site.example/0",
        "title": None,
        "description": None,
    }


def test_parse_post_reads_expanded_links() -> None:
    item = parse_post(
        {
            "id": "7",
            "text": "see https://t.co/a https://t.co/m",
            "entities": {
                "urls": [
                    {
                        "url": "https://t.co/a",
                        "expanded_url": "https://bit.ly/x",
                        "unwound_url": "https://www.insee.fr/fr/statistiques/1",
                        "title": "Taux de chômage",
                        "description": "INSEE",
                    },
                    {
                        "url": "https://t.co/m",
                        "expanded_url": "https://x.com/p/1",
                        "media_key": "3",
                    },
                ]
            },
        },
        {},
    )
    assert len(item.links) == 1
    link = item.links[0]
    assert link.expanded_url == "https://www.insee.fr/fr/statistiques/1"
    assert link.title == "Taux de chômage"


def test_pdf_dates_and_unreadable_pdf() -> None:
    assert _pdf_date("D:20261120083000+01'00'") == "2026-11-20T08:30:00"
    assert _pdf_date("D:2026") is None and _pdf_date(None) is None
    text, dates = pdf_text_and_dates(b"%PDF-1.7 not really a pdf")
    assert text is None and dates == {"published_at": None, "modified_at": None}


def test_pdf_metadata_dates() -> None:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.add_metadata({"/CreationDate": "D:20250102030405Z", "/ModDate": "D:20260101"})
    buffer = io.BytesIO()
    writer.write(buffer)
    text, dates = pdf_text_and_dates(buffer.getvalue())
    assert text is None  # a blank page has no text
    assert dates == {"published_at": "2025-01-02T03:04:05", "modified_at": "2026-01-01"}
