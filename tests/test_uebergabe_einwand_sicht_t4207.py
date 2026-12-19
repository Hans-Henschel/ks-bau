"""Abnahme-Tests #4207 (SYS-GRAPH-PFLEGE-01, Plan W-EINWAND-SICHT-4207, Fassung 7).

Die Uebergabe soll begruendete Einwaende sehen, auch wenn sie nicht binden (Fall 1, 154-t3451)
oder von einem Ersatzpruefer abgeloest wurden (Fall 2, 156-t3396). `landen` schreibt fuer einen
abgeloesten Versuch (Kennung `<ID>~v<Versuch>`) nie einen Langfuse-Wert.

Vorab geschrieben vom Test-Schreiber, nicht vom Bauer. Die Beispiel-Nummern stehen in den
Testnamen (`test_beispiel_NN`, Beispiel 9 als 9a/9b/9c). Attrappen nur fuer Berichte, Huellen
und Langfuse (kein Netz, keine Fremd-CLI). Neue Namen (`eskalation.einwand_belegt`) werden ueber
`getattr` angesprochen, damit der Test auf dem alten Stand rot (nicht ERROR) wird.

Erwartung auf dem alten Stand (`d8400b579a`): rot sind 1, 2, 3, 4, 8, 9b, 9c, 11, 13, 14, 15,
18, 19 sowie `test_zusatz_beobachtung_ohne_klasse`; gruen sind 5, 6, 7, 9a, 10, 12, 16, 17, 20
sowie `test_zusatz_beobachtung_haelt_landen_nicht`.
"""
import sys
from pathlib import Path

import pytest

from test_e5_uebergabe_graph import (
    LAUF, LOG, MARKE_URTEIL, WURZEL, abschnitt, lies, werkstatt, zustand,
)

sys.path.insert(0, str(WURZEL / "scripts"))
import eskalation as es  # noqa: E402
import gegencheck as gc  # noqa: E402
import ticket_sitzung as ts  # noqa: E402
import uebergabe_graph as ug  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="legt je Test ein Wegwerf-Repo mit `git init` und der echten PR-Vorlage an "
                         "(`werkstatt`), weil `schreibe_uebergabe` die Vorlage und `info/exclude` "
                         "im git-Ordner braucht",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

KOPF = "NO-GO-Vermerke"


# --- Hilfen -----------------------------------------------------------------------------------

def _einwand(stelle, text, klasse):
    return "EINWAND: %s — %s | KLASSE: %s" % (stelle, text, klasse)


def _klassen(*namen):
    return [{"klasse": n, "klasse_quelle": "pruefer"} for n in namen]


def befund(pid, platz, verdict, einwaende=(), klassen=None, versuch=None, bindend=None,
           returncode=0, adapter_exit=0, **extra):
    """Pruefer-Befund wie im Bericht von `gegencheck.py` (nur die gelesenen Felder)."""
    einw = list(einwaende)
    roh = ("VERDIKT: %s\n" % verdict if verdict else "") + "\n".join(einw)
    f = dict(verdict=verdict, cli="claude", model="m-%d" % platz, pruefung_id=pid,
             pruef_platz=platz, raw_output=roh, blockers=[], einwaende=einw,
             returncode=returncode, adapter_exit=adapter_exit)
    if klassen is not None:
        f["einwand_klassen"] = _klassen(*klassen)
    if versuch is not None:
        f["pruef_versuch"] = versuch
    if bindend is not None:
        f["bindend"] = bindend
    f.update(extra)
    return f


def bericht(findings, verworfen=(), stufe="mittel"):
    return {"findings": list(findings), "verworfene_befunde": list(verworfen), "pruef_stufe": stufe}


def schreiben(ordner, ber, **kw):
    return ug.schreibe_uebergabe(zustand(pruefen_report=ber), ordner, lauf_id=LAUF, log_pfad=LOG, **kw)


def nogo_zeilen(ordner):
    return abschnitt(lies(ordner), KOPF)


def zeile_mit(ordner, anfang):
    treffer = [z for z in nogo_zeilen(ordner) if z.startswith(anfang)]
    return treffer[0] if treffer else None


def maengel_urteil(ordner):
    """Maengel der Marken-Pruefung, die die Router-Urteil-Marke betreffen (die Fuellstand-Marke
    der frisch geschriebenen Uebergabe ist hier nicht Thema)."""
    maengel = ts._offene_marken_maengel(ordner, ordner, [], [], "42")
    return [m for m in maengel if MARKE_URTEIL in m]


def abgeloest_bericht(pid, *, ersatz_nogo=False, rand=False, versuch=1):
    """Fall 2: Platz 0 und 1 stehen in `findings` (Platz 0 ist der Ersatz), der abgeloeste
    Befund (Lauf-Fehler, `run_error`) steht unter `verworfene_befunde`."""
    klasse = "Rand" if rand else "Kern"
    alt = befund(pid, 0, "NO-GO", [_einwand("scripts/x.py:30", "falsche S603-Begründung", klasse)],
                 [klasse], versuch=versuch, returncode=1, run_status="run_error")
    if ersatz_nogo:
        platz0 = befund(pid, 0, "NO-GO", [_einwand("scripts/w.py:9", "anderer Ersatz-Einwand", "Kern")],
                        ["Kern"], versuch=versuch + 1, bindend=True)
    else:
        platz0 = befund(pid, 0, "GO", versuch=versuch + 1)
    return bericht([platz0, befund(pid, 1, "GO", versuch=1)], [alt])


# --- 1 bis 4: neue Sicht ----------------------------------------------------------------------

def test_beispiel_01(tmp_path, capsys):
    """Fall 1 (154-t3451): nicht bindender Einwand steht als `beobachtung`."""
    pid = "fall1aaaa111"
    f0 = befund(pid, 0, "NO-GO",
                [_einwand("scripts/x.py:12", "A", "Rand"), _einwand("scripts/y.py:7", "B", "Rand")],
                ["Rand", "Rand"], bindend=False,
                unter_schwelle=[{"einwand": "A"}, {"einwand": "B"}])
    ber = bericht([f0, befund(pid, 1, "GO")])
    assert len(ug.nogos_fortschreiben([], ber)) == 1
    ordner = werkstatt(tmp_path)
    schreiben(ordner, ber)
    zeilen = nogo_zeilen(ordner)
    assert len(zeilen) == 1, zeilen
    z = zeilen[0]
    assert z.startswith("%s 0 beobachtung | nicht bindend (Klasse Rand, Stufe mittel) | Lauf " % pid), z
    assert "scripts/x.py:12 — A" in z and "scripts/y.py:7 — B" in z
    assert "keine no-go" not in z and MARKE_URTEIL not in z
    assert "ohne Begruendung" not in capsys.readouterr().err
    assert ts._vermerk_lesen(z)[:3] == (pid, 0, "beobachtung")
    assert maengel_urteil(ordner) == []


def test_beispiel_02(tmp_path):
    """Fall 2 (156-t3396): bindender Einwand des abgeloesten Versuchs steht offen, Kennung mit `~v`."""
    pid = "fall2bbbb222"
    ordner = werkstatt(tmp_path)
    schreiben(ordner, abgeloest_bericht(pid))
    z = zeile_mit(ordner, "%s~v1 0 " % pid)
    assert z is not None, nogo_zeilen(ordner)
    assert z.startswith("%s~v1 0 %s | " % (pid, MARKE_URTEIL)), z
    assert "ersetzt (run_error)" in z
    assert "falsche S603-Begründung" in z
    assert "keine no-go" not in "\n".join(nogo_zeilen(ordner))
    maengel = maengel_urteil(ordner)
    assert len(maengel) == 1, maengel


def test_beispiel_03(tmp_path):
    """Gleicher Platz zweimal: Ersatz-NO-GO und abgeloester Versuch, zwei Zeilen, beide Wortlaute."""
    pid = "fall3cccc333"
    ordner = werkstatt(tmp_path)
    schreiben(ordner, abgeloest_bericht(pid, ersatz_nogo=True))
    aktiv = zeile_mit(ordner, "%s 0 " % pid)
    alt = zeile_mit(ordner, "%s~v1 0 " % pid)
    assert aktiv is not None and alt is not None, nogo_zeilen(ordner)
    assert aktiv.startswith("%s 0 %s | " % (pid, MARKE_URTEIL))
    assert alt.startswith("%s~v1 0 %s | " % (pid, MARKE_URTEIL))
    assert "anderer Ersatz-Einwand" in aktiv
    assert "falsche S603-Begründung" in alt and "ersetzt" in alt
    assert ug._id_schluessel(aktiv) != ug._id_schluessel(alt)
    assert len(nogo_zeilen(ordner)) == 2, nogo_zeilen(ordner)


def test_beispiel_04(tmp_path):
    """Nicht bindender abgeloester Einwand (Klasse Rand, Stufe mittel): `beobachtung`."""
    pid = "fall4dddd444"
    ordner = werkstatt(tmp_path)
    schreiben(ordner, abgeloest_bericht(pid, rand=True))
    z = zeile_mit(ordner, "%s~v1 0 " % pid)
    assert z is not None, nogo_zeilen(ordner)
    assert z.startswith("%s~v1 0 beobachtung" % pid), z
    assert "nicht bindend" in z and "ersetzt" in z
    assert MARKE_URTEIL not in z


# --- 5 bis 8: Absicherung ---------------------------------------------------------------------

def test_beispiel_05(tmp_path):
    """Absicherung: bindender aktiver Einwand, Zeile byte-gleich zum Stand `d8400b579a`."""
    pid = "fall5eeee555"
    f = befund(pid, 0, "NO-GO", [_einwand("scripts/x.py:12", "Kern-Fehler", "Kern")], ["Kern"],
               bindend=True)
    ordner = werkstatt(tmp_path)
    schreiben(ordner, bericht([f, befund(pid, 1, "GO")]))
    # Vergleichswert fest als Literal (Stand d8400b579a), nicht aus dem Produktiv-Helfer berechnet.
    wortlaut = "EINWAND: scripts/x.py:12 — Kern-Fehler | KLASSE: Kern"
    erwartet = "%s 0 %s | Lauf %s | Log %s | %s" % (pid, MARKE_URTEIL, LAUF, LOG, wortlaut)
    assert nogo_zeilen(ordner) == [erwartet]


def test_beispiel_06(tmp_path):
    """Absicherung: GO ohne Einwand und Ausfall ohne Verdikt bleiben bei `keine no-go`."""
    pid = "fall6ffff666"
    ber = bericht([befund(pid, 0, "GO"), befund(pid, 1, "GO")])
    ordner = werkstatt(tmp_path / "a")
    schreiben(ordner, ber)
    assert nogo_zeilen(ordner) == ["keine no-go"]
    assert "keine no-go<!-- graph -->" in lies(ordner)
    ausfall = befund(pid, 0, None, returncode=1, adapter_exit=1, versuch=1)
    ordner2 = werkstatt(tmp_path / "b")
    schreiben(ordner2, bericht([befund(pid, 0, "GO"), befund(pid, 1, "GO")], [ausfall]))
    assert nogo_zeilen(ordner2) == ["keine no-go"]


def test_beispiel_07(tmp_path, capsys):
    """Absicherung: nacktes NO-GO und Pruefblockade bleiben Ausfall (keine Zeile)."""
    pid_a, pid_b = "fall7aaaa777", "fall7bbbb777"
    nackt = befund(pid_a, 0, "NO-GO", raw_output="")
    ordner = werkstatt(tmp_path / "a")
    schreiben(ordner, bericht([nackt, befund(pid_a, 1, "GO")]))
    assert pid_a not in lies(ordner) and MARKE_URTEIL not in lies(ordner)
    assert "ohne Begruendung" in capsys.readouterr().err
    blockade = befund(pid_b, 0, "NO-GO", [_einwand("scripts/x.py:1", "Werkzeug fehlt", "Kern")],
                      ["Kern"], bindend=True, pruefblockade=["PRUEFBLOCKADE: keine Werkzeuge"])
    ordner2 = werkstatt(tmp_path / "b")
    schreiben(ordner2, bericht([blockade, befund(pid_b, 1, "GO")]))
    assert pid_b not in lies(ordner2) and MARKE_URTEIL not in lies(ordner2)


def test_beispiel_08(tmp_path):
    """Absicherung: Bindung und Exit unveraendert; `einwand_belegt` trennt nur die Begruendung."""
    belegt = getattr(es, "einwand_belegt", None)
    assert callable(belegt), "eskalation.einwand_belegt fehlt"
    unter = {"einwaende": ["EINWAND: x"], "bindend": False}
    assert es._nogo_belegt(unter) is False
    assert belegt(unter) is True
    assert es._nogo_belegt({"einwaende": ["EINWAND: x"], "pruefblockade": True}) is False
    assert belegt({"einwaende": ["EINWAND: x"], "pruefblockade": True}) is False
    ok = {"adapter_exit": 0, "returncode": 0, "verdict": "GO"}
    alt = {"adapter_exit": 0, "returncode": 1, "verdict": "NO-GO"}
    assert gc.exit_verdict([dict(ok), dict(ok)], verworfen=[alt]) == gc.EX_GO
    from test_eskalation import _report, _state
    nur_rand = {"adapter_exit": 0, "returncode": 0, "verdict": "NO-GO", "bindend": False,
                "einwaende": ["EINWAND: x"], "unter_schwelle": [{"einwand": "x"}]}
    rep = _report(gc.EX_NO_GO, [nur_rand, dict(ok)])
    assert es.classify(_state(), rep, "pruefung") is es.Situation.GRUEN


# --- 9: Wiederholung und Ersatz ---------------------------------------------------------------

def test_beispiel_9a(tmp_path):
    """Altstand-Absicherung: aktiver Befund, Wiederholung haengt nichts an, Router-Ersatz bleibt."""
    pid = "fall9aaaa900"
    f = befund(pid, 0, "NO-GO", [_einwand("scripts/x.py:12", "Kern-Fehler", "Kern")], ["Kern"],
               bindend=True)
    ber = bericht([f, befund(pid, 1, "GO")])
    ordner = werkstatt(tmp_path)
    assert schreiben(ordner, ber)
    erst = lies(ordner)
    assert schreiben(ordner, ber) == []
    assert lies(ordner) == erst
    z = zeile_mit(ordner, "%s 0 " % pid)
    p = Path(ordner) / "Uebergabe.md"
    p.write_bytes(p.read_bytes().replace(z.encode("utf-8"), ("%s 0 stimmte g" % pid).encode("utf-8")))
    assert schreiben(ordner, ber) == []
    assert zeile_mit(ordner, "%s 0 " % pid) == "%s 0 stimmte g" % pid
    assert MARKE_URTEIL not in lies(ordner)


def test_beispiel_9b(tmp_path):
    """Nachbau: abgeloester Befund, Wiederholung haengt keine zweite Zeile an."""
    pid = "fall9bbbb900"
    ber = abgeloest_bericht(pid)
    ordner = werkstatt(tmp_path)
    schreiben(ordner, ber)
    erst = lies(ordner)
    assert [z for z in nogo_zeilen(ordner) if z.startswith("%s~v1 0 " % pid)], "Zeile fehlt"
    assert schreiben(ordner, ber) == []
    assert lies(ordner) == erst
    assert len([z for z in nogo_zeilen(ordner) if pid in z]) == 1


def test_beispiel_9c(tmp_path):
    """Nachbau: Router ersetzt die `~v`-Zeile, die Kennung bleibt und nichts kommt wieder."""
    pid = "fall9cccc900"
    ber = abgeloest_bericht(pid)
    ordner = werkstatt(tmp_path)
    schreiben(ordner, ber)
    z = zeile_mit(ordner, "%s~v1 0 " % pid)
    assert z is not None, "Zeile fehlt"
    neu = "%s~v1 0 beobachtung Router: stimmte" % pid
    p = Path(ordner) / "Uebergabe.md"
    p.write_bytes(p.read_bytes().replace(z.encode("utf-8"), neu.encode("utf-8")))
    assert schreiben(ordner, ber) == []
    zeilen = [x for x in nogo_zeilen(ordner) if pid in x]
    assert zeilen == [neu], zeilen


# --- 10 bis 14: Fortsetzung -------------------------------------------------------------------

def test_beispiel_10(tmp_path):
    """Lauf-Fehler ohne Ersatz: aktiver Befund mit bindendem Einwand wird offen geschrieben."""
    pid = "fall10aaa100"
    f = befund(pid, 0, "NO-GO", [_einwand("scripts/x.py:30", "Lauf-Fehler-Einwand", "Kern")],
               ["Kern"], bindend=True, returncode=1)
    ordner = werkstatt(tmp_path)
    schreiben(ordner, bericht([f, befund(pid, 1, "GO")]))
    z = zeile_mit(ordner, "%s 0 " % pid)
    assert z is not None and z.startswith("%s 0 %s | " % (pid, MARKE_URTEIL)), nogo_zeilen(ordner)


class _FundSpion:
    def __init__(self):
        self.fund, self.paar = [], []

    def einbauen(self, monkeypatch):
        import langfuse_bewertung as lb
        import pruefvorgang_zaehler as pz
        monkeypatch.setattr(pz, "_spuren_an", lambda: True)
        monkeypatch.setattr(lb, "fund_schreiben",
                            lambda *a: self.fund.append(a) or ("obs-%s-%d" % (a[0], a[1]), "ok"))
        monkeypatch.setattr(lb, "paar_signal", lambda pid: self.paar.append(pid) or "paar-ok")


def test_beispiel_11(monkeypatch, capsys):
    """Urteil zu einem abgeloesten Versuch (`~v`) schreibt nie einen Wert (stimmte, stimmte-nicht)."""
    spion = _FundSpion()
    spion.einbauen(monkeypatch)
    for urteil in ("stimmte", "stimmte-nicht"):
        ergebnis = ts._vermerke_schreiben([("abc123~v1", 0, urteil, "belegt")], True)
        assert spion.fund == [], "fund_schreiben wurde fuer einen abgeloesten Versuch gerufen"
        assert spion.paar == []
        assert ergebnis == set()
        ausgabe = capsys.readouterr()
        text = ausgabe.out + ausgabe.err
        assert "abgelöster Versuch" in text and "kein Wert" in text, text


def test_beispiel_12(monkeypatch):
    """Absicherung: aktive Zeile schreibt weiter, genau einmal."""
    spion = _FundSpion()
    spion.einbauen(monkeypatch)
    ergebnis = ts._vermerke_schreiben([("abc123", 0, "stimmte", "belegt")], True)
    assert spion.fund == [("abc123", 0, ts.NO_GO_FUND["stimmte"], "belegt")]
    assert ergebnis == {"obs-abc123-0"}


def test_beispiel_13(tmp_path):
    """Ersetzte `~v`-Zeile blockt nicht mehr, ist lesbar und kommt nicht wieder."""
    pid = "fall13aaa130"
    ber = abgeloest_bericht(pid)
    ordner = werkstatt(tmp_path)
    schreiben(ordner, ber)
    z = zeile_mit(ordner, "%s~v1 0 %s" % (pid, MARKE_URTEIL))
    assert z is not None, "Voraussetzung: die Zeile entsteht beim Schreiben"
    assert len(maengel_urteil(ordner)) == 1
    neu = "%s~v1 0 beobachtung Router: stimmte, Einwand belegt" % pid
    p = Path(ordner) / "Uebergabe.md"
    p.write_bytes(p.read_bytes().replace(z.encode("utf-8"), neu.encode("utf-8")))
    assert maengel_urteil(ordner) == []
    assert ts._vermerk_lesen(neu)[:3] == ("%s~v1" % pid, 0, "beobachtung")
    assert schreiben(ordner, ber) == []
    assert [x for x in nogo_zeilen(ordner) if pid in x] == [neu]


def test_beispiel_14(tmp_path):
    """Wortlaut aus der vollen Antwort, wenn `raw_output` gekuerzt ist."""
    marke = "[... Anfang gekuerzt, siehe raw_output_truncated ...]\n"
    a = _einwand("scripts/y.py:5", "Einwand A im Ende", "Kern")
    b = _einwand("scripts/z.py:3", "nur im Anfang", "Kern")

    def f(pid, **extra):
        return befund(pid, 0, "NO-GO", [a, b], ["Kern", "Kern"], bindend=True,
                      raw_output=marke + a, raw_output_voll="VERDIKT: NO-GO\n" + b + "\n" + a, **extra)

    # (1) gekuerzt, volle Antwort da: A und B in der Zeile
    ordner = werkstatt(tmp_path / "a")
    schreiben(ordner, bericht([f("fall14aaa140", raw_output_truncated=True)]))
    z = zeile_mit(ordner, "fall14aaa140 0 ")
    assert z is not None
    assert "Einwand A im Ende" in z and "scripts/z.py:3 — nur im Anfang" in z, z
    # (2) nicht gekuerzt: Wortlaut wie bisher (nur raw_output)
    ordner2 = werkstatt(tmp_path / "b")
    schreiben(ordner2, bericht([f("fall14bbb140", raw_output_truncated=False)]))
    z2 = zeile_mit(ordner2, "fall14bbb140 0 ")
    assert z2 is not None and "Einwand A im Ende" in z2 and "nur im Anfang" not in z2, z2
    # (3) gekuerzt ohne volle Antwort: Zusatz im Wortlaut
    f3 = f("fall14ccc140", raw_output_truncated=True)
    del f3["raw_output_voll"]
    ordner3 = werkstatt(tmp_path / "c")
    schreiben(ordner3, bericht([f3]))
    z3 = zeile_mit(ordner3, "fall14ccc140 0 ")
    assert z3 is not None and "(Rohtext gekürzt, volle Antwort fehlt)" in z3, z3


# --- 15 bis 17: Ausweg-Text und Schluessel ----------------------------------------------------

def _datei(tmp_path, text):
    (tmp_path / "Uebergabe.md").write_bytes(text.encode("utf-8"))
    return ts._offene_marken_maengel(tmp_path, tmp_path, [], [], "42")


def test_beispiel_15(tmp_path):
    """Der Ausweg nennt die Kennung samt `~v` und den Hinweis, sie zu behalten."""
    maengel = _datei(tmp_path, "abc123~v1 0 %s | Lauf x | Log y | ersetzt … | Wortlaut\n" % MARKE_URTEIL)
    assert len(maengel) == 1, maengel
    assert "abc123~v1" in maengel[0], maengel[0]
    assert "behalten" in maengel[0], maengel[0]


def test_beispiel_16(tmp_path):
    """Absicherung: Text der Maengel ohne `~v` und der Fuellstand-Marke byte-gleich zu `d8400b579a`."""
    text = ("abc123 0 %s | Lauf x | Log y | Wortlaut\n"
            "- Wert: Füllstand: offen (Router misst am Stopp)\n" % MARKE_URTEIL)
    maengel = _datei(tmp_path, text)
    pfad = Path(tmp_path) / ts.UEBERGABE
    assert maengel == [
        "ABBRUCH: offene Marke `Router-Urteil: offen` in %s Zeile 1 - Zeile ersetzen durch "
        "`<id> <platz> stimmte|stimmte-nicht [Grund]`." % pfad,
        "ABBRUCH: offene Marke `Füllstand: offen (Router misst am Stopp)` in %s Zeile 2 - "
        "gemessenen Füllstand eintragen." % pfad,
    ]


def _nogo_einfuegen(ordner, zeilen):
    p = Path(ordner) / "Uebergabe.md"
    roh = p.read_bytes().decode("utf-8")
    kopf = "## %s" % KOPF
    i = roh.index(kopf)
    ende = roh.index("\n", i) + 1
    p.write_bytes((roh[:ende] + "\n".join(zeilen) + "\n" + roh[ende:]).encode("utf-8"))


def test_beispiel_17(tmp_path):
    """Absicherung: Kennung und aktive Zeile haben verschiedene Schluessel, nichts kommt dazu."""
    pid = "abc123"
    aktiv = "%s 0 stimmte g" % pid
    alt = "%s~v1 0 %s | Lauf x | Log y | ersetzt (run_error) | Wortlaut" % (pid, MARKE_URTEIL)
    assert ug._id_schluessel(aktiv) != ug._id_schluessel(alt)
    ordner = werkstatt(tmp_path)
    schreiben(ordner, bericht([befund(pid, 0, "GO"), befund(pid, 1, "GO")]), audit_gelaufen=False)
    _nogo_einfuegen(ordner, [aktiv, alt])
    ber = abgeloest_bericht(pid, ersatz_nogo=True)
    assert schreiben(ordner, ber) == []
    zeilen = [z for z in nogo_zeilen(ordner) if z.startswith(pid)]
    assert zeilen == [aktiv, alt], zeilen


# --- 18 bis 20: Abgleich fehlender Vermerke ---------------------------------------------------

def _huelle(pid, platz, versuch, urteil):
    import spuren_backend as sb
    return {"id": "h-%s-%s-%s" % (pid, platz, versuch), "start_time": "2026-11-11T10:00:00Z",
            "extra": {"metadata": {"welle_id": "ticket-42", "pruefung_id": pid,
                                   "pruef_platz": platz, "pruef_versuch": versuch}},
            "feedback_stats": {sb.URTEIL_NAME: {"n": 1, "values": {urteil: 1}}}}


def _abgleich(monkeypatch, capsys, huellen, vermerke):
    import pruefvorgang_zaehler as pz
    import spuren_backend as sb
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda welle_id: (huellen, False))
    ts._fehlende_vermerke("42", vermerke)
    return capsys.readouterr().err


def _abgeloeste_huellen():
    return [_huelle("abc123", 0, 1, "NO-GO"), _huelle("abc123", 0, 2, "GO")]


def test_beispiel_18(monkeypatch, capsys):
    """Die Kennung `~v1` deckt die abgeloeste NO-GO-Huelle."""
    err = _abgleich(monkeypatch, capsys, _abgeloeste_huellen(), [("abc123~v1", 0, "beobachtung", "g")])
    assert "FEHLENDER NO-GO-VERMERK" not in err, err


def test_beispiel_19(monkeypatch, capsys):
    """Ohne Vermerk nennt der Hinweis die Kennung und bietet keinen Wert an."""
    err = _abgleich(monkeypatch, capsys, _abgeloeste_huellen(), [])
    zeilen = [z for z in err.splitlines() if z.startswith("FEHLENDER NO-GO-VERMERK")]
    assert zeilen == ["FEHLENDER NO-GO-VERMERK Ticket #42: abc123~v1 0 beobachtung <Grund>"], err
    assert "1 NO-GO, 1 ohne Vermerk" in err


def test_beispiel_20(monkeypatch, capsys):
    """Absicherung: einzige aktive NO-GO-Huelle, Hinweis und Zaehlzeile wie auf `d8400b579a`."""
    err = _abgleich(monkeypatch, capsys, [_huelle("abc999", 1, 1, "NO-GO")], [])
    zeilen = [z for z in err.splitlines() if z.startswith(("FEHLENDER", "NO-GO-Abgleich"))]
    assert zeilen == [
        "FEHLENDER NO-GO-VERMERK Ticket #42: abc999 1 stimmte|stimmte-nicht|beobachtung <Grund>",
        "NO-GO-Abgleich ticket-42: 1 Laeufe, 1 NO-GO, 1 ohne Vermerk, 0 ohne Kennung",
    ], err


# --- Zusaetze (Ticket-Kommentare) -------------------------------------------------------------

def test_zusatz_beobachtung_haelt_landen_nicht(monkeypatch, capsys, tmp_path):
    """Eine Uebergabe mit `beobachtung`-Zeile (Form des Plans): kein Mangel, kein Wert, kein
    fehlender Vermerk (Absicherung, von Hand geschriebene Zeile, gruen vor und nach dem Bau)."""
    pid = "zusatz1aaaa1"
    zeile = ("%s 0 beobachtung | nicht bindend (Klasse Rand, Stufe mittel) | Lauf %s | Log %s | "
             "EINWAND: scripts/x.py:12 — A | KLASSE: Rand" % (pid, LAUF, LOG))
    text = ""
    for kopf in ts.UEBERGABE_PFLICHT_ABSCHNITTE:
        inhalt = "keine"
        if kopf == ts.NO_GO_UEBERSCHRIFT:
            inhalt = zeile
        elif kopf == ts.FOLGE_UEBERSCHRIFT:
            inhalt = "keins"
        text += "## %s\n%s\n\n" % (kopf, inhalt)
    spion = _FundSpion()
    spion.einbauen(monkeypatch)
    import spuren_backend as sb
    monkeypatch.setattr(sb, "laeufe_der_welle",
                        lambda welle_id: ([_huelle(pid, 0, 1, "NO-GO")], False))
    ts._landen_vermerke("42", text)
    err = capsys.readouterr().err
    assert "FEHLENDER NO-GO-VERMERK" not in err and "nicht lesbar" not in err, err
    assert spion.fund == [] and spion.paar == []
    assert maengel_urteil_text(tmp_path, text) == []


def maengel_urteil_text(tmp_path, text):
    return [m for m in _datei(tmp_path, text) if MARKE_URTEIL in m]


def test_zusatz_beobachtung_ohne_klasse(tmp_path):
    """Nicht bindender Einwand ohne lesbare Klasse: die Zeile sagt `Klasse keine`."""
    pid = "zusatz2bbbb2"
    f = befund(pid, 0, "NO-GO", ["EINWAND: scripts/q.py:5 — ohne Klasse"], klassen=None,
               bindend=False)
    ordner = werkstatt(tmp_path)
    schreiben(ordner, bericht([f, befund(pid, 1, "GO")], stufe="leicht"))
    z = zeile_mit(ordner, "%s 0 " % pid)
    assert z is not None, nogo_zeilen(ordner)
    assert z.startswith("%s 0 beobachtung | nicht bindend (Klasse keine, Stufe leicht) | " % pid), z
