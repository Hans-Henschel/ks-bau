"""W-HT-6 (#1870) — Beispiel-Tests 1, 2 und 4 der Karte, geschrieben VOR dem Bau.

Plan: BAUPLAN_SYS-HALTE-TAFEL-01.md, Abschnitt W-HT-6.
Beispiel 3 (Sitzungsstart, App-Grenze) ist nicht ausfuehrbar und hat keinen Test.

Form der Sitzungs-Abnahme-Zeile (Plan):
  **Abnahme:** Sitzung <JJJJ-MM-TT> · Halte-Tafel beispiele=<semi|aus> · Zeile <Nr> · Prüfziffer <12>
bei semi mit Zusatz „vorläufig“ (Annahme: ` · vorläufig` am Zeilenende).
Die Pruefziffer rechnet die vorhandene Lese-Funktion `gate_vorflug.beispiel_bloecke`.
"""
import os
import sys
import tempfile

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "scripts"))

import brief_preflight as bp  # noqa: E402
import gate_vorflug as gv  # noqa: E402

_B1 = "1. **Gegeben** Apfel, **wenn** Birne, **dann** C."
_B2 = "2. **Gegeben** D, **wenn** E, **dann** F."
_BEISPIELE = [_B1, _B2]
_PLAN = "docs/plan/BAUPLAN_TEST.md"
_SATZ = "Diese Beispiele: nicht ändern; nicht erfüllbar → abbrechen und melden."
_KURZ = ("**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
         "**Zuletzt geändert:** 2026-10-26: Probe.\n\n"
         "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n")


def _tmp_root():
    return tempfile.mkdtemp(prefix="wht6_", dir=os.environ.get("KS_TEST_TMP") or None
                            ).replace("\\", "/")


def _ziffer_der_beispiele():
    """Pruefziffer ueber die Beispiel-Zeilen mit der vorhandenen Funktion
    (Entwurf ohne Abnahme-Zeile lesen, `abnahme_ziffer` nehmen)."""
    text = "### Beispiele zur Abnahme\n\n" + "\n".join(_BEISPIELE) + "\n"
    bloecke = gv.beispiel_bloecke(text, _tmp_root())
    assert len(bloecke) == 1
    return bloecke[0]["abnahme_ziffer"]


def _sitzungs_zeile(stellung, ziffer, vorlaeufig):
    z = ("**Abnahme:** Sitzung 2026-11-15 · Halte-Tafel beispiele=%s · Zeile 4711 · "
         "Prüfziffer %s" % (stellung, ziffer))
    return z + (" · vorläufig" if vorlaeufig else "")


def _plan_text(abnahme_zeile):
    return ("# BAUPLAN_TEST\n\n" + _KURZ + "### Beispiele zur Abnahme\n\n"
            + "\n".join(_BEISPIELE) + "\n" + abnahme_zeile + "\n\n## Naechster\n")


def _brief():
    return ("## Auftrag\nX\n\n## CWD-Konvention\nY\n\n## Kontext\nZ\n\n"
            "## Was du tun sollst\nSchritte\n\n## Harte Regeln\nRegeln\n"
            "\n### Beispiele (schreibgeschützt)\n\n"
            + "".join(z + "\n" for z in _BEISPIELE) + _SATZ + "\n"
            "\n## Verifikation während des Baus\nChecks\n\n## Bericht-Format\nB\n")


def _p19(abnahme_zeile):
    root = _tmp_root()
    voll = os.path.join(root, _PLAN)
    os.makedirs(os.path.dirname(voll), exist_ok=True)
    with open(voll, "w", encoding="utf-8", newline="") as fh:
        fh.write(_plan_text(abnahme_zeile))
    entry = {"welle_id": "W-SC-1", "chat_id": "ticket-9004",
             "claimed_files": [_PLAN], "claimed_plan_docs": []}
    marker, text = bp._p19_beispiele(_brief(), entry, "W-SC-1", "ticket-9004", root)
    rc = 3 if marker == bp._SC_IO else 2 if marker == bp._SC_BLOCK else 0
    return rc, marker, text


def test_beispiel1_sitzungszeile_aus_mit_korrekter_ziffer_gueltig():
    """Beispiel 1: beispiele=aus, korrekte Pruefziffer -> gueltig abgenommen, kein Hinweis."""
    rc, marker, text = _p19(_sitzungs_zeile("aus", _ziffer_der_beispiele(), False))
    assert rc == 0 and marker == bp._SC_GREEN, (rc, marker, text)
    assert "BAUPLAN_TEST.md" in text and "2 Beispiele" in text, text
    assert "vorläufig" not in text, text


def test_beispiel1_sitzungszeile_semi_mit_korrekter_ziffer_ist_gueltig_nicht_block():
    """Beispiel 1 (semi-Seite): auch mit „vorläufig“ ist die Zeile gueltig (Exit 0)."""
    rc, marker, text = _p19(_sitzungs_zeile("semi", _ziffer_der_beispiele(), True))
    assert rc == 0 and marker == bp._SC_GREEN, (rc, marker, text)


def test_beispiel2_sitzungszeile_mit_falscher_ziffer_blockt_wie_hans_zeile():
    """Beispiel 2: falsche Pruefziffer -> Block (Exit 2) mit Ziffer-Abweichung."""
    rc, marker, text = _p19(_sitzungs_zeile("aus", "000000000000", False))
    assert rc == 2 and marker == bp._SC_BLOCK, (rc, marker, text)
    assert "Prüfziffer stimmt nicht" in text, text
    assert "nicht lesbar" not in text, text


def test_beispiel4_semi_vorlaeufig_exit0_mit_hinweis():
    """Beispiel 4 Teil 1: semi + „vorläufig“ -> Exit 0 mit Hinweis."""
    rc, marker, text = _p19(_sitzungs_zeile("semi", _ziffer_der_beispiele(), True))
    assert rc == 0, (rc, marker, text)
    assert "vorläufig abgenommen, Abhaken offen" in text, text


def test_beispiel4_nach_abhaken_ohne_vorlaeufig_kein_hinweis():
    """Beispiel 4 Teil 2: dieselbe Zeile ohne „vorläufig“ -> Exit 0, kein Hinweis."""
    rc, marker, text = _p19(_sitzungs_zeile("semi", _ziffer_der_beispiele(), False))
    assert rc == 0 and marker == bp._SC_GREEN, (rc, marker, text)
    assert "vorläufig" not in text, text
