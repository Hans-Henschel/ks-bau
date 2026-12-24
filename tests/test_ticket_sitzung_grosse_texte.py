"""#5344: Rohbyte-Abdruck und vollstaendige PR-Auslagerung.
Zeitbudget: <60 s gesamt (Router); zwei Git-Landewelten, Rest an der Versandnaht.
Git-Kinder: 15 s wie Produkt-Grenze; kein interaktives stdin (H6).
V5: Lastprobe beim Router; hier die ausdruecklich beauftragten Einzelprozesse.
"""
import hashlib
import re
import subprocess

import pytest
import ticket_sitzung as ts
import absender_vormerkung
import test_schlank_w3_landen as landen
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Abdruck ist nur mit echtem Git pruefbar.",
    zustaendig="#5344",
)

welt = landen.welt


@pytest.fixture
def integritaet_im_main(request):
    # Teure Landewelt nur fuer die zwei echten Lande-Tests (V2).
    if "welt" in request.fixturenames:
        w = request.getfixturevalue("welt")
        assert (w["klon"] / "integrity_check.py").is_file()


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Test",
         "-c", "user.email=test@example.invalid", *args],
        check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=15,
        **verborgen_kwargs())


@pytest.fixture
def rohrepo(tmp_path):
    _git(tmp_path, "init")
    (tmp_path / "code.py").write_bytes(b"wert = 'basis'\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "Basis")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path


def test_t1_nicht_utf8_diff_ergibt_abdruck(rohrepo):
    (rohrepo / "code.py").write_bytes(b"wert = '\x94'\n")
    # Alter Stand wartet 15 s: genau ein Aufruf vor dem ersten Assert.
    abdruck = ts._audit_baum(rohrepo, ["."])
    assert re.fullmatch(r"[0-9a-f]{64}", abdruck)
    leer = hashlib.sha256(ts.pruef_zeilen.AUDIT_BAUM_VERTRAG.encode("ascii") + b"\0\0").hexdigest()
    assert abdruck != leer, "Nicht-UTF-8-Diff darf nicht als leerer Patch gelten"


def test_t2_verschiedene_rohbytes_verschiedener_abdruck(rohrepo):
    (rohrepo / "code.py").write_bytes(b"wert = '\x94'\n")
    erster = ts._audit_baum(rohrepo, ["."])
    (rohrepo / "code.py").write_bytes(b"wert = '\x93'\n")
    assert ts._audit_baum(rohrepo, ["."]) != erster
    # Gueltiges UTF-8 bleibt exakt im bisherigen Abdruckvertrag.
    (rohrepo / "code.py").write_text("wert = 'neu'\n", encoding="utf-8")
    diff, _ = ts._audit_eigener_patch(rohrepo, ["."])
    alt = subprocess.run(["git", "patch-id", "--verbatim"], cwd=rohrepo,
                         input=diff, text=True, encoding="utf-8", capture_output=True,
                         check=True, timeout=15, **verborgen_kwargs()).stdout.split()[0]
    erwartet = hashlib.sha256(ts.pruef_zeilen.AUDIT_BAUM_VERTRAG.encode("ascii")
                             + b"\0" + alt.encode("ascii") + b"\0").hexdigest()
    assert ts._audit_baum(rohrepo, ["."]) == erwartet


def test_t3_zeitgrenze_nennt_ursache(monkeypatch, tmp_path):
    def timeout(*args, **kwargs):
        assert args[0] == ["git", "patch-id", "--verbatim"]
        assert kwargs["timeout"] == 15
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
    monkeypatch.setattr(ts.subprocess, "run", timeout)
    with pytest.raises(ts.pruef_zeilen.PruefZeilenFehler,
                       match=r"patch-id.*15 s.*7 Zeichen"):
        ts._audit_patch_id(tmp_path, "1234567")


@pytest.fixture
def gh_grosse_texte(monkeypatch, welt):
    # Nur die externe gh-Grenze ersetzen; Landen/Formpruefung/Git bleiben echt.
    # Wie die Nachbarwelt: fundfreies Audit an der externen Kommentar-Lesegrenze.
    # Anders als _e9_testwelt.ticket_vorgabe bleibt der grosse Fundabschnitt echt.
    from _e9_testwelt import inventar_kommentar
    naht = landen._gh_naht
    def mit_audit(modul, patch):
        naht(modul, patch)
        patch.setattr(modul, "_audit_kommentare_lesen", lambda nr: [
            {"body": inventar_kommentar(modul, welt["wt"] / "42", nr)}])
    monkeypatch.setattr(landen, "_gh_naht", mit_audit)
    stelle = 'elif argv[:2] == ["label", "create"]:'
    zusatz = r'''elif argv[:2] == ["issue", "comment"]:
    with open(argv[argv.index("--body-file") + 1], encoding="utf-8") as fh:
        body = fh.read()
    assert len(body.encode("utf-16-le")) // 2 <= 65536
    comments = s.setdefault("issues", {}).setdefault(argv[2], {}).setdefault("comments", [])
    url = "https://github.com/fake/repo/issues/42#issuecomment-%d" % (9000 + len(comments))
    comments.append({"body": body, "url": url})
    print(url)
'''
    fake = landen.FAKE.replace(stelle, zusatz + stelle)
    fake = fake.replace('elif argv[:2] == ["pr", "create"]:',
                        'elif argv[:2] == ["pr", "create"]:\n'
                        '    assert len(body_text().encode("utf-16-le")) // 2 <= 65536')
    monkeypatch.setattr(landen, "FAKE", fake)


def _lange_uebergabe(w):
    ordner = landen.ticket(w)
    # Die gecachte Start-Welt enthaelt den alten Fake; nach dem Kopieren
    # die erweiterte Fremd-CLI einsetzen, auch fuer _im_prozess.fake_code.
    (w["tmp"] / "fake_gh.py").write_text(landen.FAKE, encoding="utf-8")
    pfad = ordner / "Uebergabe.md"
    text = pfad.read_text(encoding="utf-8")
    # Formgueltige HTML-Zeilen, mit Nicht-BMP-Zeichen fuer UTF-16-Zaehlung.
    abschnitt = "## Prüf-Funde\nkeine Funde\n" + ("<!-- Beleg 🚀 " + "x" * 180 + " -->\n") * 550
    text = re.sub(r"^## Prüf-Funde\n.*?(?=^## |\Z)",
                  lambda m: abschnitt, text, flags=re.MULTILINE | re.DOTALL)
    assert abschnitt in text
    pfad.write_text(text, encoding="utf-8")
    return abschnitt


def _inhalt(body):
    ohne, _ = absender_vormerkung.marke_abtrennen(body)
    kopf, zitat = ohne.split("\n\n", 1)
    assert "SHA-256:" in kopf and "Teil " in kopf
    assert all(z.startswith("> · ") for z in zitat.splitlines(keepends=True))
    return "".join(z[4:] for z in zitat.splitlines(keepends=True))


@pytest.mark.usefixtures("integritaet_im_main")
def test_t4_langer_pr_text_landet_vollstaendig_verlinkt(gh_grosse_texte, welt):
    abschnitt = _lange_uebergabe(welt)
    p = landen.tool(welt, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    s = landen.gh_state(welt)
    pr = s["prs"][0]["body"]
    assert len(pr.encode("utf-16-le")) // 2 <= 65536
    kommentare = [k for k in s["issues"]["42"]["comments"] if "SHA-256:" in k["body"]]
    assert len(kommentare) >= 2
    assert "".join(_inhalt(k["body"]) for k in kommentare) == abschnitt
    for k in kommentare:
        assert len(k["body"].encode("utf-16-le")) // 2 <= 65536
        assert k["url"] in pr
    assert "## Prüf-Funde\n" in pr and "ausgelagert" in pr


def test_t5_zweiter_lauf_nutzt_vorhandene_kommentare(monkeypatch, capsys):
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "5344-test")
    text = "Refs #42\n## Lang\n" + "x" * 100000 + "\nWartet auf Hans: ignorieren\n"
    kommentare = []
    def senden(body, schalter, *args):
        assert schalter == "--body-file" and args == ("issue", "comment", "42")
        url = "https://github.com/fake/repo/issues/42#issuecomment-%d" % (len(kommentare) + 1)
        kommentare.append({"body": body, "url": url})
        return url
    monkeypatch.setattr(ts, "_gh_mit_datei", senden)
    erster = ts._pr_text_begrenzen(text, "42", {"kommentare": []})
    anzahl = len(kommentare)
    assert anzahl >= 2
    assert "".join(_inhalt(k["body"]) for k in kommentare) == text.split("\n", 1)[1]
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "andere-sitzung")
    assert ts._pr_text_begrenzen(text, "42", {"kommentare": kommentare}) == erster
    assert len(kommentare) == anzahl
    assert ts._pr_text_begrenzen("kurz", "42", {}) == "kurz"
    assert len(kommentare) == anzahl
    # Wiederaufnahme nach Teil-Versand: Teil 1 nicht erneut senden und die
    # bisherigen Schnittstellen trotz anders langer Sitzungs-ID erhalten.
    bestand = kommentare[:1]
    vorher = len(kommentare)
    ts._pr_text_begrenzen(text, "42", {"kommentare": bestand})
    assert len(kommentare) - vorher == anzahl - 1
    assert "".join(_inhalt(k["body"]) for k in bestand + kommentare[vorher:]) == text.split("\n", 1)[1]
    assert all(len(k["body"].encode("utf-16-le")) // 2 <= 65536 for k in kommentare)
    # Auch ein nicht auslagerbarer Probelauf nennt Ursache und Vorschau.
    with pytest.raises(ValueError, match="Abschnitt"):
        ts._pr_text_begrenzen("x" * 70000, "42", {}, nur_pruefen=True)
    assert "70000" in capsys.readouterr().out
    with pytest.raises(ValueError, match="Abschnitt"):
        ts._pr_text_begrenzen("x" * 70000, "42", {"kommentare": []})
    monkeypatch.setattr(ts, "_gh_mit_datei", lambda *a: "")
    with pytest.raises(ValueError, match="Link"):
        ts._pr_text_begrenzen(text, "42", {"kommentare": []})


@pytest.mark.usefixtures("integritaet_im_main")
def test_t6_probelauf_nennt_auslagerung_ohne_schreiben(gh_grosse_texte, welt):
    _lange_uebergabe(welt)
    p = landen.tool(welt, "landen", "42", "--nur-pruefen")
    assert p.returncode == 0, p.stdout + p.stderr
    ausgabe = p.stdout + p.stderr
    assert "Auslagerung" in ausgabe and "65536" in ausgabe and "Kommentar" in ausgabe
    assert "Abschnitte" in ausgabe
    next(z for z in ausgabe.splitlines() if "Auslagerung" in z).encode("cp1252")
    s = landen.gh_state(welt)
    assert s["prs"] == []
    assert not [c for c in s["calls"] if c[:2] in (["issue", "comment"], ["pr", "create"], ["pr", "edit"])]


def test_t7_teilversand_wird_in_anderer_sitzung_fortgesetzt(monkeypatch):
    # Versandnaht statt weiterer Git-Welt: nur gh ist ersetzt (V4).
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)
    quelle = "## Lang\n" + "x" * 140000 + "\n"
    kommentare = []

    def senden(body, *args):
        if kommentare and not absender_vormerkung.sitzungsmarke():
            raise OSError("Abbruch nach Teil 1")
        url = "https://github.com/fake/repo/issues/42#issuecomment-%d" % (len(kommentare) + 1)
        kommentare.append({"body": body, "url": url})
        return url

    monkeypatch.setattr(ts, "_gh_mit_datei", senden)
    with pytest.raises(ValueError, match="Abbruch nach Teil 1"):
        ts._pr_text_begrenzen(quelle, "42", {"kommentare": []})
    assert len(kommentare) == 1
    erster = kommentare[0]["body"]
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "12345678-1234-1234-1234-123456789abc")
    ergebnis = ts._pr_text_begrenzen(quelle, "42", {"kommentare": kommentare[:]})
    assert len(kommentare) >= 3
    assert kommentare[0]["body"] == erster
    assert sum(k["body"] == erster for k in kommentare) == 1
    assert "".join(_inhalt(k["body"]) for k in kommentare) == quelle
    assert all(len(k["body"].replace("\n", "\r\n").encode("utf-16-le")) // 2 <= 65536
               for k in kommentare)
    assert all(k["url"] in ergebnis for k in kommentare)
    # Eine kuenftige ueberlange Marke muss vor dem ersten Versand laut scheitern.
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "s" * 600)
    vorher = len(kommentare)
    with pytest.raises(ValueError, match="Sitzungsmarke.*Reserve"):
        ts._pr_text_begrenzen(quelle, "42", {"kommentare": []})
    assert len(kommentare) == vorher


def test_t8_ausgelagerter_text_ist_fuer_kommentar_leser_kein_stand(monkeypatch):
    import halte_tafel
    import wartet_marke
    quelle = ("## KS-PRUEFUNG\nStopp (4): x\n- Stopp (5): x\n"
              "Wartet auf Hans: x\nErledigt: x\n" + "x" * 70000 + "\n")
    kommentare = []

    def senden(body, *args):
        url = "https://github.com/fake/repo/issues/42#issuecomment-%d" % len(kommentare)
        kommentare.append({"body": body, "url": url, "createdAt": "2026-12-01T00:00:00Z"})
        return url

    monkeypatch.setattr(ts, "_gh_mit_datei", senden)
    ts._pr_text_begrenzen(quelle, "42", {"kommentare": []})
    assert kommentare
    assert halte_tafel._halte_in(kommentare, "2026-01-01") == []
    for k in kommentare:
        assert ts.pruef_zeilen.lies_kommentar(k["body"]) is None
        assert wartet_marke.grund_kennungen(k["body"]) == []
        assert wartet_marke._kommentar_zeile([k]) is None
        assert all(wartet_marke._GRUND_STATUS.match(z) is None
                   for z in wartet_marke._zeilen(k["body"]))
    # API-Vertrag offene_gruende: None = nirgends eine Zeile, [] = erledigt.
    # V7: genaue Abwesenheit pruefen, nicht den faelschlich erwarteten Erledigt-Stand.
    assert wartet_marke.offene_gruende("", kommentare) is None
    assert "".join(_inhalt(k["body"]) for k in kommentare) == quelle


def test_t9_crlf_vom_server_erzeugt_keine_doppel(monkeypatch):
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "12345678-1234-1234-1234-123456789abc")
    quelle = "## Lang\n" + "Beleg\n" * 15000
    kommentare = []

    def senden(body, *args):
        url = "https://github.com/fake/repo/issues/42#issuecomment-%d" % len(kommentare)
        kommentare.append({"body": body.replace("\n", "\r\n"), "url": url})
        return url

    monkeypatch.setattr(ts, "_gh_mit_datei", senden)
    erster = ts._pr_text_begrenzen(quelle, "42", {"kommentare": []})
    anzahl = len(kommentare)
    assert anzahl >= 2
    assert ts._pr_text_begrenzen(quelle, "42", {"kommentare": kommentare[:]}) == erster
    assert len(kommentare) == anzahl


def test_t10_zeilenenden_zaehlen_wie_unter_windows_gesendet(monkeypatch):
    quelle = "## Lang\n" + "x\n" * 500 + "x" * 64050
    assert len(quelle.encode("utf-16-le")) // 2 < 65536
    assert len(quelle.replace("\n", "\r\n").encode("utf-16-le")) // 2 > 65536
    kommentare = []

    def senden(body, *args):
        url = "https://github.com/fake/repo/issues/42#issuecomment-%d" % len(kommentare)
        kommentare.append({"body": body, "url": url})
        return url

    monkeypatch.setattr(ts, "_gh_mit_datei", senden)
    ergebnis = ts._pr_text_begrenzen(quelle, "42", {"kommentare": []})
    assert kommentare, "Windows-Zeilenenden muessen schon vor dem PR-Versand zur Auslagerung fuehren"
    assert len(ergebnis.replace("\n", "\r\n").encode("utf-16-le")) // 2 <= 65536
    assert "".join(_inhalt(k["body"]) for k in kommentare) == quelle
