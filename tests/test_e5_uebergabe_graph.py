"""Abnahme-Tests #2224 (SYS-GRAPH-PFLEGE-01 E5): der Graph schreibt die Uebergabe selbst,
`landen` haelt an, solange eine Marke offen ist.

Vorab geschrieben vom Test-Schreiber, nicht vom Bauer: rot-gruen ist das Mass des Bauers, er
schreibt diese Datei nicht um. Testnamen und Docstrings nennen die abgenommene Beispiel-Nummer
(Sitzungs-Abnahme, Halte-Tafel beispiele=aus, Pruefziffer 45dd6500f998).

Schnittstelle (steht auch im Bau-Auftrag, Abschnitt "Schnittstelle der Tests"):

* neues Modul `scripts/uebergabe_graph.py` (rein, importiert den Graphen nicht):
  - `schreibe_uebergabe(state, ordner, *, lauf_id=None, log_pfad=None, vorlage=None) -> list[str]`
    legt `<ordner>/Uebergabe.md` aus der Vorlage an (`<ordner>/.github/pull_request_template.md`,
    erste Zeile weg, `info/exclude`) bzw. ergaenzt fehlende Pflicht-Ueberschriften, haengt die
    mechanisch bekannten Angaben ans Ende des jeweiligen Abschnitts und liefert die neu
    geschriebenen oder gefuellten Zeilen. Fehler beim Lesen/Schreiben: `UebergabeFehler`.
  - `nogos_fortschreiben(alt, report) -> list`: haengt die Audit-NO-GOs eines `pruefen_report`
    (belegtes `verdict` NO-GO, ohne `pruefblockade`) an die Liste `alt`; je (pruefung_id,
    pruef_platz) einmal. Das Zustandsfeld heisst `audit_nogos`.
  - `class UebergabeFehler(Exception)`.
* `scripts/ticket_sitzung.py`: `_offene_marken_maengel(steuer, ordner, plan_namen, kommentare, nr) -> list[str]`;
  `plan_namen` = Pfade relativ zu `ordner` (wie `_beispiele_manifest`). Je Mangel ein Text, der
  Datei, Zeilennummer und die Marke nennt. `_pruefreihe` liefert diese Maengel (Exit 2).
* `scripts/graph_starter.py`: Parser-Argument `--fuellstand` (dest `fuellstand`), in
  `_graph_kommando` nur durchgereicht, wenn gesetzt. Graph-Parser: gleiches Argument; Startzustand
  `fuellstand` (None ohne Angabe).

Kein Netz, kein Push, kein echter Graph-Lauf, keine Fremd-CLI. Die Integrations-Tests nutzen die
Git-Welt (lokaler Bare-origin) aus `test_schlank_w3_landen` wie `test_ticketweg_e2`.
"""
# Ticket #3187: Test-entfernt-Trailer im selben Commit melden den W5-Speicherortwechsel ab.
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_schlank_w3_beispiele import WURZEL
import test_schlank_w3_landen as _landen

welt = _landen.welt
integritaet_im_main = _landen.integritaet_im_main   # autouse: sauberer Integritaets-Checker in main
ticket, gh_state = _landen.ticket, _landen.gh_state
# #3236 Runde 12: Diese Git-Testwelt baut auch b.txt/Checker-Code. Derselbe
# fundfreie HTTP-Auditbeleg wie in den Ticket-Tests statt falscher Auditfreiheit;
# echte Marken-/Form-/Auditpruefungen und alle vorhandenen Assertions bleiben.
from test_ticket_sitzung import tool
git = _landen.git

sys.path.insert(0, str(WURZEL / "scripts"))
import ticket_sitzung as ts  # noqa: E402
import graph_starter as gs  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402
import pruef_zeilen as pz  # noqa: E402
from start_hilfe import flags_verborgen, verborgen_kwargs  # noqa: E402

SCHWER = pytest.mark.schwer(
    warum_nicht_leichter="faehrt `ticket_sitzung.py landen --nur-pruefen` in der Git-Welt (Wegwerf-Repo mit lokalem Bare-origin); Ordner, Zweig und Commit-Verlauf gibt es nur in einem echten git",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

# Datei-Marke (Schwere-Test-Regel; ausdrueckliche Router-Ausnahme fuer diese Datei: nur diese Zeile).
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="faehrt `ticket_sitzung.py landen --nur-pruefen` in der Git-Welt (Wegwerf-Repo mit lokalem Bare-origin); Ordner, Zweig und Commit-Verlauf gibt es nur in einem echten git",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

MARKE_FUELLSTAND = "Füllstand: offen (Router misst am Stopp)"
MARKE_URTEIL = "Router-Urteil: offen"
LAUF = "20261118T010203-abcd1234"
LOG = "plan/_runtime/graph_laeufe/ticket-2224__%s.log" % LAUF
VORLAGE = WURZEL / ".github" / "pull_request_template.md"
PFLICHT = ts.UEBERGABE_PFLICHT_ABSCHNITTE


# --- Hilfen -----------------------------------------------------------------------------------

def ug():
    """Das neue Modul; fehlt es, wird JEDER Test, der es braucht, einzeln rot (kein Ueberspringen)."""
    import uebergabe_graph
    return uebergabe_graph


def test_e9_uebergabe_resume_erhaelt_router_fundzeilen(tmp_path, monkeypatch):
    """#3236 E9.4: echter Uebergabe-Schreiber darf Triage nicht ueberschreiben."""
    modul = ug()
    # Nur die git-info/exclude-Grenze ersetzen; die Dokumentbearbeitung bleibt echt.
    monkeypatch.setattr(modul, "_ausschliessen", lambda ordner: None)
    pfad = tmp_path / "Uebergabe.md"
    routerzeile = "code-review · lauf1-f1 · D · behoben in abcdef0"
    pfad.write_text("## Prüf-Funde\n" + routerzeile + "\n", encoding="utf-8")
    modul.schreibe_uebergabe({}, tmp_path, audit_gelaufen=False)
    einmal = pfad.read_text(encoding="utf-8")
    modul.schreibe_uebergabe({}, tmp_path, audit_gelaufen=False)
    zweimal = pfad.read_text(encoding="utf-8")
    assert einmal == zweimal
    assert zweimal.count(routerzeile) == 1
    assert zweimal.count("## Prüf-Funde") == 1


def test_fk2_e9_audit_knoten_transportiert_bau_bericht(tmp_path, monkeypatch):
    """#3236 E9.2: echter Knoten und Diff-Anhang, nur Modellprozess ersetzt.

    Nachbar: test_beispiel_4_landen_nur_pruefen_exit_2_bis_ersetzt prueft
    Uebergabe-Marken, nicht den an die Testfrage gelieferten Bau-Bericht.
    """
    import json
    repo = tmp_path / "werk"
    repo.mkdir()
    from subprocess import run as echt_run
    for args in (["init"], ["-c", "user.name=Test", "-c", "user.email=t@example.invalid",
                            "commit", "--allow-empty", "-m", "basis"],
                 ["branch", "origin/main"]):
        echt_run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                 stdin=subprocess.DEVNULL, timeout=15, **verborgen_kwargs())
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Plan-Abgrenzung: E9.2\n", encoding="utf-8")
    # #5815: Nur Werkstueck-_runtime und erlaubte Quittungs-Pfade werden gelesen.
    # Leere Testwelt statt echter Lauf-Ausgaben; Fehlbericht-Pruefung unveraendert.
    import pruef_unterlagen
    monkeypatch.setattr(pruef_unterlagen, "__file__",
                        str(repo / "scripts" / "pruef_unterlagen.py"))
    gesehen = []

    def run(argv, **kwargs):
        if str(gp.GEGENCHECK_SCRIPT) in argv:
            gesehen.append(Path(argv[argv.index("--prompt-file") + 1]).read_text(
                encoding="utf-8"))
            return subprocess.CompletedProcess(argv, 0, json.dumps(
                {"findings": [], "router_lektuere_noetig": False}), "")
        return echt_run(argv, **{k: v for k, v in kwargs.items() if k != "creationflags"}, creationflags=flags_verborgen(kwargs.get("creationflags", 0)))

    monkeypatch.setattr(subprocess, "run", run)
    st = dict(welle_id="TEST-E9", native="claude", workspace_root=str(repo),
              prompt_file=str(prompt),
              bau_bericht="--- Modell-Bericht (fixture) ---\nE9-Nachbartest und Zusatzfehler")
    gp.pruefen_node(st)
    assert len(gesehen) == 1
    assert "## Bau-Bericht" in gesehen[0]
    assert st["bau_bericht"] in gesehen[0]
    assert "Bau-Diff" in gesehen[0]
    del st["bau_bericht"]
    gp.pruefen_node(st)
    # #5815 A3: diese Welt hat keinen Test-Diff; fehlender Bericht blockiert nicht.
    assert "Bau-Bericht fehlt" in gesehen[1] and "Testfrage entfällt" in gesehen[1]
    assert "PRUEFBLOCKADE: Bau-Bericht fehlt" not in gesehen[1]


def werkstatt(tmp_path):
    """Wegwerf-Ordner mit git, Vorlage und plan/_runtime (kein Hauptordner, kein Netz)."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, **verborgen_kwargs())
    (tmp_path / ".github").mkdir()
    shutil.copy(VORLAGE, tmp_path / ".github" / "pull_request_template.md")
    (tmp_path / "plan" / "_runtime").mkdir(parents=True)
    return tmp_path


def finding(pid, platz, verdict="NO-GO", cli="claude", model="m-a",
            raw="Der Plan aendert\nscripts/x.py:12 nicht.", **extra):
    f = dict(verdict=verdict, cli=cli, model=model, pruefung_id=pid, pruef_platz=platz,
             raw_output=raw, blockers=[], einwaende=[])
    f.update(extra)
    return f


def zustand(findings=(), **extra):
    z = dict(welle_id="ticket-2224", build_model="deepseek/deepseek-flash",
             bau_modell_override=None, pruefen_report={"findings": list(findings)},
             fuellstand=None)
    z.update(extra)
    return z


def lies(ordner):
    return (Path(ordner) / "Uebergabe.md").read_text(encoding="utf-8")


def abschnitt(text, kopf):
    """Zeilen eines Abschnitts (HTML-Kommentare entfernt, Leerzeilen weg)."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    zeilen, drin = [], False
    for z in text.splitlines():
        m = re.match(r"^##[ \t]+(.+?)\s*$", z)
        if m:
            drin = m.group(1) == kopf
            continue
        if drin and z.strip():
            zeilen.append(z)
    return zeilen


def rolle(text, name):
    """Gefuellte Zeilen `- <name>: <wert>` im Abschnitt "Modelle je Rolle" (leere Geruestzeilen zaehlen nicht)."""
    return [z for z in abschnitt(text, "Modelle je Rolle")
            if re.match(r"^\s*[-*+]\s+%s:\s*\S" % re.escape(name), z)]


def nogo_zeilen(text):
    return [z for z in abschnitt(text, ts.NO_GO_UEBERSCHRIFT)]


def router_gefuellt(extra_abschnitte=None, **inhalte):
    """Uebergabe wie vom Router von Hand: alle Pflichtabschnitte; `inhalte`
    ueberschreiben je Abschnitt (Schluessel = Position in PFLICHT; a9 = Kontext-Fuellstand,
    seit #3236 E9.4 steht `Prüf-Funde` an Position 7)."""
    teile = []
    for i, kopf in enumerate(PFLICHT):
        # #3236 E9.4: diese Testwelt erzeugt keine Audit-Inventare.
        standard = ("entfällt, weil auditfreier Stand-Nachzug der Testwelt"
                    if kopf == "Prüf-Funde" else "keine")
        teile.append("## %s\n%s\n\n" % (kopf, inhalte.get("a%d" % i, standard)))
    return "".join(teile)


def pruefe_zeile(modelle, art="Kontra"):
    return ("| %s | Graph-Lauf %s, 2026-11-18 | %s | GO | `x.log` |" % (art, LAUF, modelle))


PRUEF_KOPF = "| Art | Lauf | Modelle | Urteil | Log-Pfad |\n|---|---|---|---|---|"


def plan_text(zeile=None, prosa=""):
    teile = ["# BAUPLAN E5-Probe\n\nText.\n\n"]
    if prosa:
        teile.append(prosa + "\n\n")
    teile.append("## Prüfungen\n\n%s\n" % PRUEF_KOPF)
    if zeile:
        teile.append(zeile + "\n")
    teile.append("\n## Danach\n\nSchluss.\n")
    return "".join(teile)


# ==============================================================================================
# Beispiel 1: zwei Audit-NO-GOs -> genau zwei Zeilen, keine Beitragsdatei
# ==============================================================================================

def _zwei_nogos():
    return [
        finding("aaaa11112222", 0, model="ma", raw="Erster Einwand:\nscripts/x.py:12 ist falsch.\n"),
        finding("bbbb33334444", 1, cli="codex", model="mb", raw="Zweiter Einwand  mit   Leerraum"),
    ]


def test_beispiel_1_zwei_nogos_genau_zwei_zeilen_mit_allen_angaben(tmp_path):
    """Beispiel 1: zwei Audit-NO-GOs -> im Abschnitt NO-GO-Vermerke genau zwei Zeilen mit
    Prueffungs-ID, Platz, Lauf-ID, Log-Pfad, einzeiligem Pruefer-Wortlaut und `Router-Urteil: offen`."""
    ordner = werkstatt(tmp_path)
    fs = _zwei_nogos() + [finding("cccc55556666", 0, verdict="GO", raw="Alles gut")]
    ug().schreibe_uebergabe(zustand(fs), ordner, lauf_id=LAUF, log_pfad=LOG)
    zeilen = nogo_zeilen(lies(ordner))
    assert zeilen == [
        "aaaa11112222 0 %s | Lauf %s | Log %s | Erster Einwand: scripts/x.py:12 ist falsch." % (MARKE_URTEIL, LAUF, LOG),
        "bbbb33334444 1 %s | Lauf %s | Log %s | Zweiter Einwand mit Leerraum" % (MARKE_URTEIL, LAUF, LOG),
    ]
    assert all("\n" not in z for z in zeilen)


def test_beispiel_1_werkzeugausfall_ist_kein_nogo_vermerk(tmp_path):
    """Beispiel 1 (Abgrenzung): ein Pruefer-Ausfall (`pruefblockade`, kein Verdikt) ist kein NO-GO."""
    ordner = werkstatt(tmp_path)
    fs = [finding("aaaa11112222", 0, verdict=None, pruefblockade=["PRUEFBLOCKADE: kein Zugriff"]),
          finding("bbbb33334444", 1)]
    ug().schreibe_uebergabe(zustand(fs), ordner, lauf_id=LAUF, log_pfad=LOG)
    zeilen = nogo_zeilen(lies(ordner))
    assert len(zeilen) == 1 and zeilen[0].startswith("bbbb33334444 1 ")


def test_beispiel_1_fehlende_lauf_angaben_stehen_als_fehlt(tmp_path):
    """Beispiel 1 (Auftrag A4): fehlt Lauf-ID oder Log-Pfad, steht `fehlt: <was>`, nie ein erfundener Wert, nie leer."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand([finding("aaaa11112222", 0)]), ordner)
    (zeile,) = nogo_zeilen(lies(ordner))
    teile = zeile.split(" | ")
    assert len(teile) == 4 and teile[0] == "aaaa11112222 0 " + MARKE_URTEIL
    assert teile[1].startswith("Lauf ") and "fehlt:" in teile[1]
    assert teile[2].startswith("Log ") and "fehlt:" in teile[2]


def test_beispiel_1_keine_beitragsdatei_in_plan_runtime(tmp_path):
    """Beispiel 1: es entsteht keine Beitragsdatei in `plan/_runtime/` (Dateiliste vorher = nachher)."""
    ordner = werkstatt(tmp_path)
    vorher = sorted(p.name for p in (ordner / "plan" / "_runtime").iterdir())
    ug().schreibe_uebergabe(zustand(_zwei_nogos()), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert sorted(p.name for p in (ordner / "plan" / "_runtime").iterdir()) == vorher
    assert (ordner / "Uebergabe.md").is_file()


def test_beispiel_1_vermerk_leser_meldet_marken_zeilen_als_unlesbar_und_blockt_nicht(tmp_path):
    """Beispiel 1 (Auftrag A4): `_nogovermerke_lesen` bleibt unveraendert; die Marken-Zeile ist dort
    "unlesbar, uebersprungen" (gewollt)."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand(_zwei_nogos()), ordner, lauf_id=LAUF, log_pfad=LOG)
    zeilen = nogo_zeilen(lies(ordner))
    vermerke, unlesbar = ts._nogovermerke_lesen(zeilen)
    assert vermerke == [] and len(unlesbar) == 2


def test_beispiel_1_nogos_frueherer_runden_gehen_nicht_verloren(tmp_path):
    """Beispiel 1 (Auftrag, Zustandsfeld `audit_nogos`): `pruefen_report` wird je Runde ersetzt; die
    NO-GOs fruehere Runden sammelt `nogos_fortschreiben` additiv, je (Pruefung, Platz) einmal."""
    runde1 = {"findings": [finding("aaaa11112222", 0), finding("xxxx00000000", 1, verdict="GO")]}
    runde2 = {"findings": [finding("aaaa11112222", 0), finding("bbbb33334444", 1),
                           finding("cccc55556666", 0, verdict=None,
                                   pruefblockade=["PRUEFBLOCKADE: weg"])]}
    stand = ug().nogos_fortschreiben([], runde1)
    stand = ug().nogos_fortschreiben(stand, runde2)
    assert [(f["pruefung_id"], f["pruef_platz"]) for f in stand] == [
        ("aaaa11112222", 0), ("bbbb33334444", 1)]
    ordner = werkstatt(tmp_path)
    # Zustand der letzten Runde (GO) + gesammelte Liste: beide NO-GOs stehen in der Uebergabe.
    ug().schreibe_uebergabe(zustand([finding("dddd77778888", 0, verdict="GO")], audit_nogos=stand),
                            ordner, lauf_id=LAUF, log_pfad=LOG)
    assert [z.split(" ")[:2] for z in nogo_zeilen(lies(ordner))] == [
        ["aaaa11112222", "0"], ["bbbb33334444", "1"]]


# ==============================================================================================
# Beispiel 2: anlegen aus Vorlage, fehlende Ueberschriften, nur anhaengen
# ==============================================================================================

def test_beispiel_2_fehlt_uebergabe_wird_aus_der_vorlage_angelegt(tmp_path):
    """Beispiel 2: fehlt `Uebergabe.md`, legt der Graph sie aus der Vorlage an (alle neun Pflicht-Ueberschriften)."""
    ordner = werkstatt(tmp_path)
    assert not (ordner / "Uebergabe.md").exists()
    ug().schreibe_uebergabe(zustand(), ordner, lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    koepfe = re.findall(r"^##[ \t]+(.+?)\s*$", text, flags=re.MULTILINE)
    # #3236 E9.4: neuer Pflichtabschnitt, bisherige neun bleiben geprueft.
    assert all(k in koepfe for k in PFLICHT) and len(PFLICHT) == 10
    assert "Prüf-Funde" in koepfe
    assert not text.startswith("Closes #")                       # erste Vorlage-Zeile weg wie `_uebergabe_lesen`
    ausschluss = (ordner / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert "/Uebergabe.md" in ausschluss.splitlines()


def test_beispiel_2_fehlende_pflicht_ueberschrift_wird_angelegt_rest_bleibt(tmp_path):
    """Beispiel 2: fehlt in einer vorhandenen Datei eine Pflicht-Ueberschrift, legt der Graph sie an;
    alles Vorhandene bleibt als Anfang der Datei erhalten."""
    ordner = werkstatt(tmp_path)
    vorher = "## Was und warum\nDer Router hat das geschrieben.\n\n## Werkzeug-Funde\nkeine\n"
    (ordner / "Uebergabe.md").write_bytes(vorher.encode("utf-8"))
    ug().schreibe_uebergabe(zustand(), ordner, lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    koepfe = re.findall(r"^##[ \t]+(.+?)\s*$", text, flags=re.MULTILINE)
    assert all(k in koepfe for k in PFLICHT)
    assert "## Was und warum\nDer Router hat das geschrieben.\n" in text
    assert "## Werkzeug-Funde\nkeine\n" in text


def _router_datei_mit_urteil():
    inhalt = router_gefuellt(
        a0="Der Router erklaert: das aendert sich fuer Hans.\r\nZweite Zeile mit Umlaut ä.",
        a5="- Bau: claude/vom-router\n- Kontra: claude/k0\n- Treue: claude/t0\n"
           "- Plan-Gegencheck: claude/p0\n- Audit: claude/a0",
        a6="aaaa11112222 0 stimmte Der Einwand war richtig\n"
           "zzzz99990000 1 stimmte-nicht schon im Test abgedeckt",
        a9="- Wert: 41 %\n- Quelle: get_usage")
    return inhalt.encode("utf-8")


def test_beispiel_2_gefuellter_abschnitt_bleibt_byte_fuer_byte_nur_angehaengt(tmp_path):
    """Beispiel 2: ein vom Router gefuellter Abschnitt ("Was und warum", `<id> <platz> stimmte ...` in
    NO-GO-Vermerke) bleibt Byte fuer Byte unveraendert; der Graph haengt nur an."""
    ordner = werkstatt(tmp_path)
    vorher = _router_datei_mit_urteil()
    (ordner / "Uebergabe.md").write_bytes(vorher)
    fs = [finding("aaaa11112222", 0), finding("bbbb33334444", 1)]
    ug().schreibe_uebergabe(zustand(fs), ordner, lauf_id=LAUF, log_pfad=LOG)
    nachher = (ordner / "Uebergabe.md").read_bytes()
    zeilen_v = vorher.splitlines(keepends=True)
    zeilen_n = nachher.splitlines(keepends=True)
    # Jede alte Zeile steht unveraendert und in der alten Reihenfolge da; neu sind nur Zeilen.
    pos = 0
    for z in zeilen_v:
        pos = zeilen_n.index(z, pos) + 1
    neu = [z for z in zeilen_n if z not in zeilen_v]
    text = nachher.decode("utf-8")
    # "Was und warum": der ganze Abschnitt als Byteblock unveraendert.
    block = vorher[:vorher.index(b"## Abweichungen vom Plan")]
    assert nachher.startswith(block)
    # Router-Urteile bleiben, die neuen Zeilen folgen danach im selben Abschnitt.
    nogo = nogo_zeilen(text)
    assert nogo[:2] == ["aaaa11112222 0 stimmte Der Einwand war richtig",
                        "zzzz99990000 1 stimmte-nicht schon im Test abgedeckt"]
    # aaaa11112222 Platz 0 hat der Router schon beurteilt: keine zweite Zeile dafuer, nur bbbb... kommt dazu.
    assert [z.split(" ")[:2] for z in nogo[2:]] == [["bbbb33334444", "1"]]
    assert len(neu) == 1 and neu[0].decode("utf-8").startswith("bbbb33334444 1 ")


def test_beispiel_2_gefuellte_rollen_und_fuellstand_bleiben_unveraendert(tmp_path):
    """Beispiel 2 (Auftrag A3/A5): bereits befuellte Rollen-Zeilen und ein gemessener Fuellstand
    bleiben unveraendert (kein zweites `- Bau:`, kein `offen` daneben)."""
    ordner = werkstatt(tmp_path)
    (ordner / "Uebergabe.md").write_bytes(_router_datei_mit_urteil())
    ug().schreibe_uebergabe(zustand([finding("bbbb33334444", 1)], fuellstand="77 % · x"),
                            ordner, lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    assert rolle(text, "Bau") == ["- Bau: claude/vom-router"]
    assert rolle(text, "Audit") == ["- Audit: claude/a0"]
    assert abschnitt(text, "Kontext-Füllstand") == ["- Wert: 41 %", "- Quelle: get_usage"]


def test_beispiel_2_zweiter_lauf_haengt_an_wiederholt_aber_nichts(tmp_path):
    """Beispiel 2 (Auftrag A2): derselbe Lauf zweimal -> Datei bleibt gleich; ein weiterer Lauf mit
    neuer Pruefungs-ID haengt seine Zeile an, die erste Zeile bleibt."""
    ordner = werkstatt(tmp_path)
    z = zustand([finding("aaaa11112222", 0)])
    ug().schreibe_uebergabe(z, ordner, lauf_id=LAUF, log_pfad=LOG)
    erste = (ordner / "Uebergabe.md").read_bytes()
    ug().schreibe_uebergabe(z, ordner, lauf_id=LAUF, log_pfad=LOG)
    assert (ordner / "Uebergabe.md").read_bytes() == erste
    ug().schreibe_uebergabe(zustand([finding("bbbb33334444", 1)]), ordner,
                            lauf_id="20261118T020304-ffff0000", log_pfad=LOG)
    zeilen = nogo_zeilen(lies(ordner))
    assert [x.split(" ")[:2] for x in zeilen] == [["aaaa11112222", "0"], ["bbbb33334444", "1"]]


def test_beispiel_2_unlesbare_datei_meldet_uebergabefehler_statt_still_auszulassen(tmp_path):
    """Beispiel 2 (Auftrag A6): ist die Datei nicht les-/schreibbar, kommt ein benannter Fehler,
    kein stilles Auslassen (Der Aufrufer im Graphen meldet ihn ins Log und endet wie vorher)."""
    ordner = werkstatt(tmp_path)
    (ordner / "Uebergabe.md").mkdir()
    with pytest.raises(ug().UebergabeFehler):
        ug().schreibe_uebergabe(zustand(), ordner, lauf_id=LAUF, log_pfad=LOG)


# ==============================================================================================
# Beispiel 3: Modelle je Rolle, `keine no-go`, Kontext-Fuellstand
# ==============================================================================================

def _zustand_mit_allen_rollen(**extra):
    z = zustand(
        [finding("aaaa11112222", 0, cli="claude", model="ma", verdict="GO"),
         finding("bbbb33334444", 1, cli="codex", model="mb", verdict="GO")],
        kontra_report={"gegencheck": {"findings": [{"cli": "claude", "model": "k1"},
                                                  {"cli": "codex", "model": "k2"}]}},
        treue_report={"pruefer": [{"cli": "claude", "model": "t1"}, {"cli": "opencode", "model": "t2"}]},
        plan_gc_report={"laeufe": [{"plan_doc": "docs/BAUPLAN_X.md", "report": {
            "findings": [{"cli": "claude", "model": "p1", "verdict": "GO"},
                         {"cli": "codex", "model": "p2", "verdict": "GO"}]}}]})
    z.update(extra)
    return z


def test_beispiel_3_modelle_je_rolle_bau_audit_und_plan_pruefer(tmp_path):
    """Beispiel 3: "Modelle je Rolle" nennt Bau-, Audit- und Plan-Pruefer-Modelle (Kontra, Treue, Plan-GC)."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(_zustand_mit_allen_rollen(), ordner, lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    assert rolle(text, "Bau") == ["- Bau: deepseek/deepseek-flash"]
    assert rolle(text, "Audit") == ["- Audit: claude/ma · codex/mb"]
    assert rolle(text, "Kontra") == ["- Kontra: claude/k1 · codex/k2"]
    assert rolle(text, "Treue") == ["- Treue: claude/t1 · opencode/t2"]
    assert rolle(text, "Plan-Gegencheck") == ["- Plan-Gegencheck: claude/p1 · codex/p2"]


def test_beispiel_3_bau_modell_override_geht_vor_build_model(tmp_path):
    """Beispiel 3: Bau-Modell = `bau_modell_override` vor `build_model`."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand(bau_modell_override="claude/sonnet-x"), ordner, lauf_id=LAUF, log_pfad=LOG)
    (zeile,) = rolle(lies(ordner), "Bau")
    assert "claude/sonnet-x" in zeile and "deepseek" not in zeile


def test_beispiel_3_rolle_ohne_lauf_eintrag_bleibt_leer(tmp_path):
    """Beispiel 3: eine Rolle ohne Lauf-Eintrag bleibt unausgefuellt (nichts erfunden)."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand(), ordner, lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    assert rolle(text, "Kontra") == [] and rolle(text, "Treue") == [] and rolle(text, "Plan-Gegencheck") == []
    assert rolle(text, "Audit") == []                      # kein Audit-Finding im Lauf
    assert len(rolle(text, "Bau")) == 1


def test_beispiel_3_lauf_ohne_nogo_traegt_keine_no_go(tmp_path):
    """Beispiel 3: ein Lauf ohne NO-GO traegt im Abschnitt NO-GO-Vermerke die Zeile `keine no-go`."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand([finding("aaaa11112222", 0, verdict="GO")]), ordner,
                            lauf_id=LAUF, log_pfad=LOG)
    assert nogo_zeilen(lies(ordner)) == [ts.NO_GO_KEINE] == ["keine no-go"]
    assert ts._nogovermerke_lesen(nogo_zeilen(lies(ordner))) == ([], [])


def test_beispiel_3_keine_no_go_nicht_neben_routerzeilen(tmp_path):
    """Beispiel 3 (Auftrag A4): `keine no-go` nur, wenn der Abschnitt noch leer ist."""
    ordner = werkstatt(tmp_path)
    (ordner / "Uebergabe.md").write_bytes(_router_datei_mit_urteil())
    ug().schreibe_uebergabe(zustand([finding("aaaa11112222", 0, verdict="GO")]), ordner,
                            lauf_id=LAUF, log_pfad=LOG)
    assert ts.NO_GO_KEINE not in nogo_zeilen(lies(ordner))


def test_beispiel_3_fuellstand_ohne_angabe_ist_die_offene_marke(tmp_path):
    """Beispiel 3, Fall 1: ohne `--fuellstand` traegt "Kontext-Fuellstand" `Fuellstand: offen (Router misst am Stopp)`."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand(), ordner, lauf_id=LAUF, log_pfad=LOG)
    zeilen = abschnitt(lies(ordner), "Kontext-Füllstand")
    assert "- Wert: " + MARKE_FUELLSTAND in zeilen


def test_beispiel_3_fuellstand_mit_angabe_traegt_wert_und_quelle(tmp_path):
    """Beispiel 3, Fall 2: mit Angabe beim Start steht der Wert (Text vor ` · `) und die Quelle (danach), kein `offen`."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand(fuellstand="41 % · get_usage"), ordner, lauf_id=LAUF, log_pfad=LOG)
    zeilen = abschnitt(lies(ordner), "Kontext-Füllstand")
    assert zeilen == ["- Wert: 41 %", "- Quelle: get_usage"]


def test_beispiel_3_fuellstand_ohne_quelle_sagt_fehlt(tmp_path):
    """Beispiel 3 (Auftrag A5): fehlt die Quelle, steht `fehlt: Quelle nicht angegeben`."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand(fuellstand="41 %"), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert abschnitt(lies(ordner), "Kontext-Füllstand") == [
        "- Wert: 41 %", "- Quelle: fehlt: Quelle nicht angegeben"]


# ==============================================================================================
# Beispiel 4: `landen --nur-pruefen` meldet offene Marken als Mangel (Exit 2)
# ==============================================================================================

def _uebergabe_text(**inhalte):
    return router_gefuellt(**inhalte)


def _marken_maengel(tmp_path, uebergabe=None, plaene=None):
    """Aufruf der Prueffunktion mit Wegwerf-Dateien; `plaene` = {relativer Name: Text}."""
    if uebergabe is not None:
        (tmp_path / "Uebergabe.md").write_bytes(uebergabe.encode("utf-8"))
    for name, text in (plaene or {}).items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
    return ts._offene_marken_maengel(tmp_path, tmp_path, list(plaene or {}), [], "42")


def test_beispiel_4_offenes_router_urteil_ist_ein_mangel_mit_datei_und_zeile(tmp_path):
    """Beispiel 4: jede Zeile in `Uebergabe.md` mit `Router-Urteil: offen` ist ein Mangel (Datei und Zeile)."""
    text = _uebergabe_text(a6="aaaa11112222 0 %s | Lauf x | Log y | Wortlaut" % MARKE_URTEIL)
    zeile_nr = text.splitlines().index(
        "aaaa11112222 0 %s | Lauf x | Log y | Wortlaut" % MARKE_URTEIL) + 1
    maengel = _marken_maengel(tmp_path, text)
    assert len(maengel) == 1
    assert "Uebergabe.md" in maengel[0] and str(zeile_nr) in maengel[0] and MARKE_URTEIL in maengel[0]
    assert "stimmte" in maengel[0]                      # nennt den Ausweg


def test_beispiel_4_offener_fuellstand_ist_ein_mangel(tmp_path):
    """Beispiel 4: jede Zeile in `Uebergabe.md` mit `Fuellstand: offen` ist ein Mangel."""
    text = _uebergabe_text(a9="- Wert: %s\n- Quelle: fehlt: x" % MARKE_FUELLSTAND)
    maengel = _marken_maengel(tmp_path, text)
    assert len(maengel) == 1 and "Uebergabe.md" in maengel[0] and "Füllstand: offen" in maengel[0]


def test_beispiel_4_nach_dem_ersetzen_kein_mangel_mehr(tmp_path):
    """Beispiel 4: nach `<id> <platz> stimmte|stimmte-nicht [Grund]` und gemessenem Fuellstand meldet es nichts."""
    text = _uebergabe_text(a6="aaaa11112222 0 stimmte Einwand war richtig\nbbbb33334444 1 stimmte-nicht Test deckt es",
                           a9="- Wert: 41 %\n- Quelle: get_usage")
    assert _marken_maengel(tmp_path, text) == []


def test_beispiel_4_handweg_uebergabe_ohne_marke_wie_vor_e5(tmp_path):
    """Beispiel 4: eine Handweg-Uebergabe ohne Marke wird wie bisher beurteilt; `_uebergabe_lesen` und
    `_nogovermerke_lesen` liefern fuer sie dieselben Ergebnisse (auch mit Marken-Zeile: lesen bleibt gleich)."""
    handweg = _uebergabe_text(a6="aaaa11112222 0 stimmte Grund", a9="- Wert: 41 %\n- Quelle: x")
    (tmp_path / "Uebergabe.md").write_bytes(handweg.encode("utf-8"))
    ts_ausschluss = tmp_path / "exclude"
    original = ts._exclude_pfad
    ts._exclude_pfad = lambda o: ts_ausschluss
    try:
        assert ts._uebergabe_lesen(tmp_path) == (handweg, None)
        assert ts._nogovermerke_lesen(["aaaa11112222 0 stimmte Grund"]) == (
            [("aaaa11112222", 0, "stimmte", "Grund")], [])
        mit_marke = _uebergabe_text(a6="aaaa11112222 0 %s | Lauf x | Log y | W" % MARKE_URTEIL)
        (tmp_path / "Uebergabe.md").write_bytes(mit_marke.encode("utf-8"))
        assert ts._uebergabe_lesen(tmp_path) == (mit_marke, None)          # lesen blockt nicht selbst
        assert ts._nogovermerke_lesen(["aaaa11112222 0 %s | Lauf x | Log y | W" % MARKE_URTEIL]) == (
            [], ["aaaa11112222 0 %s | Lauf x | Log y | W" % MARKE_URTEIL])
    finally:
        ts._exclude_pfad = original
    assert _marken_maengel(tmp_path, handweg) == []


def test_beispiel_4_marke_in_html_kommentar_zaehlt_nicht(tmp_path):
    """Beispiel 4 (Auftrag B7): gelesen wird nach HTML-Kommentar-Entfernung wie `_abschnitte_zerlegen`."""
    text = _uebergabe_text(a6="keine no-go\n<!-- aaaa11112222 0 %s | Lauf x -->" % MARKE_URTEIL)
    assert _marken_maengel(tmp_path, text) == []


def test_beispiel_4_pruefzeile_mit_offenem_fuellstand_im_bauplan_ist_ein_mangel(tmp_path):
    """Beispiel 4: eine Pruef-Zeile in `## Pruefungen` eines beruehrten BAUPLAN_*.md, deren Spalte
    "Modelle" mit `Fuellstand: offen (Router misst am Stopp)` endet, ist ein Mangel."""
    zeile = pruefe_zeile("claude/a · codex/b · " + MARKE_FUELLSTAND)
    plan = "docs/BAUPLAN_E5_probe.md"
    maengel = _marken_maengel(tmp_path, _uebergabe_text(), {plan: plan_text(zeile)})
    assert len(maengel) == 1
    assert "BAUPLAN_E5_probe.md" in maengel[0] and "Füllstand: offen" in maengel[0]
    nr = plan_text(zeile).splitlines().index(zeile) + 1
    assert str(nr) in maengel[0]


def test_beispiel_4_pruefzeile_mit_gemessenem_wert_ist_kein_mangel(tmp_path):
    """Beispiel 4: ist der Fuellstand in der Pruef-Zeile gemessen eingetragen, kein Mangel mehr."""
    zeile = pruefe_zeile("claude/a · codex/b · Füllstand: 41 % · get_usage")
    assert _marken_maengel(tmp_path, _uebergabe_text(), {"docs/BAUPLAN_E5_probe.md": plan_text(zeile)}) == []


def test_beispiel_4_prosa_und_andere_tabellen_loesen_keinen_mangel_aus(tmp_path):
    """Beispiel 4: Prosa, die die Marke nur erwaehnt, und Zeilen anderer Tabellen (auch im Abschnitt
    `## Pruefungen`) oder ausserhalb der Pruef-Zeilen-Tabelle loesen keinen Mangel aus."""
    prosa = ("Die Marke `%s` steht am Ende der Spalte Modelle; sie bleibt offen,\n"
             "bis der Router misst: %s\n\n"
             "| Frage | Antwort |\n|---|---|\n| Was ist offen? | %s |" % (MARKE_FUELLSTAND, MARKE_FUELLSTAND, MARKE_FUELLSTAND))
    in_pruefungen = ("\n| Frage | Antwort |\n|---|---|\n| Fuellstand | %s |\n" % MARKE_FUELLSTAND)
    text = plan_text(pruefe_zeile("claude/a · Füllstand: 41 % · x"), prosa=prosa)
    text = text.replace("\n## Danach", in_pruefungen + "\n## Danach")
    # Marke in der Spalte "Urteil" (nicht in "Modelle") und Tabelle ausserhalb von `## Pruefungen`
    text += "\n## Anderes\n\n" + PRUEF_KOPF + "\n" + pruefe_zeile("claude/a · " + MARKE_FUELLSTAND) + "\n"
    text += "\n## Noch eins\n\n%s\n" % PRUEF_KOPF
    ausserhalb = text.replace("## Danach", "## Danach")
    assert _marken_maengel(tmp_path, _uebergabe_text(), {"docs/BAUPLAN_E5_probe.md": ausserhalb}) == []


def test_beispiel_4_nur_beruehrte_bauplaene_werden_gelesen(tmp_path):
    """Beispiel 4: gelesen werden nur die `plan_namen` (vom Ticket beruehrte Papiere); ein anderes
    Papier mit Marke im Ordner bleibt unbeachtet."""
    zeile = pruefe_zeile("claude/a · " + MARKE_FUELLSTAND)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "BAUPLAN_fremd.md").write_text(plan_text(zeile), encoding="utf-8")
    assert _marken_maengel(tmp_path, _uebergabe_text(), {}) == []


@SCHWER
def test_beispiel_4_landen_nur_pruefen_exit_2_bis_ersetzt(welt):
    """Beispiel 4 (Ende-zu-Ende): `landen 42 --nur-pruefen` meldet die offenen Marken in `Uebergabe.md`
    mit Exit 2; nach dem Ersetzen ist der Marken-Mangel weg; die Handweg-Uebergabe davor war ohne Mangel."""
    w = welt
    ordner = ticket(w)
    pfad = ordner / "Uebergabe.md"
    pfad.write_text(_uebergabe_text(), encoding="utf-8")
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert p.returncode == 0 and MARKE_URTEIL not in p.stderr, p.stdout + p.stderr     # Handweg unveraendert
    pfad.write_text(_uebergabe_text(
        a6="aaaa11112222 0 %s | Lauf x | Log y | W" % MARKE_URTEIL,
        a9="- Wert: %s\n- Quelle: fehlt: x" % MARKE_FUELLSTAND), encoding="utf-8")
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert p.returncode == 2, p.stdout + p.stderr
    assert MARKE_URTEIL in p.stderr and "Füllstand: offen" in p.stderr and str(pfad) in p.stderr
    pfad.write_text(_uebergabe_text(a6="aaaa11112222 0 stimmte Grund",
                                    a9="- Wert: 41 %\n- Quelle: get_usage"), encoding="utf-8")
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["merges"] == [] if w["state"].exists() else True


def _plan_im_ticket(w, ordner, zeile, prosa=""):
    pfad = ordner / "docs" / "BAUPLAN_E5_probe.md"
    pfad.parent.mkdir(exist_ok=True)
    pfad.write_text(plan_text(zeile, prosa=prosa), encoding="utf-8")
    (ordner / "scripts").mkdir(exist_ok=True)           # Attrappe, damit die Papier-Pruefung nicht dazwischenfunkt
    (ordner / "scripts" / "papier_check.py").write_text("raise SystemExit(0)" + chr(10), encoding="utf-8")
    git(ordner, "add", "docs/BAUPLAN_E5_probe.md", "scripts/papier_check.py")
    git(ordner, "commit", "-m", "Plan mit Pruef-Zeile")
    return pfad


@SCHWER
def test_beispiel_4_landen_nur_pruefen_meldet_pruefzeile_des_bauplans(welt):
    """Beispiel 4 (Ende-zu-Ende): die offene Marke in der Pruef-Zeile eines vom Ticket beruehrten
    BAUPLAN_*.md ist ein Mangel (Exit 2); mit gemessenem Wert ist dieser Mangel weg."""
    w = welt
    ordner = ticket(w)
    (ordner / "Uebergabe.md").write_text(_uebergabe_text(), encoding="utf-8")
    pfad = _plan_im_ticket(w, ordner, pruefe_zeile("claude/a · " + MARKE_FUELLSTAND))
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert p.returncode == 2 and MARKE_FUELLSTAND in p.stdout + p.stderr, p.stdout + p.stderr
    assert "BAUPLAN_E5_probe.md" in p.stdout + p.stderr
    pfad.write_text(plan_text(pruefe_zeile("claude/a · Füllstand: 41 % · get_usage")), encoding="utf-8")
    git(ordner, "add", "docs/BAUPLAN_E5_probe.md")
    git(ordner, "commit", "-m", "Fuellstand gemessen")
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert MARKE_FUELLSTAND not in p.stdout + p.stderr, p.stdout + p.stderr


@SCHWER
def test_beispiel_4_landen_prosa_erwaehnung_der_marke_blockt_nicht(welt):
    """Beispiel 4 (Ende-zu-Ende, Negativfall): ein BAUPLAN, der die Marke nur in Prosa und in einer
    Antwort-Tabelle erwaehnt, loest keinen Marken-Mangel aus."""
    w = welt
    ordner = ticket(w)
    (ordner / "Uebergabe.md").write_text(_uebergabe_text(), encoding="utf-8")
    prosa = ("Die Marke %s bleibt offen.\n\n| Frage | Antwort |\n|---|---|\n| Marke | %s |"
             % (MARKE_FUELLSTAND, MARKE_FUELLSTAND))
    _plan_im_ticket(w, ordner, pruefe_zeile("claude/a · Füllstand: 41 % · x"), prosa=prosa)
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert MARKE_FUELLSTAND not in p.stdout + p.stderr, p.stdout + p.stderr


# ==============================================================================================
# Beispiel 5: `--fuellstand` am Start, Durchreichen, sauberes GO ohne Halt
# ==============================================================================================

def test_beispiel_5_starter_parser_und_durchreichen(tmp_path):
    """Beispiel 5: `graph_starter.py --fuellstand "<Wert . Quelle>"` wird an den Graphen durchgereicht;
    ohne Angabe bleibt die Kommandozeile unveraendert."""
    wert = "41 % · get_usage"
    args = gs.build_parser().parse_args(["--von", "pruefung", "--prompt-file", "p.md"])
    assert args.fuellstand is None
    args.welle_id = args.set_id = "ticket-2224"
    ohne = gs._graph_kommando(args)
    assert "--fuellstand" not in ohne
    mit_args = gs.build_parser().parse_args(
        ["--von", "pruefung", "--prompt-file", "p.md", "--fuellstand", wert])
    assert mit_args.fuellstand == wert
    mit_args.welle_id = mit_args.set_id = "ticket-2224"
    mit = gs._graph_kommando(mit_args)
    i = mit.index("--fuellstand")
    assert mit[i + 1] == wert
    assert mit[:i] + mit[i + 2:] == ohne


def test_beispiel_5_graph_parser_kennt_die_option():
    """Beispiel 5: der Graph nimmt `--fuellstand` an; Vorgabe None."""
    p = gp._build_arg_parser()
    basis = ["--welle-id", "TEST-e5", "--set-id", "ticket-2224"]
    assert p.parse_args(basis + ["--fuellstand", "41 % · get_usage"]).fuellstand == "41 % · get_usage"
    assert p.parse_args(basis).fuellstand is None


def _startzustand(monkeypatch, extra, tmp_path):
    """Startzustand, den `main` an `run` gibt (run ersetzt, kein Lauf)."""
    # #3236: kontra initialisiert seine Git-Wurzel beim ersten Import. Diesen
    # Aufbau vor der globalen Prozesssperre erledigen, damit der spaetere
    # Kommentarformatierer nicht vom Importzustand anderer Testdateien abhaengt.
    __import__("kontra")
    gesehen = []

    def run(state, *a, **k):
        gesehen.append(dict(state))
        return dict(state)

    # Papier-Ort ist eine externe Systemgrenze: dieser Startzustands-Test
    # braucht weder den echten Ticket-Papierbaum noch dessen Git-Abfragen.
    # REPO_ROOT auf den Wegwerf-Ort lenken; main und die Fuellstand-Uebergabe
    # bleiben echt, ebenso die Prozesssperre (keine Abschwaechung fuer Gruen).
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(gp._wurzeln, "papier_basis", lambda **kwargs: tmp_path)
    monkeypatch.setattr(gp, "run", run)
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: pytest.fail("kein Prozessstart"))
    gp.main(["--welle-id", "TEST-e5", "--set-id", "ticket-2224", "--build-cli", "opencode",
             "--build-model", "m", "--build-task-file", "t.md", "--build-out-dir", "o",
             "--test-path", "p.py", "--native", "claude", "--prompt-file", "x.md",
             "--konzept-doc", "keins", "--hauptplan-doc", "keins"] + extra)
    assert gesehen, "main hat run nicht erreicht"
    return gesehen[0]


def test_beispiel_5_graph_start_setzt_zustandsfeld_fuellstand(monkeypatch, tmp_path):
    """Beispiel 5: mit Angabe steht der Wert im Startzustand; ohne Angabe ist das Feld None (offene Marke)."""
    assert _startzustand(monkeypatch, ["--fuellstand", "41 % · get_usage"], tmp_path)["fuellstand"] == "41 % · get_usage"
    assert _startzustand(monkeypatch, [], tmp_path)["fuellstand"] is None


def test_beispiel_5_pruef_kommentare_tragen_den_wert_statt_offen(monkeypatch, tmp_path):
    """Beispiel 5: die Fuellstand-Zeile der vom Graphen gebauten Pruef-Kommentare traegt den Wert
    statt "offen" (#3187 W5: Kommentar statt Plan-Zeile)."""
    kontra = {"gegencheck": {"findings": [{"cli": "claude", "model": "k1",
                                           "pruefung_id": "k1k1k1k1k1k1"}]}, "auswertbar": True}
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "BAUPLAN_X.md").write_text("# Plan\n", encoding="utf-8")
    fp, _paare = pz.plan_stand(str(tmp_path), ["docs/BAUPLAN_X.md"])
    for angabe, ende in (("41 % · get_usage", "Füllstand: 41 % · get_usage"), (None, MARKE_FUELLSTAND)):
        st = _startzustand(monkeypatch, ["--fuellstand", angabe] if angabe else [], tmp_path)
        st = dict(st, kontra_report=kontra, kontra_angriffe=[], welle_id="ticket-2224",
                  plan_docs=["docs/BAUPLAN_X.md"])
        ((station, kommentar),) = pz.baue_kommentare(st, [], wurzel=str(tmp_path),
                                                     erwarteter_pruefwert=fp)
        assert station == "kontra" and ende in kommentar.splitlines()


def _router_fuellt_rest(pfad, abschnitte):
    """Wie im Handweg: der Router schreibt `keine` in die Abschnitte, die er verantwortet."""
    text = pfad.read_text(encoding="utf-8")
    for kopf in abschnitte:
        inhalt = ("entfällt, weil auditfreier Stand-Nachzug der Testwelt"
                  if kopf == "Prüf-Funde" else "keine")
        text = re.sub(r"(^## %s[ \t]*\n)" % re.escape(kopf), r"\g<1>" + inhalt + "\n",
                      text, count=1, flags=re.MULTILINE)
    pfad.write_text(text, encoding="utf-8")


@SCHWER
def test_beispiel_5_sauberes_go_mit_fuellstand_ohne_marken_mangel(welt):
    """Beispiel 5: mit `--fuellstand` und sauberem GO (ohne NO-GO) meldet `landen --nur-pruefen` fuer
    `Uebergabe.md` keinen Mangel aus den Marken; die uebrigen Pflicht-Abschnitte fuellt der Router.
    Ohne Angabe waere dieselbe Uebergabe ein Marken-Mangel."""
    w = welt
    ordner = ticket(w)
    pfad = ordner / "Uebergabe.md"
    if pfad.exists():
        pfad.unlink()
    state = zustand([finding("aaaa11112222", 0, verdict="GO"), finding("bbbb33334444", 1, verdict="GO")],
                    fuellstand="41 % · get_usage")
    ug().schreibe_uebergabe(state, ordner, lauf_id=LAUF, log_pfad=LOG)
    _router_fuellt_rest(pfad, ["Was und warum", "Abweichungen vom Plan", "Werkzeug-Funde",
                                "Offen bei Hans + nächste Schritte", "⚠ SCOPE-ÄNDERUNG", "Folge von", "Prüf-Funde"])
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Füllstand: offen" not in p.stderr and MARKE_URTEIL not in p.stderr
    # Gegenprobe: dieselbe Uebergabe ohne Angabe beim Start traegt die Marke und haelt an.
    pfad.unlink()
    ug().schreibe_uebergabe(dict(state, fuellstand=None), ordner, lauf_id=LAUF, log_pfad=LOG)
    _router_fuellt_rest(pfad, ["Was und warum", "Abweichungen vom Plan", "Werkzeug-Funde",
                                "Offen bei Hans + nächste Schritte", "⚠ SCOPE-ÄNDERUNG", "Folge von", "Prüf-Funde"])
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert p.returncode == 2 and "Füllstand: offen" in p.stderr, p.stdout + p.stderr


# ==============================================================================================
# Aufruf im Graphen: abschluss_node schreibt VOR `landen`
# ==============================================================================================

def test_beispiel_1_bis_3_abschluss_node_schreibt_uebergabe_vor_dem_landen_aufruf(tmp_path, monkeypatch):
    """Beispiele 1 bis 3 (Auftrag A): `abschluss_node` schreibt die Uebergabe, BEVOR es
    `ticket_sitzung.py landen` aufruft (zum Aufrufzeitpunkt steht die NO-GO-Marken-Zeile schon da)."""
    ordner = werkstatt(tmp_path)
    gesehen = []

    def fake_run(cmd, **kw):
        gesehen.append((list(cmd), (ordner / "Uebergabe.md").is_file()
                        and MARKE_URTEIL in (ordner / "Uebergabe.md").read_text(encoding="utf-8")))
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr(gp, "_abschluss_bereit", lambda s: True)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(ordner))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: ("2224", ""))
    monkeypatch.setattr(gp, "_lauf_log_griff", lambda: None)
    monkeypatch.setattr(gp, "_lauf_zusatz_drucken", lambda **k: None)
    monkeypatch.setattr(gp.subprocess, "run", fake_run)
    state = zustand([finding("aaaa11112222", 0)])
    erg = gp.abschluss_node(state)
    landen_aufrufe = [(c, da) for c, da in gesehen if "landen" in [str(x) for x in c]]
    assert len(landen_aufrufe) == 1 and landen_aufrufe[0][1] is True, (gesehen, erg)
