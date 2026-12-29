"""Testlisten-Vergleich fuer den GitHub-Testlauf (Karte E3b.4b; Abmeldung W-TESTGATE-ABMELDUNG-1).

In einfach: Ein Test, der auf dem Stand existiert, von dem der Pull-Request
abzweigt, aber im PR-Kopf fehlt, wird in ks-bau sichtbar gemeldet, ohne den
Antrag anzuhalten — ausser ein Commit des PR meldet ihn mit einer Commit-Zeile ab:

    Test-entfernt: <ID oder Testdatei> | <Grund>

Die Zeile steht im letzten Absatz der Commit-Nachricht (Trailer-Block, z. B.
zusammen mit `Co-Authored-By:`), und zwar in dem Commit, der die Testdatei
aendert. Es laeuft kein Test; verglichen werden nur zwei Test-Listen
(`pytest --collect-only -q`). Eine Abmelde-Datei gibt es nicht mehr (die fruehere
Sammeldatei `testgate_ausserdienst_bis_2026-10.json` liegt im Beleg-Archiv).

Eingaben (der Workflow erzeugt sie):
  --basis-liste / --kopf-liste   Ausgaben von `pytest --collect-only -q` (UTF-8)
                                 auf Abzweigpunkt bzw. PR-Kopf
  --repo, --basis, --kopf        Git-Arbeitsbaum und die zwei Commits (Abzweigpunkt,
                                 PR-Kopf); gelesen werden die Commits `<basis>..<kopf>`

Commit-Zeile (gelesen ueber `git log --format=%(trailers:key=Test-entfernt,valueonly,unfold)`):
  * Trennung: die ID endet am ersten ` | ` — hat die ID einen Parameter-Teil `[...]`,
    am ersten ` | ` nach dessen schliessender `]` (so duerfen `|` und Leerzeichen im
    Parameter stehen). Der Rest ist der Grund (Pflicht, nicht leer).
  * ID-Formen: Node-Form `tests/x.py::test_y[p]`, JUnit-Form `tests.x::test_y[p]`
    (auch mit Klasse) oder ein Testdatei-Pfad `tests/x.py` — der meldet alle
    fehlenden IDs dieser Datei ab. Abgemeldet wird je ID genau, nicht je Funktion.
  * Gueltig nur, wenn der Commit die Testdatei der ID aendert
    (`git diff-tree --no-commit-id --name-only -r --root`). Die Testdatei einer ID:
    laengster Modul-Praefix, der im Abzweigpunkt als `<pfad>.py` existiert.
  * Ungueltige Zeile (Form falsch, kein Grund, Datei nicht ableitbar, Commit aendert
    die Datei nicht, `Test-entfernt:` ausserhalb des Trailer-Blocks) -> Befund, Exit 1.

Regel: fehlend = Basis - Kopf (je Test-ID, JUnit-Form); davon abgezogen werden die
gueltig abgemeldeten IDs. Bleibt etwas uebrig -> Exit 1 mit jeder ID einzeln und den
fertigen Zeilen zum Kopieren. „Abgemeldet und noch vorhanden" ist nur ein Hinweis.

Ausfall: Listen-Datei nicht lesbar (OSError), Git nicht ausfuehrbar, Zeitgrenze,
Git-Fehler oder unlesbares Verschiebungs-Merkmal -> Exit 3; der Vortest-Kleber
warnt und laesst weiterlaufen. Bereits bekannte fehlende IDs werden einzeln
benannt; die Warnung nennt ihre Zahl und dass die Abmeldung nicht geprueft ist.
Ungueltige UTF-8-Bytes aus Collect werden ersetzt, nicht als Ausfall gewertet.
Leere Liste, ungueltige Node-ID oder unerwartete git-log-Satzform
bleiben Eingabe-Fehler (Exit 2, ::warning::); argparse-Aufruf-Fehler bleiben Exit 2.
Exit 0 = nichts ohne Abmeldung verschwunden; ein Fund bleibt Exit 1 mit ::warning::.
In ks-bau macht der weiche pre-commit-Schritt daraus eine Warnung, ohne anzuhalten.
Funde: genau eine Annotation mit Anzahl und ersten Namen; alle Befund- und Abmelde-Zeilen
stehen im Log und, wenn gesetzt, vollstaendig in GITHUB_STEP_SUMMARY (auch Eingabe-Fehler).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_SKRIPTE_DIR = str(Path(__file__).resolve().parent)
if _SKRIPTE_DIR not in sys.path:
    sys.path.insert(0, _SKRIPTE_DIR)
import verschiebung_erkennen as ve  # noqa: E402  (Ticket #4260: Merkmal "verschoben, unveraendert")
from vortest_hook import ausfall_warnung  # noqa: E402

TRAILER_SCHLUESSEL = "Test-entfernt"
TRENNER = " | "
# Grenze je Git-Aufruf: Schutz gegen ein haengendes git (Lock, Netz-Laufwerk) im
# CI-Lauf; ein normaler Aufruf braucht Sekunden. Ueberschritten -> Ausfall, Exit 3.
GIT_ZEITGRENZE_S = 300
# JUnit-Form: Modulpfad aus Bezeichnern, `::`, Name(n); Parameter-Teil woertlich.
_JUNIT_KOPF = re.compile(r"[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)*"
                         r"::[A-Za-z_][A-Za-z_0-9]*(?:::[A-Za-z_][A-Za-z_0-9]*)*")
_ZEILE_IM_TEXT = re.compile(r"^[ \t]*" + TRAILER_SCHLUESSEL + r"[ \t]*:",
                            re.IGNORECASE | re.MULTILINE)


class VergleichsFehler(RuntimeError):
    """Ungueltige Eingabe -> Exit 2; der weiche Haken meldet."""


class VergleichsAusfall(VergleichsFehler):
    """Liste, Git oder Verschiebungs-Merkmal nicht lesbar -> Exit 3."""

    def __init__(self, text: str, *, fehlend=()):
        super().__init__(text)
        self.fehlend = tuple(fehlend)


@dataclass(frozen=True)
class Abmeldung:
    commit: str
    zeile: str
    ziel: str          # JUnit-ID oder Testdatei-Pfad
    ist_datei: bool
    grund: str


def _log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def junit_id(node_id: str) -> str:
    """pytest-Node-ID -> JUnit-Form.

    `tests/test_x.py::TestK::test_y[p]` -> `tests.test_x.TestK::test_y[p]`;
    `tests/test_x.py::test_y` -> `tests.test_x::test_y`. Der Parameter-Teil
    `[...]` bleibt woertlich (darf `::` enthalten). Die Form entspricht
    der JUnit-Kennung der CI (mit Klassen-Teil); daher diese eigene Abbildung."""
    datei, trenner, rest = node_id.partition("::")
    if not trenner or not datei.endswith(".py") or not rest:
        raise VergleichsFehler(f"keine Node-ID-Form (datei.py::name): {node_id!r}")
    klammer = rest.find("[")
    kopf, param = (rest, "") if klammer < 0 else (rest[:klammer], rest[klammer:])
    teile = kopf.split("::")
    if any(not t for t in teile):
        raise VergleichsFehler(f"leerer Namensteil in Node-ID: {node_id!r}")
    modul = datei[:-3].replace("\\", "/").replace("/", ".")
    return ".".join([modul, *teile[:-1]]) + "::" + teile[-1] + param


def lies_liste(pfad: Path) -> dict[str, str]:
    """{JUnit-ID: Node-ID} aus einer `--collect-only -q`-Ausgabe. Gelesen werden
    nur Zeilen ohne fuehrenden Leerraum, deren Teil vor dem ersten `::` auf
    `.py` endet (Zusammenfassungs- und Warnzeilen fallen so heraus)."""
    try:
        text = pfad.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise VergleichsAusfall(f"Testliste unlesbar ({pfad}): {exc}") from exc
    ids: dict[str, str] = {}
    for zeile in text.splitlines():
        zeile = zeile.rstrip("\r")
        if not zeile or zeile[0].isspace():
            continue
        datei, trenner, _rest = zeile.partition("::")
        if trenner and datei.endswith(".py"):
            ids[junit_id(zeile)] = zeile
    if not ids:
        raise VergleichsFehler(f"Testliste leer ({pfad}) — Collect gescheitert?")
    return ids


def _git(repo: Path, *args: str) -> str:
    try:
        out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                             check=False, timeout=GIT_ZEITGRENZE_S)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VergleichsAusfall(f"git {' '.join(args[:2])} nicht ausfuehrbar: {exc}") from exc
    if out.returncode != 0:
        raise VergleichsAusfall(f"git {' '.join(args[:2])} gescheitert: {out.stderr.strip()[:200]}")
    return out.stdout


def testdatei_der_id(junit: str, dateien: set[str]) -> str | None:
    """Laengster Modul-Praefix der ID, der in `dateien` als `<pfad>.py` steht."""
    modul = junit.partition("::")[0].split(".")
    for n in range(len(modul), 0, -1):
        kandidat = "/".join(modul[:n]) + ".py"
        if kandidat in dateien:
            return kandidat
    return None


def zerlege_zeile(wert: str) -> tuple[str, str]:
    """`<ID oder Datei> | <Grund>` -> (ID, Grund). Hat die ID vor dem ersten ` | `
    einen Parameter-Teil `[`, endet sie am ersten `] | `. ValueError bei falscher Form."""
    # Ein Leerzeichen anhaengen: git kuerzt `<ID> | ` (leerer Grund) zu `<ID> |`; so meldet
    # das den fehlenden Grund statt einer falschen Form.
    wert = wert.strip() + " "
    erster = wert.find(TRENNER)
    klammer = wert.find("[")
    if 0 <= klammer and (erster < 0 or klammer < erster):
        ende = wert.find("]" + TRENNER, klammer)
        if ende < 0:
            raise ValueError("kein ` | ` nach der schliessenden `]` der ID")
        tid, grund = wert[:ende + 1], wert[ende + 1 + len(TRENNER):]
    elif erster < 0:
        raise ValueError("kein Trenner ` | ` zwischen ID und Grund")
    else:
        tid, grund = wert[:erster], wert[erster + len(TRENNER):]
    tid, grund = tid.strip(), grund.strip()
    if not tid:
        raise ValueError("ID fehlt")
    if not grund:
        raise ValueError("Grund fehlt (Pflicht, nicht leer)")
    return tid, grund


def ziel_der_id(tid: str) -> tuple[str, bool]:
    """(JUnit-ID oder Datei-Pfad, ist_datei). ValueError bei unbekannter Form."""
    datei, trenner, _rest = tid.partition("::")
    if not trenner:
        pfad = tid.replace("\\", "/")
        if pfad.endswith(".py") and " " not in pfad:
            return pfad, True
        raise ValueError("weder Test-ID (`::`) noch Testdatei (`.py`)")
    if datei.endswith(".py"):
        try:
            return junit_id(tid), False
        except VergleichsFehler as exc:
            raise ValueError(str(exc)) from exc
    kopf = tid.split("[", 1)[0]
    if not _JUNIT_KOPF.fullmatch(kopf):
        raise ValueError("keine Test-ID-Form (Node `datei.py::name` oder JUnit `modul::name`)")
    return tid, False


def lies_commit_zeilen(repo: Path, basis: str, kopf: str) -> tuple[list[tuple[str, str]], list[str]]:
    """([(Commit, Zeilenwert)], Befunde) aus den Commits `<basis>..<kopf>`. Befund:
    `Test-entfernt:` steht im Commit-Text, aber nicht im Trailer-Block (git liest es nicht)."""
    fmt = (f"%H%x00%B%x00%(trailers:key={TRAILER_SCHLUESSEL},valueonly,unfold)%x1e")
    roh = _git(repo, "log", f"--format={fmt}", f"{basis}..{kopf}")
    zeilen: list[tuple[str, str]] = []
    befunde: list[str] = []
    for satz in roh.split("\x1e"):
        satz = satz.strip("\r\n")
        if not satz:
            continue
        teile = satz.split("\x00")
        if len(teile) != 3:
            raise VergleichsFehler(f"git log: unerwartete Satzform ({len(teile)} Teile)")
        commit, text, trailer = teile
        werte = [w for w in (z.strip() for z in trailer.splitlines()) if w]
        if len(_ZEILE_IM_TEXT.findall(text)) > len(werte):
            befunde.append(f"Commit {commit[:12]}: `{TRAILER_SCHLUESSEL}:` ohne Wert oder nicht "
                           "im letzten Absatz (Trailer-Block) — git liest die Zeile so nicht")
        zeilen.extend((commit, w) for w in werte)
    return zeilen, befunde


def gueltige_abmeldungen(repo: Path, basis: str,
                         kopf: str) -> tuple[list[Abmeldung], list[str], list[str]]:
    """(gueltige Abmeldungen, Befunde, Hinweise). Befunde melden (Exit 1). Hinweise sind
    laut, aber nicht blockierend: eine Datei-Zeile, deren Testdatei im Abzweigpunkt fehlt
    (z. B. weil main sie nach der Abmeldung geloescht hat), kann keinen Basis-Test abmelden
    und ist wirkungslos."""
    zeilen, befunde = lies_commit_zeilen(repo, basis, kopf)
    hinweise: list[str] = []
    if not zeilen:
        return [], befunde, hinweise
    dateien = set(_git(repo, "ls-tree", "-r", "--name-only", basis).splitlines())
    geaendert: dict[str, set[str]] = {}
    gueltig: list[Abmeldung] = []
    for commit, wert in zeilen:
        kennung = f"Commit {commit[:12]}, Zeile `{TRAILER_SCHLUESSEL}: {wert}`"
        try:
            tid, grund = zerlege_zeile(wert)
            ziel, ist_datei = ziel_der_id(tid)
        except ValueError as exc:
            befunde.append(f"{kennung}: Form falsch — {exc}")
            continue
        datei = ziel if ist_datei else testdatei_der_id(ziel, dateien)
        if ist_datei and datei not in dateien:
            hinweise.append(f"{kennung}: Testdatei nicht im Abzweigpunkt — Zeile wirkungslos")
            continue
        if datei is None or datei not in dateien:
            befunde.append(f"{kennung}: Testdatei im Abzweigpunkt nicht vorhanden/ableitbar")
            continue
        if commit not in geaendert:
            geaendert[commit] = set(_git(repo, "diff-tree", "--no-commit-id", "--name-only",
                                         "-r", "--root", commit).splitlines())
        if datei not in geaendert[commit]:
            befunde.append(f"{kennung}: Commit aendert Datei nicht ({datei})")
            continue
        gueltig.append(Abmeldung(commit, wert, ziel, ist_datei, grund))
    return gueltig, befunde, hinweise


def _umgezogene(repo: Path, basis: str, kopf: str, basis_ids: dict[str, str],
                kopf_ids: dict[str, str], fehlend: list[str]) -> dict[str, str]:
    """Ticket #4260 (E25): {fehlende JUnit-ID: JUnit-ID im Kopf} fuer Tests, deren Funktion unveraendert umgezogen ist.

    Bedingungen: (1) die Funktion der ID (Parameter-Teil ab dem ersten `[` abgeschnitten) ist ein Umzug oder eine
    Kopie mit gleichem Rumpf und der Ursprung fehlt im Kopf; (2) die gleiche ID mit gleichem Parameter-Teil wird im
    Kopf gesammelt (fehlt ein Parameter, bleibt die ID verschwunden); (3) jede gesammelte Kopf-ID deckt hoechstens
    eine fehlende Basis-ID, am Ort erhaltene IDs sind vorher reserviert. Kein Hash-Lauf, wenn keine `.py` unter
    tests/ im Unterschied der Staende liegt. Ein Git-Fehler ist ein Vergleichsfehler (Exit 3), nie still gruen."""
    if not fehlend:
        return {}
    geaendert = _git(repo, "diff-tree", "-r", "--name-only", "--no-commit-id", "-z", basis, kopf, "--", "tests/")
    if not any(p.endswith(".py") for p in geaendert.split("\0")):
        return {}
    try:
        verschiebung = ve.verschoben_stand(repo, ve.Ref(basis), ve.Ref(kopf), unter="tests/")
    except ve.VerschiebungsFehler as exc:
        raise VergleichsAusfall(f"Verschiebungs-Merkmal nicht lesbar: {exc}") from exc
    reserviert = set(kopf_ids) & set(basis_ids)
    verbraucht: set[str] = set()
    erg: dict[str, str] = {}
    for tid in fehlend:
        node = basis_ids[tid]
        for ziel in verschiebung.basis_zu_kopf.get(ve.funktion_der_id(node), []):
            kandidat = junit_id(ziel + ve.parameter_teil(node))
            if kandidat in kopf_ids and kandidat not in reserviert and kandidat not in verbraucht:
                verbraucht.add(kandidat)
                erg[tid] = kandidat
                break
    return erg


def vergleiche(args: argparse.Namespace) -> int:
    basis_ids = lies_liste(Path(args.basis_liste))
    kopf_ids = lies_liste(Path(args.kopf_liste))
    fehlend = sorted(set(basis_ids) - set(kopf_ids))
    try:
        return _vergleiche_ids(args, basis_ids, kopf_ids, fehlend)
    except VergleichsAusfall as exc:
        if not fehlend:
            raise
        raise VergleichsAusfall(
            f"{exc}; {len(fehlend)} fehlende Test-ID(s); Abmeldung nicht geprueft",
            fehlend=fehlend) from exc


def _vergleiche_ids(args, basis_ids, kopf_ids, fehlend) -> int:
    """Git-Abgleich nach dem Listenlesen; Ausfaelle behalten die bekannten Verluste."""
    repo = Path(args.repo)
    umgezogen = _umgezogene(repo, args.basis, args.kopf, basis_ids, kopf_ids, fehlend)
    print(f"Testlisten-Vergleich: Basis {len(basis_ids)} Tests, Kopf {len(kopf_ids)} Tests, "
          f"neu {len(set(kopf_ids) - set(basis_ids))}, fehlend {len(fehlend)}"
          + (f", davon verschoben {len(umgezogen)}" if umgezogen else ""))
    # Commit-Zeilen immer pruefen (auch ohne fehlende Tests): ungueltige Zeilen melden.
    abmeldungen, befunde, hinweise = gueltige_abmeldungen(repo, args.basis, args.kopf)
    ab_ids = {a.ziel for a in abmeldungen if not a.ist_datei}
    ab_dateien = {a.ziel for a in abmeldungen if a.ist_datei}
    dateien: set[str] = set()
    if ab_dateien and fehlend:
        dateien = set(_git(repo, "ls-tree", "-r", "--name-only", args.basis).splitlines())

    def abgemeldet(tid: str) -> bool:
        return tid in ab_ids or (bool(ab_dateien) and testdatei_der_id(tid, dateien) in ab_dateien)

    for tid in sorted(ab_ids & set(kopf_ids)):
        print(f"Hinweis: {tid} ist abgemeldet, aber im PR-Kopf noch vorhanden")
    for tid in fehlend:
        if abgemeldet(tid):
            print(f"abgemeldet: {tid}")
    for tid in fehlend:
        if tid in umgezogen and not abgemeldet(tid):
            print(f"verschoben: {tid} -> {umgezogen[tid]}")
    ungedeckt = [tid for tid in fehlend if not abgemeldet(tid) and tid not in umgezogen]
    for hinweis in hinweise:
        print(f"Hinweis: {hinweis}")
    meldungen = [*befunde, *(f"Test verschwunden ohne Abmeldung: {tid} ({basis_ids[tid]})"
                             for tid in ungedeckt)]
    if ungedeckt:
        meldungen.append(f"{len(ungedeckt)} Test(s) verschwunden. Gewollt entfernt? Diese Zeilen in den "
                         "letzten Absatz des Commits schreiben, der die Testdatei aendert (Grund ersetzen):")
        meldungen.extend(f"{TRAILER_SCHLUESSEL}: {basis_ids[tid]} | <Grund>" for tid in ungedeckt)
        meldungen.append("Eine ganz geloeschte Testdatei deckt eine Zeile ab: "
                         f"`{TRAILER_SCHLUESSEL}: tests/test_x.py | <Grund>`.")
    if ungedeckt or befunde:
        for meldung in meldungen:
            print(meldung.encode("ascii", "backslashreplace").decode("ascii"))
        # Eine Annotation statt GitHubs hoechstens 10 je Schritt; Details unbeschraenkt.
        # Drei erste Namen als Kurzvorschau, keine Begrenzung fuer Log oder Summary.
        namen = ", ".join(ungedeckt[:3]) if ungedeckt else befunde[0]
        ausfall_warnung(f"Testlisten-Vergleich: {len(ungedeckt) + len(befunde)} Befund(e), "
                        f"{len(ungedeckt)} verschwundene Test-ID(s): {namen}; "
                        "Details in der Job-Zusammenfassung", details=meldungen)
        return 1
    verschoben = len([t for t in fehlend if t in umgezogen and not abgemeldet(t)])
    print("Testlisten-Vergleich gruen: kein Test ohne Abmeldung verschwunden"
          + (f" ({verschoben} verschoben, unveraendert)" if verschoben else ""))
    return 0


def testliste_verdacht(lauf, basis: str, kopf: str) -> tuple[bool, str]:
    """Vorfilter (U5-2, GL-5 E14): ist ein Testlisten-Vergleich `basis..kopf` noetig?

    `lauf(*git_argumente)` liefert `(returncode, stdout, stderr)` und laeuft im Arbeitsbaum des PR.
    Rueckgabe: (True, "") = Vergleich noetig, (False, "") = uebersprungen, (False, Grund) = Git-Fehler
    (Mangel, nie still gruen). Verdacht = Status D/R unter `tests/` oder eine entfernte Zeile `def test_`
    in einer geaenderten Testdatei. Einzige Quelle; `ticket_sitzung._testliste_verdacht` und der
    Vortest-Kleber `scripts/vortest_hook.py` rufen sie."""
    bereich = "%s..%s" % (basis, kopf)
    rc, aus, fehler = lauf("-c", "core.quotePath=false", "diff", "--name-status", "-M", bereich, "--", "tests/")
    if rc != 0:
        return False, "Vorfilter (name-status) nicht lesbar: %s" % (fehler or aus).strip()
    for zeile in aus.splitlines():
        if zeile[:1] in ("D", "R"):
            return True, ""
    rc, aus, fehler = lauf("-c", "core.quotePath=false", "diff", "-U0", "--diff-filter=M", bereich, "--", "tests/")
    if rc != 0:
        return False, "Vorfilter (diff) nicht lesbar: %s" % (fehler or aus).strip()
    if re.search(r"^-\s*(?:async\s+)?def test_", aus, re.MULTILINE):
        return True, ""
    return False, ""


def main(argv: list[str] | None = None, *, ausfall_melden=None) -> int:
    """CLI-Codes; optionaler Melder reicht bekannte Verluste an den Haken weiter."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--basis-liste", required=True)
    p.add_argument("--kopf-liste", required=True)
    p.add_argument("--basis", required=True, help="Abzweigpunkt (merge-base)")
    p.add_argument("--kopf", required=True, help="PR-Kopf")
    p.add_argument("--repo", default=str(ROOT))
    args = p.parse_args(argv)
    try:
        return vergleiche(args)
    except VergleichsAusfall as exc:
        for tid in exc.fehlend:
            _log(f"Fehlende Test-ID (Abmeldung nicht geprueft): {tid}"
                 .encode("ascii", "backslashreplace").decode("ascii"))
        text = f"Testlisten-Vergleich Ausfall: {exc}"
        _log(text.encode("ascii", "backslashreplace").decode("ascii"))
        if exc.fehlend and ausfall_melden is not None:
            ausfall_melden(text)
        return 3
    except VergleichsFehler as exc:
        text = f"Testlisten-Vergleich Eingabe-Fehler: {exc}"
        text = text.encode("ascii", "backslashreplace").decode("ascii")
        _log(text)
        ausfall_warnung(f"Testlisten-Vergleich: 1 Eingabe-Fehler; {text}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
