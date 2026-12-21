"""Tests scripts/halte_tafel.py (SYS-HALTE-TAFEL-01 W-HT-2, Ticket #1866).

Kein Netz: die eine gh-Naht `halte_tafel._gh` wird durch eine Attrappe ersetzt. Die vier abgenommenen Beispiele
stehen in tests/test_halte_tafel_w_ht_2_beispiele.py (dort nicht anfassen).
"""
import importlib.util
import json
from pathlib import Path

import pytest

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
TAFEL = "9000"


def _modul():
    spec = importlib.util.spec_from_file_location("halte_tafel_test", SKRIPTE / "halte_tafel.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _k(text, datum="2026-11-13T10:00:00Z"):
    return {"body": text, "createdAt": datum, "author": {"login": "x"}}


class Welt:
    def __init__(self, ht):
        self.ht = ht
        self.tickets = {TAFEL: {"body": "", "comments": []}, "1844": {"body": "", "comments": []}}
        self.aufrufe = []
        self.fehler = {}                      # nr -> Grund fuer "issue view"
        self.schreib_fehler = None            # Grund fuer jeden schreibenden Aufruf

    def gh(self, args, zeit, eingabe=None):
        self.aufrufe.append((list(args), eingabe))
        if args[:2] == ["issue", "view"]:
            nr = args[2]
            if nr in self.fehler:
                return None, self.fehler[nr]
            return json.dumps(self.tickets[nr]), None
        if self.schreib_fehler:
            return None, self.schreib_fehler
        if args[:2] == ["issue", "comment"]:
            self.tickets[args[2]]["comments"].append(_k(eingabe, "2026-11-13T12:00:00Z"))
        elif args[:2] == ["issue", "edit"]:
            self.tickets[args[2]]["body"] = eingabe
        return "", None

    def schreibend(self):
        return [a for a, _ in self.aufrufe if a[:2] in (["issue", "comment"], ["issue", "edit"])]

    def lauf(self, capsys, *argv):
        rc = self.ht.main(list(argv))
        o = capsys.readouterr()
        return rc, o.out, o.err


@pytest.fixture
def welt(monkeypatch):
    ht = _modul()
    w = Welt(ht)
    monkeypatch.setenv(ht.TAFEL_ENV, TAFEL)
    monkeypatch.setattr(ht, "_gh", w.gh)
    return w


TABELLE = "| Schlüssel | Haltegrund | Stellung |\n|---|---|---|\n" + "".join(
    "| %s | Grund %s | an |\n" % (s, s)
    for s in ("h4", "h5", "h7", "start", "beispiele", "abschluss", "sonstig", "vertretung"))


def test_vertretung_anzeige_nicht_setzbar_nicht_wirksam(welt, capsys):
    ht = welt.ht
    assert "vertretung" in ht.SCHLUESSEL
    assert "zielkarte" in ht.FESTE_SCHLUESSEL
    assert welt.lauf(capsys, "zeigen", "1844", "vertretung")[1].strip() == "aus"
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: vertretung=an")]
    welt.tickets["1844"]["comments"] = [_k("Halte-Tafel: vertretung=aus")]
    assert welt.lauf(capsys, "zeigen", "1844", "vertretung")[1].strip() == "an"
    erg, _ = ht.wirksam(welt.tickets["1844"], welt.tickets[TAFEL])
    assert "vertretung" not in erg
    assert set(erg) == set(ht.HALTE_SCHLUESSEL)
    zeit = "2026-11-14T00:00:00Z"
    assert "vertretung" not in ht._juengster_stand(welt.tickets[TAFEL]["comments"], zeit)
    with pytest.raises(ValueError, match="kein Halt-Schalter"):
        ht._stellung_zum_zeitpunkt("vertretung", zeit, [], [])
    with pytest.raises(ValueError, match="kein Halt-Schalter"):
        ht.stellung("1844", "vertretung")
    rc, _, err = welt.lauf(capsys, "setzen", "vertretung=an", "--wortlaut", "x", "--fundort", "Chat")
    assert rc == 2 and "vertretung_schalter.py" in err
    assert welt.schreibend() == []


# --- Lesen ------------------------------------------------------------------------------------------------

def test_mehrere_paare_in_einer_zeile_leerzeichen_und_komma(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h4=semi, h5=aus start=semi")]
    rc, out, _ = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0
    assert "h4: semi (Tafel)" in out and "h5: aus (Tafel)" in out and "start: semi (Tafel)" in out
    assert "h7: an (Grundstellung)" in out


def test_juengste_zeile_gilt_je_schluessel(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=aus", "2026-11-12T10:00:00Z"),
                                       _k("Halte-Tafel: h5=semi", "2026-11-13T10:00:00Z"),
                                       _k("Halte-Tafel: h4=aus", "2026-11-11T10:00:00Z")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "semi"
    assert welt.lauf(capsys, "zeigen", "1844", "h4")[1].strip() == "aus"


def test_juengste_gilt_auch_bei_vertauschter_listenreihenfolge(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=semi", "2026-11-13T10:00:00Z"),
                                       _k("Halte-Tafel: h5=aus", "2026-11-12T10:00:00Z")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "semi"


def test_nur_die_erste_zeile_zaehlt(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [
        _k("Das Beispiel lautet\nHalte-Tafel: h5=aus"),
        _k("Notiz: Halte-Tafel: h5=aus"),
        _k("Halte-Tafel: h7=semi\nWortlaut Hans: „Halte-Tafel: h7=aus“\nFundort: Chat")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "an"
    assert welt.lauf(capsys, "zeigen", "1844", "h7")[1].strip() == "semi"


@pytest.mark.parametrize("text", ["\nHalte-Tafel: h5=aus", "\r\n\r\nHalte-Tafel: h5=aus"])
@pytest.mark.parametrize("ort", ["tafel", "ticket"])
def test_fuehrende_leerzeile_macht_kommentar_ungueltig(welt, capsys, text, ort):
    nr = TAFEL if ort == "tafel" else "1844"
    welt.tickets[nr]["comments"] = [_k(text)]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "an"


@pytest.mark.parametrize("ort", ["tafel", "ticket"])
def test_einrueckung_der_ersten_zeile_macht_kommentar_ungueltig(welt, capsys, ort):
    nr = TAFEL if ort == "tafel" else "1844"
    welt.tickets[nr]["comments"] = [_k("  Halte-Tafel: h5=aus\nWeiterer Text")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "an"


def test_leerraum_am_zeilenende_ist_erlaubt(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=aus   \nWeiterer Text")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "aus"


def test_ungueltige_werte_und_schluessel_werden_ignoriert_und_gemeldet(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=ausgeschaltet h2=aus gibtsnicht=an h4=semi h7")]
    rc, out, err = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0
    assert "h5: an (Grundstellung)" in out and "h4: semi (Tafel)" in out
    for wort in ("h5=ausgeschaltet", "h2=aus", "gibtsnicht=an", "h7"):
        assert wort in err
    # B2/S1: sieben Halte bleiben gleich; achte Zeile ist reine Anzeige (Grund aus).
    assert "aus" not in [z.split(": ")[1].split(" ")[0] for z in out.splitlines()[:-1]]
    assert out.splitlines()[-1] == "vertretung: aus (Anzeige, nicht wirksam)"


def test_ticket_vor_tafel_vor_grundstellung(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=semi h7=aus")]
    welt.tickets["1844"]["comments"] = [_k("Halte-Tafel: h5=aus")]
    out = welt.lauf(capsys, "zeigen", "1844")[1]
    assert "h5: aus (Ticket)" in out and "h7: aus (Tafel)" in out and "h4: an (Grundstellung)" in out


def test_tafel_nicht_lesbar_alle_an_exit_0_mit_grund(welt, capsys):
    welt.fehler[TAFEL] = "gh ohne Antwort nach 8 s"
    welt.tickets["1844"]["comments"] = [_k("Halte-Tafel: h5=aus")]
    rc, out, err = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0 and "Tafel nicht lesbar, alle an (gh ohne Antwort nach 8 s)" in err
    # B2/S1: Anzeige aus ist kein Halt; alle sieben echten Halte bleiben an.
    assert all(z.split(": ")[1].startswith("an ") for z in out.splitlines()[:-1]) and len(out.splitlines()) == 8
    assert out.splitlines()[-1] == "vertretung: aus (Anzeige, nicht wirksam)"


def test_tafel_antwort_unlesbar_ist_nicht_lesbar(welt, monkeypatch, capsys):
    monkeypatch.setattr(welt.ht, "_gh", lambda a, z, eingabe=None: ("{kaputt", None))
    rc, out, err = welt.lauf(capsys, "zeigen", "1844", "h5")
    assert rc == 0 and out.strip() == "an" and "Tafel nicht lesbar, alle an" in err


NICHT_OBJEKT = ["null", "[]", '"x"', "42"]


@pytest.mark.parametrize("antwort", NICHT_OBJEKT)
def test_tafel_antwort_kein_objekt_ist_nicht_lesbar(welt, monkeypatch, capsys, antwort):
    monkeypatch.setattr(welt.ht, "_gh", lambda a, z, eingabe=None: (antwort, None))
    rc, out, err = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0 and "Tafel nicht lesbar, alle an" in err
    # B2/S1: die neue Anzeige aendert keinen der sieben Halte.
    assert len(out.splitlines()) == 8 and all(z.split(": ")[1].startswith("an ") for z in out.splitlines()[:-1])
    assert out.splitlines()[-1] == "vertretung: aus (Anzeige, nicht wirksam)"


@pytest.mark.parametrize("antwort", NICHT_OBJEKT)
def test_ticket_antwort_kein_objekt_ist_nicht_lesbar(welt, monkeypatch, capsys, antwort):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=semi")]
    echt = welt.gh
    monkeypatch.setattr(welt.ht, "_gh", lambda a, z, eingabe=None:
                        (antwort, None) if a[:3] == ["issue", "view", "1844"] else echt(a, z, eingabe))
    rc, out, err = welt.lauf(capsys, "zeigen", "1844", "h5")
    assert rc == 0 and out.strip() == "an" and "Ticket nicht lesbar, alle an" in err


@pytest.mark.parametrize("daten", [{"body": ""}, {"body": "", "comments": None}, {"body": "", "comments": "x"}])
def test_antwort_ohne_comments_liste_ist_nicht_lesbar(welt, monkeypatch, daten):
    monkeypatch.setattr(welt.ht, "_gh", lambda a, z, eingabe=None: (json.dumps(daten), None))
    d, grund = welt.ht.ticket_lesen("1844")
    assert d is None and grund.startswith("Antwort von gh nicht lesbar")


def test_leere_comments_liste_bleibt_gueltig(welt, monkeypatch):
    monkeypatch.setattr(welt.ht, "_gh", lambda a, z, eingabe=None: (json.dumps({"body": "", "comments": []}), None))
    d, grund = welt.ht.ticket_lesen("1844")
    assert grund is None and d["comments"] == []


@pytest.mark.parametrize("daten", [{"body": 5, "comments": []}, {"body": "", "comments": [{"body": 5}]}])
def test_text_kein_string_ist_nicht_lesbar(welt, monkeypatch, daten):
    monkeypatch.setattr(welt.ht, "_gh", lambda a, z, eingabe=None: (json.dumps(daten), None))
    d, grund = welt.ht.ticket_lesen("1844")
    assert d is None and "nicht lesbar" in grund


def test_setzen_global_tabelle_antwort_kein_objekt_exit_1(welt, monkeypatch, capsys):
    echt = welt.gh

    def gh(a, z, eingabe=None):
        if a[:2] == ["issue", "view"]:
            return "[]", None
        return echt(a, z, eingabe)
    monkeypatch.setattr(welt.ht, "_gh", gh)
    rc, _, err = welt.lauf(capsys, "setzen", "h5=aus", "--wortlaut", "x", "--fundort", "Chat")
    assert rc == 1 and "Tabelle im Ticket-Text" in err and "nicht lesbar" in err


def test_ticket_nicht_lesbar_alle_an_auch_gegen_globales_aus(welt, capsys):
    welt.fehler["1844"] = "kaputt"
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=aus h4=semi")]
    rc, out, err = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0 and "Ticket nicht lesbar, alle an (kaputt)" in err
    # B2/S1: alle sieben Halte unveraendert an, zusaetzlich globale Anzeige.
    assert len(out.splitlines()) == 8 and all(z.endswith(": an (Grundstellung)")
                                              for z in out.splitlines()[:-1])
    assert out.splitlines()[-1] == "vertretung: aus (Anzeige, nicht wirksam)"


def test_unbekannter_schluessel_und_h2_exit_2(welt, capsys):
    for s in ("gibtsnicht", "h2", "2"):
        rc, out, err = welt.lauf(capsys, "zeigen", "1844", s)
        assert rc == 2 and out == "" and err
    assert welt.aufrufe == []


def test_nummer_mit_raute_und_unsinn(welt, capsys):
    assert welt.lauf(capsys, "zeigen", "#1844", "h5")[0] == 0
    assert welt.lauf(capsys, "zeigen", "abc")[0] == 2


def test_tafel_zeile_fuer_wieder_formen(welt):
    ht = welt.ht
    leer = {"body": "", "comments": []}
    erg, m = ht.wirksam(leer, leer)
    assert ht.tafel_zeile(erg, m, leer, None) == "Halte-Tafel: alle an"
    tafel = {"body": "", "comments": [_k("Halte-Tafel: h5=semi")]}
    ticket = {"body": "", "comments": [_k("Halte-Tafel: start=aus")]}
    erg, m = ht.wirksam(ticket, tafel)
    zeile = ht.tafel_zeile(erg, m, tafel, None)
    assert zeile.startswith("Halte-Tafel: an: h4, h7") and "semi: h5" in zeile and "aus: start (Ticket)" in zeile
    erg, m = ht.wirksam(None, None, None, "gh weg")
    assert ht.tafel_zeile(erg, m, None, "gh weg") == "Halte-Tafel: nicht lesbar, alle an (gh weg)"


# --- Schreiben --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("argv", [
    ("setzen", "h2=aus", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "2=aus", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "gibtsnicht=aus", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "h5=vielleicht", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "h5", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "h5=aus", "--fundort", "Chat"),
    ("setzen", "h5=aus", "--wortlaut", "   ", "--fundort", "Chat"),
    ("setzen", "h5=aus", "--wortlaut", "x"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "irgendwo"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "http://github.com/x"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "https://github.com/Hans-Henschel/kalter-stern"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "https://github.com/Hans-Henschel/kalter-stern/issues/1844"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort",
     "https://github.com/Hans-Henschel/kalter-stern/issues/abc#issuecomment-1"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "Chat", "--ticket", "abc"),
])
def test_setzen_formfehler_exit_2_und_schreibt_nichts(welt, capsys, argv):
    rc, _, err = welt.lauf(capsys, *argv)
    assert rc == 2 and "Nichts geschrieben" in err
    assert welt.aufrufe == []


def test_setzen_dry_run_gibt_nur_aus(welt, capsys):
    rc, out, _ = welt.lauf(capsys, "setzen", "h5=semi", "--wortlaut", "Mach h5 semi", "--fundort", "Chat", "--dry-run")
    assert rc == 0 and welt.aufrufe == []
    assert "Halte-Tafel: h5=semi\nWortlaut Hans: „Mach h5 semi“\nFundort: Chat" in out


@pytest.mark.parametrize("sorte", ["issues", "pull"])
def test_setzen_kommentar_link_als_fundort_gueltig(welt, capsys, sorte):
    link = "https://github.com/Hans-Henschel/kalter-stern/%s/1844#issuecomment-4242" % sorte
    rc, out, _ = welt.lauf(capsys, "setzen", "h5=aus", "--wortlaut", "x", "--fundort", link, "--dry-run")
    assert rc == 0 and welt.aufrufe == [] and "Fundort: " + link in out


def test_setzen_ticket_schreibt_nur_kommentar_am_ticket(welt, capsys):
    rc, out, _ = welt.lauf(capsys, "setzen", "--ticket", "1844", "h5=aus", "--wortlaut", "nur hier aus",
                           "--fundort", "https://github.com/Hans-Henschel/kalter-stern/issues/1844#issuecomment-1")
    assert rc == 0
    assert [a[:3] for a in welt.schreibend()] == [["issue", "comment", "1844"]]
    text = welt.tickets["1844"]["comments"][0]["body"]
    assert text.splitlines()[0] == "Halte-Tafel: h5=aus" and "Wortlaut Hans: „nur hier aus“" in text
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "aus"
    welt.tickets["1845"] = {"body": "", "comments": []}
    assert welt.lauf(capsys, "zeigen", "1845", "h5")[1].strip() == "an"


def test_setzen_global_kommentar_und_tabelle_nachgezogen(welt, capsys):
    welt.tickets[TAFEL]["body"] = TABELLE
    rc, out, err = welt.lauf(capsys, "setzen", "h5=semi", "--wortlaut", "h5 auf semi", "--fundort", "Task")
    assert rc == 0, err
    assert [a[:3] for a in welt.schreibend()] == [["issue", "comment", TAFEL], ["issue", "edit", TAFEL]]
    body = welt.tickets[TAFEL]["body"]
    assert "| h5 | Grund h5 | semi |" in body and "| h4 | Grund h4 | an |" in body
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "semi"
    # zweite Umstellung zurueck auf an: Tabelle folgt dem Journal
    assert welt.lauf(capsys, "setzen", "h5=an", "--wortlaut", "zurueck", "--fundort", "chat")[0] == 0
    assert "| h5 | Grund h5 | an |" in welt.tickets[TAFEL]["body"]


def test_setzen_global_ohne_tabellenzeile_meldet_exit_1(welt, capsys):
    welt.tickets[TAFEL]["body"] = "keine Tabelle"
    rc, _, err = welt.lauf(capsys, "setzen", "h5=semi", "--wortlaut", "x", "--fundort", "Chat")
    assert rc == 1 and "Tabelle" in err
    assert [a[:2] for a in welt.schreibend()] == [["issue", "comment"]]


def test_setzen_gh_fehler_beim_kommentar_exit_1(welt, capsys):
    welt.schreib_fehler = "gh weg"
    rc, _, err = welt.lauf(capsys, "setzen", "--ticket", "1844", "h5=aus", "--wortlaut", "x", "--fundort", "Chat")
    assert rc == 1 and "gh weg" in err
