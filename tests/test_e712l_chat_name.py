"""E7.12l: Chat-Name zeigt den Auftrag - Beispiele 70 bis 73 (rot vor Bau).

Nur Unit-Tests mit Test-Doppel fuer `naht`; kein echter Orca-Aufruf, kein Netz.
Plan: BAUPLAN_SYS-OPENHANDS-01_E7-ORCA.md, Abschnitt "E7.12l", Beispielblock "Entwurf E7.12l".
"""

import pytest

from scripts import orca_ticket as ot
from scripts import ticket_sitzung as ts

NR = "2678"
TITEL = "Chat-Name zeigt den Auftrag"
NAME = f"#{NR} {TITEL}"


class FakeNaht:
    """Zeichnet jeden `orca(...)`-Aufruf auf; `launch_antwort` und `rename_fehler` steuern die Welt."""

    def __init__(self, launch_antwort=None, rename_fehler=None):
        self.launch_antwort = {"sessionId": "sess-neu-1"} if launch_antwort is None else launch_antwort
        self.rename_fehler = rename_fehler
        self.aufrufe = []

    def orca(self, *args, **kwargs):
        self.aufrufe.append(args)
        if args[:2] == ("agent", "launch"):
            return dict(self.launch_antwort)
        if args[:2] == ("chat", "rename"):
            if self.rename_fehler is not None:
                raise self.rename_fehler
            return {"ok": True}
        raise AssertionError(f"unerwarteter Orca-Aufruf: {args}")

    # Der Launcher liest jetzt die wirksame Ordner-Rolle vor dem Start.
    def rolle(self, ordner):
        return "ticket"

    def renames(self):
        return [a for a in self.aufrufe if a[:2] == ("chat", "rename")]

    def launches(self):
        return [a for a in self.aufrufe if a[:2] == ("agent", "launch")]


def starten(naht, tmp_path, *, neustart_lauf=False, rolle="ticket"):
    return ot.sitzung_launchen(
        naht, nr=NR, titel=TITEL, ordner=str(tmp_path), zweig="ticket/2678-test", rolle=rolle,
        werkzeug="claude", stand="Stand-Test", warnungen=[], wiederholung="Wiederholung-Test",
        neustart_lauf=neustart_lauf)


def wert_nach(args, schalter):
    return args[args.index(schalter) + 1]


# --- Beispiel 70: genau ein rename nach dem Launch, mit Id und Name -------------------------------------
@pytest.mark.parametrize("neustart_lauf", [False, True])
def test_beispiel_70_rename_einmal_mit_sitzungs_id_und_name(tmp_path, neustart_lauf):
    naht = FakeNaht()
    starten(naht, tmp_path, neustart_lauf=neustart_lauf)
    renames = naht.renames()
    assert len(renames) == 1, f"erwartet genau ein `chat rename`, Aufrufe: {naht.aufrufe}"
    assert wert_nach(renames[0], "--session") == "sess-neu-1"
    assert wert_nach(renames[0], "--name") == NAME


def test_beispiel_70_rename_kommt_nach_dem_launch(tmp_path):
    naht = FakeNaht()
    starten(naht, tmp_path)
    arten = [a[:2] for a in naht.aufrufe]
    assert ("chat", "rename") in arten, f"kein rename aufgerufen: {naht.aufrufe}"
    assert arten.index(("agent", "launch")) < arten.index(("chat", "rename"))


def test_beispiel_70_id_aus_alternativfeld_id(tmp_path):
    naht = FakeNaht(launch_antwort={"id": "sess-alt-9"})
    starten(naht, tmp_path)
    renames = naht.renames()
    assert len(renames) == 1
    assert wert_nach(renames[0], "--session") == "sess-alt-9"


# --- Beispiel 71: rename scheitert -> Start gemeldet, Warnung, kein Abbruch, kein zweiter Launch -------
@pytest.mark.parametrize("fehler", [ot.Abbruch("rename kaputt"), OSError("orca weg")])
def test_beispiel_71_rename_scheitert_start_bleibt_gueltig(tmp_path, fehler):
    naht = FakeNaht(rename_fehler=fehler)
    text, warnungen = starten(naht, tmp_path)  # darf nicht werfen
    assert "Sitzung gestartet" in text
    assert len(naht.launches()) == 1, "kein zweiter Launch"
    assert len(naht.renames()) == 1, "rename wurde versucht"
    zeilen = [w for w in warnungen if "Chat-Name" in w or "rename" in w.lower()]
    assert zeilen, f"keine Warnung zum Chat-Namen: {warnungen}"
    assert any(str(fehler) in w for w in zeilen), f"Warnung nennt den Grund nicht: {zeilen}"


# --- Beispiel 72: auf-Weg, Antwort ohne Sitzungs-Id -> kein rename, Warnung --------------------------------
def test_beispiel_72_ohne_sitzungs_id_kein_rename_mit_warnung(tmp_path):
    naht = FakeNaht(launch_antwort={"outcome": {"kind": "chat"}})
    text, warnungen = starten(naht, tmp_path, neustart_lauf=False)
    assert naht.renames() == []
    assert "Sitzung gestartet" in text
    assert any("Chat-Name nicht gesetzt" in w for w in warnungen), f"Warnungen: {warnungen}"


# --- Beispiel 73: erste Prompt-Zeile ist der Name, Rest unveraendert --------------------------------------
@pytest.mark.parametrize("rolle", ["ticket", "mini"])
def test_beispiel_73_prompt_beginnt_mit_name_rest_unveraendert(tmp_path, rolle):
    prompt = ot.sitzungs_prompt(rolle, NR, TITEL, str(tmp_path))
    erste, _, rest = prompt.partition("\n")
    assert erste == NAME, f"erste Zeile ist {erste[:60]!r}"
    pflicht = ts.LESEPFLICHT_TICKET if rolle == "ticket" else ts.LESEPFLICHT
    assert rest.startswith(f"{pflicht}{ts.LESEPFLICHT_WIEDER}")
    assert str(tmp_path / ts.AUFTRAG) in rest
    # KO-2/V7: Der bisherige Wortlaut bleibt vor der eigenen letzten Marken-Zeile erhalten.
    from ereignis import ABSENDER_MARKE
    assert rest.endswith(f"Ticket #{NR} abarbeiten: {TITEL}\n{ABSENDER_MARKE}")


def test_beispiel_73_launch_reicht_prompt_mit_kopfzeile_durch(tmp_path):
    naht = FakeNaht()
    starten(naht, tmp_path)
    prompt = wert_nach(naht.launches()[0], "--prompt")
    assert prompt.split("\n", 1)[0] == NAME
