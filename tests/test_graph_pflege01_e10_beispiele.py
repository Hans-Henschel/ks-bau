"""E10: Nachweis-Form am Plan-Schreib-Knoten, ohne echte Beschaffung."""

from unittest.mock import patch

import pytest

import test_graph_plandoc_node as plandoc_tests
from test_graph_plandoc_node import (
    BAUPLAN_REL, _bauplan_fake, _lauf, _state, gp,
)

form_nur_marker = plandoc_tests.form_nur_marker

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echter Plan-Schreib-Knoten mit Plan-Datei an der Prozessnaht",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

PLAN = ("# Bauplan\n\n## Hans-Übersicht\nText\n\n## Ziel-Karte\nText\n"
        "\n## Vision-Anker\nText\n")


def test_beispiel_1_ohne_nachweis_endet_vor_kontra(tmp_path, form_nur_marker):
    state = _state(tmp_path, plan_docs=[BAUPLAN_REL])
    calls, fake = _bauplan_fake(tmp_path, PLAN)
    with patch.object(gp, "_plandoc_docwacht_entscheid") as waechter:
        out = _lauf(state, fake)
    waechter.assert_not_called()
    assert (tmp_path / BAUPLAN_REL).read_text(encoding="utf-8") == PLAN
    assert len(calls) == 1
    assert "WFB-FVE-01" in out["plandoc_block_grund"]
    assert ("Beschaffung durch einen read-only Helfer, Nachweis eintragen, "
            "dann `--von kontra`") in out["plandoc_block_grund"]
    assert gp.route_nach_plandoc({**state, **out}) == gp.END


@pytest.mark.parametrize("nachweis", [
    "## Fremdlösung\nSuchbegriffe: vorhandene Plan-Prüfung\n",
    "Fremdlösung: entfällt, weil Fehlerbehebung.\n",
    "Entfällt, weil Doku.\n",
    "### FREMDLOESUNG\nEntfaellt, weil reine Anbindung.\n",
])
def test_beispiel_2_mit_nachweis_weiter_zu_kontra(
        tmp_path, form_nur_marker, nachweis):
    state = _state(tmp_path, plan_docs=[BAUPLAN_REL])
    calls, fake = _bauplan_fake(tmp_path, PLAN + nachweis)
    with patch.object(gp, "_plandoc_docwacht_entscheid",
                      return_value=("weiter", [])):
        out = _lauf(state, fake)
    assert (tmp_path / BAUPLAN_REL).is_file()
    assert len(calls) == 1
    assert not out.get("plandoc_block_grund")
    assert gp.route_nach_plandoc({**state, **out}) == "kontra_node"


@pytest.mark.parametrize("vorfeld,ziel", [(False, "build_node"), (True, "kontra_node")])
def test_beispiel_3_ohne_plan_auftrag_unveraendert(tmp_path, vorfeld, ziel):
    pfad = tmp_path / BAUPLAN_REL
    pfad.parent.mkdir(parents=True)
    pfad.write_text(PLAN, encoding="utf-8")
    state = _state(tmp_path, plan_docs=[BAUPLAN_REL], plan_auftrag=None,
                   vorfeld_tor_scharf=vorfeld)
    with patch.object(gp, "_plandoc_form_befunde") as form:
        assert gp.route_nach_plan(state) == ziel
        with pytest.raises(RuntimeError, match="kein Plan-Auftrag"):
            gp.plandoc_node(state)
    form.assert_not_called()


@pytest.mark.parametrize("text", [
    "", "# Titel\nText",
    "## Fremdlösung\n<Suchbegriffe und Kandidaten>\n",
    "## Fremdlösung\n<!-- Nachweis folgt -->\n",
    "<!--\n## Fremdlösung\nText\n-->\n",
    "## Fremdlösung\n<!-- mehrzeilig\nText\n-->\n<Nachweis>\n",
    "## Fremdlösung\n## Nächster Abschnitt\nText\n",
    "### Fremdloesung\n## Nächster Abschnitt\nText\n",
    "## Fremdlösung\n### Kandidaten\n",
    "Fremdlösung: entfällt, weil\n",
    "Fremdloesung: entfaellt, weil <Grund>\n",
    "## Fremdlösung\nentfällt, weil\n",
    "## Fremdlösung\nentfällt, weil <Grund>\n",
    "Prosa zur Änderung entfällt, weil Doku.\n",
    "## Fremdlösung\n---\n",
    "## Fremdlösung\n***\n",
    "## Fremdlösung\n```\n```\n",
    "## Fremdlösung\n- <Suchbegriffe und Kandidaten>\n",
    "## Fremdlösung\n* <Suchbegriffe und Kandidaten>\n",
    "```markdown\n## Fremdlösung\nKandidat: Werkzeug\n```\n",
    "#### Fremdlösung\nText\n",
])
def test_hilfsfunktion_fehlender_nachweis(text):
    assert gp._fremdloesung_nachweis_fehlt(text) is True


@pytest.mark.parametrize("text", [
    "## Fremdlösung\nKandidat: vorhandenes Werkzeug\n",
    "### Fremdloesung und Eigenbau\nSuchbegriffe: Planprüfung\n",
    "## FREMDLÖSUNG\n<!-- Notiz -->\nAngaben\n",
    "## Fremdlösung\n### Kandidaten\nWerkzeug\n",
    "FREMDLOESUNG: ENTFAELLT, WEIL Fehlerbehebung\n",
    "## Fremdlösung: entfällt, weil Doku\n",
    "## Fremdlösung\nentfällt, weil unter 50 Zeilen\n",
    "## Fremdlösung\n<Platzhalter>\nText\n",
    "Entfällt, weil Doku.\n",
    "- Entfällt, weil Doku.\n",
    "* **Entfällt, weil Doku.**\n",
    "**Entfaellt, weil Fehlerbehebung.**\n",
    "- **Fremdlösung: entfällt, weil Doku.**\n",
    "Prosa: Fremdlösung entfällt, weil Doku.\n",
])
def test_hilfsfunktion_nachweis_vorhanden(text):
    assert gp._fremdloesung_nachweis_fehlt(text) is False


def test_konzept_braucht_keinen_nachweis(tmp_path, form_nur_marker):
    state = _state(tmp_path)
    calls, fake = plandoc_tests._build_fake(tmp_path)
    with patch.object(gp, "_plandoc_docwacht_entscheid",
                      return_value=("weiter", [])):
        out = _lauf(state, fake)
    assert len(calls) == 1
    assert not out.get("plandoc_block_grund")


@pytest.mark.parametrize("inhalt,erwartet", [
    (None, "existiert nicht"), ("", "leer"), (" \n", "leer"),
])
def test_fehlende_und_leere_datei_behalten_befund(
        tmp_path, form_nur_marker, inhalt, erwartet):
    state = _state(tmp_path, plan_docs=[BAUPLAN_REL])
    if inhalt is not None:
        pfad = tmp_path / BAUPLAN_REL
        pfad.parent.mkdir(parents=True)
        pfad.write_text(inhalt, encoding="utf-8")
    befunde = gp._plandoc_form_befunde(state)
    assert len(befunde) == 1
    assert erwartet in befunde[0]
    assert "WFB-FVE-01" not in befunde[0]


def test_lesefehler_bleibt_befund(tmp_path, form_nur_marker):
    pfad = tmp_path / BAUPLAN_REL
    pfad.parent.mkdir(parents=True)
    pfad.write_bytes(b"\xff")
    befunde = gp._plandoc_form_befunde(_state(tmp_path, plan_docs=[BAUPLAN_REL]))
    assert len(befunde) == 1
    assert "Datei nicht lesbar (UnicodeDecodeError" in befunde[0]
