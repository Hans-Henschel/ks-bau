"""Tests für scripts/park_wiedervorlage.py (SYS-PARK-WIEDERVORLAGE-01 W-PW-1).

Vertrag: <Archiv>/vorhaben/BAUPLAN_SYS-PARK-WIEDERVORLAGE-01.md §B2/§B4/§B5.
Alle Fälle laufen gegen ein Fixture-Repo in `tmp_path` — nie gegen das echte Repo.
"""

import datetime
import json
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(os.path.dirname(_HERE), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import park_wiedervorlage as pw  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

STICHTAG = datetime.date(2026, 10, 2)

#: Der Plan ist keine Quelle mehr (W-TS-10 T5 E4.2). Die Fixture legt ihn trotzdem an, damit die
#: Tests belegen, dass eine geparkte Papier-Zeile dort NICHT gemeldet wird.
_PLAN_REL = f"{_REL_VORHABEN}/RENOVATION_PLAN.md"
_PLAN_ORDNER = f"{_REL_VORHABEN}/bau-system/1500-t"
_NEU_QUELLE = f"{_REL_VORHABEN}/<bereich>/<nr>-<name>"
_PLAN_KOPF = (
    "# RENOVATION_PLAN (Fixture)\n\n<!-- reno:tickets -->\n"
    "| Initiative | Was (in einfach) | Detail | D | Z | Zustand | Stand | Blockiert durch |\n"
    "|---|---|---|---|---|---|---|---|\n"
)


def _ticket(tid, zustand, stand):
    return f"| **{tid}** | was | — | D3 | Z-X | {zustand} | {stand} | — |\n"


def _park(wid, stand):
    """Bauplan-Zeile mit Park-Zelle in der Status-Spalte."""
    return f"| {wid} | was | soll | ⏸ Park · {stand} |\n"


def _bauplan(zeilen):
    return (
        "> Rück-Link\n\n# BAUPLAN — Fixture\n\n## Hans-Übersicht\n\n"
        "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
        "|---|---|---|---|\n" + "".join(zeilen)
        + "\n**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park\n\n## Vision-Anker\n\nx\n"
    )


_REGISTER_KOPF = (
    "# Park-Register (Fixture)\n\n"
    "| ID | Fähigkeit | geparkt in Welle | Fundort heute | Status | Review-Trigger |\n"
    "|---|---|---|---|---|---|\n"
)


def _reg(pid, status, trigger):
    return f"| {pid} | **F** | W-X | `scripts/x.py` | {status} | {trigger} |\n"


def _schreibe(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def _repo(tmp_path, *, tickets=(), bauplan=None, register=None, archiv=None):
    _schreibe(tmp_path, _PLAN_REL, _PLAN_KOPF + "".join(tickets))
    if bauplan is not None:
        _schreibe(tmp_path, _PLAN_ORDNER + "/BAUPLAN_SYS-FIX-01.md", _bauplan(bauplan))
    else:
        (tmp_path / _PLAN_ORDNER).mkdir(parents=True, exist_ok=True)
    if archiv is not None:
        _schreibe(tmp_path, _PLAN_ORDNER + f"/{_ARCHIV}/BAUPLAN_SYS-ALT-01.md",
                  _bauplan(archiv))
    _schreibe(tmp_path, pw.REGISTER_REL, _REGISTER_KOPF + "".join(register or ()))
    return tmp_path


def _arten(erg, eid):
    return sorted(e["art"] for e in erg["eintraege"]
                  if e["id"] == eid)


def _eintrag(erg, eid, art):
    treffer = [e for e in erg["eintraege"] if e["id"] == eid and e["art"] == art]
    assert len(treffer) == 1, treffer
    return treffer[0]


# --- Fälligkeit: Grenze E3 (≤ Stichtag) -------------------------------------

def test_faellig_gestern_heute_morgen(tmp_path):
    root = _repo(tmp_path, bauplan=[
        _park("SYS-GESTERN-01", "Auslöser: x · Review 2026-10-01"),
        _park("SYS-HEUTE-01", "Auslöser: x · Review 2026-10-02"),
        _park("SYS-MORGEN-01", "Auslöser: x · Review 2026-10-03"),
    ])
    erg = pw.wiedervorlage(root, STICHTAG)
    g = _eintrag(erg, "SYS-GESTERN-01", "review_faellig")
    assert (g["review"], g["tage_ueber"], g["quelle"]) == ("2026-10-01", 1, "bauplan")
    h = _eintrag(erg, "SYS-HEUTE-01", "review_faellig")
    assert (h["review"], h["tage_ueber"]) == ("2026-10-02", 0)
    assert _arten(erg, "SYS-MORGEN-01") == []
    assert erg["stichtag"] == "2026-10-02"


def test_park_zeilen_im_text_gleich_bauplaene(tmp_path):
    text = _bauplan([_park("E1", "Auslöser: x · Review 2026-10-01"),
                     _park("E2", "Auslöser: x"),
                     _park("E3", "Auslöser: x · Review 2026-02-30")])
    rel = _PLAN_ORDNER + "/BAUPLAN_SYS-FIX-01.md"
    _schreibe(tmp_path, rel, text)
    zeilen = pw.park_zeilen_im_text(text)
    assert [(z["id"], z["review"], z["art"]) for z in zeilen] == [
        ("E1", datetime.date(2026, 10, 1), None),
        ("E2", None, "review_fehlt"), ("E3", None, "review_unlesbar")]
    alt = pw._bauplaene(pw.DateisystemLeser(tmp_path), STICHTAG, [])
    assert [(e["zeile"], e["id"], e["review"], e["art"]) for e in alt] == [
        (z["zeile"], z["id"], z["review"].isoformat() if z["review"] else None,
         z["art"] or "review_faellig") for z in zeilen]
    assert all("⏸" in z["zelle"] for z in zeilen)


# E4.2-Abmeldung: ersetzt wurden `test_fehlende_plan_datei_unlesbar_ohne_absturz` (jetzt
# `test_fehlende_plan_datei_ist_kein_befund`), `test_register_form_gelesen_ticket_form_bleibt_unlesbar`
# (jetzt `..._bauplan_form_bleibt_unlesbar`, Register-Form PARK-01/-02 bleibt abgedeckt) und
# `test_ruht_zaehlt_wie_geparkt_offen_nicht` (jetzt `test_park_nur_im_papier_wird_nicht_gemeldet`),
# weil der Plan keine Quelle mehr ist und `ruht`/`geparkt` dort nichts mehr unterscheidet.
def test_park_nur_im_papier_wird_nicht_gemeldet(tmp_path):
    """E4.2: Ticketzeilen im RENOVATION_PLAN (geparkt wie ruht) sind keine Quelle mehr."""
    root = _repo(tmp_path, tickets=[
        _ticket("SYS-PAPIER-01", "geparkt", "Auslöser: x · Review 2026-09-01"),
        _ticket("SYS-RUHT-01", "ruht", "Auslöser: x · Review 2026-09-01"),
        _ticket("SYS-NACKT-01", "geparkt", "liegt rum"),
    ])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert erg["eintraege"] == []
    assert all(q["pfad"] != _PLAN_REL for q in erg["quellen"])   # Plan wird nicht einmal gelesen


def test_park_ticket_wird_einmal_gemeldet_nicht_zusaetzlich_aus_dem_papier(tmp_path):
    """E4.2, Beispiel 3: derselbe Park als GitHub-Ticket und als eingefrorene Papier-Zeile."""
    root = _repo(tmp_path, tickets=[
        _ticket("SYS-DOPPELT-01", "geparkt", "Auslöser: x · Review 2026-09-01")])
    erg = pw.wiedervorlage(root, STICHTAG, gh_abruf=lambda: [_gh_ticket(7, "2026-09-01")])
    faellig = [e for e in erg["eintraege"] if e["art"] == "review_faellig"]
    assert [(e["quelle"], e["id"]) for e in faellig] == [("github_ticket", "#7")]
    assert _arten(erg, "SYS-DOPPELT-01") == []


# --- Form-Arten ---------------------------------------------------------------

def test_review_mit_doppelpunkt_ist_unlesbar(tmp_path):
    root = _repo(tmp_path, bauplan=[
        _park("SYS-KOLON-01", "Auslöser: x · Review: 2026-09-01")])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert _arten(erg, "SYS-KOLON-01") == ["review_unlesbar"]
    assert _eintrag(erg, "SYS-KOLON-01", "review_unlesbar")["review"] is None


def test_unmoegliches_datum_ist_unlesbar(tmp_path):
    root = _repo(tmp_path, bauplan=[
        _park("SYS-MONAT-01", "Auslöser: x · Review 2026-13-40")])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert _arten(erg, "SYS-MONAT-01") == ["review_unlesbar"]


def test_ohne_review_fehlt_und_ohne_ausloeser(tmp_path):
    root = _repo(tmp_path, bauplan=[_park("SYS-NACKT-01", "liegt rum")])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert _arten(erg, "SYS-NACKT-01") == ["ausloeser_fehlt", "review_fehlt"]


def test_faellig_und_ausloeser_fehlt_zwei_saetze(tmp_path):
    root = _repo(tmp_path, bauplan=[_park("SYS-ZWEI-01", "Review 2026-09-01")])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert _arten(erg, "SYS-ZWEI-01") == ["ausloeser_fehlt", "review_faellig"]
    a = _eintrag(erg, "SYS-ZWEI-01", "ausloeser_fehlt")
    assert a["review"] == "2026-09-01" and a["tage_ueber"] is None


def test_ausloeser_text_wird_mitgegeben(tmp_path):
    root = _repo(tmp_path, bauplan=[
        _park("SYS-TXT-01", "🟡 Rest · Auslöser: Hans-Freigabe · Review 2026-09-01")])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert _eintrag(erg, "SYS-TXT-01", "review_faellig")["ausloeser"] == "Auslöser: Hans-Freigabe"


# --- Park-Register: eigene, eng gefasste Leseregel ---------------------------

def test_register_form_gelesen_bauplan_form_bleibt_unlesbar(tmp_path):
    root = _repo(
        tmp_path,
        bauplan=[_park("SYS-REGFORM-01", "Auslöser: x · Review-Datum **2026-09-01**")],
        register=[_reg("PARK-01", "geparkt", "Review-Datum **2026-09-15** · vorgezogen, wenn y"),
                  _reg("PARK-02", "geparkt", "Review-Datum 2026-12-01 · ohne Fettschrift")])
    erg = pw.wiedervorlage(root, STICHTAG)
    p1 = _eintrag(erg, "PARK-01", "review_faellig")
    assert (p1["quelle"], p1["review"], p1["tage_ueber"]) == ("park_register", "2026-09-15", 17)
    assert p1["ausloeser"].startswith("Review-Datum **2026-09-15**")
    assert _arten(erg, "PARK-02") == []                     # Zukunft, ohne ** gelesen
    assert _arten(erg, "SYS-REGFORM-01") == ["review_unlesbar"]


def test_register_uebrige_status_uebersprungen_und_ohne_ausloeser_art(tmp_path):
    root = _repo(tmp_path, register=[
        _reg("PARK-03", "verworfen", "Review-Datum **2026-01-01**"),
        _reg("PARK-04", "wiederaufgegriffen", "Review-Datum **2026-01-01**"),
        _reg("PARK-05", "geparkt", "Sobald etwas passiert"),
        _reg("PARK-06", "geparkt", "Review: irgendwann"),
    ])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert _arten(erg, "PARK-03") == []
    assert _arten(erg, "PARK-04") == []
    assert _arten(erg, "PARK-05") == ["review_fehlt"]        # kein ausloeser_fehlt
    assert _arten(erg, "PARK-06") == ["review_unlesbar"]


# --- Baupläne -----------------------------------------------------------------

def test_bauplan_pause_zeile(tmp_path):
    root = _repo(tmp_path, bauplan=[
        "| W-1 | a | muss | ✅ |\n",
        "| W-2 | b | soll | ⏸ Park · Auslöser: x · Review 2026-09-30 |\n",
        "| W-3 | c | kann | ⏸ Park |\n",
        "| W-4 | d | soll | ⏸ Park · Auslöser: y · Review 2026-12-01 |\n",
    ])
    erg = pw.wiedervorlage(root, STICHTAG)
    w2 = _eintrag(erg, "W-2", "review_faellig")
    assert w2["quelle"] == "bauplan"
    assert w2["datei"] == _PLAN_ORDNER + "/BAUPLAN_SYS-FIX-01.md"
    assert w2["zeile"] == 10
    assert _arten(erg, "W-1") == []
    assert _arten(erg, "W-3") == ["ausloeser_fehlt", "review_fehlt"]
    assert _arten(erg, "W-4") == []


def test_bauplan_hybrid_zelle_zaehlt_pause_anteil(tmp_path):
    root = _repo(tmp_path, bauplan=[
        "| W-H | h | soll | ✅ Teil 1 gebaut; ⏸ Teil 2 wartet |\n",
        "| W-K | k | soll | ✅ Teil 1 · ⏸ Park · Auslöser: z · Review 2026-09-01 |\n",
    ])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert _arten(erg, "W-H") == ["ausloeser_fehlt", "review_fehlt"]
    assert _arten(erg, "W-K") == ["review_faellig"]


def test_bauplan_kennung_aus_welle_spalte(tmp_path):
    text = ("# B\n\n## Hans-Übersicht\n\n| Phase | Welle | Status |\n|---|---|---|\n"
            "| 3 | W-A | ⏸ Park |\n| 3 | W-B | ⏸ Park |\n\n## Vision-Anker\n")
    _repo(tmp_path)
    _schreibe(tmp_path, _PLAN_ORDNER + "/BAUPLAN_SYS-PHASE-01.md", text)
    erg = pw.wiedervorlage(tmp_path, STICHTAG)
    assert _arten(erg, "W-A") == ["ausloeser_fehlt", "review_fehlt"]
    assert _arten(erg, "W-B") == ["ausloeser_fehlt", "review_fehlt"]


def test_archiv_bauplan_ignoriert(tmp_path):
    root = _repo(tmp_path, bauplan=[], archiv=["| W-ALT | a | soll | ⏸ Park |\n"])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert _arten(erg, "W-ALT") == []
    assert not any("_archive" in q["pfad"] for q in erg["quellen"])


# --- Systemgrenze + Lese-Eigenschaft -----------------------------------------

def test_fehlende_plan_datei_ist_kein_befund(tmp_path):
    root = _repo(tmp_path, register=[_reg("PARK-07", "geparkt", "Review-Datum **2026-09-01**")])
    os.remove(root / _PLAN_REL)
    erg = pw.wiedervorlage(root, STICHTAG)
    assert all(q["status"] == "gelesen" for q in erg["quellen"])   # nichts wird vermisst
    assert _arten(erg, "PARK-07") == ["review_faellig"]


def test_fehlender_bauplan_ordner_und_register_unlesbar(tmp_path):
    _schreibe(tmp_path, _PLAN_REL, _PLAN_KOPF)
    erg = pw.wiedervorlage(tmp_path, STICHTAG)
    status = {q["pfad"]: q["status"] for q in erg["quellen"]}
    # Ohne Papier in der Vorhaben-Tiefe gibt es keine Bauplan-Quelle und keinen Befund.
    assert status == {pw.REGISTER_REL: "unlesbar"}
    assert erg["eintraege"] == []


# --- Leser-Parameter (W-PW-2): alle Quellen über EINEN Leser ----------------

class _FakeLeser:
    """Leser-Vertrag: lies(rel) -> Text|None|Ausnahme · liste_vorhaben() -> Pfade."""

    def __init__(self, texte, dateien):
        self.texte, self.dateien, self.gefragt = texte, dateien, []

    def lies(self, rel):
        self.gefragt.append(rel)
        wert = self.texte.get(rel)
        if isinstance(wert, Exception):
            raise wert
        return wert

    def liste_vorhaben(self):
        self.gefragt.append("liste_vorhaben")
        if isinstance(self.dateien, Exception):
            raise self.dateien
        return self.dateien


def test_leser_ergebnis_folgt_dem_leser_nicht_dem_dateisystem(tmp_path):
    # Dateisystem sagt SYS-DATEI-01 — der Leser sagt etwas anderes.
    repo = _repo(tmp_path,
                 bauplan=[_park("SYS-DATEI-01", "Auslöser: x · Review 2026-09-01")],
                 register=[_reg("PARK-90", "geparkt", "Review-Datum **2026-09-15**")])
    bp = _PLAN_ORDNER + "/BAUPLAN_SYS-LESER-01.md"
    leser = _FakeLeser({
        bp: _bauplan(["| W-L-1 | was | soll | ⏸ Park · Auslöser: x · Review 2026-09-01 |\n"]),
        pw.REGISTER_REL: _REGISTER_KOPF + _reg("PARK-91", "geparkt",
                                               "Review-Datum **2026-09-15**"),
    }, [bp])
    erg = pw.wiedervorlage(repo, STICHTAG, leser=leser)
    ids = {e["id"] for e in erg["eintraege"]}
    assert ids == {"W-L-1", "PARK-91"}
    assert all(q["status"] == "gelesen" for q in erg["quellen"])
    assert [q["pfad"] for q in erg["quellen"]] == [bp, pw.REGISTER_REL]
    # ALLE Quellen liefen über den Leser (inkl. Auflistung der Baupläne).
    assert leser.gefragt == ["liste_vorhaben", bp, pw.REGISTER_REL]
    # Ohne Leser: unverändert das Dateisystem.
    ohne = {e["id"] for e in pw.wiedervorlage(repo, STICHTAG)["eintraege"]}
    assert ohne == {"SYS-DATEI-01", "PARK-90"}


def test_leser_wirft_quelle_unlesbar_kein_absturz(tmp_path):
    leser = _FakeLeser({
        pw.REGISTER_REL: _REGISTER_KOPF + _reg("PARK-92", "geparkt",
                                               "Review-Datum **2026-09-15**"),
    }, RuntimeError("ls-tree kaputt"))
    erg = pw.wiedervorlage(tmp_path, STICHTAG, leser=leser)
    q = {x["pfad"]: x for x in erg["quellen"]}
    assert _PLAN_REL not in q
    assert q[_NEU_QUELLE]["status"] == "unlesbar"
    assert q[_NEU_QUELLE]["grund"] == "RuntimeError: ls-tree kaputt"
    assert q[pw.REGISTER_REL]["status"] == "gelesen"
    assert _arten(erg, "PARK-92") == [pw.ART_FAELLIG]   # der lesbare Rest zählt weiter


def test_leser_none_heisst_nicht_vorhanden(tmp_path):
    erg = pw.wiedervorlage(tmp_path, STICHTAG, leser=_FakeLeser({}, []))
    assert erg["eintraege"] == []
    q = {x["pfad"]: x for x in erg["quellen"]}
    assert set(q) == {pw.REGISTER_REL}
    assert q[pw.REGISTER_REL]["grund"] == "nicht vorhanden"


def test_schreibt_nichts(tmp_path):
    root = _repo(tmp_path,
                 tickets=[_ticket("SYS-W-01", "geparkt", "Review 2026-09-01")],
                 bauplan=["| W-1 | a | soll | ⏸ Park |\n"],
                 register=[_reg("PARK-08", "geparkt", "Review-Datum **2026-09-01**")],
                 archiv=["| W-ALT | a | soll | ⏸ Park |\n"])
    vorher = {p: (p.stat().st_mtime_ns, p.stat().st_size)
              for p in root.rglob("*") if p.is_file()}
    pw.wiedervorlage(root, STICHTAG)
    nachher = {p: (p.stat().st_mtime_ns, p.stat().st_size)
               for p in root.rglob("*") if p.is_file()}
    assert vorher == nachher


def test_stichtag_pflicht_als_date(tmp_path):
    root = _repo(tmp_path)
    with pytest.raises(TypeError):
        pw.wiedervorlage(root, "2026-10-02")
    with pytest.raises(TypeError):
        pw.wiedervorlage(root, datetime.datetime(2026, 10, 2))


# --- Verträge -----------------------------------------------------------------

def test_importvertrag_wiederverwendete_namen():
    """Laut rot, falls W7C-1 o.ä. die wiederverwendeten Namen umbenennt."""
    import hygiene_checks
    import papier_check
    import papier_pfade
    for mod, namen in (
        (papier_check, ("_F3_REVIEW_RE", "_AUSLOESER_RE", "_ausloeser_fehlt",
                          "_hans_uebersicht_bereich", "_sektion_tabellen")),
        (papier_pfade, ("ist_papier_bauplan",)),
        (hygiene_checks, ("_check22_parse_register",)),
    ):
        for n in namen:
            assert hasattr(mod, n), f"{mod.__name__}.{n} fehlt"


def test_fall_id_enthaelt_art_und_ist_eindeutig(tmp_path):
    root = _repo(tmp_path,
                 bauplan=[_park("SYS-ZWEI-01", "Review 2026-09-01"),
                          "| W-3 | c | kann | ⏸ Park |\n"])
    erg = pw.wiedervorlage(root, STICHTAG)
    f = pw.fall_id(_eintrag(erg, "SYS-ZWEI-01", "review_faellig"))
    bp = _PLAN_ORDNER + "/BAUPLAN_SYS-FIX-01.md"
    assert f == ["park", "bauplan", bp, "SYS-ZWEI-01", "review_faellig", "2026-09-01"]
    ids = [tuple(pw.fall_id(e)) for e in erg["eintraege"]]
    assert len(ids) == len(set(ids))
    schluessel = [(e["quelle"], e["datei"], e["id"], e["art"]) for e in erg["eintraege"]]
    assert len(schluessel) == len(set(schluessel))


def test_ausgabe_form_vertrag(tmp_path):
    root = _repo(tmp_path, bauplan=[_park("SYS-F-01", "Review 2026-09-01")])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert set(erg) == {"stichtag", "quellen", "eintraege"}
    for q in erg["quellen"]:
        assert set(q) == {"pfad", "status", "grund"}
    for e in erg["eintraege"]:
        assert set(e) == {"art", "quelle", "datei", "zeile", "id", "review",
                          "tage_ueber", "ausloeser"}
        assert e["art"] in pw.ARTEN
    json.dumps(erg)                                           # serialisierbar


# --- CLI ----------------------------------------------------------------------

_CLI = os.path.join(_SCRIPTS, "park_wiedervorlage.py")


def _cli(*args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, _CLI, *args], capture_output=True,
                          text=True, encoding="utf-8", env=env)


def test_cli_json_und_text_exit_0(tmp_path):
    root = _repo(tmp_path, bauplan=[_park("SYS-CLI-01", "Auslöser: x · Review 2026-09-01")])
    r = _cli("--root", str(root), "--stichtag", "2026-10-02", "--json")
    assert r.returncode == 0, r.stderr
    erg = json.loads(r.stdout)
    assert [e["art"] for e in erg["eintraege"]] == ["review_faellig"]
    r = _cli("--root", str(root), "--stichtag", "2026-10-02")
    assert r.returncode == 0, r.stderr
    assert "SYS-CLI-01" in r.stdout and "Wiedervorlage fällig (1)" in r.stdout


def test_cli_aufruffehler_exit_2(tmp_path):
    assert _cli("--stichtag", "02.10.2026").returncode == 2
    assert _cli("--root", str(tmp_path / "gibtsnicht")).returncode == 2


# --- GitHub-Tickets mit Marke `geparkt` (W-TS-9 T2, Beispiel 1) -----------------
# Kein echter Netzzugriff: der Abruf wird durch Attrappen ersetzt.

def _gh_ticket(nr, review="2026-10-02", ausloeser="Wenn X eintritt", body=None):
    if body is None:
        body = ("## Grund\nweil\n\n## Nutzen\nviel\n\n## Risiko-wenn-nicht\nwenig\n\n"
                f"## Auslöser\n{ausloeser}\n\n## Review-Datum\n{review}\n")
    return {"number": nr, "title": "t", "body": body, "url": f"https://x/issues/{nr}"}


def _mit_gh(root, tickets, stichtag=STICHTAG):
    return pw.wiedervorlage(root, stichtag, gh_abruf=lambda: tickets)


def test_gh_ticket_faellig_ab_review_datum(tmp_path):
    root = _repo(tmp_path)
    erg = _mit_gh(root, [_gh_ticket(7, "2026-10-02"), _gh_ticket(8, "2026-10-03"),
                         _gh_ticket(9, "2026-09-30")])
    assert _arten(erg, "#7") == ["review_faellig"]            # heute: fällig
    assert _arten(erg, "#8") == []                            # morgen: noch nicht
    e9 = _eintrag(erg, "#9", "review_faellig")
    assert (e9["quelle"], e9["tage_ueber"], e9["review"]) == ("github_ticket", 2, "2026-09-30")
    assert e9["datei"] == "https://x/issues/9" and e9["zeile"] is None
    assert e9["ausloeser"] == "Wenn X eintritt"
    assert any(q["pfad"] == pw.GH_QUELLE_PFAD and q["status"] == "gelesen" for q in erg["quellen"])


def test_gh_ticket_felder_fehlen_oder_unlesbar(tmp_path):
    root = _repo(tmp_path)
    erg = _mit_gh(root, [
        _gh_ticket(1, body="## Grund\nx\n\n"),                                  # nichts
        _gh_ticket(2, review="irgendwann"),                                     # unlesbar
        _gh_ticket(3, review="2026-13-40"),                                     # unmöglich
        _gh_ticket(4, review="<!-- 2026-01-01 -->"),                            # nur Kommentar
        _gh_ticket(5, ausloeser="<!-- Platzhalter -->"),                        # Auslöser leer
    ])
    assert _arten(erg, "#1") == ["ausloeser_fehlt", "review_fehlt"]
    assert _arten(erg, "#2") == ["review_unlesbar"]
    assert _arten(erg, "#3") == ["review_unlesbar"]
    assert _arten(erg, "#4") == ["review_fehlt"]
    assert _arten(erg, "#5") == ["ausloeser_fehlt", "review_faellig"]


def test_gh_ticket_vorlage_unausgefuellt_ist_nicht_faellig(tmp_path):
    vorlage = (pathlib_root() / ".github" / "ISSUE_TEMPLATE" / "geparkt.md").read_text(encoding="utf-8")
    body = vorlage.split("---\n", 2)[2]
    erg = _mit_gh(_repo(tmp_path), [{"number": 5, "title": "t", "body": body, "url": "u"}])
    assert sorted(e["art"] for e in erg["eintraege"] if e["id"] == "#5") == [
        "ausloeser_fehlt", "review_fehlt"]
    for pflicht in ("## Grund", "## Nutzen", "## Risiko-wenn-nicht", "## Auslöser",
                    "## Review-Datum"):
        assert pflicht in body, pflicht
    assert 'labels: "geparkt"' in vorlage


def pathlib_root():
    import pathlib
    return pathlib.Path(_HERE).parent


def test_gh_ohne_abruf_bleibt_alles_beim_alten(tmp_path):
    root = _repo(tmp_path, bauplan=[_park("SYS-A-01", "Review 2026-09-01")])
    erg = pw.wiedervorlage(root, STICHTAG)
    assert all(q["pfad"] != pw.GH_QUELLE_PFAD for q in erg["quellen"])
    assert _arten(erg, "SYS-A-01") == ["ausloeser_fehlt", "review_faellig"]


def test_gh_ticket_und_alte_quellen_nebeneinander(tmp_path):
    root = _repo(tmp_path,
                 bauplan=["| W-3 | c | kann | ⏸ Park · Auslöser: y · Review 2026-09-01 |\n"],
                 register=[_reg("PARK-01", "geparkt", "Review-Datum **2026-09-01**")])
    erg = _mit_gh(root, [_gh_ticket(7)])
    assert {e["quelle"] for e in erg["eintraege"]} == {"bauplan", "park_register", "github_ticket"}
    schluessel = [(e["quelle"], e["datei"], e["id"], e["art"]) for e in erg["eintraege"]]
    assert len(schluessel) == len(set(schluessel))
    assert pw.fall_id(_eintrag(erg, "#7", "review_faellig")) == [
        "park", "github_ticket", "https://x/issues/7", "#7", "review_faellig", "2026-10-02"]


def test_gh_abruf_fehler_bricht_laut_ab_kein_stilles_leer(tmp_path):
    root = _repo(tmp_path)

    def kaputt():
        raise pw.GhFehler("kein Netz")
    with pytest.raises(pw.GhFehler):
        pw.wiedervorlage(root, STICHTAG, gh_abruf=kaputt)


def _fake_run(rc=0, out="[]", err="", exc=None):
    def run(cmd, **kw):
        if exc:
            raise exc
        return subprocess.CompletedProcess(cmd, rc, out, err)
    return run


@pytest.mark.parametrize("fake,teil", [
    (_fake_run(exc=FileNotFoundError("gh")), "nicht startbar"),
    (_fake_run(rc=1, err="could not resolve host"), "could not resolve host"),
    (_fake_run(out="kein json"), "kein JSON"),
    (_fake_run(out="{}"), "keine Liste"),
    (_fake_run(out=json.dumps([{"number": i} for i in range(200)])), "Limit erreicht"),
])
def test_gh_abruf_standard_fehlergrenzen_laut(monkeypatch, fake, teil):
    monkeypatch.setattr(pw.subprocess, "run", fake)
    with pytest.raises(pw.GhFehler, match=teil):
        pw.gh_abruf_standard()


def test_gh_abruf_standard_fragt_marke_geparkt_offen(monkeypatch):
    gesehen = {}

    def run(cmd, **kw):
        gesehen["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0, "[]", "")
    monkeypatch.setattr(pw.subprocess, "run", run)
    assert pw.gh_abruf_standard() == []
    c = gesehen["cmd"]
    assert c[:3] == ["gh", "issue", "list"]
    assert c[c.index("--label") + 1] == "geparkt" and c[c.index("--state") + 1] == "open"
    assert c[c.index("--limit") + 1] == str(pw.GH_LIMIT)


def test_cli_ohne_netz_bricht_laut_ab_exit_1(tmp_path, monkeypatch, capsys):
    root = _repo(tmp_path)
    monkeypatch.setattr(pw.subprocess, "run", _fake_run(rc=1, err="no route to host"))
    assert pw.main(["--root", str(root), "--github", "--stichtag", "2026-10-02"]) == 1
    err = capsys.readouterr().err
    assert "ABBRUCH" in err and "no route to host" in err


def test_cli_faellig_meldung_mit_attrappe(tmp_path, monkeypatch, capsys):
    root = _repo(tmp_path)
    antwort = json.dumps([_gh_ticket(7, "2026-10-02")])
    monkeypatch.setattr(pw.subprocess, "run", _fake_run(out=antwort))
    assert pw.main(["--root", str(root), "--github", "--stichtag", "2026-10-02"]) == 0
    out = capsys.readouterr().out
    assert "Wiedervorlage fällig (1)" in out and "[github_ticket] #7" in out


def test_cli_mit_root_ohne_github_flag_liest_kein_github(tmp_path, monkeypatch, capsys):
    root = _repo(tmp_path)

    def nie(*a, **k):
        raise AssertionError("gh darf nicht laufen")
    monkeypatch.setattr(pw.subprocess, "run", nie)
    assert pw.main(["--root", str(root), "--stichtag", "2026-10-02"]) == 0
    assert "nicht gelesen" in capsys.readouterr().err


def test_cli_standardwurzel_liest_github(monkeypatch, capsys):
    aufrufe = []

    def run(cmd, **kw):
        aufrufe.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "[]", "")
    monkeypatch.setattr(pw.subprocess, "run", run)
    assert pw.main(["--stichtag", "2026-10-02", "--json"]) == 0
    assert aufrufe and aufrufe[0][:3] == ["gh", "issue", "list"]


# --- Marke `geparkt` fehlt auf GitHub: kein Abbruch (Korrekturrunde 1) -----------

@pytest.mark.parametrize("text", ["label 'geparkt' not found", "could not find label: not found label geparkt",
                                  "Unknown label geparkt"])
def test_gh_marke_fehlt_ist_eigene_ausnahme(monkeypatch, text):
    monkeypatch.setattr(pw.subprocess, "run", _fake_run(rc=1, err=text))
    with pytest.raises(pw.GhMarkeFehlt):
        pw.gh_abruf_standard()


def test_gh_netzfehler_ist_nicht_marke_fehlt(monkeypatch):
    monkeypatch.setattr(pw.subprocess, "run", _fake_run(rc=1, err="HTTP 401: Bad credentials"))
    with pytest.raises(pw.GhFehler) as e:
        pw.gh_abruf_standard()
    assert not isinstance(e.value, pw.GhMarkeFehlt)


def test_cli_marke_fehlt_exit_0_hinweis_und_dateiquellen(tmp_path, monkeypatch, capsys):
    root = _repo(tmp_path, bauplan=[_park("SYS-A-01", "Auslöser: x · Review 2026-09-01")])
    monkeypatch.setattr(pw.subprocess, "run", _fake_run(rc=1, err="label 'geparkt' not found"))
    assert pw.main(["--root", str(root), "--github", "--stichtag", "2026-10-02"]) == 0
    cap = capsys.readouterr()
    assert "Marke 'geparkt' auf GitHub noch nicht angelegt" in cap.err
    assert "SYS-A-01" in cap.out and "ABBRUCH" not in cap.err


def test_cli_standardaufruf_ohne_root_marke_fehlt_exit_0(monkeypatch, capsys):
    monkeypatch.setattr(pw.subprocess, "run", _fake_run(rc=1, err="label not found"))
    assert pw.main(["--stichtag", "2026-10-02"]) == 0
    assert "noch nicht angelegt" in capsys.readouterr().err


def test_cli_standardaufruf_ohne_root_netzfehler_exit_1(monkeypatch, capsys):
    monkeypatch.setattr(pw.subprocess, "run", _fake_run(rc=1, err="dial tcp: no such host"))
    assert pw.main(["--stichtag", "2026-10-02"]) == 1
    assert "ABBRUCH" in capsys.readouterr().err


@pytest.mark.parametrize("feld", ["2027-01-01 oder 2026-10-01", "2026-10-011", "x2026-10-01",
                                  "2026-10-01-2", "2026-10-01 2026-10-02"])
def test_gh_review_genau_ein_datum_mit_wortgrenzen(tmp_path, feld):
    body = f"## Auslöser\nx\n\n## Review-Datum\n{feld}\n"
    erg = _mit_gh(_repo(tmp_path), [_gh_ticket(3, body=body)])
    assert _arten(erg, "#3") == ["review_unlesbar"]


def test_gh_review_einzelnes_datum_mit_text_drumherum_ok(tmp_path):
    body = "## Auslöser\nx\n\n## Review-Datum\nam 2026-10-01.\n"
    erg = _mit_gh(_repo(tmp_path), [_gh_ticket(3, body=body)])
    assert _arten(erg, "#3") == ["review_faellig"]
