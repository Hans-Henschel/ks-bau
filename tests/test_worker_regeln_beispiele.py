# -*- coding: utf-8 -*-
"""SYS-WORKER-01-W8 (Ticket #1903): Beispiel-Tests zum Regel-Hinterfrager, VOR dem Bau, ROT.

Je ausfuehrbarem Beispiel (Pruefung: Test) des Plans `<Vorhaben>/<Archiv>/BAUPLAN_SYS-WORKER-01-W8.md`
mindestens ein `test_beispiel_<nr>_<kurz>`; Beispiele 19-22 (Pruefung: Hand) haben keinen Test.
`scripts/worker_regeln.py` gibt es noch nicht: die Tests laufen gegen die hier festgelegte Schnittstelle und
scheitern an ihrem Fehlen. Kein Netz, kein echtes Modell, kein echtes `gh`; die Probe-Repos sind echte
Wegwerf-Git-Repos in `tmp_path` (Kindprozess `git`, daher Marke `schwer`).

======================================================================================
SCHNITTSTELLEN-VERTRAG (der Bauer baut genau dagegen; der Plan liess diese Namen offen)
======================================================================================
Modul `scripts/worker_regeln.py` (`import worker_regeln as wr`)

  main(argv=None, *, aussen=None, root=None, heute=None) -> int
      CLI `python scripts/worker_regeln.py [--json] [--nur-pruefen] [--einheiten] [--ohne-modell]`
      plus zwei Zusatz-Optionen (hier festgelegt, mit Standard = Plan-Wert):
        --ref <git-ref>           Quelle der Umbau-Spur (`git log <ref> --since=...`), Standard `origin/main`;
                                  die Tests geben `--ref HEAD` (Probe-Repos haben kein origin).
        --buendel-grenze <byte>   Bündel-Grenze, Standard `wr.BUENDEL_GRENZE_BYTE`.
      `root` = Aufruf-Ordner (Standard: Repo-Ordner des Skripts), `heute` = datetime.date (Standard: heute);
      Umbau-Fenster = `heute` minus 8 Tage, `extern`-Fenster = 14 Tage.
      `--einheiten` und `--ohne-modell`: Einheiten, Pakete, Bündel, Lauf-Kopf, KEIN Modell-Aufruf und KEINE
      Modellwahl. Ohne beide Optionen: Modell einmal waehlen, je Bündel nacheinander ein Aufruf.
      stdout traegt NUR das JSON (kein anderer Druck, auch nicht der Index-Pruefer); Lauf-Fehler: Exit 1,
      `ABBRUCH: <Grund>` auf stderr, stdout leer. Schlaegt JEDES Bündel fehl: ebenfalls Exit 1 + `ABBRUCH:`.
      Einzelne Bündel-Fehler: Exit 0, Warnung, Einheiten in `uebersprungen`.
  class Aussen(root)            (Huelle um alles, was Prozess/Netz/Modell beruehrt; Tests leiten ab)
      git(*args) -> str         stdout von `git <args>` im Ordner `root` (Fehler: worker_start.WorkerFehler)
      gh(*args) -> str          stdout von `gh <args>` (drei Abrufe je Lauf, nie je Einheit):
                                  issue list --state open   ... --json number,title,body
                                  issue list --state closed ... --json number,title,body
                                  issue view 1963 --json comments   (Kommentare: {"body", "createdAt"})
      modell_waehlen() -> (cli, model)       einmal je Lauf; echt: worker_start.modell_waehlen(ws_aussen) UNVERAENDERT
      modell_text(cli, model, prompt) -> str Antwort-Text; Fehler (run_status != ok): worker_start.WorkerFehler
  buendel_bilden(pakete, grenze=None) -> list[list[dict]]   (rein, ohne git; Reihenfolge siehe Beispiel 2)
  paket_gewicht(paket) -> int                               (Gewicht eines Pakets im Bündel, Byte)
  BUENDEL_GRENZE_BYTE : int      (<= 68 * 1024)

Ausgabe-JSON (Starter-Vertrag + W8):
  routine "regeln" · nur_pruefen · buendel_modell "<cli>/<model>" (nur mit Modell) ·
  kopf {index_befunde: [...], lookup: [...], hinweise: [str], buendel: <Zahl>} ·
  zaehlung {einheiten_gesamt, beurteilt, umbau_einheiten, buendel, buendel_fehlgeschlagen, behalten,
            vorschlaege, zitate_verworfen, gekuerzt, pakete_gekuerzt, tote_nennungen, im_archiv,
            nicht_pruefbar, selbst_ueberholt} ·
  geraeumt [] · uebersprungen [{kennung, grund, nennung?}] · warnungen [str] ·
  einheiten [Paket] (nur mit --einheiten/--ohne-modell) ·
  buendel [{nr (ab 1), kennungen: [...], gewicht}] · melden [Vorschlag]
Paket (je Einheit): kennung ("regeln/lage/x.md" | "<datei>#<Ueberschrift>") · text · groesse ·
  gekuerzt: true + nicht_beurteilt_byte (nur wenn der TEXT gekuerzt wurde, Text <= 16384 Byte) ·
  paket_gekuerzt {feld: <Zahl weggelassen>} (Kuerzung anderer Felder; der Plan nennt beides `gekuerzt`,
  die zwei Schluessel trennen den Bool- vom Dict-Fall) · alter {erstes, letztes, commits} ·
  eingang {wegweiser, regeln, kern, skripte, hooks, befunde, plaene : Zahl} ·
  traeger [{pfad, art}] (art "skript" fuer scripts/*.py) ·
  tote_nennungen [{pfad, zeilen, kontext, im_archiv?, geloescht_am? {datum, commit}, jetzt_unter?}] ·
  selbst_ueberholt {marker, kopfzeile} | None · extern [{quelle, lauf, zeile}] · kern · aehnlich ·
  umbau {neu?, selbst_geaendert {datum, betreff, diff_auszug}, traeger_geaendert [{pfad, art
         ("umbenannt"|"geloescht"|"geaendert"), nach?, datum, betreff}], nachbar_geaendert
         [{kennung, datum, betreff}], kern_geaendert [{kennung, richtung, datum, betreff}]} ·
  umbau_gruende [Schluessel der gefuellten umbau-Felder] (leer = nicht in der Umbau-Spur)
Bündel-Prompt: der LETZTE Block ```json ... ``` im Prompt ist die JSON-Liste der Pakete des Bündels.
Bündel-Auftrag (docs/worker/regeln-urteil.md, E3) steht im Prompt VOR dem Pakete-Block; Frage (e) beginnt dort mit einer
  Zeile, die mit `(e)` anfaengt; der Abschnitt Frage (e) endet vor der ersten Leerzeile, einer Zeile `(f)…` oder
  einer `#`-Zeile, und nennt den Aehnlichkeitsfall ("neue Regel doppelt eine alte").
Modell-Antwort: ein JSON-Array [{kennung, urteil, beleg: [Zitat, ...], schritt, frage_e}, ...] je Einheit;
  urteil in behalten | umformulieren | als Programm bauen | überholt | unklar.
melden-Eintrag (nur Vorschlaege = gueltige Urteile ausser `behalten`):
  {nr: 0, grund: "vorschlag", detail: "<Kennung>|<Urteil>|<Text8>|<Beleg8>", regel: "<Kennung>",
   urteil, beleg: [geprueft], schritt, frage_e, umbau: bool, umbau_gruende: [...]}
  WICHTIG (Plan-Widerspruch, hier aufgeloest): der Eintrag traegt KEIN Feld `kennung`; sonst nimmt
  `worker_start._fall_schluessel` (:279) nur die Kennung als Schluessel und die Daempfung (Urteil/Text/Beleg
  gewechselt = neu) greift nicht. Ohne `kennung` entsteht genau das Merkmal des Plans
  `[0, "vorschlag", "<Kennung>|<Urteil>|<Text8>|<Beleg8>"]`.
Probe-Ordner: enthaelt `docs/worker/regeln-urteil.md` (Bündel-Auftrag), `scripts/regeln_lookup.json`,
  `regeln/MEMORY.md`. Die Index-Pruefer lesen Modul-Globale (`regeln_index.REGELN/INDEX/LOOKUP_TABELLE`,
  regeln_index.py:68-74; `cmd_check` :651 hat keinen root-Parameter, `lookup_pruefen` hat `regeln_root`): der Bauer muss sie
  fuer den Probe-Ordner umbiegen oder einen root-Parameter nachruesten; die Tests erwarten nur das Ergebnis
  (kopf.index_befunde / kopf.lookup) und dass der Druck der Pruefer nicht auf stdout landet.

Starter `scripts/worker_start.py`: unveraendert (Hans-Linie #1839: keine eigene Modellwahl, keine Modellnamen,
keine Traeger-Filterung; Beispiel 23 entfaellt). Die Fakes liefern irgendein (cli, model)-Paar; kein Test haengt vom Namen ab.
"""
import contextlib
import datetime
import hashlib
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import worker_start as ws  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from _worker_ablage import AblageAussen, texte, handlungen  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = [
    pytest.mark.skipif(shutil.which("git") is None, reason="git fehlt"),
    pytest.mark.schwer(
        warum_nicht_leichter="legt echte Wegwerf-Git-Repos in tmp_path an (git init/commit/mv/rm als Kindprozess) und das Skript liest daraus echte Historie (log -M, --follow, --diff-filter); Fakes koennten Umbenennen/Loeschen/Diff nicht beweisen",
        zustaendig="#1903 SYS-WORKER-01 W8",
    ),
]

HEUTE = datetime.date(2026, 11, 18)       # Umbau-Fenster ab 2026-11-10
IM_FENSTER = "2026-11-15"
ALT = "2026-08-01"
Q1 = "Kopf sagt GEPARKT seit 2026-07-29"
Q2 = "Skript wurde am 1. Mai gelöscht"
Q3 = "alle vier Skripte fehlen"
KEIN_SCHREIBEN = {"add", "commit", "push", "checkout", "reset", "rm", "mv", "clean", "stash", "merge",
                  "rebase", "restore", "switch", "tag", "apply", "fetch", "pull", "gc"}


# --------------------------------------------------------------------------- #
# Probe-Repo
# --------------------------------------------------------------------------- #
def fuell(byte, tag="x", ersetze=None):
    """Zeilenweiser Fuelltext (mindestens `byte` Byte); `ersetze` {zeilen_nr: text} tauscht eine Zeile."""
    ersetze = ersetze or {}
    teile, n, i = [], 0, 0
    while n < byte:
        norm = ("Zeile %04d %s: Fuelltext der Regel, damit der Abschnitt Gewicht hat.\n" % (i, tag))
        teile.append(ersetze.get(i, norm))
        n += len(norm.encode("utf-8"))          # gleiche Zeilenzahl, auch wenn eine Zeile getauscht wird
        i += 1
    return "".join(teile)


def regel_text(name, text, lagen=("lage",), bindung="P2"):
    kopf = "---\nname: %s\ndescription: Regel %s\nlagen:\n%sbindung: %s\nmaschinell geprüft: \"\"\n---\n\n" % (
        name, name, "".join("  - %s\n" % l for l in lagen), bindung)
    return kopf + text


class Probe:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.regeln = {}                      # rel (ab regeln/) -> (name)
        self.index_extra = []                 # zusaetzliche Index-Zeilen (z. B. tote)
        self.git("init", "-q")

    def git(self, *args, datum=None):
        env = dict(os.environ, GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.org",
                   GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@example.org",
                   GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        if datum:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = datum + "T12:00:00+00:00"
        p = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false",
                            "-c", "core.quotepath=false", *args], cwd=str(self.root), env=env,
                           capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
                           **verborgen_kwargs())
        assert p.returncode == 0, "git %s: %s" % (" ".join(args), p.stderr)
        return p.stdout

    def schreibe(self, rel, text):
        pfad = self.root / rel
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)

    def regel(self, rel, name, text, lagen=("lage",), bindung="P2"):
        self.schreibe(rel, regel_text(name, text, lagen, bindung))
        self.regeln[rel[len("regeln/"):]] = name

    def index_schreiben(self):
        if not self.regeln:
            return
        zeilen = ["<!-- Index -->", ""] + ["- [%s](%s) — Regel %s" % (n, rel, n)
                                           for rel, n in sorted(self.regeln.items())] + self.index_extra
        self.schreibe("regeln/MEMORY.md", "\n".join(zeilen) + "\n")

    def basis(self):
        if not (self.root / "docs/worker/regeln-paare.md").exists():
            self.schreibe("docs/worker/regeln-paare.md", (_REPO / "tests/fixtures/worker/regeln-paare.md").read_text(encoding="utf-8"))
        if not (self.root / "docs/worker/regeln-urteil.md").exists():
            self.schreibe("docs/worker/regeln-urteil.md", "Beurteile die Einheiten anhand der Pakete.\n")
        if not (self.root / "scripts/regeln_lookup.json").exists():
            self.schreibe("scripts/regeln_lookup.json", json.dumps(
                {"situationen": [], "brief_memory_situationen": [], "cluster": []}))

    def commit(self, betreff="basis", datum=ALT):
        self.basis()
        self.index_schreiben()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", betreff, datum=datum)

    fertig = commit

    def stage(self, rel):
        self.git("add", rel)

    def mv(self, alt, neu):
        (self.root / neu).parent.mkdir(parents=True, exist_ok=True)
        self.git("mv", alt, neu)

    def rm(self, rel):
        self.git("rm", "-q", rel)

    def sha(self):
        return self.git("rev-parse", "HEAD").strip()


def agents_text(namen=("Halte-Liste", "Kontext-Füllstand", "Antwort-Disziplin"), extra=None, ersetze=None):
    """AGENTS.md: ein `##`-Abschnitt (>16 KB) mit drei `###`-Abschnitten zu je rund 7 KB."""
    extra, ersetze = extra or {}, ersetze or {}
    teile = ["# AGENTS\n\n## Projekt\n\n"]
    for n in namen:
        teile.append("### %s\n\n%s%s\n" % (n, extra.get(n, ""), fuell(7000, n[:4].lower(), ersetze.get(n))))
    return "".join(teile)


def gross_text(namen):
    return "# Gross\n\n" + "".join("## %s\n\n%s\n" % (n, fuell(10000, n[-4:])) for n in namen)


# --------------------------------------------------------------------------- #
# Schnittstelle zum Skript
# --------------------------------------------------------------------------- #
@pytest.fixture
def wr():
    try:
        return importlib.import_module("worker_regeln")
    except ModuleNotFoundError as exc:
        if exc.name != "worker_regeln":
            raise
        pytest.fail("scripts/worker_regeln.py fehlt (W8 noch nicht gebaut; erwartet rot)")


@pytest.fixture
def fa(wr):
    class FakeAussen(wr.Aussen):
        """Echtes git im Probe-Ordner; gh und Modell sind Attrappen."""

        def __init__(self, root, *, urteile=None, antwort=None, kommentare=(), offen=(), geschlossen=(),
                     git_fehler=None, modell=("pi", "openai/gpt-6.1-terra")):
            super().__init__(root)
            self.urteile = urteile or {}
            self.antwort = antwort
            self.kommentare = list(kommentare)
            self.tickets = {"open": list(offen), "closed": list(geschlossen)}
            self.git_fehler = git_fehler
            self.modell = modell
            self.git_aufrufe, self.gh_aufrufe, self.prompts, self.modell_aufrufe = [], [], [], []
            self.waehlen_aufrufe = 0

        def git(self, *args):
            self.git_aufrufe.append(args)
            if self.git_fehler and self.git_fehler(args):
                raise ws.WorkerFehler("git %s fehlgeschlagen (Test)" % " ".join(args[:2]))
            return super().git(*args)

        def gh(self, *args):
            self.gh_aufrufe.append(args)
            if args[:2] == ("issue", "view"):
                return json.dumps({"comments": self.kommentare})
            if args[:2] == ("issue", "list"):
                return json.dumps(self.tickets[args[args.index("--state") + 1]])
            raise AssertionError("unerwarteter gh-Aufruf: %r" % (args,))

        def modell_waehlen(self):
            self.waehlen_aufrufe += 1
            return self.modell

        def offene_paar_faelle(self):
            return []

        def modell_text(self, cli, model, prompt):
            bloecke = re.findall(r"```json\r?\n(.*?)\r?\n```", prompt, re.S)
            assert bloecke, "Bündel-Prompt ohne ```json-Block mit den Paketen (Schnittstellen-Vertrag)"
            pakete = json.loads(bloecke[-1])
            pakete = pakete["einheiten"] if isinstance(pakete, dict) else pakete
            if pakete and "paar_id" in pakete[0]:
                return json.dumps([{"paar_id": p["paar_id"], "urteil": "kein"} for p in pakete])
            self.prompts.append(prompt)
            self.modell_aufrufe.append([p["kennung"] for p in pakete])
            if self.antwort:
                return self.antwort(len(self.modell_aufrufe), pakete)
            antworten = []
            for p in pakete:
                u = {"urteil": "behalten", "beleg": [], "schritt": "", "frage_e": ""}
                u.update(self.urteile.get(p["kennung"], {}))
                antworten.append(dict(u, kennung=p["kennung"]))
            return json.dumps(antworten, ensure_ascii=False)

    return FakeAussen


def lauf(wr, root, aussen, *argv, heute=HEUTE):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = wr.main(["--json", "--ref", "HEAD", *argv], aussen=aussen, root=root, heute=heute)
    return rc, out.getvalue(), err.getvalue()


def lauf_json(wr, fa, probe, *argv, aussen=None, heute=HEUTE):
    aussen = aussen or fa(probe.root)
    rc, out, err = lauf(wr, probe.root, aussen, *argv, heute=heute)
    assert rc == 0, "Exit %s, stderr: %s" % (rc, err)
    return json.loads(out), aussen


def einheiten_json(wr, fa, probe, *argv, aussen=None, heute=HEUTE):
    return lauf_json(wr, fa, probe, "--einheiten", *argv, aussen=aussen, heute=heute)


def paket(out, kennung):
    for e in out["einheiten"]:
        if e["kennung"] == kennung:
            return e
    raise AssertionError("Einheit %r fehlt; vorhanden: %s" % (kennung, [e["kennung"] for e in out["einheiten"]]))


def flach(out):
    return [k for b in out["buendel"] for k in b["kennungen"]]


def als_text(wert):
    return json.dumps(wert, ensure_ascii=False)


def warntexte(out):
    return [w if isinstance(w, str) else json.dumps(w, ensure_ascii=False) for w in out["warnungen"]]


def sha8(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


@pytest.mark.parametrize("variante", ["widerspruch", "erfunden", "nur_a", "aus_c", "ausfall", "unklar", "fehlt"])
def test_w14_beispiele_1_bis_4_im_echten_lauf(wr, fa, tmp_path, variante):
    p = Probe(tmp_path / "r")
    a, b = "regeln/x/a.md", "regeln/x/b.md"
    p.regel(a, "a", "Nie zwei Helfer an derselben Datei\n`scripts/a.py` `scripts/b.py`", bindung="P1")
    p.regel(b, "b", "Dieselbe Datei ist kein Grund für eine Reihenfolge; die Tickets laufen gleichzeitig\n`scripts/a.py` `scripts/b.py`")
    p.regel("regeln/y/c.md", "c", "Zitat außerhalb des Bündels", lagen=("andere",))
    p.commit()

    class Paare(fa):
        def modell_text(self, cli, model, prompt):
            ps = json.loads(re.findall(r"```json\n(.*?)\n```", prompt, re.S)[-1])
            if ps and "paar_id" in ps[0]:
                if variante == "ausfall":
                    raise ws.WorkerFehler("Paar-Adapter ausgefallen")
                if variante == "fehlt":
                    return "[]"
                z = {"paar_id": ps[0]["paar_id"], "urteil": "widerspricht",
                     "zitat_a": "Nie zwei Helfer an derselben Datei", "zitat_b": "die Tickets laufen gleichzeitig",
                     "grund": "Rangfolge klären: a oder b anpassen"}
                if variante == "erfunden":
                    z["zitat_b"] = "erfunden"
                elif variante == "nur_a":
                    del z["zitat_b"]
                elif variante == "aus_c":
                    z["zitat_b"] = "Zitat außerhalb des Bündels"
                elif variante == "unklar":
                    z["urteil"] = "unklar"
                return json.dumps([z])
            return super().modell_text(cli, model, prompt)

    f = Paare(p.root, urteile={a: {"urteil": "unklar", "schritt": "Einzel A"},
                              b: {"urteil": "unklar", "schritt": "Einzel B"}})
    out, _ = lauf_json(wr, fa, p, aussen=f)
    assert {e["regel"] for e in out["melden"] if e["grund"] == "vorschlag"} == {a, b}
    assert out["zaehlung"]["paare"] == 1 and out["zaehlung"]["einheiten_ohne_paar"] == 1
    assert all(set(g) == {"nr", "paarzahl", "gewicht"} for g in out["paar_buendel"])
    assert "nicht_beurteilt_paare" not in out and "text_staende" not in out
    paare = [e for e in out["melden"] if e["grund"] == "widerspruch"]
    if variante == "widerspruch":
        assert len(paare) == 1 and (paare[0]["regel"], paare[0]["gegenstelle"]) == (a, b)
        assert out["zaehlung"]["paare_beurteilt"] == 1
        assert paare[0]["vorrang"]["quelle"] == "programm"
    else:
        assert paare == [] and out["zaehlung"]["nicht_beurteilt_paare_anzahl"] == 1
        if variante in ("erfunden", "nur_a", "aus_c"):
            assert out["zaehlung"]["zitate_verworfen"] == 1


def test_w14_beispiel_5_kern_detail_weg_b_und_vorrang(wr, fa, tmp_path):
    p = Probe(tmp_path / "r")
    pfade = "\n`scripts/a.py` `scripts/b.py`"
    p.schreibe("AGENTS.md", "Nie zwei Helfer an derselben Datei" + pfade)
    p.regel("regeln/x/b.md", "b", "die Tickets laufen gleichzeitig" + pfade, lagen=("X",), bindung="P0")
    p.commit()

    class Kern(fa):
        def modell_text(self, cli, model, prompt):
            ps = json.loads(re.findall(r"```json\n(.*?)\n```", prompt, re.S)[-1])
            if ps and "paar_id" in ps[0]:
                assert len(ps) == 1 and ps[0]["a"] == "AGENTS.md"
                assert ps[0]["vorrang_programm"]["stufe"] == 1
                return json.dumps([{"paar_id": ps[0]["paar_id"], "urteil": "widerspricht",
                                    "zitat_a": "Nie zwei Helfer an derselben Datei", "zitat_b": "die Tickets laufen gleichzeitig",
                                    "grund": "Gleicher Fall", "vorrang": "b", "vorrang_stufe": 4, "vorrang_grund": "Detail"}])
            return super().modell_text(cli, model, prompt)
    out, _ = lauf_json(wr, fa, p, aussen=Kern(p.root))
    assert out["zaehlung"]["paare"] == 1
    assert out["melden"][0]["vorrang"] == {"gilt": "a", "stufe": 1, "quelle": "programm", "grund": "Kern vor Detail (AGENTS.md)"}
    p.schreibe("AGENTS.md", "Nie zwei Helfer an derselben Datei\n`scripts/a.py`")
    ohne, _ = einheiten_json(wr, fa, p)
    assert ohne["zaehlung"]["paare"] == 0 and ohne["zaehlung"]["einheiten_ohne_paar"] == 2


def test_w14_nur_pruefen_und_ungueltige_bindung_im_bericht(wr, fa, tmp_path):
    p = Probe(tmp_path / "r")
    for n in "abcd":
        p.regel("regeln/x/%s.md" % n, n, "Text " + fuell(1000), bindung="P9" if n == "a" else "P2")
    p.commit()
    out, _ = lauf_json(wr, fa, p, "--nur-pruefen", "--buendel-grenze", "1")
    assert out["zaehlung"]["paare"] == 6 and out["zaehlung"]["paare_beurteilt"] == 2
    assert out["zaehlung"]["nicht_beurteilt_paare_anzahl"] == 4
    assert "nicht_beurteilt_paare" not in out and "Ungültige Bindung" in " ".join(warntexte(out))


def test_w14_modell_keine_bericht_nennt_konfliktweg(wr, fa, tmp_path):
    p = Probe(tmp_path / "r")
    p.regel("regeln/x/a.md", "a", "Nie zwei Helfer")
    p.regel("regeln/x/b.md", "b", "Immer zwei Helfer")
    p.commit()
    class Keine(fa):
        def modell_text(self, cli, model, prompt):
            ps = json.loads(re.findall(r"```json\n(.*?)\n```", prompt, re.S)[-1])
            if ps and "paar_id" in ps[0]:
                return json.dumps([{"paar_id": ps[0]["paar_id"], "urteil": "widerspricht", "zitat_a": "Nie zwei Helfer",
                                    "zitat_b": "Immer zwei Helfer", "grund": "Unvereinbar", "vorrang": "keine",
                                    "vorrang_stufe": 4, "vorrang_grund": "Gleiche Bindung und Geltung"}])
            return super().modell_text(cli, model, prompt)
    out, _ = lauf_json(wr, fa, p, aussen=Keine(p.root))
    assert out["melden"][0]["vorrang"]["gilt"] == "keine"
    bericht = wr.klartext(out)
    assert "Vorrang: keine" in bericht and "Halt (4)" in bericht and "Halte-Tafel h4" in bericht
    assert "erledigt" not in bericht


# =========================================================================== #
# Beispiel 1 - Einheiten-Zerlegung
# =========================================================================== #
ABSCHNITTE = ["Abschnitt Eins", "Abschnitt Zwei", "Abschnitt Drei", "Abschnitt Vier"]


def test_beispiel_01_einheiten_zerlegung(wr, fa, tmp_path):
    r"""1. **Einheiten-Zerlegung.** **Gegeben** ein Probe-Repo mit `regeln/lage/feedback_a.md` (3 KB), einer 40-KB-Datei `regeln/lage/gross.md` mit vier `##`-Abschnitten und einer `AGENTS.md` mit drei `###`-Abschnitten. **wenn** `python scripts/worker_regeln.py --einheiten --json` läuft, **dann** stehen darin 1 + 4 + 3 = 8 Einheiten mit Kennungen `regeln/lage/feedback_a.md`, `regeln/lage/gross.md#<Überschrift>`, `AGENTS.md#<Überschrift>`; ein Abschnitt über 16 KB wird an der nächsttieferen Überschrift geteilt, ist das nicht möglich, trägt die Einheit `gekuerzt: true` und `nicht_beurteilt_byte` (Zahl der nicht beurteilten Byte); der Zähler `zaehlung.gekuerzt` zählt solche Einheiten. `STRATEGIE_HINWEISE.md`, `<Archiv>/`, `_wegweiser/` und `MEMORY.md` kommen nicht vor. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/feedback_a.md", "feedback_a", fuell(3000, "a"))
    p.schreibe("regeln/lage/gross.md", gross_text(ABSCHNITTE))
    namen = ("Sektion A", "Sektion B", "Sektion C")
    p.schreibe("AGENTS.md", agents_text(namen))
    p.schreibe("regeln/STRATEGIE_HINWEISE.md", "# Chronik\n\n## 11a\n\n" + fuell(500, "s"))
    p.schreibe(f"regeln/{_ARCHIV}/alt_regel.md", regel_text("alt_regel", "x"))
    p.schreibe(f"regeln/lage/{_ARCHIV}/tief.md", regel_text("tief", "x"))
    p.schreibe("regeln/_wegweiser/w.md", "# Wegweiser\n")
    p.fertig()
    out, aussen = einheiten_json(wr, fa, p)
    kennungen = [e["kennung"] for e in out["einheiten"]]
    erwartet = {"regeln/lage/feedback_a.md",
                *("regeln/lage/gross.md#" + n for n in ABSCHNITTE),
                *("AGENTS.md#" + n for n in namen)}
    assert len(kennungen) == 8 and set(kennungen) == erwartet
    assert out["zaehlung"]["einheiten_gesamt"] == 8
    assert not any(e.get("gekuerzt") for e in out["einheiten"])
    assert aussen.waehlen_aufrufe == 0 and aussen.modell_aufrufe == []     # --einheiten ruft kein Modell
    assert len(aussen.gh_aufrufe) <= 3                                      # nie je Einheit


def test_beispiel_01_abschnitt_ueber_16kb_wird_an_der_tieferen_ueberschrift_geteilt(wr, fa, tmp_path):
    r"""1. **Einheiten-Zerlegung.** **Gegeben** ein Probe-Repo mit `regeln/lage/feedback_a.md` (3 KB), einer 40-KB-Datei `regeln/lage/gross.md` mit vier `##`-Abschnitten und einer `AGENTS.md` mit drei `###`-Abschnitten. **wenn** `python scripts/worker_regeln.py --einheiten --json` läuft, **dann** stehen darin 1 + 4 + 3 = 8 Einheiten mit Kennungen `regeln/lage/feedback_a.md`, `regeln/lage/gross.md#<Überschrift>`, `AGENTS.md#<Überschrift>`; ein Abschnitt über 16 KB wird an der nächsttieferen Überschrift geteilt, ist das nicht möglich, trägt die Einheit `gekuerzt: true` und `nicht_beurteilt_byte` (Zahl der nicht beurteilten Byte); der Zähler `zaehlung.gekuerzt` zählt solche Einheiten. `STRATEGIE_HINWEISE.md`, `<Archiv>/`, `_wegweiser/` und `MEMORY.md` kommen nicht vor. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "ein Abschnitt ueber 16 KB wird an der naechsttieferen Ueberschrift geteilt": ein `##`-Abschnitt von
    20 KB mit zwei `###`-Unterabschnitten ergibt zwei Einheiten, nicht eine gekuerzte.
    """
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a_filler.md", "a_filler", "Text.\n")
    p.schreibe("regeln/lage/tief.md", "# Tief\n\n## Teil\n\n### Unter A\n\n%s\n### Unter B\n\n%s\n" % (
        fuell(10000, "ua"), fuell(10000, "ub")))
    p.fertig()
    out, _ = einheiten_json(wr, fa, p)
    kennungen = [e["kennung"] for e in out["einheiten"] if e["kennung"].startswith("regeln/lage/tief.md")]
    assert sorted(kennungen) == ["regeln/lage/tief.md#Unter A", "regeln/lage/tief.md#Unter B"]
    assert not any(e.get("gekuerzt") for e in out["einheiten"]) and out["zaehlung"]["gekuerzt"] == 0


def test_beispiel_01_abschnitt_ueber_16kb_ohne_tiefere_ueberschrift_wird_gekuerzt(wr, fa, tmp_path):
    r"""1. **Einheiten-Zerlegung.** **Gegeben** ein Probe-Repo mit `regeln/lage/feedback_a.md` (3 KB), einer 40-KB-Datei `regeln/lage/gross.md` mit vier `##`-Abschnitten und einer `AGENTS.md` mit drei `###`-Abschnitten. **wenn** `python scripts/worker_regeln.py --einheiten --json` läuft, **dann** stehen darin 1 + 4 + 3 = 8 Einheiten mit Kennungen `regeln/lage/feedback_a.md`, `regeln/lage/gross.md#<Überschrift>`, `AGENTS.md#<Überschrift>`; ein Abschnitt über 16 KB wird an der nächsttieferen Überschrift geteilt, ist das nicht möglich, trägt die Einheit `gekuerzt: true` und `nicht_beurteilt_byte` (Zahl der nicht beurteilten Byte); der Zähler `zaehlung.gekuerzt` zählt solche Einheiten. `STRATEGIE_HINWEISE.md`, `<Archiv>/`, `_wegweiser/` und `MEMORY.md` kommen nicht vor. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: ein Abschnitt ueber 16 KB, der sich nicht weiter teilen laesst, traegt `gekuerzt: true` mit der Zahl
    der nicht beurteilten Byte (nie still).
    """
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a_filler.md", "a_filler", "Text.\n")
    roh = "# Riesig\n\n## Einziger Abschnitt\n\n" + fuell(20000, "r")
    p.schreibe("regeln/lage/riesig.md", roh)
    p.fertig()
    out, _ = einheiten_json(wr, fa, p)
    e = paket(out, "regeln/lage/riesig.md#Einziger Abschnitt")
    assert e["gekuerzt"] is True
    assert len(e["text"].encode("utf-8")) <= 16384
    assert e["nicht_beurteilt_byte"] >= 3000          # 20 000 - 16 384 = 3 616, Rest fuer Kopfzeile/Vermerk
    assert out["zaehlung"]["gekuerzt"] == 1
    ungekuerzt = paket(out, "regeln/lage/a_filler.md")
    assert not ungekuerzt.get("gekuerzt")


# =========================================================================== #
# Beispiel 2 - jede Woche alle Einheiten, in Bündeln
# =========================================================================== #
def _groessen():
    roh = [300 + (i * 7919 + 13 * i * i) % 6900 for i in range(228)]
    roh[5], roh[77] = 16170, 15900
    gross = [g * 855206 // sum(roh) for g in roh]
    gross[-1] += 855206 - sum(gross)
    assert sum(gross) == 855206 and max(gross) <= 16384
    return gross


def _json_byte(paket):
    return len(json.dumps(paket, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _synth(i, groesse, *, voll=False, gruende=(), diff=False, mittel=False):
    p = {"kennung": "regeln/lage/e%03d.md" % i, "text": "a" * groesse, "groesse": groesse,
         "umbau_gruende": list(gruende)}
    if voll:    # jeder Paketteil bis zu seiner Grenze (Plan, Pipeline-Werte)
        p["tote_nennungen"] = [{"pfad": "p" * 215, "zeilen": [1], "kontext": "k"} for _ in range(40)]
        p["umbau"] = {"selbst_geaendert": {"diff_auszug": "d" * 4096}, "betreffe": ["b" * 185] * 44}
        p["eingang"] = {"stellen": ["e" * 190] * 20}
        p["extern"] = [{"quelle": "neuerungen", "lauf": "2026-11-10", "zeile": "z" * 230}] * 10
        p["tickets_offen"] = [{"nr": 1, "titel": "t" * 120}] * 10
        p["traeger"] = [{"pfad": "p" * 150, "art": "skript"}] * 10
        p["aehnlich"] = [{"kennung": "k" * 100, "gemeinsame_pfade": ["g" * 100, "h" * 100]}] * 4
        p["kopf"] = "k" * 1900
    elif mittel:
        p["kopf"] = "k" * 2359                     # mittleres Paket je Einheit (E0: 18 874 / 8 Byte)
    if diff:
        p.setdefault("umbau", {})["selbst_geaendert"] = {"diff_auszug": "d" * 4096}
    return p


def test_beispiel_02_jede_einheit_in_genau_einem_buendel_und_umbau_zuerst(wr):
    r"""2. **Jede Woche alle Einheiten, in Bündeln.** **Gegeben** 228 Einheiten mit den gemessenen Größen (855 206 Byte Text) und beliebigen, bis zu den Paketteil-Grenzen gefüllten Paketen. **wenn** das Skript die Bündel bildet, **dann** steht **jede Einheit in genau einem Bündel**, kein Bündel überschreitet die Bündel-Grenze (Pipeline-Wert; eine Einheit mit allen Teilen an der Grenze wiegt höchstens rund 57,9 KB und passt allein); eine einzelne Einheit, die allein schon größer als die Grenze ist, steht **allein** in einem Bündel **und** der Lauf trägt die Warnung „Einheit über Bündel-Grenze“ in `warnungen`, jede Kürzung ist markiert und wird im Bericht gezählt (Text gekürzt: `gekuerzt: true` mit `nicht_beurteilt_byte`, Zähler `zaehlung.gekuerzt`; andere Paketteile gekürzt: `paket_gekuerzt: {<feld>: <Zahl weggelassen>}`, Zähler `zaehlung.pakete_gekuerzt`), die Einheiten der Umbau-Spur stehen in den **ersten** Bündeln, und zwar nach Zahl ihrer Umbau-Gründe absteigend, bei gleicher Zahl nach Kennung (Ablauf Schritt 5), die übrigen nach Kennung; die Zahl der Bündel steht im Lauf-Kopf (Hochrechnung: etwa 24). Derselbe Bestand liefert am selben Tag dieselben Bündel. Nichts wird nach Teilmengen verteilt, es gibt keinen Wochenzähler. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    grenze = wr.BUENDEL_GRENZE_BYTE
    assert 0 < grenze <= 68 * 1024
    pakete = []
    for i, g in enumerate(_groessen()):
        gruende = ("selbst_geaendert", "traeger_geaendert", "genannt_in")[:(i % 3) + 1] if i % 4 == 0 else ()
        pakete.append(_synth(i, g, voll=(i % 5 == 0), gruende=gruende, diff=bool(gruende)))
    buendel = wr.buendel_bilden(pakete)
    ids = [p["kennung"] for b in buendel for p in b]
    assert sorted(ids) == sorted(p["kennung"] for p in pakete) and len(ids) == 228     # genau einmal
    for b in buendel:
        assert sum(len(p["text"].encode("utf-8")) for p in b) <= grenze
        assert sum(_json_byte(p) for p in b) <= grenze       # unabhaengig nachgerechnet (Paket-JSON), alle Einheiten passen allein
        assert sum(wr.paket_gewicht(p) for p in b) <= grenze
    umbau = [p for p in pakete if p["umbau_gruende"]]
    rest = [p for p in pakete if not p["umbau_gruende"]]
    soll = ([p["kennung"] for p in sorted(umbau, key=lambda p: (-len(p["umbau_gruende"]), p["kennung"]))]
            + sorted(p["kennung"] for p in rest))
    assert ids == soll                                        # Umbau-Spur zuerst, Rest nach Kennung
    # Derselbe Bestand ergibt dieselben Buendel (auch bei anderer Eingangs-Reihenfolge, auch beim zweiten Mal).
    nochmal = wr.buendel_bilden(list(reversed(pakete)))
    assert [[p["kennung"] for p in b] for b in nochmal] == [[p["kennung"] for p in b] for b in buendel]
    assert [[p["kennung"] for p in b] for b in wr.buendel_bilden(pakete)] == \
        [[p["kennung"] for p in b] for b in buendel]


def test_beispiel_02_einheit_mit_allen_teilen_an_der_grenze_passt_allein(wr):
    r"""2. **Jede Woche alle Einheiten, in Bündeln.** **Gegeben** 228 Einheiten mit den gemessenen Größen (855 206 Byte Text) und beliebigen, bis zu den Paketteil-Grenzen gefüllten Paketen. **wenn** das Skript die Bündel bildet, **dann** steht **jede Einheit in genau einem Bündel**, kein Bündel überschreitet die Bündel-Grenze (Pipeline-Wert; eine Einheit mit allen Teilen an der Grenze wiegt höchstens rund 57,9 KB und passt allein); eine einzelne Einheit, die allein schon größer als die Grenze ist, steht **allein** in einem Bündel **und** der Lauf trägt die Warnung „Einheit über Bündel-Grenze“ in `warnungen`, jede Kürzung ist markiert und wird im Bericht gezählt (Text gekürzt: `gekuerzt: true` mit `nicht_beurteilt_byte`, Zähler `zaehlung.gekuerzt`; andere Paketteile gekürzt: `paket_gekuerzt: {<feld>: <Zahl weggelassen>}`, Zähler `zaehlung.pakete_gekuerzt`), die Einheiten der Umbau-Spur stehen in den **ersten** Bündeln, und zwar nach Zahl ihrer Umbau-Gründe absteigend, bei gleicher Zahl nach Kennung (Ablauf Schritt 5), die übrigen nach Kennung; die Zahl der Bündel steht im Lauf-Kopf (Hochrechnung: etwa 24). Derselbe Bestand liefert am selben Tag dieselben Bündel. Nichts wird nach Teilmengen verteilt, es gibt keinen Wochenzähler. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "eine Einheit mit allen Teilen an der Grenze wiegt hoechstens rund 57,9 KB und passt allein".
    """
    p = _synth(1, 16384, voll=True)
    assert _json_byte(p) <= wr.BUENDEL_GRENZE_BYTE
    assert wr.paket_gewicht(p) <= wr.BUENDEL_GRENZE_BYTE
    assert [[q["kennung"] for q in b] for b in wr.buendel_bilden([p])] == [[p["kennung"]]]


def test_beispiel_02_zahl_der_buendel_der_hochrechnung(wr):
    r"""2. **Jede Woche alle Einheiten, in Bündeln.** **Gegeben** 228 Einheiten mit den gemessenen Größen (855 206 Byte Text) und beliebigen, bis zu den Paketteil-Grenzen gefüllten Paketen. **wenn** das Skript die Bündel bildet, **dann** steht **jede Einheit in genau einem Bündel**, kein Bündel überschreitet die Bündel-Grenze (Pipeline-Wert; eine Einheit mit allen Teilen an der Grenze wiegt höchstens rund 57,9 KB und passt allein); eine einzelne Einheit, die allein schon größer als die Grenze ist, steht **allein** in einem Bündel **und** der Lauf trägt die Warnung „Einheit über Bündel-Grenze“ in `warnungen`, jede Kürzung ist markiert und wird im Bericht gezählt (Text gekürzt: `gekuerzt: true` mit `nicht_beurteilt_byte`, Zähler `zaehlung.gekuerzt`; andere Paketteile gekürzt: `paket_gekuerzt: {<feld>: <Zahl weggelassen>}`, Zähler `zaehlung.pakete_gekuerzt`), die Einheiten der Umbau-Spur stehen in den **ersten** Bündeln, und zwar nach Zahl ihrer Umbau-Gründe absteigend, bei gleicher Zahl nach Kennung (Ablauf Schritt 5), die übrigen nach Kennung; die Zahl der Bündel steht im Lauf-Kopf (Hochrechnung: etwa 24). Derselbe Bestand liefert am selben Tag dieselben Bündel. Nichts wird nach Teilmengen verteilt, es gibt keinen Wochenzähler. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: 228 Einheiten, 855 206 Byte Text, mittlere Pakete, 60 Einheiten der Umbau-Spur mit Diff-Auszug:
    "die Zahl der Buendel steht im Lauf-Kopf (Hochrechnung: etwa 24)".
    """
    pakete = [_synth(i, g, mittel=True, gruende=("selbst_geaendert",) if i % 4 == 0 else (), diff=(i % 4 == 0))
              for i, g in enumerate(_groessen())]
    n = len(wr.buendel_bilden(pakete))
    assert 20 <= n <= 32            # Plan: etwa 24 (gerechnet); die Messung macht E5


def test_beispiel_02_buendelzahl_im_lauf_kopf_und_jede_kuerzung_ist_markiert(wr, fa, tmp_path):
    r"""2. **Jede Woche alle Einheiten, in Bündeln.** **Gegeben** 228 Einheiten mit den gemessenen Größen (855 206 Byte Text) und beliebigen, bis zu den Paketteil-Grenzen gefüllten Paketen. **wenn** das Skript die Bündel bildet, **dann** steht **jede Einheit in genau einem Bündel**, kein Bündel überschreitet die Bündel-Grenze (Pipeline-Wert; eine Einheit mit allen Teilen an der Grenze wiegt höchstens rund 57,9 KB und passt allein); eine einzelne Einheit, die allein schon größer als die Grenze ist, steht **allein** in einem Bündel **und** der Lauf trägt die Warnung „Einheit über Bündel-Grenze“ in `warnungen`, jede Kürzung ist markiert und wird im Bericht gezählt (Text gekürzt: `gekuerzt: true` mit `nicht_beurteilt_byte`, Zähler `zaehlung.gekuerzt`; andere Paketteile gekürzt: `paket_gekuerzt: {<feld>: <Zahl weggelassen>}`, Zähler `zaehlung.pakete_gekuerzt`), die Einheiten der Umbau-Spur stehen in den **ersten** Bündeln, und zwar nach Zahl ihrer Umbau-Gründe absteigend, bei gleicher Zahl nach Kennung (Ablauf Schritt 5), die übrigen nach Kennung; die Zahl der Bündel steht im Lauf-Kopf (Hochrechnung: etwa 24). Derselbe Bestand liefert am selben Tag dieselben Bündel. Nichts wird nach Teilmengen verteilt, es gibt keinen Wochenzähler. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: jede Kuerzung eines Pakets traegt die Marke `gekuerzt` (hier: 60 tote Nennungen, Grenze 40 Pfade)
    und wird gezaehlt; die Zahl der Buendel steht im Lauf-Kopf.
    """
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/viele_tote.md", "viele_tote",
            "".join("- `scripts/tot%02d.py`\n" % i for i in range(60)))
    p.regel("regeln/lage/ruhig.md", "ruhig", "Nichts.\n")
    p.fertig()
    out, _ = einheiten_json(wr, fa, p)
    e = paket(out, "regeln/lage/viele_tote.md")
    assert len(e["tote_nennungen"]) == 40
    assert e["paket_gekuerzt"]["tote_nennungen"] == 20
    assert len(json.dumps(e["tote_nennungen"], ensure_ascii=False).encode("utf-8")) <= 10000
    assert out["zaehlung"]["pakete_gekuerzt"] == 1 and out["zaehlung"]["gekuerzt"] == 0     # getrennte Zaehler
    assert out["zaehlung"]["tote_nennungen"] == 60           # die Zaehlung bleibt vollstaendig
    assert not paket(out, "regeln/lage/ruhig.md").get("paket_gekuerzt")
    assert out["kopf"]["buendel"] == out["zaehlung"]["buendel"] == len(out["buendel"]) >= 1
    assert sorted(flach(out)) == sorted(x["kennung"] for x in out["einheiten"])


def test_beispiel_02_einzelne_uebergrosse_einheit_steht_allein_mit_warnung(wr, fa, tmp_path):
    r"""2. **Jede Woche alle Einheiten, in Bündeln.** **Gegeben** 228 Einheiten mit den gemessenen Größen (855 206 Byte Text) und beliebigen, bis zu den Paketteil-Grenzen gefüllten Paketen. **wenn** das Skript die Bündel bildet, **dann** steht **jede Einheit in genau einem Bündel**, kein Bündel überschreitet die Bündel-Grenze (Pipeline-Wert; eine Einheit mit allen Teilen an der Grenze wiegt höchstens rund 57,9 KB und passt allein); eine einzelne Einheit, die allein schon größer als die Grenze ist, steht **allein** in einem Bündel **und** der Lauf trägt die Warnung „Einheit über Bündel-Grenze“ in `warnungen`, jede Kürzung ist markiert und wird im Bericht gezählt (Text gekürzt: `gekuerzt: true` mit `nicht_beurteilt_byte`, Zähler `zaehlung.gekuerzt`; andere Paketteile gekürzt: `paket_gekuerzt: {<feld>: <Zahl weggelassen>}`, Zähler `zaehlung.pakete_gekuerzt`), die Einheiten der Umbau-Spur stehen in den **ersten** Bündeln, und zwar nach Zahl ihrer Umbau-Gründe absteigend, bei gleicher Zahl nach Kennung (Ablauf Schritt 5), die übrigen nach Kennung; die Zahl der Bündel steht im Lauf-Kopf (Hochrechnung: etwa 24). Derselbe Bestand liefert am selben Tag dieselben Bündel. Nichts wird nach Teilmengen verteilt, es gibt keinen Wochenzähler. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: eine einzelne Einheit, die allein schon groesser als die Grenze ist, steht allein in einem Buendel und
    der Lauf traegt die Warnung "Einheit ueber Buendel-Grenze"; jedes andere Buendel haelt die Grenze (unabhaengig
    nachgerechnet an der Laenge des Paket-JSON).
    """
    grenze = 9000
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/gross.md", "gross", fuell(12000, "g"))
    for i in range(4):
        p.regel("regeln/lage/klein%d.md" % i, "klein%d" % i, "Kurz %d.\n" % i)
    p.fertig()
    out, _ = einheiten_json(wr, fa, p, "--buendel-grenze", str(grenze))
    pakete = {e["kennung"]: e for e in out["einheiten"]}
    ueber = [k for k, e in pakete.items() if _json_byte(e) > grenze]
    assert "regeln/lage/gross.md" in ueber
    buendel = [b["kennungen"] for b in out["buendel"]]
    for k in ueber:
        assert [b for b in buendel if k in b] == [[k]]
    assert any("Einheit über Bündel-Grenze" in w for w in warntexte(out))
    for b in buendel:
        assert sum(_json_byte(pakete[k]) for k in b) <= grenze or len(b) == 1
    assert sorted(k for b in buendel for k in b) == sorted(pakete)


# =========================================================================== #
# Beispiel 3 - tote Nennung mit Hans' Archiv-Antwort
# =========================================================================== #
def _regel_probe(tmp_path, text, dateien=()):
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/r.md", "r", text)
    for rel, t in dateien:
        p.schreibe(rel, t)
    p.fertig()
    return p


def test_beispiel_03_tote_nennung_nennt_den_archiv_treffer(wr, fa, tmp_path):
    r"""3. **Tote Nennung mit Hans' Archiv-Antwort.** **Gegeben** eine Regel nennt `scripts/alt.py`; `<Vorhaben>/<Archiv>/alt.py` existiert, `scripts/alt.py` nicht; **wenn** das Skript das Paket baut, **dann** steht im Paket der Einheit eine **tote Nennung** mit Zusatz `im_archiv: <Vorhaben>/<Archiv>/alt.py`. Nennt dieselbe Regel **ausdrücklich** `<Vorhaben>/<Archiv>/alt.py`, ist das **gültig** (kein Fund). Nennt sie nur `alt.py`, ist es tot mit Zusatz, wenn es nur Archiv-Treffer gibt, und gültig, wenn ein lebender Pfad `…/alt.py` existiert. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = _regel_probe(tmp_path, "Nutzt `scripts/alt.py` fuer alles.\n",
                     [(f"{_REL_VORHABEN}/{_ARCHIV}/alt.py", "print(1)\n")])
    out, _ = einheiten_json(wr, fa, p)
    tote = {t["pfad"]: t for t in paket(out, "regeln/lage/r.md")["tote_nennungen"]}
    assert set(tote) == {"scripts/alt.py"}
    assert tote["scripts/alt.py"]["im_archiv"] == f"{_REL_VORHABEN}/{_ARCHIV}/alt.py"
    assert out["zaehlung"]["tote_nennungen"] == 1 and out["zaehlung"]["im_archiv"] == 1


def test_beispiel_03_ausdruecklich_genannter_archiv_pfad_ist_gueltig(wr, fa, tmp_path):
    r"""3. **Tote Nennung mit Hans' Archiv-Antwort.** **Gegeben** eine Regel nennt `scripts/alt.py`; `<Vorhaben>/<Archiv>/alt.py` existiert, `scripts/alt.py` nicht; **wenn** das Skript das Paket baut, **dann** steht im Paket der Einheit eine **tote Nennung** mit Zusatz `im_archiv: <Vorhaben>/<Archiv>/alt.py`. Nennt dieselbe Regel **ausdrücklich** `<Vorhaben>/<Archiv>/alt.py`, ist das **gültig** (kein Fund). Nennt sie nur `alt.py`, ist es tot mit Zusatz, wenn es nur Archiv-Treffer gibt, und gültig, wenn ein lebender Pfad `…/alt.py` existiert. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "Nennt dieselbe Regel ausdruecklich `<Vorhaben>/<Archiv>/alt.py`, ist das gueltig (kein Fund)."
    """
    p = _regel_probe(tmp_path, f"Alt: `{_REL_VORHABEN}/{_ARCHIV}/alt.py` (bewusst Archiv).\n",
                     [(f"{_REL_VORHABEN}/{_ARCHIV}/alt.py", "print(1)\n")])
    out, _ = einheiten_json(wr, fa, p)
    assert paket(out, "regeln/lage/r.md")["tote_nennungen"] == []
    assert out["zaehlung"]["tote_nennungen"] == 0


def test_beispiel_03_blosser_dateiname_nur_im_archiv_ist_tot_mit_zusatz(wr, fa, tmp_path):
    r"""3. **Tote Nennung mit Hans' Archiv-Antwort.** **Gegeben** eine Regel nennt `scripts/alt.py`; `<Vorhaben>/<Archiv>/alt.py` existiert, `scripts/alt.py` nicht; **wenn** das Skript das Paket baut, **dann** steht im Paket der Einheit eine **tote Nennung** mit Zusatz `im_archiv: <Vorhaben>/<Archiv>/alt.py`. Nennt dieselbe Regel **ausdrücklich** `<Vorhaben>/<Archiv>/alt.py`, ist das **gültig** (kein Fund). Nennt sie nur `alt.py`, ist es tot mit Zusatz, wenn es nur Archiv-Treffer gibt, und gültig, wenn ein lebender Pfad `…/alt.py` existiert. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "Nennt sie nur `alt.py`, ist es tot mit Zusatz, wenn es nur Archiv-Treffer gibt".
    """
    p = _regel_probe(tmp_path, "Nutzt `alt.py` irgendwo.\n",
                     [(f"{_REL_VORHABEN}/{_ARCHIV}/alt.py", "print(1)\n")])
    out, _ = einheiten_json(wr, fa, p)
    tote = paket(out, "regeln/lage/r.md")["tote_nennungen"]
    assert [t["pfad"] for t in tote] == ["alt.py"]
    assert tote[0]["im_archiv"] == f"{_REL_VORHABEN}/{_ARCHIV}/alt.py"


def test_beispiel_03_blosser_dateiname_mit_lebendem_pfad_ist_gueltig(wr, fa, tmp_path):
    r"""3. **Tote Nennung mit Hans' Archiv-Antwort.** **Gegeben** eine Regel nennt `scripts/alt.py`; `<Vorhaben>/<Archiv>/alt.py` existiert, `scripts/alt.py` nicht; **wenn** das Skript das Paket baut, **dann** steht im Paket der Einheit eine **tote Nennung** mit Zusatz `im_archiv: <Vorhaben>/<Archiv>/alt.py`. Nennt dieselbe Regel **ausdrücklich** `<Vorhaben>/<Archiv>/alt.py`, ist das **gültig** (kein Fund). Nennt sie nur `alt.py`, ist es tot mit Zusatz, wenn es nur Archiv-Treffer gibt, und gültig, wenn ein lebender Pfad `…/alt.py` existiert. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "... und gueltig, wenn ein lebender Pfad `…/alt.py` existiert."
    """
    p = _regel_probe(tmp_path, "Nutzt `alt.py` irgendwo.\n",
                     [(f"{_REL_VORHABEN}/{_ARCHIV}/alt.py", "print(1)\n"), ("tools/alt.py", "print(2)\n")])
    out, _ = einheiten_json(wr, fa, p)
    assert paket(out, "regeln/lage/r.md")["tote_nennungen"] == []


# =========================================================================== #
# Beispiel 4 - Platzhalter, Stern, Web-Adresse
# =========================================================================== #
def test_beispiel_04_platzhalter_stern_web_adresse_sind_keine_pruefziele(wr, fa, tmp_path):
    r"""4. **Platzhalter, Stern, Web-Adresse.** **Gegeben** eine Regel nennt `<name>.py`, `scripts/*.py` und `https://example.org` (und `http://x.test/a.md`: die Endung ist gleichgültig); **wenn** das Skript das Paket baut, **dann** sind das keine Prüfziele: gezählt in `zaehlung.nicht_pruefbar` und je Nennung ein `uebersprungen`-Eintrag `nicht-pruefbar`, nie ein Fund. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = _regel_probe(tmp_path, "Beispiele: `<name>.py`, `scripts/*.py`, `https://example.org` und `http://x.test/a.md`.\n")
    out, _ = einheiten_json(wr, fa, p)
    assert paket(out, "regeln/lage/r.md")["tote_nennungen"] == []
    z = out["zaehlung"]
    assert z["nicht_pruefbar"] == 4 and z["tote_nennungen"] == 0
    uebersprungen = [u for u in out["uebersprungen"] if u["grund"] == "nicht-pruefbar"]
    assert sorted(u["nennung"] for u in uebersprungen) == sorted(["<name>.py", "scripts/*.py", "https://example.org", "http://x.test/a.md"])
    assert all(u["kennung"] == "regeln/lage/r.md" for u in uebersprungen)
    assert out["melden"] == []


# =========================================================================== #
# Beispiel 5 - Selbst-Überholt-Vermerk
# =========================================================================== #
def test_beispiel_05_selbst_ueberholt_vermerk_im_kopf(wr, fa, tmp_path):
    r"""5. **Selbst-Überholt-Vermerk.** **Gegeben** eine Regel-Datei mit „ALT seit 2026-10-01 — ersetzt durch …“ in den ersten 10 Zeilen nach dem Kopf; **wenn** das Skript das Paket baut, **dann** trägt das Paket `selbst_ueberholt: {marker, kopfzeile}` (Quelle `_ueberholt_grund`), auch wenn die Datei in keiner Lookup-Zeile steht. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/alt_regel.md", "alt_regel",
            "ALT seit 2026-10-01 — ersetzt durch regeln/lage/neu_regel.md\n\nRest der Regel.\n")
    p.regel("regeln/lage/gesund.md", "gesund",
            "Alles gut.\n" + "\n" * 14 + "Spaeter steht hier: ALT seit 2026-01-01 (Historie).\n")
    p.fertig()                                  # die Lookup-Tabelle der Probe nennt keine der Dateien
    out, _ = einheiten_json(wr, fa, p)
    s = paket(out, "regeln/lage/alt_regel.md")["selbst_ueberholt"]
    assert "ALT seit" in s["marker"] and isinstance(s["kopfzeile"], int) and 1 <= s["kopfzeile"] <= 10
    assert not paket(out, "regeln/lage/gesund.md").get("selbst_ueberholt")     # nur im Kopf zaehlt es
    assert out["zaehlung"]["selbst_ueberholt"] == 1


# =========================================================================== #
# Beispiel 6 - vorhandene Index-Prüfer fließen ein
# =========================================================================== #
def test_beispiel_06_index_befunde_und_lookup_stehen_im_lauf_kopf(wr, fa, tmp_path):
    r"""6. **Vorhandene Index-Prüfer fließen ein.** **Gegeben** `regeln/MEMORY.md` hat eine Index-Zeile ohne Datei und `scripts/regeln_lookup.json` nennt eine fehlende Datei; **wenn** das Skript den Lauf-Kopf baut, **dann** erscheinen beide als `index_befunde` und `lookup` im Lauf-Kopf (nicht je Einheit); ein sauberer Index erzeugt keinen Eintrag. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a.md", "a", "Text.\n")
    p.schreibe("scripts/regeln_lookup.json", json.dumps(
        {"situationen": [{"situation": "S", "ziele": ["a.md", "fehlt.md"]}],
         "brief_memory_situationen": [], "cluster": []}))
    p.index_extra.append("- [weg](lage/weg.md) — Regel weg")      # Index-Zeile ohne Datei
    p.commit()
    out, _ = einheiten_json(wr, fa, p)
    assert "weg.md" in als_text(out["kopf"]["index_befunde"])
    assert "fehlt.md" in als_text(out["kopf"]["lookup"])
    assert not any("index_befunde" in e or "lookup" in e for e in out["einheiten"])    # nicht je Einheit


def test_beispiel_06_sauberer_index_erzeugt_keinen_eintrag(wr, fa, tmp_path):
    r"""6. **Vorhandene Index-Prüfer fließen ein.** **Gegeben** `regeln/MEMORY.md` hat eine Index-Zeile ohne Datei und `scripts/regeln_lookup.json` nennt eine fehlende Datei; **wenn** das Skript den Lauf-Kopf baut, **dann** erscheinen beide als `index_befunde` und `lookup` im Lauf-Kopf (nicht je Einheit); ein sauberer Index erzeugt keinen Eintrag. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "ein sauberer Index erzeugt keinen Eintrag".
    """
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a.md", "a", "Text.\n")
    p.schreibe("scripts/regeln_lookup.json", json.dumps(
        {"situationen": [{"situation": "S", "ziele": ["a.md"]}], "brief_memory_situationen": [], "cluster": []}))
    p.commit()
    out, _ = einheiten_json(wr, fa, p)
    assert out["kopf"]["index_befunde"] == [] and out["kopf"]["lookup"] == []


# =========================================================================== #
# Beispiel 7 - Träger werden erkannt
# =========================================================================== #
def test_beispiel_07_traeger_skript_wird_erkannt(wr, fa, tmp_path):
    r"""7. **Träger werden erkannt.** **Gegeben** die Regel `AGENTS.md#Kontext-Füllstand` nennt `scripts/kontext_fuellstand.py` (existiert); **wenn** das Skript das Paket baut, **dann** steht im Paket `traeger: [{pfad: "scripts/kontext_fuellstand.py", art: "skript"}]`; eine Regel, die nur auf nicht vorhandene Skripte zeigt, trägt `traeger: []` und `tote_nennungen` mit den Pfaden, je mit `geloescht_am` (Datum und Commit aus `git log --diff-filter=D`). **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a_filler.md", "a_filler", "Text.\n")
    p.schreibe("scripts/kontext_fuellstand.py", "print('x')\n")
    p.schreibe("AGENTS.md", agents_text(extra={"Kontext-Füllstand": "Messen mit `scripts/kontext_fuellstand.py`.\n"}))
    p.fertig()
    out, _ = einheiten_json(wr, fa, p)
    e = paket(out, "AGENTS.md#Kontext-Füllstand")
    assert e["traeger"] == [{"pfad": "scripts/kontext_fuellstand.py", "art": "skript"}]
    assert e["tote_nennungen"] == []


def test_beispiel_07_regel_nur_mit_toten_nennungen_hat_keinen_traeger_und_geloescht_am(wr, fa, tmp_path):
    r"""7. **Träger werden erkannt.** **Gegeben** die Regel `AGENTS.md#Kontext-Füllstand` nennt `scripts/kontext_fuellstand.py` (existiert); **wenn** das Skript das Paket baut, **dann** steht im Paket `traeger: [{pfad: "scripts/kontext_fuellstand.py", art: "skript"}]`; eine Regel, die nur auf nicht vorhandene Skripte zeigt, trägt `traeger: []` und `tote_nennungen` mit den Pfaden, je mit `geloescht_am` (Datum und Commit aus `git log --diff-filter=D`). **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "eine Regel, die nur auf nicht vorhandene Skripte zeigt, traegt `traeger: []` und `tote_nennungen`
    mit den Pfaden, je mit `geloescht_am` (Datum und Commit aus `git log --diff-filter=D`)".
    """
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/nur_tot.md", "nur_tot", "Nutzt `scripts/weg1.py` und `scripts/weg2.py`.\n")
    p.schreibe("scripts/weg1.py", "print(1)\n")
    p.schreibe("scripts/weg2.py", "print(2)\n")
    p.fertig()
    p.rm("scripts/weg1.py")
    p.git("commit", "-q", "-m", "weg1 entfernt", datum="2026-09-10")
    sha1 = p.sha()
    p.rm("scripts/weg2.py")
    p.git("commit", "-q", "-m", "weg2 entfernt", datum="2026-09-12")
    sha2 = p.sha()
    out, _ = einheiten_json(wr, fa, p)
    e = paket(out, "regeln/lage/nur_tot.md")
    assert e["traeger"] == []
    tote = {t["pfad"]: t for t in e["tote_nennungen"]}
    assert set(tote) == {"scripts/weg1.py", "scripts/weg2.py"}
    for pfad, datum, sha in (("scripts/weg1.py", "2026-09-10", sha1), ("scripts/weg2.py", "2026-09-12", sha2)):
        g = tote[pfad]["geloescht_am"]
        assert g["datum"] == datum and len(g["commit"]) >= 7 and sha.startswith(g["commit"])


# =========================================================================== #
# Beispiel 8 - Nutzer und Alter
# =========================================================================== #
def test_beispiel_08_eingang_zaehlt_wegweiser_hooks_befunde(wr, fa, tmp_path):
    r"""8. **Nutzer und Alter.** **Gegeben** eine Regel, die in 2 Wegweisern, 1 Hook-Datei und keiner Befund-Akte genannt wird; **wenn** das Skript das Paket baut, **dann** trägt das Paket `eingang: {wegweiser: 2, hooks: 1, befunde: 0, …}` und `alter: {erstes, letztes, commits}` aus `git log --follow`; hat die Datei noch keinen Verlauf (neu), steht `commits: 0`. Bei Abschnitt-Einheiten wird nur die Überschrift gesucht. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/benutzt.md", "benutzt", "Eine genutzte Regel.\n")
    p.schreibe("regeln/_wegweiser/w1.md", "- `regeln/lage/benutzt.md`\n")
    p.schreibe("regeln/_wegweiser/w2.md", "- `regeln/lage/benutzt.md`\n")
    p.schreibe("scripts/hooks/h.py", "# liest regeln/lage/benutzt.md\n")
    p.schreibe(f"{_REL_BEFUNDE}/MEMO_x.md", "Nichts Passendes.\n")
    # nicht zaehlen: Archiv, Laufdaten, die Einheit selbst
    p.schreibe(f"regeln/{_ARCHIV}/alt.md", "regeln/lage/benutzt.md\n")
    p.schreibe(f"{_REL_VORHABEN}/{_ARCHIV}/n.md", "regeln/lage/benutzt.md\n")
    p.schreibe("_runtime/lauf.txt", "regeln/lage/benutzt.md\n")
    p.fertig()
    out, _ = einheiten_json(wr, fa, p)
    eingang = paket(out, "regeln/lage/benutzt.md")["eingang"]
    assert eingang["wegweiser"] == 2 and eingang["hooks"] == 1 and eingang["befunde"] == 0
    assert eingang["regeln"] == 0 and eingang["plaene"] == 0      # Wegweiser sind keine Regel-Einheiten; Archiv zaehlt nicht


def test_beispiel_08_alter_aus_git_log_follow_und_neu_ohne_verlauf(wr, fa, tmp_path):
    r"""8. **Nutzer und Alter.** **Gegeben** eine Regel, die in 2 Wegweisern, 1 Hook-Datei und keiner Befund-Akte genannt wird; **wenn** das Skript das Paket baut, **dann** trägt das Paket `eingang: {wegweiser: 2, hooks: 1, befunde: 0, …}` und `alter: {erstes, letztes, commits}` aus `git log --follow`; hat die Datei noch keinen Verlauf (neu), steht `commits: 0`. Bei Abschnitt-Einheiten wird nur die Überschrift gesucht. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: `alter: {erstes, letztes, commits}` aus `git log --follow`; "hat die Datei noch keinen Verlauf (neu),
    steht `commits: 0`".
    """
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/gealtert.md", "gealtert", "Version eins.\n")
    p.commit("eins", datum="2026-06-01")
    p.regel("regeln/lage/gealtert.md", "gealtert", "Version zwei.\n")
    p.commit("zwei", datum="2026-07-01")
    p.regel("regeln/lage/gealtert.md", "gealtert", "Version drei.\n")
    p.commit("drei", datum="2026-07-15")
    p.regel("regeln/lage/brandneu.md", "brandneu", "Noch nie committet.\n")
    p.index_schreiben()
    p.stage("regeln/lage/brandneu.md")
    out, _ = einheiten_json(wr, fa, p)
    assert paket(out, "regeln/lage/gealtert.md")["alter"] == {"erstes": "2026-06-01", "letztes": "2026-07-15", "commits": 3}
    assert paket(out, "regeln/lage/brandneu.md")["alter"]["commits"] == 0


def test_beispiel_08_bei_abschnitt_einheiten_wird_nur_die_ueberschrift_gesucht(wr, fa, tmp_path):
    r"""8. **Nutzer und Alter.** **Gegeben** eine Regel, die in 2 Wegweisern, 1 Hook-Datei und keiner Befund-Akte genannt wird; **wenn** das Skript das Paket baut, **dann** trägt das Paket `eingang: {wegweiser: 2, hooks: 1, befunde: 0, …}` und `alter: {erstes, letztes, commits}` aus `git log --follow`; hat die Datei noch keinen Verlauf (neu), steht `commits: 0`. Bei Abschnitt-Einheiten wird nur die Überschrift gesucht. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "Bei Abschnitt-Einheiten wird nur die Ueberschrift gesucht" (der Dateiname trifft dort fast alles).
    """
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a_filler.md", "a_filler", "Text.\n")
    p.schreibe("regeln/lage/gross.md", gross_text(ABSCHNITTE))
    p.schreibe("scripts/hooks/h.py", "# nennt nur die Datei: regeln/lage/gross.md\n")
    p.schreibe("regeln/_wegweiser/w1.md", "- Abschnitt Zwei steht in regeln/lage/gross.md\n")
    p.fertig()
    out, _ = einheiten_json(wr, fa, p)
    zwei = paket(out, "regeln/lage/gross.md#Abschnitt Zwei")["eingang"]
    drei = paket(out, "regeln/lage/gross.md#Abschnitt Drei")["eingang"]
    assert zwei["wegweiser"] == 1 and zwei["hooks"] == 0
    assert drei["wegweiser"] == 0 and drei["hooks"] == 0


# =========================================================================== #
# Beispiel 9 - Eingang von außen (W10), Fenster 14 Tage
# =========================================================================== #
def _w10_bericht(datum, zeilen):
    kopf = "neuerungen · Lauf %s · vorheriger Lauf keiner (Erstlauf) · Modell x/m1 · gelesen 5" % datum
    return {"body": kopf + "\n\n" + "\n".join(zeilen), "createdAt": datum + "T05:00:00Z"}


def _extern_probe(tmp_path):
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a_filler.md", "a_filler", "Text.\n")
    p.schreibe("regeln/lage/compact_instructions.md", "# Compact\n\nRegeln zum Verdichten.\n")
    p.schreibe("regeln/lage/andere.md", "# Andere\n\nNichts.\n")
    p.fertig()
    return p


ZEILEN = ["- Neue Version aendert `regeln/lage/compact_instructions.md` im Verhalten.",
          "- Eine Zeile ganz ohne Regelnennung."]


def test_beispiel_09_bericht_im_14_tage_fenster_kommt_ins_paket(wr, fa, tmp_path):
    r"""9. **Eingang von außen (W10), Fenster 14 Tage.** **Gegeben** ein Kommentar an #1963 mit Kopf `neuerungen · Lauf …` nennt in einer Zeile `regeln/lage/compact_instructions.md`; **wenn** das Skript das Paket baut, **dann** trägt das Paket dieser Einheit `extern: [{quelle: "neuerungen", lauf: "<Datum>", zeile: "<Zeile>"}]`, wenn der Bericht höchstens 14 Tage alt ist (7 Tage Lauf-Abstand plus 7 Tage Puffer für eine verpasste Woche); ein 15 Tage alter Bericht kommt nicht mehr hinein (er lag vor dem Vorlauf der letzten Woche und wurde dort schon beurteilt). Zeilen, die keine Regel nennen, kommen in kein Paket; gibt es noch keinen W10-Bericht, ist `extern` leer und der Lauf meldet das einmal als Hinweis (kein Fehler). **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = _extern_probe(tmp_path)
    aussen = fa(p.root, kommentare=[_w10_bericht("2026-11-04", ZEILEN)])          # genau 14 Tage vor heute
    out, aussen = einheiten_json(wr, fa, p, aussen=aussen)
    extern = paket(out, "regeln/lage/compact_instructions.md")["extern"]
    assert len(extern) == 1 and extern[0]["quelle"] == "neuerungen" and extern[0]["lauf"] == "2026-11-04"
    assert "compact_instructions.md" in extern[0]["zeile"]
    assert paket(out, "regeln/lage/andere.md")["extern"] == []                       # Zeile ohne Regelnennung: in kein Paket
    assert not any("ohne Regelnennung" in als_text(e.get("extern", [])) for e in out["einheiten"])
    assert len(aussen.gh_aufrufe) <= 3


def test_beispiel_09_15_tage_alter_bericht_kommt_nicht_mehr_hinein(wr, fa, tmp_path):
    r"""9. **Eingang von außen (W10), Fenster 14 Tage.** **Gegeben** ein Kommentar an #1963 mit Kopf `neuerungen · Lauf …` nennt in einer Zeile `regeln/lage/compact_instructions.md`; **wenn** das Skript das Paket baut, **dann** trägt das Paket dieser Einheit `extern: [{quelle: "neuerungen", lauf: "<Datum>", zeile: "<Zeile>"}]`, wenn der Bericht höchstens 14 Tage alt ist (7 Tage Lauf-Abstand plus 7 Tage Puffer für eine verpasste Woche); ein 15 Tage alter Bericht kommt nicht mehr hinein (er lag vor dem Vorlauf der letzten Woche und wurde dort schon beurteilt). Zeilen, die keine Regel nennen, kommen in kein Paket; gibt es noch keinen W10-Bericht, ist `extern` leer und der Lauf meldet das einmal als Hinweis (kein Fehler). **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "ein 15 Tage alter Bericht kommt nicht mehr hinein".
    """
    p = _extern_probe(tmp_path)
    aussen = fa(p.root, kommentare=[_w10_bericht("2026-11-03", ZEILEN)])
    out, _ = einheiten_json(wr, fa, p, aussen=aussen)
    assert paket(out, "regeln/lage/compact_instructions.md")["extern"] == []


def test_beispiel_09_ohne_w10_bericht_ist_extern_leer_und_ein_hinweis_kein_fehler(wr, fa, tmp_path):
    r"""9. **Eingang von außen (W10), Fenster 14 Tage.** **Gegeben** ein Kommentar an #1963 mit Kopf `neuerungen · Lauf …` nennt in einer Zeile `regeln/lage/compact_instructions.md`; **wenn** das Skript das Paket baut, **dann** trägt das Paket dieser Einheit `extern: [{quelle: "neuerungen", lauf: "<Datum>", zeile: "<Zeile>"}]`, wenn der Bericht höchstens 14 Tage alt ist (7 Tage Lauf-Abstand plus 7 Tage Puffer für eine verpasste Woche); ein 15 Tage alter Bericht kommt nicht mehr hinein (er lag vor dem Vorlauf der letzten Woche und wurde dort schon beurteilt). Zeilen, die keine Regel nennen, kommen in kein Paket; gibt es noch keinen W10-Bericht, ist `extern` leer und der Lauf meldet das einmal als Hinweis (kein Fehler). **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "gibt es noch keinen W10-Bericht, ist `extern` leer und der Lauf meldet das einmal als Hinweis
    (kein Fehler)".
    """
    p = _extern_probe(tmp_path)
    aussen = fa(p.root, kommentare=[{"body": "Ein Kommentar ohne Berichtskopf.", "createdAt": "2026-11-16T05:00:00Z"}])
    out, _ = einheiten_json(wr, fa, p, aussen=aussen)
    assert all(e["extern"] == [] for e in out["einheiten"])
    assert len([h for h in out["kopf"]["hinweise"] if "neuerungen" in h]) == 1
    assert not any("neuerungen" in w for w in warntexte(out))


# =========================================================================== #
# Beispiel 10 - Bündel-Fehler wird laut, der Lauf geht weiter
# =========================================================================== #
def _24_regeln(tmp_path):
    p = Probe(tmp_path / "r")
    for i in range(1, 25):
        p.regel("regeln/lage/r%02d.md" % i, "r%02d" % i, "Regel Nummer %d.\n" % i)
    p.fertig()
    return p


def _scheitert_bei(nr, wie):
    def antwort(aufruf, pakete):
        if aufruf == nr:
            if wie == "status":
                raise ws.WorkerFehler("Adapter pi/x: run_status=error (Exit 1)")
            return "das ist kein gueltiges Urteils-JSON {"
        return json.dumps([{"kennung": p["kennung"], "urteil": "behalten", "beleg": [], "schritt": "", "frage_e": ""}
                           for p in pakete])
    return antwort


@pytest.mark.parametrize("wie, grund", [("status", "run_status"), ("json", "")])
def test_beispiel_10_ein_buendel_scheitert_der_lauf_geht_weiter(wr, fa, tmp_path, wie, grund):
    r"""10. **Bündel-Fehler wird laut, der Lauf geht weiter.** **Gegeben** (im Test mit `--buendel-grenze 1`, je Einheit ein Bündel) von 24 Bündeln liefert eines `run_status` ungleich `ok` (oder eine Antwort, die kein gültiges Urteils-JSON ist); **wenn** das Skript die Bündel abarbeitet, **dann** steht in `warnungen` „Bündel 7 von 24 fehlgeschlagen“ mit Grund, die Einheiten dieses Bündels stehen in `uebersprungen` mit `grund: "buendel-fehlgeschlagen"`, `zaehlung.buendel_fehlgeschlagen` ist 1 (die Zahl steht damit in der Skript-JSON und im Starter-Prompt); kein stiller Ersatz, kein Wiederholen. Schlägt **jedes** Bündel fehl, endet das Skript mit Exit 1 und `ABBRUCH: …` (Fehlerkommentar und Marke durch den Starter). **Prüfung (a):** Test (Skript, Modell-Aufruf eingespritzt). **Bericht-Teil:** der Berichtstext nennt die Zahl der fehlgeschlagenen Bündel; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5)."""
    p = _24_regeln(tmp_path)
    aussen = fa(p.root, antwort=_scheitert_bei(7, wie))
    out, aussen = lauf_json(wr, fa, p, "--buendel-grenze", "1", aussen=aussen)     # 1 Byte: je Einheit ein Bündel
    z = out["zaehlung"]
    assert z["buendel"] == 24 and z["buendel_fehlgeschlagen"] == 1 and z["beurteilt"] == 23
    treffer = [w for w in warntexte(out) if "Bündel 7 von 24 fehlgeschlagen" in w]
    assert len(treffer) == 1 and (not grund or grund in treffer[0])
    uebersprungen = [u for u in out["uebersprungen"] if u["grund"] == "buendel-fehlgeschlagen"]
    assert [u["kennung"] for u in uebersprungen] == ["regeln/lage/r07.md"]
    assert len(aussen.modell_aufrufe) == 24                       # kein Wiederholen, kein stiller Ersatz


def test_beispiel_10_schlaegt_jedes_buendel_fehl_endet_das_skript_mit_abbruch(wr, fa, tmp_path):
    r"""10. **Bündel-Fehler wird laut, der Lauf geht weiter.** **Gegeben** (im Test mit `--buendel-grenze 1`, je Einheit ein Bündel) von 24 Bündeln liefert eines `run_status` ungleich `ok` (oder eine Antwort, die kein gültiges Urteils-JSON ist); **wenn** das Skript die Bündel abarbeitet, **dann** steht in `warnungen` „Bündel 7 von 24 fehlgeschlagen“ mit Grund, die Einheiten dieses Bündels stehen in `uebersprungen` mit `grund: "buendel-fehlgeschlagen"`, `zaehlung.buendel_fehlgeschlagen` ist 1 (die Zahl steht damit in der Skript-JSON und im Starter-Prompt); kein stiller Ersatz, kein Wiederholen. Schlägt **jedes** Bündel fehl, endet das Skript mit Exit 1 und `ABBRUCH: …` (Fehlerkommentar und Marke durch den Starter). **Prüfung (a):** Test (Skript, Modell-Aufruf eingespritzt). **Bericht-Teil:** der Berichtstext nennt die Zahl der fehlgeschlagenen Bündel; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil: "Schlaegt jedes Buendel fehl, endet das Skript mit Exit 1 und `ABBRUCH: …`".
    """
    p = _24_regeln(tmp_path)

    def immer(aufruf, pakete):
        raise ws.WorkerFehler("Adapter pi/x: run_status=error (Exit 1)")
    aussen = fa(p.root, antwort=immer)
    rc, out, err = lauf(wr, p.root, aussen, "--buendel-grenze", "1")
    assert rc == 1 and "ABBRUCH:" in err


# =========================================================================== #
# Beispiel 11 - Fehler wird laut
# =========================================================================== #
def _abbruch(rc, out, err):
    assert rc == 1, "Exit %s, stderr: %s" % (rc, err)
    assert "ABBRUCH:" in err
    assert out.strip() == ""                                      # kein JSON, kein Teilbericht


def test_beispiel_11_fehlendes_regeln_verzeichnis_ist_abbruch(wr, fa, tmp_path):
    r"""11. **Fehler wird laut.** **Gegeben** `regeln/` fehlt, `git ls-files` endet mit Fehler oder ein Kopf ist nicht lesbar; **wenn** das Skript läuft, **dann** endet das Skript mit Exit 1 und `ABBRUCH: …` ohne JSON; `worker_start.py regeln` schreibt „regeln · Lauf <Datum> · FEHLER · …“ ans Ticket und setzt die Marke (im Test über die Fake-Außenhülle); kein zweiter Versuch, kein Teilbericht. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = Probe(tmp_path / "r")
    p.schreibe("AGENTS.md", agents_text())
    p.schreibe("docs/klein.md", "# Klein\n\nText.\n")
    p.commit()
    assert not (p.root / "regeln").exists()
    aussen = fa(p.root)
    _abbruch(*lauf(wr, p.root, aussen))
    assert aussen.modell_aufrufe == [] and aussen.waehlen_aufrufe == 0


def test_beispiel_11_git_ls_files_fehler_ist_abbruch_ohne_zweiten_versuch(wr, fa, tmp_path):
    r"""11. **Fehler wird laut.** **Gegeben** `regeln/` fehlt, `git ls-files` endet mit Fehler oder ein Kopf ist nicht lesbar; **wenn** das Skript läuft, **dann** endet das Skript mit Exit 1 und `ABBRUCH: …` ohne JSON; `worker_start.py regeln` schreibt „regeln · Lauf <Datum> · FEHLER · …“ ans Ticket und setzt die Marke (im Test über die Fake-Außenhülle); kein zweiter Versuch, kein Teilbericht. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "`git ls-files` endet mit Fehler" - Exit 1, `ABBRUCH`, kein zweiter Versuch.
    """
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a.md", "a", "Text.\n")
    p.fertig()
    aussen = fa(p.root, git_fehler=lambda args: args[:1] == ("ls-files",))
    _abbruch(*lauf(wr, p.root, aussen))
    assert len([a for a in aussen.git_aufrufe if a[:1] == ("ls-files",)]) == 1


def test_beispiel_11_nicht_lesbarer_kopf_ist_abbruch(wr, fa, tmp_path):
    r"""11. **Fehler wird laut.** **Gegeben** `regeln/` fehlt, `git ls-files` endet mit Fehler oder ein Kopf ist nicht lesbar; **wenn** das Skript läuft, **dann** endet das Skript mit Exit 1 und `ABBRUCH: …` ohne JSON; `worker_start.py regeln` schreibt „regeln · Lauf <Datum> · FEHLER · …“ ans Ticket und setzt die Marke (im Test über die Fake-Außenhülle); kein zweiter Versuch, kein Teilbericht. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "ein Kopf ist nicht lesbar" (hier: Datei, die kein UTF-8 ist).
    """
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a.md", "a", "Text.\n")
    p.schreibe("regeln/lage/kaputt.md", b"---\nname: \xff\xfe\x00\x80\n---\n\nText\n")
    p.fertig()
    aussen = fa(p.root)
    _abbruch(*lauf(wr, p.root, aussen))
    assert aussen.modell_aufrufe == []


AUFTRAG = """---
routine: regeln
skript: scripts/worker_regeln.py
modell: ja
worker_ticket: 1963
---
Schreibe den Bericht aus der Vorschlagsliste.
"""


@pytest.fixture
def ort(tmp_path):
    """Ein 'Hauptordner' fuer den Starter (nur .git-Ordner, Starter und Skript als Dateien)."""
    main = tmp_path / "Bau_System"
    (main / ".git").mkdir(parents=True)
    (main / "scripts").mkdir()
    (main / "scripts" / "worker_start.py").write_text("# x", encoding="utf-8")
    (main / "scripts" / "worker_regeln.py").write_text("# x", encoding="utf-8")
    (main / "docs" / "worker").mkdir(parents=True)
    (main / "docs" / "worker" / "regeln.md").write_text(AUFTRAG, encoding="utf-8")
    return main


@pytest.fixture
def sfake(wr):
    class StarterFake(AblageAussen):
        """Aussen-Huelle des Starters ohne Netz/Modell; das feste Skript ist `wr.main` mit eingespritzter Huelle."""

        def __init__(self, root, regeln_aussen, regeln_root, kommentare=(), extra_argv=()):
            super().__init__(root)
            self.extra_argv = list(extra_argv)
            self.ra, self.rr = regeln_aussen, regeln_root
            self.kommentare = list(kommentare)
            self.adapter_argv, self.prompt, self.skript_aufrufe = [], None, 0

        def git(self, *args):
            if args[:1] == ("fetch",):
                return ""
            if args[:1] == ("show",):
                return AUFTRAG
            if args[:1] == ("rev-parse",):
                return "a" * 40
            raise AssertionError(args)

        def berichte(self, routine):
            # W11 E2: frueherer Bericht kommt aus der lokalen Ablage (kein Ticket-Kommentar mehr).
            return self.vorberichte(routine, self.kommentare)

        def festes_skript(self, skript_pfad, nur_pruefen, stand=None):
            self.skript_aufrufe += 1
            argv = ["--json", "--ref", "HEAD", *self.extra_argv] + (["--nur-pruefen"] if nur_pruefen else [])
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wr.main(argv, aussen=self.ra, root=self.rr, heute=HEUTE)
            if rc != 0:            # wie der echte Starter (worker_start.Aussen.festes_skript)
                raise ws.WorkerFehler("festes Skript %s endete mit Exit %d: %s" % (
                    Path(skript_pfad).name, rc, (err.getvalue() or out.getvalue()).strip()[-400:]))
            return json.loads(out.getvalue())

        def waehle(self, *, benutzt=()):
            from _worker_ablage import wahl_aus_testdaten
            return wahl_aus_testdaten([("x", "m1")], benutzt=benutzt)

        def adapter(self, argv):
            self.adapter_argv.append(argv)
            self.prompt = Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
            huelle = {"cli": "x", "model": "m1", "raw_output": "Bericht.",
                      "meta": {"returncode": 0, "run_status": "ok"}}
            return 0, json.dumps(huelle), ""

    return StarterFake


def starter(ort, sfake, regeln_aussen, probe, kommentare=(), extra_argv=()):
    sf = sfake(ort, regeln_aussen, probe.root, kommentare, extra_argv)
    rc = ws.starten("regeln", False, root=ort, main_root=ort, aussen=sf, heute=HEUTE, ausgabe=lambda s: None)
    return rc, sf


def kommentare_von(sf):
    """Berichtstexte, die der Starter in die lokale Ablage geschrieben hat (W11 E2: kein Ticket-Kommentar)."""
    return texte(sf)


def marken(sf):
    """Laeufe mit Handlungsbedarf (Ablage-Feld `handlung`; ersetzt die fruehere GitHub-Marke)."""
    return handlungen(sf)


def test_beispiel_11_starter_schreibt_fehlerkommentar_und_setzt_die_marke(wr, fa, ort, sfake, tmp_path):
    r"""11. **Fehler wird laut.** **Gegeben** `regeln/` fehlt, `git ls-files` endet mit Fehler oder ein Kopf ist nicht lesbar; **wenn** das Skript läuft, **dann** endet das Skript mit Exit 1 und `ABBRUCH: …` ohne JSON; `worker_start.py regeln` schreibt „regeln · Lauf <Datum> · FEHLER · …“ ans Ticket und setzt die Marke (im Test über die Fake-Außenhülle); kein zweiter Versuch, kein Teilbericht. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "`worker_start.py regeln` schreibt „regeln · Lauf <Datum> · FEHLER · …“ ans Ticket und setzt die Marke
    (im Test ueber die Fake-Aussenhuelle); kein zweiter Versuch, kein Teilbericht."

    W11 E2 (Z4/Z6, Hans 2026-11-15): Starter setzt keine GitHub-Marke und schreibt keinen Kommentar mehr; der
    Fehlertext und der Handlungsbedarf stehen als Fehler-Lauf in der lokalen Ablage (Name des Tests bleibt).
    """
    p = Probe(tmp_path / "probe")
    p.schreibe("regeln/lage/klein.md", "# Klein\n\nText.\n")
    p.commit()                                          # kein regeln/-Ordner
    rc, sf = starter(ort, sfake, fa(p.root), p)
    assert rc == 1 and sf.skript_aufrufe == 1 and sf.adapter_argv == []
    texte = kommentare_von(sf)
    assert len(texte) == 1 and texte[0].startswith("regeln · Lauf 2026-11-18 · FEHLER · ")
    assert "ABBRUCH" in texte[0] and "worker-faelle" not in texte[0]
    assert marken(sf) == [True]                         # Handlungsbedarf steht in der Ablage (statt Marke am Ticket)


# =========================================================================== #
# Beispiel 12 - Der Lauf schreibt nichts
# =========================================================================== #
def _staende(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.relative_to(root).parts}


@pytest.mark.parametrize("argv", [["--einheiten"], []])
def test_beispiel_12_der_lauf_schreibt_nichts(wr, fa, tmp_path, monkeypatch, argv):
    r"""12. **Der Lauf schreibt nichts.** **Gegeben** ein Test-Ordner mit Regel-Dateien und `regeln/MEMORY.md`; **wenn** das Skript durchgelaufen ist, **dann** gilt vor und nach dem Lauf: gleiche Dateiliste, gleiche Prüfsummen, `git status` leer, auch `regeln/MEMORY.md` (der Lauf ruft `check` und `lookup --check`, nie `erzeugen`, `sync`, `ordnen`). **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    import regeln_index as ri
    for verb in ("cmd_erzeugen", "cmd_sync", "cmd_ordnen"):          # nie `erzeugen`, `sync`, `ordnen`
        if hasattr(ri, verb):
            def verboten(*a, _v=verb, **k):
                raise AssertionError("der Lauf rief %s" % _v)
            monkeypatch.setattr(ri, verb, verboten)
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a.md", "a", "Text a.\n")
    p.regel("regeln/lage/b.md", "b", "Text b.\n")
    p.schreibe("regeln/lage/klein.md", "# Klein\n\nText.\n")
    p.commit()
    vorher = _staende(p.root)
    assert "regeln/MEMORY.md" in vorher
    aussen = fa(p.root)
    out, _ = lauf_json(wr, fa, p, *argv, aussen=aussen)
    assert out["zaehlung"]["einheiten_gesamt"] == 3                     # der Lauf hat wirklich gearbeitet
    assert _staende(p.root) == vorher                                  # gleiche Dateiliste, gleiche Pruefsummen
    assert p.git("status", "--porcelain").strip() == ""                # git status leer, auch MEMORY.md
    assert not [a for a in aussen.git_aufrufe if a and a[0] in KEIN_SCHREIBEN]


# =========================================================================== #
# Beispiel 13 - Zitat-Prüfung
# =========================================================================== #
PANEL = "regeln/lage/panel.md"


def _panel_urteil(**mehr):
    return {PANEL: dict({"urteil": "überholt", "beleg": [Q1, Q2], "schritt": "ins Archiv verschieben"}, **mehr)}


def test_beispiel_13_nicht_im_paket_stehendes_zitat_verwirft_den_vorschlag(wr, fa, tmp_path):
    r"""13. **Zitat-Prüfung.** **Gegeben** die eingespritzte Modell-Antwort enthält zu einer Einheit das Urteil „überholt“ mit `beleg: ["Kopf sagt GEPARKT seit 2026-07-29", "Skript wurde am 1. Mai gelöscht"]`, und nur das erste Zitat steht im Paket; **wenn** das Skript die Antwort liest, **dann** wird der Vorschlag **verworfen** (er steht nicht in `melden`), `zaehlung.zitate_verworfen` ist 1 (die Zahl steht damit in der Skript-JSON und im Starter-Prompt); stehen beide Zitate im Paket, bleibt der Vorschlag. Die Prüfung prüft Zitate, nicht Prosa (Grenze laut Memo). **Prüfung (a):** Test (Skript, Modell-Aufruf eingespritzt). **Bericht-Teil:** der Berichtstext nennt die Zahl der verworfenen Zitate; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5)."""
    p = Probe(tmp_path / "r")
    p.regel(PANEL, "panel", "Regel zum Panel.\n%s\nSchluss.\n" % Q1)          # nur das erste Zitat steht im Paket
    p.fertig()
    out, _ = lauf_json(wr, fa, p, aussen=fa(p.root, urteile=_panel_urteil()))
    assert out["melden"] == []
    assert out["zaehlung"]["zitate_verworfen"] == 1 and out["zaehlung"]["vorschlaege"] == 0


def test_beispiel_13_stehen_beide_zitate_im_paket_bleibt_der_vorschlag(wr, fa, tmp_path):
    r"""13. **Zitat-Prüfung.** **Gegeben** die eingespritzte Modell-Antwort enthält zu einer Einheit das Urteil „überholt“ mit `beleg: ["Kopf sagt GEPARKT seit 2026-07-29", "Skript wurde am 1. Mai gelöscht"]`, und nur das erste Zitat steht im Paket; **wenn** das Skript die Antwort liest, **dann** wird der Vorschlag **verworfen** (er steht nicht in `melden`), `zaehlung.zitate_verworfen` ist 1 (die Zahl steht damit in der Skript-JSON und im Starter-Prompt); stehen beide Zitate im Paket, bleibt der Vorschlag. Die Prüfung prüft Zitate, nicht Prosa (Grenze laut Memo). **Prüfung (a):** Test (Skript, Modell-Aufruf eingespritzt). **Bericht-Teil:** der Berichtstext nennt die Zahl der verworfenen Zitate; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil: "stehen beide Zitate im Paket, bleibt der Vorschlag".
    """
    p = Probe(tmp_path / "r")
    p.regel(PANEL, "panel", "Regel zum Panel.\n%s\n%s\nSchluss.\n" % (Q1, Q2))
    p.fertig()
    out, _ = lauf_json(wr, fa, p, aussen=fa(p.root, urteile=_panel_urteil()))
    assert len(out["melden"]) == 1
    m = out["melden"][0]
    assert m["regel"] == PANEL and m["urteil"] == "überholt" and sorted(m["beleg"]) == sorted([Q1, Q2])
    assert m["schritt"] == "ins Archiv verschieben"
    assert out["zaehlung"]["zitate_verworfen"] == 0 and out["zaehlung"]["vorschlaege"] == 1


# =========================================================================== #
# Beispiel 14 - Dämpfung: nur Neues oder Geändertes
# =========================================================================== #
PANEL_TEXT = "Regel zum Panel.\n%s\n%s\n%s\nSchluss.\n" % (Q1, Q2, Q3)


def _panel_probe(tmp_path):
    p = Probe(tmp_path / "probe")
    p.regel(PANEL, "panel", PANEL_TEXT)
    p.fertig()
    return p


def _grundlauf(wr, fa, ort, sfake, p):
    """Lauf 1: ein Vorschlag, Bericht am Ticket. Rueckgabe: (Fake, Berichtstext)."""
    rc, sf = starter(ort, sfake, fa(p.root, urteile=_panel_urteil()), p)
    assert rc == 0 and len(marken(sf)) == 1
    return sf, kommentare_von(sf)[0]


def _abschnitte(prompt):
    neu = prompt.split("## Neu zu melden (nicht im letzten Bericht)")[1].split("## Schon im letzten Bericht")[0]
    bekannt = prompt.split("## Schon im letzten Bericht gemeldet (nicht erneut berichten)")[1].split("## Pflicht")[0]
    return neu, bekannt


def test_beispiel_14_melden_eintrag_hat_den_wiederholungsschluessel_des_plans(wr, fa, tmp_path):
    r"""14. **Dämpfung: nur Neues oder Geändertes.** **Gegeben** der letzte Bericht trägt das Merkmal `<!-- worker-faelle: regeln [[0,"vorschlag","<Kennung>|überholt|<Text8>|<Beleg8>"], …] -->`; **wenn** das Skript denselben Fall erneut liefert und der Starter die neuen Fälle bestimmt (`neue_faelle`, `worker_start.py:285-288`), **dann** gilt: **(a) Daten-Teil.** (a1) Kennung, Text-Hash, Urteil und Beleg-/Schritt-Hash gleich: der Fall steht nicht in `neue`, die Kopfzeile nennt „melden n“ ohne ihn, die Marke wird dafür nicht gesetzt, und er zählt in `bekannte_zahl` (`worker_start.py:553`). (a2) Neue Kennung, geänderter Regeltext (anderer Text-Hash) oder gewechseltes Urteil (z. B. von „überholt“ zu „umformulieren“): der Fall steht in `neue` und im Prompt-Abschnitt „Neu zu melden“. (a3) Regeltext und Urteil gleich, aber ein anderes geprüftes Belegzitat oder ein geänderter Umsetzungsschritt (anderer Beleg-/Schritt-Hash): **geändert, neu**, ebenfalls in `neue`. (a4) Dieselben Belegzitate in anderer Reihenfolge oder mit anderem Leerraum: derselbe Hash, nicht neu. (a5) Ein Vorschlag aus dem letzten Bericht kommt im neuen Skript-Lauf nicht mehr vor (Regel repariert): er fehlt in `melden`, steht weder in `neue` noch in `bekannte_zahl` und wird nicht erneut gemeldet; der Starter gibt die Fälle des letzten Berichts weiter als JSON-Liste in den Prompt-Abschnitt „Schon im letzten Bericht gemeldet (nicht erneut berichten)“ (`worker_start.py:383-384`, `:546`, `:556-557`), dort steht er also noch; im nächsten Bericht fehlt er im Merkmal, weil das Merkmal aus dem aktuellen `melden` geschrieben wird. Messgröße: „melden n“ in der Kopfzeile des Starters je Lauf (`kopfzeile` `worker_start.py:309`; das Skript führt keinen eigenen Zähler für „neu“); sie soll über die Läufe sinken (Hans' Ziel). **Prüfung (a):** Test (Skript und Starter-Naht über `ws.starten(..., aussen=Fake(...))`, Modell-Aufruf eingespritzt und den Prompt aufzeichnend). **(b) Bericht-Teil:** der Berichtstext nennt Unverändertes als Zahl „bleibt offen: n“ und die neuen oder geänderten Vorschläge im Wortlaut; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil: Form des Schluessels `(0, "vorschlag", "<Kennung>|<Urteil>|<Text8>|<Beleg8>")`; Text8 = erste 8 Zeichen
    von sha1 des Einheiten-Textes. Kein Feld `kennung` (sonst nimmt der Starter nur die Kennung als Schluessel).
    """
    p = _panel_probe(tmp_path)
    text = paket(einheiten_json(wr, fa, p)[0], PANEL)["text"]
    assert PANEL_TEXT in text
    out, _ = lauf_json(wr, fa, p, aussen=fa(p.root, urteile=_panel_urteil()))
    m = out["melden"][0]
    assert "kennung" not in m, "Plan-Widerspruch: mit `kennung` ignoriert worker_start._fall_schluessel nr/grund/detail"
    assert m["nr"] == 0 and m["grund"] == "vorschlag"
    teile = m["detail"].split("|")
    assert len(teile) == 4 and teile[0] == PANEL and teile[1] == "überholt"
    assert teile[2] == sha8(text) and re.fullmatch(r"[0-9a-f]{8}", teile[3])
    ws.pruefe_ergebnis(out)                                     # Starter-Vertrag erfuellt
    assert ws.faelle_merkmal("regeln", out["melden"]) == '<!-- worker-faelle: regeln %s -->' % json.dumps(
        [[0, "vorschlag", m["detail"]]], ensure_ascii=False)


def test_beispiel_14_a1_unveraendert_nicht_neu_ohne_marke_und_in_bekannte_zahl(wr, fa, ort, sfake, tmp_path):
    r"""14. **Dämpfung: nur Neues oder Geändertes.** **Gegeben** der letzte Bericht trägt das Merkmal `<!-- worker-faelle: regeln [[0,"vorschlag","<Kennung>|überholt|<Text8>|<Beleg8>"], …] -->`; **wenn** das Skript denselben Fall erneut liefert und der Starter die neuen Fälle bestimmt (`neue_faelle`, `worker_start.py:285-288`), **dann** gilt: **(a) Daten-Teil.** (a1) Kennung, Text-Hash, Urteil und Beleg-/Schritt-Hash gleich: der Fall steht nicht in `neue`, die Kopfzeile nennt „melden n“ ohne ihn, die Marke wird dafür nicht gesetzt, und er zählt in `bekannte_zahl` (`worker_start.py:553`). (a2) Neue Kennung, geänderter Regeltext (anderer Text-Hash) oder gewechseltes Urteil (z. B. von „überholt“ zu „umformulieren“): der Fall steht in `neue` und im Prompt-Abschnitt „Neu zu melden“. (a3) Regeltext und Urteil gleich, aber ein anderes geprüftes Belegzitat oder ein geänderter Umsetzungsschritt (anderer Beleg-/Schritt-Hash): **geändert, neu**, ebenfalls in `neue`. (a4) Dieselben Belegzitate in anderer Reihenfolge oder mit anderem Leerraum: derselbe Hash, nicht neu. (a5) Ein Vorschlag aus dem letzten Bericht kommt im neuen Skript-Lauf nicht mehr vor (Regel repariert): er fehlt in `melden`, steht weder in `neue` noch in `bekannte_zahl` und wird nicht erneut gemeldet; der Starter gibt die Fälle des letzten Berichts weiter als JSON-Liste in den Prompt-Abschnitt „Schon im letzten Bericht gemeldet (nicht erneut berichten)“ (`worker_start.py:383-384`, `:546`, `:556-557`), dort steht er also noch; im nächsten Bericht fehlt er im Merkmal, weil das Merkmal aus dem aktuellen `melden` geschrieben wird. Messgröße: „melden n“ in der Kopfzeile des Starters je Lauf (`kopfzeile` `worker_start.py:309`; das Skript führt keinen eigenen Zähler für „neu“); sie soll über die Läufe sinken (Hans' Ziel). **Prüfung (a):** Test (Skript und Starter-Naht über `ws.starten(..., aussen=Fake(...))`, Modell-Aufruf eingespritzt und den Prompt aufzeichnend). **(b) Bericht-Teil:** der Berichtstext nennt Unverändertes als Zahl „bleibt offen: n“ und die neuen oder geänderten Vorschläge im Wortlaut; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil (a1).
    """
    p = _panel_probe(tmp_path)
    _, bericht = _grundlauf(wr, fa, ort, sfake, p)
    rc, sf = starter(ort, sfake, fa(p.root, urteile=_panel_urteil()), p, [{"body": bericht}])
    assert rc == 0 and marken(sf) == []
    neu, bekannt = _abschnitte(sf.prompt)
    assert neu.strip() == "keine" and PANEL + "|überholt|" in bekannt
    assert " · melden 0 · " in kommentare_von(sf)[0].split("\n")[0]
    melden = lauf_json(wr, fa, p, aussen=fa(p.root, urteile=_panel_urteil()))[0]["melden"]
    _, faelle = ws.letzter_bericht(sf, "regeln")
    neue = ws.neue_faelle(melden, faelle)
    assert neue == [] and len(melden) - len(neue) == 1               # bekannte_zahl


def test_beispiel_14_a2_neue_kennung_neuer_text_gewechseltes_urteil_sind_neu(wr, fa, ort, sfake, tmp_path):
    r"""14. **Dämpfung: nur Neues oder Geändertes.** **Gegeben** der letzte Bericht trägt das Merkmal `<!-- worker-faelle: regeln [[0,"vorschlag","<Kennung>|überholt|<Text8>|<Beleg8>"], …] -->`; **wenn** das Skript denselben Fall erneut liefert und der Starter die neuen Fälle bestimmt (`neue_faelle`, `worker_start.py:285-288`), **dann** gilt: **(a) Daten-Teil.** (a1) Kennung, Text-Hash, Urteil und Beleg-/Schritt-Hash gleich: der Fall steht nicht in `neue`, die Kopfzeile nennt „melden n“ ohne ihn, die Marke wird dafür nicht gesetzt, und er zählt in `bekannte_zahl` (`worker_start.py:553`). (a2) Neue Kennung, geänderter Regeltext (anderer Text-Hash) oder gewechseltes Urteil (z. B. von „überholt“ zu „umformulieren“): der Fall steht in `neue` und im Prompt-Abschnitt „Neu zu melden“. (a3) Regeltext und Urteil gleich, aber ein anderes geprüftes Belegzitat oder ein geänderter Umsetzungsschritt (anderer Beleg-/Schritt-Hash): **geändert, neu**, ebenfalls in `neue`. (a4) Dieselben Belegzitate in anderer Reihenfolge oder mit anderem Leerraum: derselbe Hash, nicht neu. (a5) Ein Vorschlag aus dem letzten Bericht kommt im neuen Skript-Lauf nicht mehr vor (Regel repariert): er fehlt in `melden`, steht weder in `neue` noch in `bekannte_zahl` und wird nicht erneut gemeldet; der Starter gibt die Fälle des letzten Berichts weiter als JSON-Liste in den Prompt-Abschnitt „Schon im letzten Bericht gemeldet (nicht erneut berichten)“ (`worker_start.py:383-384`, `:546`, `:556-557`), dort steht er also noch; im nächsten Bericht fehlt er im Merkmal, weil das Merkmal aus dem aktuellen `melden` geschrieben wird. Messgröße: „melden n“ in der Kopfzeile des Starters je Lauf (`kopfzeile` `worker_start.py:309`; das Skript führt keinen eigenen Zähler für „neu“); sie soll über die Läufe sinken (Hans' Ziel). **Prüfung (a):** Test (Skript und Starter-Naht über `ws.starten(..., aussen=Fake(...))`, Modell-Aufruf eingespritzt und den Prompt aufzeichnend). **(b) Bericht-Teil:** der Berichtstext nennt Unverändertes als Zahl „bleibt offen: n“ und die neuen oder geänderten Vorschläge im Wortlaut; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil (a2).
    """
    p = _panel_probe(tmp_path)
    _, bericht = _grundlauf(wr, fa, ort, sfake, p)
    alt = [{"body": bericht}]
    rc, sf = starter(ort, sfake, fa(p.root, urteile=_panel_urteil(urteil="umformulieren")), p, alt)
    assert rc == 0 and len(marken(sf)) == 1
    assert PANEL + "|umformulieren|" in _abschnitte(sf.prompt)[0]
    p.regel(PANEL, "panel", PANEL_TEXT + "Eine neue Zeile.\n")
    p.commit("text geaendert", datum="2026-09-01")
    rc, sf = starter(ort, sfake, fa(p.root, urteile=_panel_urteil()), p, alt)
    assert rc == 0 and len(marken(sf)) == 1 and PANEL + "|überholt|" in _abschnitte(sf.prompt)[0]
    p.regel(PANEL, "panel", PANEL_TEXT)
    p.regel("regeln/lage/zweit.md", "zweit", PANEL_TEXT)
    p.commit("zweite regel", datum="2026-09-02")
    urteile = dict(_panel_urteil(), **{"regeln/lage/zweit.md": _panel_urteil()[PANEL]})
    rc, sf = starter(ort, sfake, fa(p.root, urteile=urteile), p, alt)
    neu, bekannt = _abschnitte(sf.prompt)
    assert rc == 0 and len(marken(sf)) == 1
    assert "regeln/lage/zweit.md|" in neu and PANEL not in neu and PANEL in bekannt


def test_beispiel_14_a3_anderes_belegzitat_oder_anderer_schritt_ist_geaendert_neu(wr, fa, ort, sfake, tmp_path):
    r"""14. **Dämpfung: nur Neues oder Geändertes.** **Gegeben** der letzte Bericht trägt das Merkmal `<!-- worker-faelle: regeln [[0,"vorschlag","<Kennung>|überholt|<Text8>|<Beleg8>"], …] -->`; **wenn** das Skript denselben Fall erneut liefert und der Starter die neuen Fälle bestimmt (`neue_faelle`, `worker_start.py:285-288`), **dann** gilt: **(a) Daten-Teil.** (a1) Kennung, Text-Hash, Urteil und Beleg-/Schritt-Hash gleich: der Fall steht nicht in `neue`, die Kopfzeile nennt „melden n“ ohne ihn, die Marke wird dafür nicht gesetzt, und er zählt in `bekannte_zahl` (`worker_start.py:553`). (a2) Neue Kennung, geänderter Regeltext (anderer Text-Hash) oder gewechseltes Urteil (z. B. von „überholt“ zu „umformulieren“): der Fall steht in `neue` und im Prompt-Abschnitt „Neu zu melden“. (a3) Regeltext und Urteil gleich, aber ein anderes geprüftes Belegzitat oder ein geänderter Umsetzungsschritt (anderer Beleg-/Schritt-Hash): **geändert, neu**, ebenfalls in `neue`. (a4) Dieselben Belegzitate in anderer Reihenfolge oder mit anderem Leerraum: derselbe Hash, nicht neu. (a5) Ein Vorschlag aus dem letzten Bericht kommt im neuen Skript-Lauf nicht mehr vor (Regel repariert): er fehlt in `melden`, steht weder in `neue` noch in `bekannte_zahl` und wird nicht erneut gemeldet; der Starter gibt die Fälle des letzten Berichts weiter als JSON-Liste in den Prompt-Abschnitt „Schon im letzten Bericht gemeldet (nicht erneut berichten)“ (`worker_start.py:383-384`, `:546`, `:556-557`), dort steht er also noch; im nächsten Bericht fehlt er im Merkmal, weil das Merkmal aus dem aktuellen `melden` geschrieben wird. Messgröße: „melden n“ in der Kopfzeile des Starters je Lauf (`kopfzeile` `worker_start.py:309`; das Skript führt keinen eigenen Zähler für „neu“); sie soll über die Läufe sinken (Hans' Ziel). **Prüfung (a):** Test (Skript und Starter-Naht über `ws.starten(..., aussen=Fake(...))`, Modell-Aufruf eingespritzt und den Prompt aufzeichnend). **(b) Bericht-Teil:** der Berichtstext nennt Unverändertes als Zahl „bleibt offen: n“ und die neuen oder geänderten Vorschläge im Wortlaut; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil (a3).
    """
    p = _panel_probe(tmp_path)
    _, bericht = _grundlauf(wr, fa, ort, sfake, p)
    for abweichung in ({"beleg": [Q1, Q3]}, {"schritt": "stattdessen als Programm abbilden"}):
        rc, sf = starter(ort, sfake, fa(p.root, urteile=_panel_urteil(**abweichung)), p, [{"body": bericht}])
        assert rc == 0 and len(marken(sf)) == 1, abweichung
        assert PANEL + "|überholt|" in _abschnitte(sf.prompt)[0], abweichung


def test_beispiel_14_a4_andere_reihenfolge_oder_leerraum_der_zitate_ist_derselbe_hash(wr, fa, ort, sfake, tmp_path):
    r"""14. **Dämpfung: nur Neues oder Geändertes.** **Gegeben** der letzte Bericht trägt das Merkmal `<!-- worker-faelle: regeln [[0,"vorschlag","<Kennung>|überholt|<Text8>|<Beleg8>"], …] -->`; **wenn** das Skript denselben Fall erneut liefert und der Starter die neuen Fälle bestimmt (`neue_faelle`, `worker_start.py:285-288`), **dann** gilt: **(a) Daten-Teil.** (a1) Kennung, Text-Hash, Urteil und Beleg-/Schritt-Hash gleich: der Fall steht nicht in `neue`, die Kopfzeile nennt „melden n“ ohne ihn, die Marke wird dafür nicht gesetzt, und er zählt in `bekannte_zahl` (`worker_start.py:553`). (a2) Neue Kennung, geänderter Regeltext (anderer Text-Hash) oder gewechseltes Urteil (z. B. von „überholt“ zu „umformulieren“): der Fall steht in `neue` und im Prompt-Abschnitt „Neu zu melden“. (a3) Regeltext und Urteil gleich, aber ein anderes geprüftes Belegzitat oder ein geänderter Umsetzungsschritt (anderer Beleg-/Schritt-Hash): **geändert, neu**, ebenfalls in `neue`. (a4) Dieselben Belegzitate in anderer Reihenfolge oder mit anderem Leerraum: derselbe Hash, nicht neu. (a5) Ein Vorschlag aus dem letzten Bericht kommt im neuen Skript-Lauf nicht mehr vor (Regel repariert): er fehlt in `melden`, steht weder in `neue` noch in `bekannte_zahl` und wird nicht erneut gemeldet; der Starter gibt die Fälle des letzten Berichts weiter als JSON-Liste in den Prompt-Abschnitt „Schon im letzten Bericht gemeldet (nicht erneut berichten)“ (`worker_start.py:383-384`, `:546`, `:556-557`), dort steht er also noch; im nächsten Bericht fehlt er im Merkmal, weil das Merkmal aus dem aktuellen `melden` geschrieben wird. Messgröße: „melden n“ in der Kopfzeile des Starters je Lauf (`kopfzeile` `worker_start.py:309`; das Skript führt keinen eigenen Zähler für „neu“); sie soll über die Läufe sinken (Hans' Ziel). **Prüfung (a):** Test (Skript und Starter-Naht über `ws.starten(..., aussen=Fake(...))`, Modell-Aufruf eingespritzt und den Prompt aufzeichnend). **(b) Bericht-Teil:** der Berichtstext nennt Unverändertes als Zahl „bleibt offen: n“ und die neuen oder geänderten Vorschläge im Wortlaut; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil (a4).
    """
    p = _panel_probe(tmp_path)
    _, bericht = _grundlauf(wr, fa, ort, sfake, p)
    merkmal = re.search(r"<!-- worker-faelle: regeln .*? -->", bericht, re.S).group(0)
    for beleg in ([Q2, Q1], ["\n%s\n" % Q2, Q1], [Q1, "%s\n" % Q2]):
        rc, sf = starter(ort, sfake, fa(p.root, urteile=_panel_urteil(beleg=beleg)), p, [{"body": bericht}])
        assert rc == 0 and marken(sf) == [], beleg
        assert _abschnitte(sf.prompt)[0].strip() == "keine", beleg
        # positiv: derselbe Fall bleibt als bekannter Fall erhalten (gleicher Schluessel, gleiches Merkmal)
        assert re.search(r"<!-- worker-faelle: regeln .*? -->", kommentare_von(sf)[0], re.S).group(0) == merkmal, beleg
        melden = lauf_json(wr, fa, p, aussen=fa(p.root, urteile=_panel_urteil(beleg=beleg)))[0]["melden"]
        _, faelle = ws.letzter_bericht(sf, "regeln")
        assert len(melden) == 1 and ws.neue_faelle(melden, faelle) == [], beleg      # bekannte_zahl == 1


def test_beispiel_14_a5_repariert_fehlt_in_melden_steht_aber_noch_im_prompt_der_bekannten(wr, fa, ort, sfake, tmp_path):
    r"""14. **Dämpfung: nur Neues oder Geändertes.** **Gegeben** der letzte Bericht trägt das Merkmal `<!-- worker-faelle: regeln [[0,"vorschlag","<Kennung>|überholt|<Text8>|<Beleg8>"], …] -->`; **wenn** das Skript denselben Fall erneut liefert und der Starter die neuen Fälle bestimmt (`neue_faelle`, `worker_start.py:285-288`), **dann** gilt: **(a) Daten-Teil.** (a1) Kennung, Text-Hash, Urteil und Beleg-/Schritt-Hash gleich: der Fall steht nicht in `neue`, die Kopfzeile nennt „melden n“ ohne ihn, die Marke wird dafür nicht gesetzt, und er zählt in `bekannte_zahl` (`worker_start.py:553`). (a2) Neue Kennung, geänderter Regeltext (anderer Text-Hash) oder gewechseltes Urteil (z. B. von „überholt“ zu „umformulieren“): der Fall steht in `neue` und im Prompt-Abschnitt „Neu zu melden“. (a3) Regeltext und Urteil gleich, aber ein anderes geprüftes Belegzitat oder ein geänderter Umsetzungsschritt (anderer Beleg-/Schritt-Hash): **geändert, neu**, ebenfalls in `neue`. (a4) Dieselben Belegzitate in anderer Reihenfolge oder mit anderem Leerraum: derselbe Hash, nicht neu. (a5) Ein Vorschlag aus dem letzten Bericht kommt im neuen Skript-Lauf nicht mehr vor (Regel repariert): er fehlt in `melden`, steht weder in `neue` noch in `bekannte_zahl` und wird nicht erneut gemeldet; der Starter gibt die Fälle des letzten Berichts weiter als JSON-Liste in den Prompt-Abschnitt „Schon im letzten Bericht gemeldet (nicht erneut berichten)“ (`worker_start.py:383-384`, `:546`, `:556-557`), dort steht er also noch; im nächsten Bericht fehlt er im Merkmal, weil das Merkmal aus dem aktuellen `melden` geschrieben wird. Messgröße: „melden n“ in der Kopfzeile des Starters je Lauf (`kopfzeile` `worker_start.py:309`; das Skript führt keinen eigenen Zähler für „neu“); sie soll über die Läufe sinken (Hans' Ziel). **Prüfung (a):** Test (Skript und Starter-Naht über `ws.starten(..., aussen=Fake(...))`, Modell-Aufruf eingespritzt und den Prompt aufzeichnend). **(b) Bericht-Teil:** der Berichtstext nennt Unverändertes als Zahl „bleibt offen: n“ und die neuen oder geänderten Vorschläge im Wortlaut; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil (a5).
    """
    p = _panel_probe(tmp_path)
    _, bericht = _grundlauf(wr, fa, ort, sfake, p)
    schluessel = json.loads(re.search(r"worker-faelle: regeln (\[.*?\]) -->", bericht, re.S).group(1))[0]
    assert schluessel[:2] == [0, "vorschlag"] and schluessel[2].startswith(PANEL + "|")
    rc, sf = starter(ort, sfake, fa(p.root), p, [{"body": bericht}])      # Modell urteilt jetzt: behalten
    assert rc == 0 and marken(sf) == []
    melden = lauf_json(wr, fa, p)[0]["melden"]
    _, faelle = ws.letzter_bericht(sf, "regeln")
    neue = ws.neue_faelle(melden, faelle)
    assert melden == [] and neue == [] and len(melden) - len(neue) == 0     # weder in neue noch in bekannte_zahl
    neu, bekannt = _abschnitte(sf.prompt)
    assert neu.strip() == "keine"
    # typneutral: faelle_merkmal schreibt nr als int (worker_start.py:360), letzter_bericht liest alles als str
    # zurueck (:252), der Prompt traegt daher [["0", ...]] (:384).
    norm = [[str(x) for x in e] for e in json.loads(bekannt)]
    assert [str(x) for x in schluessel] in norm                           # noch als JSON im Prompt der Bekannten
    text = kommentare_von(sf)[0]
    assert " · melden 0 · " in text.split("\n")[0]
    assert "worker-faelle: regeln []" in text                               # das neue Merkmal kommt aus dem aktuellen `melden`


def test_beispiel_10_zahl_der_fehlgeschlagenen_buendel_steht_im_starter_prompt(wr, fa, ort, sfake, tmp_path):
    r"""10. **Bündel-Fehler wird laut, der Lauf geht weiter.** **Gegeben** (im Test mit `--buendel-grenze 1`, je Einheit ein Bündel) von 24 Bündeln liefert eines `run_status` ungleich `ok` (oder eine Antwort, die kein gültiges Urteils-JSON ist); **wenn** das Skript die Bündel abarbeitet, **dann** steht in `warnungen` „Bündel 7 von 24 fehlgeschlagen“ mit Grund, die Einheiten dieses Bündels stehen in `uebersprungen` mit `grund: "buendel-fehlgeschlagen"`, `zaehlung.buendel_fehlgeschlagen` ist 1 (die Zahl steht damit in der Skript-JSON und im Starter-Prompt); kein stiller Ersatz, kein Wiederholen. Schlägt **jedes** Bündel fehl, endet das Skript mit Exit 1 und `ABBRUCH: …` (Fehlerkommentar und Marke durch den Starter). **Prüfung (a):** Test (Skript, Modell-Aufruf eingespritzt). **Bericht-Teil:** der Berichtstext nennt die Zahl der fehlgeschlagenen Bündel; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil (a), Starter-Naht: "(die Zahl steht damit in der Skript-JSON und im Starter-Prompt)".
    """
    p = _24_regeln(tmp_path)
    rc, sf = starter(ort, sfake, fa(p.root, antwort=_scheitert_bei(7, "status")), p,
                     extra_argv=["--buendel-grenze", "1"])
    assert rc == 0
    assert '"buendel_fehlgeschlagen": 1' in sf.prompt
    assert "Bündel 7 von 24 fehlgeschlagen" in sf.prompt


def test_beispiel_13_zahl_der_verworfenen_zitate_steht_im_starter_prompt(wr, fa, ort, sfake, tmp_path):
    r"""13. **Zitat-Prüfung.** **Gegeben** die eingespritzte Modell-Antwort enthält zu einer Einheit das Urteil „überholt“ mit `beleg: ["Kopf sagt GEPARKT seit 2026-07-29", "Skript wurde am 1. Mai gelöscht"]`, und nur das erste Zitat steht im Paket; **wenn** das Skript die Antwort liest, **dann** wird der Vorschlag **verworfen** (er steht nicht in `melden`), `zaehlung.zitate_verworfen` ist 1 (die Zahl steht damit in der Skript-JSON und im Starter-Prompt); stehen beide Zitate im Paket, bleibt der Vorschlag. Die Prüfung prüft Zitate, nicht Prosa (Grenze laut Memo). **Prüfung (a):** Test (Skript, Modell-Aufruf eingespritzt). **Bericht-Teil:** der Berichtstext nennt die Zahl der verworfenen Zitate; das ist Modell-Ausgabe. **Prüfung (b):** Hand nach Bau (E5).

    Teil (a), Starter-Naht: "(die Zahl steht damit in der Skript-JSON und im Starter-Prompt)".
    """
    p = Probe(tmp_path / "probe")
    p.regel(PANEL, "panel", "Regel zum Panel.\n%s\nSchluss.\n" % Q1)
    p.fertig()
    rc, sf = starter(ort, sfake, fa(p.root, urteile=_panel_urteil()), p)
    assert rc == 0 and marken(sf) == []
    assert '"zitate_verworfen": 1' in sf.prompt


# =========================================================================== #
# Beispiel 15 - Umbau-Spur: Regel nennt ein entferntes oder umbenanntes Skript
# =========================================================================== #
def _umbau_probe(tmp_path, aktion, datum=IM_FENSTER):
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a_filler.md", "a_filler", "Nichts Besonderes.\n")
    p.regel("regeln/lage/b_filler.md", "b_filler", "Nichts Besonderes.\n")
    p.regel("regeln/lage/z_nennt_alt.md", "z_nennt_alt", "Die Regel nutzt `scripts/alt.py` fuer den Lauf.\n")
    p.schreibe("scripts/alt.py", "".join("zeile %d = %d\n" % (i, i) for i in range(30)))
    p.fertig()
    if aktion == "umbenennen":
        p.mv("scripts/alt.py", "scripts/neu.py")
        p.git("commit", "-q", "-m", "Ticket #7: alt.py heisst jetzt neu.py", datum=datum)
    else:
        p.rm("scripts/alt.py")
        p.git("commit", "-q", "-m", "Ticket #7: alt.py entfernt", datum=datum)
    return p


def test_beispiel_15_umbenanntes_skript_steht_in_den_ersten_buendeln(wr, fa, tmp_path):
    r"""15. **Umbau-Spur: Regel nennt ein entferntes oder umbenanntes Skript.** **Gegeben** eine Regel nennt `scripts/alt.py`; in den letzten 8 Tagen wurde `scripts/alt.py` per `git mv` zu `scripts/neu.py` umbenannt (oder gelöscht); **wenn** das Skript das Paket baut, **dann** steht die Einheit in den **ersten** Bündeln, trägt `umbau: {traeger_geaendert: [{pfad: "scripts/alt.py", art: "umbenannt", nach: "scripts/neu.py", datum, betreff}], …}` und zusätzlich die Nennung als tote Nennung: bei **Umbenennung** mit `jetzt_unter: "scripts/neu.py"`, bei **Löschung** mit `geloescht_am` (Datum und Commit), und der `melden`-Eintrag des Vorschlags trägt `umbau: true` mit `umbau_gruende` (**Daten-Teil**). **Prüfung (a):** Test (Skript, Modell-Aufruf eingespritzt). **Bericht-Teil:** der Berichtstext führt den Vorschlag unter der Rubrik „Nach den Umbauten der Woche“ (zuerst); das ist Modell-Ausgabe nach dem Auftrag `regeln.md`. **Prüfung (b):** Hand nach Bau (E5)."""
    p = _umbau_probe(tmp_path, "umbenennen")
    kennung = "regeln/lage/z_nennt_alt.md"
    aussen = fa(p.root, urteile={kennung: {"urteil": "umformulieren", "beleg": ["`scripts/alt.py`"],
                                           "schritt": "Verweis auf scripts/neu.py umbiegen"}})
    out, _ = einheiten_json(wr, fa, p, "--buendel-grenze", "1", aussen=aussen)
    assert out["buendel"][0]["kennungen"] == [kennung]              # alphabetisch laege sie zuletzt
    e = paket(out, kennung)
    geaendert = e["umbau"]["traeger_geaendert"]
    assert len(geaendert) == 1
    soll = {"pfad": "scripts/alt.py", "art": "umbenannt", "nach": "scripts/neu.py", "datum": IM_FENSTER}
    assert all(geaendert[0][k] == v for k, v in soll.items())
    assert "neu.py" in geaendert[0]["betreff"]
    tot = {t["pfad"]: t for t in e["tote_nennungen"]}
    assert tot["scripts/alt.py"]["jetzt_unter"] == "scripts/neu.py"
    assert "traeger_geaendert" in e["umbau_gruende"] and out["zaehlung"]["umbau_einheiten"] == 1


def test_beispiel_15_geloeschtes_skript_traegt_die_tote_nennung_mit_geloescht_am(wr, fa, tmp_path):
    r"""15. **Umbau-Spur: Regel nennt ein entferntes oder umbenanntes Skript.** **Gegeben** eine Regel nennt `scripts/alt.py`; in den letzten 8 Tagen wurde `scripts/alt.py` per `git mv` zu `scripts/neu.py` umbenannt (oder gelöscht); **wenn** das Skript das Paket baut, **dann** steht die Einheit in den **ersten** Bündeln, trägt `umbau: {traeger_geaendert: [{pfad: "scripts/alt.py", art: "umbenannt", nach: "scripts/neu.py", datum, betreff}], …}` und zusätzlich die Nennung als tote Nennung: bei **Umbenennung** mit `jetzt_unter: "scripts/neu.py"`, bei **Löschung** mit `geloescht_am` (Datum und Commit), und der `melden`-Eintrag des Vorschlags trägt `umbau: true` mit `umbau_gruende` (**Daten-Teil**). **Prüfung (a):** Test (Skript, Modell-Aufruf eingespritzt). **Bericht-Teil:** der Berichtstext führt den Vorschlag unter der Rubrik „Nach den Umbauten der Woche“ (zuerst); das ist Modell-Ausgabe nach dem Auftrag `regeln.md`. **Prüfung (b):** Hand nach Bau (E5).

    Teil: "(oder geloescht)" - die tote Nennung traegt `geloescht_am`; der Vorschlag traegt `umbau: true`.
    """
    p = _umbau_probe(tmp_path, "loeschen")
    sha = p.sha()
    kennung = "regeln/lage/z_nennt_alt.md"
    aussen = fa(p.root, urteile={kennung: {"urteil": "überholt", "beleg": ["`scripts/alt.py`"],
                                           "schritt": "Verweis entfernen"}})
    out, _ = einheiten_json(wr, fa, p, "--buendel-grenze", "1", aussen=aussen)
    assert out["buendel"][0]["kennungen"] == [kennung]
    e = paket(out, kennung)
    assert e["umbau"]["traeger_geaendert"][0]["art"] == "geloescht"
    g = {t["pfad"]: t for t in e["tote_nennungen"]}["scripts/alt.py"]["geloescht_am"]
    assert g["datum"] == IM_FENSTER and sha.startswith(g["commit"])
    voll, _ = lauf_json(wr, fa, p, "--buendel-grenze", "1", aussen=aussen)
    m = [x for x in voll["melden"] if x["regel"] == kennung]
    assert len(m) == 1 and m[0]["umbau"] is True and "traeger_geaendert" in m[0]["umbau_gruende"]


def test_beispiel_15_aenderung_vor_dem_fenster_ist_keine_umbau_spur(wr, fa, tmp_path):
    r"""15. **Umbau-Spur: Regel nennt ein entferntes oder umbenanntes Skript.** **Gegeben** eine Regel nennt `scripts/alt.py`; in den letzten 8 Tagen wurde `scripts/alt.py` per `git mv` zu `scripts/neu.py` umbenannt (oder gelöscht); **wenn** das Skript das Paket baut, **dann** steht die Einheit in den **ersten** Bündeln, trägt `umbau: {traeger_geaendert: [{pfad: "scripts/alt.py", art: "umbenannt", nach: "scripts/neu.py", datum, betreff}], …}` und zusätzlich die Nennung als tote Nennung: bei **Umbenennung** mit `jetzt_unter: "scripts/neu.py"`, bei **Löschung** mit `geloescht_am` (Datum und Commit), und der `melden`-Eintrag des Vorschlags trägt `umbau: true` mit `umbau_gruende` (**Daten-Teil**). **Prüfung (a):** Test (Skript, Modell-Aufruf eingespritzt). **Bericht-Teil:** der Berichtstext führt den Vorschlag unter der Rubrik „Nach den Umbauten der Woche“ (zuerst); das ist Modell-Ausgabe nach dem Auftrag `regeln.md`. **Prüfung (b):** Hand nach Bau (E5).

    Teil: Negativkontrolle - "in den letzten 8 Tagen": ein Umbau vor 13 Tagen zaehlt nicht.
    """
    p = _umbau_probe(tmp_path, "umbenennen", datum="2026-11-05")
    out, _ = einheiten_json(wr, fa, p)
    e = paket(out, "regeln/lage/z_nennt_alt.md")
    assert e["umbau_gruende"] == [] and out["zaehlung"]["umbau_einheiten"] == 0
    assert [t["pfad"] for t in e["tote_nennungen"]] == ["scripts/alt.py"]     # tot bleibt sie trotzdem


# =========================================================================== #
# Beispiel 16 - Umbau-Spur: Regel geändert, Verweiser nicht
# =========================================================================== #
def _nachbar_probe(tmp_path, aenderung):
    p = Probe(tmp_path / "r")
    for n in ("a_filler", "b_filler"):
        p.regel("regeln/lage/%s.md" % n, n, "Nichts Besonderes.\n")
    basis = "".join("Zeile %d der Regel A.\n" % i for i in range(30)) + "Regel gilt NUR werktags.\n"
    p.regel("regeln/lage/x_a.md", "x_a", basis)
    p.regel("regeln/lage/y_b.md", "y_b", "Siehe [A](x_a.md) und `regeln/lage/x_a.md`.\n")
    p.fertig()
    p.regel("regeln/lage/x_a.md", "x_a", aenderung(basis))
    p.commit("Ticket #8: Regel A gilt jetzt auch am Wochenende", datum=IM_FENSTER)
    return p


def test_beispiel_16_geaenderte_regel_und_unveraenderter_verweiser_in_den_ersten_buendeln(wr, fa, tmp_path):
    r"""16. **Umbau-Spur: Regel geändert, Verweiser nicht.** **Gegeben** eine Regel A wurde in den letzten 8 Tagen inhaltlich geändert (`git log -p`, nicht nur umgezogen); Regel B nennt A, B blieb unverändert; **wenn** das Skript die Pakete baut, **dann** trägt das Paket von A `umbau.selbst_geaendert` mit Diff-Auszug (höchstens 4 KB, sichtbar gekürzt) und das Paket von B `umbau.nachbar_geaendert: [{kennung: A, datum, betreff}]`; beide stehen in den ersten Bündeln. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt)."""
    p = _nachbar_probe(tmp_path, lambda t: t.replace("Regel gilt NUR werktags.", "Regel gilt auch am Wochenende."))
    out, _ = einheiten_json(wr, fa, p, "--buendel-grenze", "1")
    assert set(flach(out)[:2]) == {"regeln/lage/x_a.md", "regeln/lage/y_b.md"}
    a = paket(out, "regeln/lage/x_a.md")["umbau"]["selbst_geaendert"]
    assert a["datum"] == IM_FENSTER and "Wochenende" in a["betreff"]
    assert "+Regel gilt auch am Wochenende." in a["diff_auszug"] and len(a["diff_auszug"].encode("utf-8")) <= 4096
    b = paket(out, "regeln/lage/y_b.md")
    nachbar = b["umbau"]["nachbar_geaendert"]
    assert len(nachbar) == 1 and nachbar[0]["kennung"] == "regeln/lage/x_a.md" and nachbar[0]["datum"] == IM_FENSTER
    assert "Wochenende" in nachbar[0]["betreff"]
    assert not b["umbau"].get("selbst_geaendert")                         # B blieb unveraendert
    assert paket(out, "regeln/lage/a_filler.md")["umbau_gruende"] == []
    assert out["zaehlung"]["umbau_einheiten"] == 2


def test_beispiel_16_diff_auszug_ist_hoechstens_4_kb_und_sichtbar_gekuerzt(wr, fa, tmp_path):
    r"""16. **Umbau-Spur: Regel geändert, Verweiser nicht.** **Gegeben** eine Regel A wurde in den letzten 8 Tagen inhaltlich geändert (`git log -p`, nicht nur umgezogen); Regel B nennt A, B blieb unverändert; **wenn** das Skript die Pakete baut, **dann** trägt das Paket von A `umbau.selbst_geaendert` mit Diff-Auszug (höchstens 4 KB, sichtbar gekürzt) und das Paket von B `umbau.nachbar_geaendert: [{kennung: A, datum, betreff}]`; beide stehen in den ersten Bündeln. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil: "Diff-Auszug (hoechstens 4 KB, sichtbar gekuerzt)".
    """
    p = _nachbar_probe(tmp_path, lambda t: t + fuell(10000, "neu"))
    out, _ = einheiten_json(wr, fa, p)
    e = paket(out, "regeln/lage/x_a.md")
    assert len(e["umbau"]["selbst_geaendert"]["diff_auszug"].encode("utf-8")) <= 4096
    assert e["paket_gekuerzt"]["diff_auszug"] > 0
    assert out["zaehlung"]["pakete_gekuerzt"] >= 1


# =========================================================================== #
# Beispiel 17 - Umbau-Spur: neue Regel doppelt eine alte
# =========================================================================== #
def frage_e_abschnitt(prompt):
    """Frage (e) aus dem Bündel-Auftrag: ab der Zeile, die mit `(e)` beginnt, bis vor die erste Leerzeile,
    eine Zeile `(f)…` oder eine `#`-Zeile (Vertrag, siehe Kopf-Docstring). Nur der Teil VOR dem Pakete-Block."""
    zeilen = prompt.split("```json")[0].split("\n")
    start = next((i for i, z in enumerate(zeilen) if re.match(r"^\W*\(e\)", z)), None)
    if start is None:
        return None
    ende = len(zeilen)
    for i in range(start + 1, len(zeilen)):
        if not zeilen[i].strip() or re.match(r"^\W*\(f\)", zeilen[i]) or zeilen[i].startswith("#"):
            ende = i
            break
    return "\n".join(zeilen[start:ende])


def nennt_aehnlichkeitsfall(abschnitt):
    a = (abschnitt or "").lower()
    return "neue regel" in a and ("doppelt" in a or "ähnlich" in a)


def test_beispiel_17_hilfe_schneidet_frage_e_aus_und_sieht_spaetere_abschnitte_nicht():
    r"""17. **Umbau-Spur: neue Regel doppelt eine alte.** **Gegeben** in den letzten 8 Tagen kam die Datei `regeln/lage/neu.md` dazu (Status `A`); in derselben Lage gibt es `regeln/lage/alt.md`, und beide nennen mindestens zwei gleiche Dateipfade; **wenn** das Skript das Paket baut, **dann** trägt das Paket von `neu.md` `umbau.neu: true` und `aehnlich: [{kennung: "regeln/lage/alt.md", gemeinsame_pfade: [...]}]`; der **Bündel-Auftrag** (Prompt an das Modell) nennt in Frage (e) den Ähnlichkeitsfall „neue Regel doppelt eine alte“ als Prüffall; geprüft über den eingespritzten Modell-Aufruf, der den Prompt aufzeichnet: der Prompt enthält den Frage-(e)-Text mit dem Ähnlichkeitsfall und das Paket von `neu.md` mit `aehnlich`. (Der Grad der Ähnlichkeit ist ⚠ BAUCH; E2-Probe misst Treffer und Fehlalarme.) **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt und den Prompt aufzeichnend).

    Teil: Negativprobe der Hilfsfunktion - steht der Aehnlichkeitsfall NUR in einem spaeteren Abschnitt, muss die
    Pruefung auf Frage (e) rot werden.
    """
    gut = "(d) Erklaert sie?\n\n(e) Noch stimmig? Pruefe: neue Regel doppelt eine alte.\nzweite Zeile.\n\nSpaeter.\n"
    schlecht = "(e) Noch stimmig? Pruefe Traeger.\n\n(f) Sonst: neue Regel doppelt eine alte.\n"
    spaeter = "(e) Noch stimmig?\n\nAnhang: neue Regel doppelt eine alte.\n"
    assert nennt_aehnlichkeitsfall(frage_e_abschnitt(gut))
    assert not nennt_aehnlichkeitsfall(frage_e_abschnitt(schlecht))
    assert not nennt_aehnlichkeitsfall(frage_e_abschnitt(spaeter))
    assert frage_e_abschnitt("(d) nur eine Frage\n") is None


# =========================================================================== #
# Beispiel 18 - Umbau-Spur: Kern geändert, Detail-Doc nicht (beide Richtungen)
# =========================================================================== #
def _kern_probe(tmp_path, halte_extra="", scope_text="Scope-Regeln.\n"):
    p = Probe(tmp_path / "r")
    p.regel("regeln/lage/a_filler.md", "a_filler", "Nichts Besonderes.\n")
    p.schreibe("regeln/lage/scope_control.md", "# Scope\n\n" + scope_text)
    extra = {"Halte-Liste": halte_extra} if halte_extra else {}
    p.schreibe("AGENTS.md", agents_text(extra=extra))
    p.fertig()
    # eine Zeile mitten im Abschnitt `Halte-Liste` aendern (weit weg von der Ueberschrift)
    p.schreibe("AGENTS.md", agents_text(extra=extra, ersetze={"Halte-Liste": {70: "Zeile 0070 halte: GEAENDERT.\n"}}))
    p.commit("Ticket #10: Halte-Liste angepasst", datum=IM_FENSTER)
    return p


def test_beispiel_18_i_kern_nennt_das_unveraenderte_detail_doc(wr, fa, tmp_path):
    r"""18. **Umbau-Spur: Kern geändert, Detail-Doc nicht (beide Richtungen).** (i) **Gegeben** ein Abschnitt von `AGENTS.md` wurde in den letzten 8 Tagen geändert und nennt `regeln/lage/scope_control.md`, das unverändert blieb; **wenn** das Skript die Pakete baut, **dann** trägt das Paket von `regeln/lage/scope_control.md` `umbau.kern_geaendert: [{kennung: "AGENTS.md#…", richtung: "kern_nennt_detail", datum, betreff}]`, und das Paket des Abschnitts trägt den Diff-Auszug. (ii) **Gegeben** `regeln/lage/scope_control.md` nennt den im Fenster geänderten Abschnitt `AGENTS.md#Halte-Liste` (oder `AGENTS.md`), der Abschnitt nennt `scope_control.md` aber nicht; **wenn** das Skript die Pakete baut, **dann** trägt `scope_control.md` `kern_geaendert` mit `richtung: "detail_nennt_kern"`. Beide Fälle stehen in den ersten Bündeln. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil (i): ein Abschnitt von `AGENTS.md` wurde geaendert und nennt `regeln/lage/scope_control.md`.
    """
    p = _kern_probe(tmp_path, halte_extra="Details: `regeln/lage/scope_control.md`\n")
    out, _ = einheiten_json(wr, fa, p, "--buendel-grenze", "1")
    kern = "AGENTS.md#Halte-Liste"
    detail = paket(out, "regeln/lage/scope_control.md")
    eintraege = detail["umbau"]["kern_geaendert"]
    assert len(eintraege) == 1
    assert eintraege[0]["kennung"] == kern and eintraege[0]["richtung"] == "kern_nennt_detail"
    assert eintraege[0]["datum"] == IM_FENSTER and "Halte-Liste" in eintraege[0]["betreff"]
    assert "GEAENDERT" in paket(out, kern)["umbau"]["selbst_geaendert"]["diff_auszug"]
    assert set(flach(out)[:2]) == {kern, "regeln/lage/scope_control.md"}          # beide in den ersten Bündeln
    assert paket(out, "AGENTS.md#Kontext-Füllstand")["umbau_gruende"] == []       # unveraenderter Abschnitt
    assert paket(out, "AGENTS.md#Antwort-Disziplin")["umbau_gruende"] == []


@pytest.mark.parametrize("nennung", ["`AGENTS.md#Halte-Liste`", "`AGENTS.md`"])
def test_beispiel_18_ii_detail_doc_nennt_den_geaenderten_kern_abschnitt(wr, fa, tmp_path, nennung):
    r"""18. **Umbau-Spur: Kern geändert, Detail-Doc nicht (beide Richtungen).** (i) **Gegeben** ein Abschnitt von `AGENTS.md` wurde in den letzten 8 Tagen geändert und nennt `regeln/lage/scope_control.md`, das unverändert blieb; **wenn** das Skript die Pakete baut, **dann** trägt das Paket von `regeln/lage/scope_control.md` `umbau.kern_geaendert: [{kennung: "AGENTS.md#…", richtung: "kern_nennt_detail", datum, betreff}]`, und das Paket des Abschnitts trägt den Diff-Auszug. (ii) **Gegeben** `regeln/lage/scope_control.md` nennt den im Fenster geänderten Abschnitt `AGENTS.md#Halte-Liste` (oder `AGENTS.md`), der Abschnitt nennt `scope_control.md` aber nicht; **wenn** das Skript die Pakete baut, **dann** trägt `scope_control.md` `kern_geaendert` mit `richtung: "detail_nennt_kern"`. Beide Fälle stehen in den ersten Bündeln. **Prüfung:** Test (Skript, Modell-Aufruf eingespritzt).

    Teil (ii): `regeln/lage/scope_control.md` nennt `AGENTS.md#Halte-Liste` (oder `AGENTS.md`), der Abschnitt
    nennt `scope_control.md` aber nicht.
    """
    p = _kern_probe(tmp_path, scope_text="Beachte den Kern: %s.\n" % nennung)
    out, _ = einheiten_json(wr, fa, p, "--buendel-grenze", "1")
    kern = "AGENTS.md#Halte-Liste"
    eintraege = paket(out, "regeln/lage/scope_control.md")["umbau"]["kern_geaendert"]
    assert [(e["kennung"], e["richtung"]) for e in eintraege] == [(kern, "detail_nennt_kern")]
    assert set(flach(out)[:2]) == {kern, "regeln/lage/scope_control.md"}


# =========================================================================== #
# Ausgabe-Vertrag (kein Beispiel; legt Schnittstelle fest, die mehrere Beispiele brauchen)
# =========================================================================== #
def test_ausgabe_im_starter_vertrag_mit_buendel_modell(wr, fa, tmp_path):
    r"""Kein Beispiel des Plans: Ausgabe im Starter-Vertrag (`worker_start.pruefe_ergebnis`), `buendel_modell`
    im JSON, ein Modell-Aufruf je Buendel, die Modellwahl genau einmal je Lauf (Plan, Ablauf Schritt 6).
    """
    p = Probe(tmp_path / "r")
    for i in range(1, 4):
        p.regel("regeln/lage/r%d.md" % i, "r%d" % i, "Regel %d.\n" % i)
    p.fertig()
    aussen = fa(p.root)
    out, aussen = lauf_json(wr, fa, p, "--buendel-grenze", "1", aussen=aussen)
    ws.pruefe_ergebnis(out)
    assert out["routine"] == "regeln" and out["geraeumt"] == [] and out["buendel_modell"] == "%s/%s" % aussen.modell
    assert aussen.waehlen_aufrufe == 1 and len(aussen.modell_aufrufe) == 3
    assert out["zaehlung"]["behalten"] == 3 and out["melden"] == []
