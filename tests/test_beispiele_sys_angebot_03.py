"""Beispiel-Tests zu SYS-ANGEBOT-03 (#2097): Gegenprobe vor dem Angebot "schließen".

Geschrieben VOR dem Bau (Test-Schreiber, WFB-BEISPIELE-01). Quelle der Beispiele:
`BAUPLAN_SYS-ANGEBOT-03.md` (Archiv), `### Beispiele zur Abnahme`.

- E1-Beispiele: `scripts/schliessen_gegenprobe.py`, `gegenprobe(ticket, heute)` -> `(urteil, kennung, beleg)`;
  `ticket` hat die Form von `gh issue view --json title,body,comments,labels,state`.
- E2-Beispiele: `ticket_sitzung lage <nr> --angebote` mit gefaelschtem `_gh` (kein Netz) und
  `KS_ANGEBOTE_MERK_ORDNER` in `tmp_path`.

Nicht als Test abgebildet: Beispiel 15 (Verweis auf `tests/test_ruhe.py` und `tests/test_nachzug.py:388-509`,
laufen unveraendert) und Beispiel 16 (Trockenlauf E3 von Hand gegen echte Tickets).
"""
import datetime
import sys
from pathlib import Path

import pytest

from test_ticket_sitzung import LageGh, _angebote, _eltern, _lage, _pr_gemergt

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert die Hilfen aus tests/test_ticket_sitzung.py, dessen Tests Kindprozesse (git, ticket_sitzung) starten",
    zustaendig="SYS-ANGEBOT-03 #2097",
)

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
HEUTE = datetime.date(2026, 11, 16)
KENNUNGEN = {"S1", "S2", "S3", "S4", "S5"}
KONTO = "hanshenschel2001-ops"


# --- Fixtures: Ticket-Dicts in der Form von `gh issue view --json title,body,comments,labels,state` ----------

def _kommentar(body, i):
    return {"author": {"login": KONTO}, "body": body, "createdAt": "2026-11-13T%02d:00:00Z" % (8 + i)}


def _gh_ticket(nr, bodies, state="OPEN", titel="T"):
    return {"number": nr, "title": titel, "body": "", "labels": [], "state": state,
            "comments": [_kommentar(b, i) for i, b in enumerate(bodies)]}


def _stand(nr, wartet="Nichts", als_naechstes=None, offen=None, fertig="Test grün, Zweig gepusht.", extra=()):
    zeilen = ["## Stand 2026-11-13 (ticket-%s)" % nr, "Fertig: %s" % fertig, "Wartet auf Hans: %s" % wartet]
    if offen is not None:
        zeilen.append("Offen: %s" % offen)
    if als_naechstes is not None:
        zeilen.append("Als Nächstes: %s" % als_naechstes)
    zeilen.extend(extra)
    return "\n".join(zeilen) + "\n"


def _entscheid(wortlaut, wartet="Nichts"):
    return "## Entscheid 2026-11-14 (ticket-1)\nWortlaut: %s\nWartet auf Hans: %s\n" % (wortlaut, wartet)


TELEMETRIE = "LANDE-TELEMETRIE Ticket #1966: kein Pflicht-Testlauf (leere Testauswahl). PR #2067."
GRAPH_LAUF = "Graph-Lauf 2026-11-13: Knoten abgeschlossen, keine offene Frage."
STAND_NACH_LANDEN = _stand(1966, als_naechstes="Übergabe.md füllen und `landen 1966`.")   # Beispiel 4


@pytest.fixture(autouse=True)
def _protokoll_in_tmp(monkeypatch, tmp_path):
    """Protokoll `plan/_runtime/angebote_gegenprobe.log` nie ins Repo schreiben (Umleitung: KS_ANGEBOTE_GEGENPROBE_LOG)."""
    monkeypatch.setenv("KS_ANGEBOTE_GEGENPROBE_LOG", str(tmp_path / "angebote_gegenprobe.log"))


@pytest.fixture(autouse=True)
def _orca_zustand_attrappe(monkeypatch):
    """E7.12f (ii): Orca-Zustand fuer die Beispiele als Attrappe - kein echter git-/Orca-Aufruf.

    Keine Ticket-Worktrees und nichts arbeitet; die Angebote dieser Beispiele bleiben damit
    unveraendert (der Orca-Schritt nach der Gegenprobe traegt nichts hinzu)."""
    import orca_ticket
    monkeypatch.setattr(orca_ticket, "worktrees", lambda naht, zeit=None, lesend=False: [])
    monkeypatch.setattr(orca_ticket, "arbeitende_sitzungen",
                        lambda naht, ordner, zeit=None: [])


def _gp():
    """Bausteins-Import erst im Test: heute scheitert er (Modul fehlt), jeder Test ist einzeln rot."""
    if str(SKRIPTE) not in sys.path:
        sys.path.insert(0, str(SKRIPTE))
    import schliessen_gegenprobe
    return schliessen_gegenprobe


def _urteil(bodies, state="OPEN"):
    urteil, kennung, beleg = _gp().gegenprobe(_gh_ticket(1966, bodies, state), HEUTE)
    assert urteil in ("durch", "gesperrt")
    if urteil == "gesperrt":
        assert kennung in KENNUNGEN
    assert isinstance(beleg, str)
    return urteil, kennung


def _baum(kinder, gemergt=True):
    """Eltern #100 mit Unter-Tickets {nr: [Kommentar-Texte]}; offen, PR gemergt -> Vorschlag "schließen"."""
    tickets = {"100": _eltern([(nr, "OPEN") for nr in kinder])}
    for nr, bodies in kinder.items():
        tickets[str(nr)] = _gh_ticket(nr, bodies)
    return GhMitLeseFehler(tickets=tickets, prs=[_pr_gemergt(nr) for nr in kinder] if gemergt else [])


class GhMitLeseFehler(LageGh):
    """Wie LageGh; `issue view` einer Nummer in `kaputt` bricht laut ab (wie das echte `_gh`)."""

    def __init__(self, *args, kaputt=(), **kw):
        super().__init__(*args, **kw)
        self.kaputt = {str(k) for k in kaputt}

    def __call__(self, *args):
        if args[:2] == ("issue", "view") and args[2] in self.kaputt:
            self.aufrufe.append(args)
            sys.exit("ABBRUCH: `gh issue view` fehlgeschlagen: Netz weg")
        return super().__call__(*args)


# --- Beispiel 1 (E1): Stand mit "Wartet auf Hans: Nichts", ohne "Als Nächstes" (Vorbild #1972) ---------------

def test_beispiel_1_stand_nichts_ohne_als_naechstes_ist_durch():
    """Beispiel 1: letzter inhaltlicher Kommentar = Stand mit Wartet auf Hans: Nichts, ohne Als Nächstes."""
    assert _urteil([_stand(1972)])[0] == "durch"


def test_beispiel_1_entscheid_loest_offenen_stand_ab_ist_durch():
    """Beispiel 1 (Vorbild #1972): Entscheid "Nichts" löst einen älteren Stand mit offener Frage ab; danach nur Telemetrie."""
    alt = _stand(1972, wartet="Hans: zwei Formulierungen schärfen?", als_naechstes="nach Hans' Wort schärfen, dann landen.")
    assert _urteil([alt, _entscheid("Schärfen und landen"), TELEMETRIE])[0] == "durch"


# --- Beispiel 1 (E2): Angebot "schließen" steht im Hook-Text ----------------------------------------------------

def test_beispiel_1_lage_angebote_zeigt_schliessen_fuer_sauberen_stand(monkeypatch, capsys, tmp_path):
    """Beispiel 1: `lage <eltern> --angebote` zeigt "Angebot fällig (schließen): #<nr>" bei sauberem Stand."""
    gh = _baum({11: [_stand(11)]})
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert (rc, err) == (0, "")
    assert out == "Angebot fällig (schließen): #11\n"


# --- Beispiel 2: Als Nächstes nennt weitere Etappe / Ablese-Termin (Vorbild #1506) ---------------------------------

BSP2_FAELLE = {
    "etappe_sobald_termin": "W3-E2 sobald je Zelle 30 Läufe vorliegen; Ablese-Termin 2026-11-18",
    "nur_etappe": "E2 bauen",
    "nur_ablese_termin": "Ablese-Termin 2026-11-18",
}


@pytest.mark.parametrize("als_naechstes", list(BSP2_FAELLE.values()), ids=list(BSP2_FAELLE))
def test_beispiel_2_als_naechstes_etappe_oder_termin_sperrt(als_naechstes):
    """Beispiel 2: Als Nächstes nennt weitere Etappe oder Ablese-Termin -> gesperrt (Plan-Tabelle #1506: S3/S4)."""
    urteil, kennung = _urteil([_stand(1506, als_naechstes=als_naechstes)])
    assert urteil == "gesperrt" and kennung in ("S3", "S4")


def test_beispiel_2_lage_angebote_ticket_fehlt_und_einziges_gibt_keine_zeile(monkeypatch, capsys, tmp_path):
    """Beispiel 2: das gesperrte Ticket fehlt im Angebot; war es das einzige, kommt keine Zeile."""
    gh = _baum({11: [_stand(11, als_naechstes=BSP2_FAELLE["etappe_sobald_termin"])]})
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert (rc, out, err) == (0, "", "")


def test_beispiel_2_lage_angebote_nur_das_saubere_geschwister_bleibt(monkeypatch, capsys, tmp_path):
    """Beispiel 2: neben einem gesperrten Ticket bleibt das saubere im Angebot."""
    gh = _baum({11: [_stand(11, als_naechstes=BSP2_FAELLE["etappe_sobald_termin"])], 12: [_stand(12)]})
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == "Angebot fällig (schließen): #12\n"


# --- Beispiel 3: "Stopp" als letzter Kommentar oder Hans' Bescheid "bleibt offen" (Vorbilder #1750, #495) -------

def test_beispiel_3_stopp_als_letzter_kommentar_sperrt():
    """Beispiel 3 (Vorbild #1750): letzter inhaltlicher Kommentar ist ein "Stopp"."""
    stopp = "Stopp (5): Hans entscheidet: E2 trotzdem landen oder zurücknehmen.\n"
    assert _urteil([_stand(1750), stopp])[0] == "gesperrt"


def test_beispiel_3_stand_traegt_bleibt_offen_sperrt_mit_s2():
    """Beispiel 3 (Vorbild #495): der Stand-Kommentar trägt Hans' Bescheid "bleibt offen" (R4: S2)."""
    stand = _stand(495, extra=["Hans: 495 bleibt offen."])
    assert _urteil([stand]) == ("gesperrt", "S2")


@pytest.mark.parametrize("bodies", [
    [_stand(11), "Stopp (5): Hans entscheidet: E2 trotzdem landen oder zurücknehmen.\n"],
    [_stand(11, extra=["Hans: 11 bleibt offen."])],
], ids=["stopp", "bleibt_offen"])
def test_beispiel_3_lage_angebote_kein_schliessen_dafuer(monkeypatch, capsys, tmp_path, bodies):
    """Beispiel 3: kein "schließen"-Angebot für Stopp-Ticket und für "bleibt offen"-Ticket."""
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, _baum({11: bodies}))
    assert (rc, out, err) == (0, "", "")


# --- Beispiel 4: enge Abschluss-Ausnahme (Vorbild #1966) -----------------------------------------------------

def test_beispiel_4_nur_telemetrie_und_graph_lauf_nach_dem_stand_bleibt_durch():
    """Beispiel 4: nach dem Stand nur LANDE-TELEMETRIE/Graph-Lauf; Als Nächstes: Übergabe.md füllen und `landen 1966`."""
    assert _urteil([STAND_NACH_LANDEN, TELEMETRIE, GRAPH_LAUF])[0] == "durch"


def test_beispiel_4_landen_mit_nummer_allein_ist_durch():
    """Beispiel 4 (Plan, Ergebnis-Absatz): "Als Nächstes: landen 7" geht durch."""
    assert _urteil([_stand(7, als_naechstes="landen 7")])[0] == "durch"


def test_beispiel_4_lage_angebote_angebot_bleibt_bestehen(monkeypatch, capsys, tmp_path):
    """Beispiel 4: das Angebot bleibt bestehen (enge Abschluss-Ausnahme)."""
    gh = _baum({11: [STAND_NACH_LANDEN, TELEMETRIE, GRAPH_LAUF]})
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == "Angebot fällig (schließen): #11\n"


# --- Beispiel 5: "E2 implementieren und landen" -------------------------------------------------------------

def test_beispiel_5_etappe_und_bau_verb_sperrt_auch_mit_landen():
    """Beispiel 5: Als Nächstes: E2 implementieren und landen -> gesperrt (Kennung und Bau-Verb; "landen" genügt nie)."""
    assert _urteil([_stand(1966, als_naechstes="E2 implementieren und landen")])[0] == "gesperrt"


# --- Beispiel 6: Nachziehen, Messung, Datum ----------------------------------------------------------------

BSP6_FAELLE = {
    "landen5_danach_E3_nachziehen": "`landen 5`, danach E3 nachziehen",
    "landen_und_messung_am_datum": "landen und Messung am 2026-12-01 ablesen",
}


@pytest.mark.parametrize("als_naechstes", list(BSP6_FAELLE.values()), ids=list(BSP6_FAELLE))
def test_beispiel_6_nachziehen_messung_datum_sperrt(als_naechstes):
    """Beispiel 6: Als Nächstes mit Nachziehen / Messung / Datum -> gesperrt, trotz "landen"."""
    assert _urteil([_stand(1966, als_naechstes=als_naechstes)])[0] == "gesperrt"


# --- Beispiel 7: S1 im Fließtext ---------------------------------------------------------------------------

BSP7_FAELLE = {
    "e1_gelandet_e2_steht_aus": "E1 gelandet; E2 steht noch aus",
    "teil_landung_nur_e1": "Teil-Landung: nur E1",
}


@pytest.mark.parametrize("fliesstext", list(BSP7_FAELLE.values()), ids=list(BSP7_FAELLE))
def test_beispiel_7_teil_landung_im_fliesstext_sperrt_mit_s1(fliesstext):
    """Beispiel 7: Wartet auf Hans: Nichts, aber im Fließtext Teil-Landung / offene Etappe -> gesperrt (S1)."""
    assert _urteil([_stand(1966, fertig=fliesstext)]) == ("gesperrt", "S1")


# --- Beispiel 8: jede Kennung muss als erledigt ausgewiesen sein ------------------------------------------

@pytest.mark.parametrize("fertig", ["E1 gelandet. E2 benötigt noch Umsetzung.", "E1 gelandet und E2 offen"],
                         ids=["e2_benoetigt_umsetzung", "e1_gelandet_und_e2_offen"])
def test_beispiel_8_kennung_ohne_erledigt_wort_sperrt(fertig):
    """Beispiel 8: Stand wie Beispiel 4, aber eine genannte Etappe ist nicht als erledigt ausgewiesen -> gesperrt."""
    stand = _stand(1966, fertig=fertig, als_naechstes="Übergabe.md füllen und `landen 1966`.")
    assert _urteil([stand])[0] == "gesperrt"


def test_beispiel_8_alle_kennungen_gelandet_sperrt_nicht():
    """Beispiel 8: "E1 gelandet. E2 gelandet." sperrt nicht."""
    stand = _stand(1966, fertig="E1 gelandet. E2 gelandet.", als_naechstes="Übergabe.md füllen und `landen 1966`.")
    assert _urteil([stand])[0] == "durch"


# --- Beispiel 9: Offen-Abschnitt sperrt immer ---------------------------------------------------------------

@pytest.mark.parametrize("stand", [
    _stand(1966, offen="E2 bauen"),
    _stand(1966, offen="landen"),
    _stand(1966, extra=["Nächster Schritt: E2 bauen"]),
], ids=["offen_e2_bauen", "offen_landen", "naechster_schritt_e2_bauen"])
def test_beispiel_9_offen_abschnitt_mit_inhalt_sperrt_immer(stand):
    """Beispiel 9: "Offen: E2 bauen", "Offen: landen" (auch mit Abschluss-Wort), "Nächster Schritt: E2 bauen" -> gesperrt."""
    assert _urteil([stand])[0] == "gesperrt"


@pytest.mark.parametrize("leer", ["nichts", "—"], ids=["nichts", "gedankenstrich"])
def test_beispiel_9_offen_nichts_oder_strich_sperrt_nicht(leer):
    """Beispiel 9: "Offen: nichts" oder "Offen: —" sperrt nicht."""
    assert _urteil([_stand(1966, offen=leer)])[0] == "durch"


# --- Beispiel 10: Klammer und Kennung (Vorbild #1588, bekannter Fail-closed-Fall) ----------------------------

def test_beispiel_10_klammer_mit_kennung_sperrt():
    """Beispiel 10: Als Nächstes mit Klammer und Kennung (E12/E13) -> gesperrt (Fail-closed; Folge: Hans tippt `lage`)."""
    text = "Mini #1358 entscheidet Abschluss (Antrag mit Refs, E12/E13 liegen bei #1358)"
    assert _urteil([_stand(1588, als_naechstes=text)])[0] == "gesperrt"


# --- Beispiel 11: kein Stand/Entscheid nach der Landung (Vorbild #2010) ------------------------------------

BSP11_FAELLE = {
    "keine_kommentare": [],
    "nur_telemetrie": [TELEMETRIE],
    "stopp_nicht_gelandet_dann_telemetrie": ["Stopp (5): nicht gelandet.\n", TELEMETRIE, GRAPH_LAUF],   # Vorbild #2010 (S5)
}


@pytest.mark.parametrize("bodies", list(BSP11_FAELLE.values()), ids=list(BSP11_FAELLE))
def test_beispiel_11_ohne_stand_oder_entscheid_gesperrt_mit_s5(bodies):
    """Beispiel 11: kein "## Stand"/"## Entscheid"-Kommentar nach der Landung -> gesperrt (R1, S5)."""
    assert _urteil(bodies) == ("gesperrt", "S5")


def test_beispiel_11_stopp_mit_hans_frage_dann_telemetrie_gesperrt():
    """Beispiel 11 (Vorbild #1750, Plan-Tabelle: S2): Stopp mit Hans-Entscheid, danach nur Telemetrie; Kennung nicht überbestimmt."""
    bodies = ["Stopp: Hans entscheidet: E2 trotzdem landen oder zurücknehmen.\n", TELEMETRIE, GRAPH_LAUF]
    assert _urteil(bodies)[0] == "gesperrt"


def test_beispiel_11_lage_angebote_kein_schliessen(monkeypatch, capsys, tmp_path):
    """Beispiel 11: kein "schließen"-Angebot für ein Ticket, dessen einziger Kommentar die Landetelemetrie ist."""
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, _baum({11: [TELEMETRIE]}))
    assert (rc, out, err) == (0, "", "")


# --- Beispiel 12 (E2): gh-Fehler bei einem "schließen"-Kandidaten --------------------------------------------

def _gemischt(kaputt):
    """Eltern #100: #11 "schließen" (PR gemergt), #21 "öffnen" (kein PR); `issue view` von `kaputt` bricht ab."""
    tickets = {"100": _eltern([(11, "OPEN"), (21, "OPEN")]), "11": _gh_ticket(11, [_stand(11)]),
               "21": _gh_ticket(21, [])}
    return GhMitLeseFehler(tickets=tickets, prs=[_pr_gemergt(11)], kaputt=kaputt)


def test_beispiel_12_gh_fehler_laute_zeile_oeffnen_bleibt_nichts_gemerkt(monkeypatch, capsys, tmp_path):
    """Beispiel 12: Fehler bei `gh issue view` des schließen-Kandidaten -> laute Zeile, kein schließen, öffnen unverändert, keine Merk-Datei."""
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, _gemischt(kaputt=[11]))
    assert rc == 0
    assert any(z.startswith("Angebote: Gegenprobe für #11 nicht gelesen (") for z in out.splitlines())
    assert "Angebot fällig (schließen)" not in out
    assert "Angebot fällig (öffnen): #21" in out.splitlines()
    assert not (tmp_path / "merk" / "angebote_merk_100.json").exists()


def test_beispiel_12_naechster_weckruf_versucht_es_neu(monkeypatch, capsys, tmp_path):
    """Beispiel 12: nichts gemerkt -> gleicher Baum, gleicher Fingerabdruck; 2. Lauf liest gh, "schließen" erscheint."""
    merk = tmp_path / "merk" / "angebote_merk_100.json"
    _angebote(monkeypatch, capsys, tmp_path, _gemischt(kaputt=[11]))
    assert not merk.exists()                                                  # Lauf 1 hat nichts gemerkt
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, _gemischt(kaputt=[]))
    assert rc == 0 and out == "Angebot fällig (schließen): #11\nAngebot fällig (öffnen): #21\n"
    assert merk.exists()                                                      # erst jetzt gemerkt


def test_beispiel_12_fehler_bleibt_auf_den_kandidaten_begrenzt(monkeypatch, capsys, tmp_path):
    """Beispiel 12 (Ebene B, "lokale Fassung"): ein zweiter schließen-Kandidat ohne Fehler bleibt im Angebot."""
    tickets = {"100": _eltern([(11, "OPEN"), (12, "OPEN")]), "11": _gh_ticket(11, [_stand(11)]),
               "12": _gh_ticket(12, [_stand(12)])}
    gh = GhMitLeseFehler(tickets=tickets, prs=[_pr_gemergt(11), _pr_gemergt(12)], kaputt=[11])
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0
    assert any(z.startswith("Angebote: Gegenprobe für #11 nicht gelesen (") for z in out.splitlines())
    assert "Angebot fällig (schließen): #12" in out.splitlines()


# --- Beispiel 13: Aufhebung älterer Treffer; Angebot genau einmal ------------------------------------------

@pytest.mark.parametrize("alt", [
    _stand(1882, als_naechstes=None, fertig="gelandet, Messung offen"),
    _stand(1882, fertig="gelandet", extra=["Hans 2026-11-13: ruht das Ticket."]),
], ids=["messung_offen", "ruht"])
def test_beispiel_13_neuer_sauberer_stand_hebt_aelteren_treffer_auf(alt):
    """Beispiel 13: älterer Stand "Messung offen"/"ruht", danach neuer Stand mit Nichts, ohne Offen/Als Nächstes -> durch."""
    assert _urteil([alt, _stand(1882, fertig="alles erledigt.")])[0] == "durch"


def test_beispiel_13_hans_entscheid_bleibt_offen_sperrt_auch_hinter_sauberem_stand():
    """Beispiel 13: Hans-Entscheid "bleibt offen" sperrt weiter, auch hinter einem späteren sauberen Stand."""
    alt = _entscheid("495 bleibt offen")
    assert _urteil([alt, _stand(495)])[0] == "gesperrt"


@pytest.mark.parametrize("spaeter", ["schließen", "aufgehoben"])
def test_beispiel_13_spaeterer_entscheid_schliessen_oder_aufgehoben_hebt_auf(spaeter):
    """Beispiel 13: bis ein späterer Entscheid "schließen" oder "aufgehoben" sagt -> dann durch."""
    bodies = [_entscheid("495 bleibt offen"), _stand(495), _entscheid(spaeter)]
    assert _urteil(bodies)[0] == "durch"


def test_beispiel_13_stand_aendert_sich_angebot_genau_einmal(monkeypatch, capsys, tmp_path):
    """Beispiel 13: gesperrt -> Stand ändert sich -> Angebot genau einmal (Fingerabdruck wie #1851), danach nicht mehr."""
    gh = _baum({11: [_stand(11, als_naechstes="E3 bauen")]})
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert (rc, out) == (0, "")                                              # gesperrt: nichts
    gh.tickets["11"]["comments"].append(_kommentar(_stand(11), 5))           # neuer, sauberer Stand
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert (rc, out) == (0, "Angebot fällig (schließen): #11\n")             # genau einmal
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert (rc, out) == (0, "")                                              # gleicher Stand: stumm


# --- Beispiel 14: `lage <nr>` ohne --angebote und "öffnen"/"abräumen" unverändert ------------------------------

def _baum_oeffnen_abraeumen(tmp_path):
    """#11 schließen (aber Stopp-Kommentar), #21 öffnen (kein PR), #31 zu mit Ordner (abräumen)."""
    (tmp_path / "wt" / "31").mkdir(parents=True)
    tickets = {"100": _eltern([(11, "OPEN"), (21, "OPEN"), (31, "CLOSED")]),
               "11": _gh_ticket(11, [_stand(11), "Stopp (5): Hans entscheidet.\n"]),
               "21": _gh_ticket(21, []), "31": _gh_ticket(31, [], state="CLOSED")}
    return LageGh(tickets=tickets, prs=[_pr_gemergt(11)])


def test_beispiel_14_lage_ohne_angebote_zeigt_schliessen_wie_bisher(monkeypatch, capsys, tmp_path):
    """Beispiel 14: `lage <nr>` ohne --angebote zeigt weiter "schließen" (keine Gegenprobe) und "öffnen" wie bisher."""
    rc, out, err = _lage(monkeypatch, capsys, _baum_oeffnen_abraeumen(tmp_path), "100")
    assert (rc, err) == (0, "")
    zeilen = {z.strip().split(" ")[0]: z for z in out.splitlines() if z.strip().startswith("#")}
    assert "Vorschlag: schließen" in zeilen["#11"]
    assert "Vorschlag: öffnen" in zeilen["#21"]


def test_beispiel_14_angebote_oeffnen_und_abraeumen_erscheinen_unveraendert(monkeypatch, capsys, tmp_path):
    """Beispiel 14: mit --angebote erscheinen "öffnen" und "abräumen" unverändert; nur das gesperrte "schließen" fehlt."""
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, _baum_oeffnen_abraeumen(tmp_path))
    assert (rc, err) == (0, "")
    assert out == "Angebot fällig (öffnen): #21\nAngebot fällig (abräumen): #31\n"
