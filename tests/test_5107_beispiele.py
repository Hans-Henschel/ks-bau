"""Abnahme-Tests Ticket #5107 (Plan `_runtime/5107/BAUPLAN_5107.md` §7): je Beispiel 1-25 ein
Test. Rot heute, wo das Beispiel neues Verhalten verlangt (Auto-Stand als Traeger mit Anker/
Luecke, `Geklaert:`/`Erledigt:`-Form, nachzug-Abschluss-Stand, wartet_marke E2b); Beispiele,
die heutiges Verhalten absichern, bleiben gruen und sind je Test begruendet. Kein Netz, kein
echtes gh: Beispiel 23 faelscht `nachzug._ticket_kommentar`, alles andere ist reine Objekt-
Eingabe. H8/V7/V8: keine Skips, keine Abschwaechung; Verify-RED-Grund steht je Test.
"""
import datetime
import sys
from pathlib import Path

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

import nachzug
import schliessen_gegenprobe as gp
import wartet_marke as wm

# ------------------------------------------------------------------------------------------
# Schnittstelle für den Bau (Plan §4/§5, E1/E2/E2b) — die Tests unten legen sie fest:
#
# 1. `schliessen_gegenprobe.gegenprobe(ticket, heute=None)` bleibt die Schnittstelle; je
#    Kommentar kommt `url` dazu (`https://github.com/Hans-Henschel/kalter-stern/issues/<nr>
#    #issuecomment-<id>`); `_lesen()` braucht `url` je Kommentar (fehlt -> ValueError).
#    - Auto-Stand = Kopf `## Stand <JJJJ-MM-TT> (ticket-<nr>) — fertig gemeldet` UND Zeile
#      `Quelle: FERTIG-Meldung (nachzug)`; er ist Traeger, auch wenn spaetere inhaltliche
#      Kommentare dastehen (PRAXIS-LAUF, Planer-Hinweis).
#    - Anker = letzter Hand-Traeger (`## Stand`/`## Entscheid`, kein Auto-Stand) vor dem
#      Auto-Stand, sonst Ticket-Beginn (dann entfaellt die Anker-Probe); LANDE-TELEMETRIE
#      ist kein Anker.
#    - Luecke = alle inhaltlichen Kommentare nach dem Anker ausser Auto-Staende; ohne
#      `Geklaert:`-Zeile erlaubt sind nur: `PRAXIS-LAUF GRUEN commit=<40|64 hex> datum=… art=…`,
#      `## Halt-Protokoll … · aus` (ohne zurueckgeholt), `## Halt-Protokoll … · semi` nur mit
#      `## Halt-Abhaken … · abgehakt|mitgeschlossen`, `## Halt-Abhaken …`,
#      `Pruef-Stufe: leicht|mittel|schwer · Grund: …`; alles andere -> S5 „ungeklaert“.
#    - `Geklaert: <URL> · <Satz>` hebt die Anker-Sperre (S1/S3/S4/S5, nie S2) bzw. erklaert
#      einen Luecken-Kommentar; die URL muss auf das eigene Ticket und einen vorhandenen
#      Kommentar (Luecke oder Anker) zeigen, der Satz nicht leer sein und mindestens einen
#      GitHub-Beleg-Link (PR, Commit, issuecomment) tragen, sonst S3.
#    - Unveraendert: S1-S4-Wortsperren auf dem Auto-Stand-Text inkl. Geklaert-Saetze,
#      `offene_gruende()` und R4 ueber alle Kommentare, Hand-Staende wie heute.
# 2. `nachzug`: `_mini_melden(cwd, session, marke, text, zweiter)` schreibt nach erfolgreicher
#    Zustellung NUR bei marke == "FERTIG" (nicht BLOCKER/ENTSCHEIDUNG/ZWISCHENSTAND) den
#    Abschluss-Stand als Kommentar ans eigene Ticket — ueber die gh-Naht `_ticket_kommentar`
#    (Body beginnt mit der Kopf-Zeile und traegt `Quelle: FERTIG-Meldung (nachzug)`,
#    `Fertig:`/`Belege:`/`Befunde:` und `Wartet auf Hans: Nichts`; Merker gegen Doppel).
#    Empfohlene Naht: neue Funktion `_abschluss_stand(...)` (Name/Signatur frei).
# 3. `wartet_marke`: beim Bestimmen des Wartet-Zustandes (`wartet_zeile`/`offene_gruende`)
#    werden Auto-Staende uebersprungen, sodass `soll()` die Marke `wartet-auf-hans` bei
#    offener Wartet-Zeile nicht entfernt.
# ------------------------------------------------------------------------------------------

HEUTE = datetime.date(2026, 12, 19)
REPO = "https://github.com/Hans-Henschel/kalter-stern"
PR = REPO + "/pull/5027"
NR = 5107
HALT_X = "halt-20261218T105753_616980Z"
HALT_ZEILE = "7875053653"

HINWEIS_ROT = "Hinweis vom Planer (#4565): Tests rot."
PRUEFER = "Prüfer-Hinweise ungesichtet · Graph-Lauf L · A: Form, B: Beleg, C: Ort · 3"
PRAXIS_GRUEN = "PRAXIS-LAUF GRUEN commit=" + "a" * 64 + " datum=2026-12-19 art=pytest"
PRAXIS_ROT = "PRAXIS-LAUF ROT art=pytest: 2 Tests rot."
LANDE = "LANDE-TELEMETRIE Ticket #5107: gelandet in " + PR + "."


def _url(nr, cid):
    return f"{REPO}/issues/{nr}#issuecomment-{cid}"


def _k(cid, body, nr=NR):
    return {"body": body, "url": _url(nr, cid)}


def _auto(cid, nr=NR, *, geklaert=(), erledigt=(), befunde="keine"):
    """Auto-Stand wortgetreu in der Form aus Plan §4 (Kopf + `Quelle:`-Zeile)."""
    zeilen = [f"## Stand 2026-12-19 (ticket-{nr}) — fertig gemeldet",
              "Quelle: FERTIG-Meldung (nachzug)",
              "Fertig: Reparatur gelandet, Tests grün.",
              "Belege: " + PR,
              "Befunde: " + befunde]
    zeilen.extend(geklaert)
    zeilen.extend(erledigt)
    zeilen.append("Wartet auf Hans: Nichts")
    return _k(cid, "\n".join(zeilen), nr)


def _geklaert(cid, satz, nr=NR):
    return f"Geklärt: {_url(nr, cid)} · {satz}"


def _hand(cid, koerper, nr=NR):
    return _k(cid, f"## Stand 2026-12-19 (ticket-{nr})\n{koerper}", nr)


def _ticket(kommentare, nr=NR):
    return {"number": nr, "title": "T", "body": "", "labels": [], "state": "OPEN",
            "comments": list(kommentare)}


def _urteil(kommentare, nr=NR):
    urteil, kennung, _ = gp.gegenprobe(_ticket(kommentare, nr), HEUTE)
    return urteil, kennung


def test_bsp_01():
    """Beispiel 1: Auto-Stand allein → durch."""
    # Gruen heute und neu: der Auto-Stand passt schon als `## Stand`-Traeger durch die
    # heutige Probe; der Test sichert ab, dass die neue Erkennung ihn nicht strenger macht.
    assert _urteil([_auto(1)]) == ("durch", "")


def test_bsp_02():
    """Beispiel 2: Auto-Stand → `PRAXIS-LAUF GRUEN …` → durch."""
    # Rot heute (E2): der spaetere PRAXIS-LAUF GRUEN ist heute Traeger und sperrt S5;
    # neu ist der Auto-Stand Traeger und die erlaubte Luecken-Form 1 zaehlt als geklaert.
    assert _urteil([_auto(1), _k(2, PRAXIS_GRUEN)]) == ("durch", "")


def test_bsp_03():
    """Beispiel 3: Auto-Stand → `PRAXIS-LAUF ROT …` → S5."""
    # Gruen heute (R1 sperrt S5 am Nicht-Stand-Traeger), neu ueber die Luecke: PRAXIS-LAUF
    # ROT ist keine erlaubte Luecken-Form — fail-closed bleibt.
    assert _urteil([_auto(1), _k(2, PRAXIS_ROT)]) == ("gesperrt", "S5")


def test_bsp_04():
    """Beispiel 4: Auto-Stand → `Hinweis vom Planer …: Tests rot` → S5."""
    # Gruen heute (R1 sperrt S5 am Nicht-Stand-Traeger), neu ueber die Luecke: der Hinweis
    # braucht `Geklaert:` — die S5-Sperre bleibt in jedem Fall bestehen.
    assert _urteil([_auto(1), _k(2, HINWEIS_ROT)]) == ("gesperrt", "S5")


def test_bsp_05():
    """Beispiel 5: `Hinweis vom Planer …: Tests rot` → LANDE-TELEMETRIE → Auto-Stand ohne
    Geklaert → S5."""
    # Rot heute (K1): der Auto-Stand ist heute Traeger und verdeckt den freien Planer-Hinweis
    # (heute "durch"); neu ist der Hinweis eine offene Luecke -> S5.
    assert _urteil([_k(1, HINWEIS_ROT), _k(2, LANDE), _auto(3)]) == ("gesperrt", "S5")


def test_bsp_06():
    """Beispiel 6: wie 5, mit `Geklaert: …#issuecomment-<id des Hinweises> · Fix gelandet in
    https://github.com/<o>/<r>/pull/5027` → durch; ohne Link → S3."""
    hinweis, telemetrie = _k(1, HINWEIS_ROT), _k(2, LANDE)
    # Rot heute im zweiten Ast (Geklaert-Form wird heute nicht geprueft): ohne Beleg-Link
    # sperrt neu S3; der erste Ast (durch mit Link) ist Gruen-Fassung beider Wege.
    assert _urteil([hinweis, telemetrie,
                    _auto(3, geklaert=[_geklaert(1, "Fix gelandet in " + PR)])]) == ("durch", "")
    assert _urteil([hinweis, telemetrie,
                    _auto(4, geklaert=[_geklaert(1, "Fix gelandet")])]) == ("gesperrt", "S3")


def test_bsp_07():
    """Beispiel 7: `## Stand … Offen: Fehlerbehebung · Wartet auf Hans: Nichts` → Auto-Stand
    → S3."""
    # Rot heute (K2): der Auto-Stand ist heute Traeger und verdeckt das `Offen:` des
    # Hand-Stands (heute "durch"); neu sperrt der Anker mit S3 weiter.
    assert _urteil([_hand(1, "Offen: Fehlerbehebung\nWartet auf Hans: Nichts"),
                    _auto(2)]) == ("gesperrt", "S3")


def test_bsp_08():
    """Beispiel 8: wie 7, mit `Geklaert: <Anker-URL> · Fehlerbehebung gelandet in
    https://github.com/<o>/<r>/pull/<N>` → durch."""
    # Gruen heute und neu: mit Geklaert auf die Anker-URL hebt die S3-Sperre — heute durch
    # verdeckten Anker, neu durch die geliehene Aufloesung.
    assert _urteil([_hand(1, "Offen: Fehlerbehebung\nWartet auf Hans: Nichts"),
                    _auto(2, geklaert=[_geklaert(1, "Fehlerbehebung gelandet in " + REPO
                                                 + "/pull/5101")])]) == ("durch", "")


def test_bsp_09():
    """Beispiel 9: `## Stand … Wartet auf Hans: Soll X?` → Auto-Stand mit `Geklaert:
    <Anker-URL> · …` → S2."""
    # Rot heute (E2b/§4): der Auto-Stand verdraengt heute die offene Hans-Frage (heute
    # "durch"); neu sperrt der Anker mit S2 und `Geklaert:` loest S2 nie.
    assert _urteil([_hand(1, "Wartet auf Hans: Soll X?"),
                    _auto(2, geklaert=[_geklaert(1, "Soll X: ja, entschieden im Chat, Beleg "
                                                  + PR)])]) == ("gesperrt", "S2")


def test_bsp_10():
    """Beispiel 10: `Stopp (…)` + `Wartet auf Hans: [halt-x] …` → Auto-Stand ohne
    `Erledigt: halt-x` → S2; mit → durch."""
    stopp = _k(1, f"Stopp (5): Tests rot im Tor.\nWartet auf Hans: [{HALT_X}] Tests im Tor rot")
    # Gruen heute und neu: der benannte Graph-Halt sperrt ueber `offene_gruende()` bis ein
    # `Erledigt: halt-x` ihn beendet — beide Seiten werden hier abgesichert.
    assert _urteil([stopp, _auto(2)]) == ("gesperrt", "S2")
    assert _urteil([stopp, _auto(3, erledigt=["Erledigt: " + HALT_X])]) == ("durch", "")


def test_bsp_11():
    """Beispiel 11: `Prüfer-Hinweise ungesichtet · Graph-Lauf L · … · 3` → Auto-Stand ohne
    Geklaert → S5."""
    # Rot heute (K1): der Auto-Stand ist heute Traeger und verdeckt die ungesichteten
    # Pruefer-Hinweise (heute "durch"); neu sind sie eine offene Luecke -> S5.
    assert _urteil([_k(1, PRUEFER), _auto(2)]) == ("gesperrt", "S5")


def test_bsp_12():
    """Beispiel 12: wie 11, mit `Geklaert: <URL> · Sichtung C/C/D in
    https://github.com/<o>/<r>/pull/4843` → durch."""
    # Gruen heute und neu: mit Geklaert (Zuordnung zum Hinweis + Beleg-Link) ist die Luecke
    # geklaert — heute durch verdeckten Traeger, neu durch die geliehene Aufloesung.
    assert _urteil([_k(1, PRUEFER),
                    _auto(2, geklaert=[_geklaert(1, "Sichtung C/C/D in " + REPO
                                                  + "/pull/4843")])]) == ("durch", "")


def test_bsp_13():
    """Beispiel 13: wie 11, mit `Geklaert: <URL> · gesichtet` (ohne Link) → S3."""
    # Rot heute: die Geklaert-Form wird heute nicht geprueft (heute "durch"); ohne Beleg-Link
    # sperrt neu S3.
    assert _urteil([_k(1, PRUEFER),
                    _auto(2, geklaert=[_geklaert(1, "gesichtet")])]) == ("gesperrt", "S3")


def test_bsp_14():
    """Beispiel 14: `## Halt-Protokoll … · aus` → Auto-Stand → durch."""
    # Gruen heute und neu: das aus-Halt-Protokoll ist erlaubte Luecken-Form 2 und sperrt
    # nicht — Kopfform vertragstreu an halte_tafel._KOPF_PROTOKOLL.
    protokoll = _k(1, "## Halt-Protokoll 2026-12-19 (ticket-5107) — sitzung · aus")
    assert _urteil([protokoll, _auto(2)]) == ("durch", "")


def test_bsp_15():
    """Beispiel 15: `## Halt-Protokoll … · semi` → Auto-Stand → S5; mit `## Halt-Abhaken …
    Zeile <id> · abgehakt` dazwischen → durch."""
    protokoll = _k(HALT_ZEILE, "## Halt-Protokoll 2026-12-19 (ticket-5107) — sitzung · semi")
    abhaken = _k(2, f"## Halt-Abhaken 2026-12-19 (ticket-5107) — Zeile {HALT_ZEILE} · abgehakt")
    # Rot heute im ersten Ast (K1): semi ohne Abhaken verdeckt der Auto-Stand heute (heute
    # "durch"); neu sperrt S5. Mit Abhaken (Ast 2) ist die Luecke geklaert -> durch.
    assert _urteil([protokoll, _auto(3)]) == ("gesperrt", "S5")
    assert _urteil([protokoll, abhaken, _auto(4)]) == ("durch", "")


def test_bsp_16():
    """Beispiel 16: `## Halt-Protokoll … · aus` → `## Halt-Abhaken … · zurueckgeholt` →
    Auto-Stand → S5."""
    protokoll = _k(HALT_ZEILE, "## Halt-Protokoll 2026-12-18 (ticket-5107) — sitzung · aus")
    abhaken = _k(2, f"## Halt-Abhaken 2026-12-19 (ticket-5107) — Zeile {HALT_ZEILE} · zurückgeholt")
    # Rot heute (K1): das zurueckgeholte aus-Halt ist heute verdeckt (heute "durch"); neu
    # macht der zurueckgeholt-Abhaken die Form 2 ungueltig -> S5.
    assert _urteil([protokoll, abhaken, _auto(3)]) == ("gesperrt", "S5")


def test_bsp_17():
    """Beispiel 17: `## Handgriff-Vorbereitung …` → Auto-Stand → S5; mit Geklaert → durch
    (Tor bei `ende` bleibt)."""
    handgriff = _k(1, "## Handgriff-Vorbereitung 2026-12-19 (ticket-5107)\n"
                      "Zeile am Issue ablegen (Bot-Antrag)")
    # Rot heute im ersten Ast (K1): der Handgriff ist heute verdeckt (heute "durch"); neu
    # sperrt S5. Mit Geklaert (Ast 2) ist die Luecke geklaert -> durch; das Tor bei `ende`
    # bleibt von der Gegenprobe unberuehrt.
    assert _urteil([handgriff, _auto(2)]) == ("gesperrt", "S5")
    assert _urteil([handgriff,
                    _auto(3, geklaert=[_geklaert(1, "Handgriff als Bot-Antrag abgelegt, Beleg "
                                                    + PR)])]) == ("durch", "")


def test_bsp_18():
    """Beispiel 18: `Geklaert: https://github.com/<o>/<r>/issues/<fremde nr>#issuecomment-1 ·
    …` → S5."""
    # Rot heute: die Geklaert-Zuordnung wird heute nicht geprueft (heute "durch"); eine URL
    # auf ein fremdes Ticket weist keinen Kommentar der eigenen Luecke zu -> S5.
    fremd = f"Geklärt: {_url(9999, 1)} · Fix gelandet in {PR}"
    assert _urteil([_auto(1, geklaert=[fremd])]) == ("gesperrt", "S5")


def test_bsp_19():
    """Beispiel 19: Auto-Stand mit Geklaert-Satz „Stopp war Infrastruktur“ → S2."""
    # Gruen heute und neu: die Wortsperre `Stopp` greift am Traeger-Text inkl. Geklaert-Saetze
    # (heute wie neu fail-closed S2).
    satz = f"Geklärt: {_url(NR, 1)} · Stopp war Infrastruktur, Beleg {PR}"
    assert _urteil([_auto(1, geklaert=[satz])]) == ("gesperrt", "S2")


def test_bsp_20():
    """Beispiel 20: Auto-Stand mit „Befunde: Messung offen“ → S4."""
    # Gruen heute und neu: offene Messung im Auto-Stand-Text sperrt S4 (fail-closed bleibt).
    assert _urteil([_auto(1, befunde="Messung offen")]) == ("gesperrt", "S4")


def test_bsp_21():
    """Beispiel 21: Hand-Stand Nichts hinter Planer-Hinweis → durch."""
    # Gruen heute und neu: ohne Auto-Stand gilt der heutige Weg weiter (Traeger = Hand-Stand,
    # der Planer-Hinweis dahinter sperrt nicht).
    assert _urteil([_k(1, HINWEIS_ROT), _hand(2, "Wartet auf Hans: Nichts")]) == ("durch", "")


def test_bsp_22():
    """Beispiel 22: Nur LANDE-TELEMETRIE, keine FERTIG-Meldung → S5."""
    # Gruen heute und neu: nur Maschinenzeilen -> kein inhaltlicher Traeger -> S5.
    assert _urteil([_k(1, LANDE)]) == ("gesperrt", "S5")


def test_bsp_23(tmp_path, monkeypatch):
    """Beispiel 23: Stop-Hook mit BLOCKER → kein Auto-Stand."""
    # Rot heute (E1): der Abschluss-Stand fehlt ganz — der FERTIG-Gegenast faengt das fehlende
    # Verhalten, der BLOCKER-Ast haelt die Regel "nur bei FERTIG" fest.
    ordner = tmp_path / "5107"
    ordner.mkdir()
    (ordner / "Auftrag.md").write_text(
        "# Auftrag zu Ticket #5107: Probe\n\n## Erster Schritt\nStarter-Ticket: #4565\n",
        encoding="utf-8")
    monkeypatch.setenv(nachzug.MERK_ORDNER_ENV, str(tmp_path / "merk"))
    ruefe = []

    def fake_kommentar(ordner_, cwd, betreff, koerper, fehler=None, *, kopf=None, nr=None):
        ruefe.append((nr, betreff, koerper, kopf or ""))
        return "geschrieben"

    monkeypatch.setattr(nachzug, "_ticket_kommentar", fake_kommentar)

    # Die neue GitHub-Planer-Lesung findet keine Zeile; Starter-Ticket bleibt Ziel.
    def issue_lesen(befehl, **kwargs):
        assert befehl[1:] == ["issue", "view", "5107", "--repo",
                              "Hans-Henschel/kalter-stern", "--json", "body"]
        return nachzug.subprocess.CompletedProcess(befehl, 0, stdout='{"body": ""}')

    monkeypatch.setattr(nachzug.subprocess, "run", issue_lesen)

    blockertext = "BLOCKER: gh-Schreibaufruf endete mit Exit 1; Meldung nicht zugestellt."
    nachzug._mini_melden(ordner, "test-sitzung-bsp23", "BLOCKER", blockertext, False)
    assert ruefe, "BLOCKER-Ast: der Uebergabe-Kommentar ueber _ticket_kommentar fehlt"
    assert all(not k[2].startswith("## Stand ") for k in ruefe)
    assert all("Quelle: FERTIG-Meldung (nachzug)" not in k[2] for k in ruefe)

    ruefe.clear()
    bericht = ("FERTIG: Reparatur gelandet.\n"
               "Ergebnis: Gegenprobe sperrt sauber gelandete Tickets nicht mehr.\n"
               "Befunde: keine\n"
               "Belege: " + PR + "\n")
    nachzug._mini_melden(ordner, "test-sitzung-bsp23", "FERTIG", bericht, False)
    auto = [k for k in ruefe if k[2].startswith("## Stand ")
            and "Quelle: FERTIG-Meldung (nachzug)" in k[2]]
    assert len(auto) == 1, "FERTIG-Ast: genau ein Auto-Stand ans eigene Ticket erwartet"
    assert auto[0][0] in (None, "5107"), "Auto-Stand geht ans eigene Ticket, nicht ans Starter"
    assert "Wartet auf Hans: Nichts" in auto[0][2]
    assert "Fertig: Gegenprobe sperrt sauber gelandete Tickets nicht mehr." in auto[0][2]


def test_bsp_24():
    """Beispiel 24: `## Stand … Wartet auf Hans: Soll X?` (unbenannt) → Auto-Stand → Marke
    `wartet-auf-hans` bleibt, Gegenprobe S2."""
    # Rot heute (E2b): der Auto-Stand traegt `Wartet auf Hans: Nichts` und verdraengt heute
    # die unbenannte offene Frage — `wartet_zeile` liest heute NICHTS und `soll()` wuerde die
    # Marke entfernen; die Gegenprobe liest heute "durch". Neu bleibt die Frage sichtbar.
    kommentare = [_hand(1, "Wartet auf Hans: Soll X?"), _auto(2)]
    zustand, _, inhalt = wm.wartet_zeile("", kommentare)
    assert zustand == wm.OFFEN, "der Auto-Stand wird uebersprungen, die Frage bleibt offen"
    assert "Soll X?" in inhalt
    assert wm.soll(zustand, True) is None, "die Marke wartet-auf-hans bleibt stehen"
    assert _urteil(kommentare) == ("gesperrt", "S2")


def test_bsp_25():
    """Beispiel 25: Ticket ohne Hand-Stand, Luecke leer → Auto-Stand → durch."""
    # Gruen heute und neu: ohne Hand-Traeger entfaellt die Anker-Probe (Anker =
    # Ticket-Beginn), die Luecke ist leer -> durch.
    assert _urteil([_k(1, LANDE), _auto(2)]) == ("durch", "")
