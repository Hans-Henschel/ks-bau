"""E3a/b nur Wegwerf-Orte. Naechster Bestand: E2 _messdaten_auswahl-Tests in
 test_ticket_sitzung_fremd; neu: Arten/Alter, globale Belege, Rename-Recheck.
"""
import json
import os
import subprocess
from pathlib import Path

import messdaten_raeumen as mr
import pytest

# Gemeinsame Git-Welt und Link-Helfer starten echte Wegwerf-Kinder;
# der statische Prozess-Nachweis gilt dateiweit, daher eine gemeinsame Marke.
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte lokale Git-Baeume/Stash-Eltern und Windows-Junctions belegen den Schutz; kein Netz",
    zustaendig="Ticket #5401")

NOW = 2_000_000_000  # injizierte Uhr: auch Anlagezeit der Testdateien ist alt

# E4a Nachbesserung: betroffen mr, diese Tests und 11p; Konsumenten
# _text_datei/_blobs, Belege.lesen, _quellschutz und Inventar. Neue Abhaengigkeiten:
# leer (ctypes/struct/itertools sind Standardbibliothek); ticket_sitzung/11c leer.
# Vorab gefangene Fehler: 1 Medien-Volltext erreicht Lesarten; 2 LX-Link wirft
# ValueError statt Zielschutz; 3 TypeError verliert den Arbeitsordner im Bericht.
# Mindeststueck 7 statt 12: STEMPEL mindestens 13, HEX mindestens 12,
# aber Belege.lesen erkennt schon den Schluessel-Anfang 'runtime' (7).

# E4a Randfaelle: betroffen mr, diese Tests und 11p; Abhaengigkeiten:
# _text_bloecke -> Belege.lesen, _linkziel -> Inventar/linkziele_lesen.
# Cacheformat -> 11c/11p und Format-Dokutest: alte falsche Blobbelege neu lesen.
# ticket_sitzung.py: leer. Neue Fremdabhaengigkeiten: leer.
# Verify RED vor Fix: druckbarer ID3-Text/BOM verliert umbrochenen Pfad;
# LX-Kette endet faelschlich am Zwischenlink; //mnt und /mnt/./ bleiben Linux.

# E4a Korrektur: nur mr, diese Tests und 11p; Abhaengigkeiten
# _linkziel -> Linkschutz/Inventar, _medien_signatur -> Git-/Arbeitsbelege.
# ticket_sitzung/11c: leer; neue Abhaengigkeiten: leer.
# Verify RED: pnpm-Elternjunction sperrt, OggS+NUL verliert Umbruchbeleg,
# RIFF-WAV/WEBP erreicht teure Volltext-Lesarten statt Medienextraktor.

@pytest.mark.parametrize("kopf", [
    b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff\xe0", b"\x1a\x45\xdf\xa3",
    b"ID3\x02\x00\x00\x00\x00\x00\x00", b"ID3\x03\x00\x00\x00\x00\x00\x00",
    b"ID3\x04\x00\x00\x00\x00\x00\x00", b"\xff\xfb\x90\x00",
    b"\x00\x00\x00\x18ftypisom", b"OggS\x00\x02" + bytes(8), b"fLaC\x00", b"fLaC\x80",
])
def test_e4s_echte_medienkoepfe(kopf):
    # E4-5; Nachbar e4r_medien_stuecke_blockrand prueft keine Klassifikation.
    assert mr._medien_signatur(kopf)


@pytest.mark.parametrize("kopf", [
    b"PNG", b"JPEG", b"WEBM", b"ID3,pfad", b"int ftyp = 0;", b"OggS text", b"fLaC text",
    b"GIF87a text", b"GIF89a text", b"RIFFxxxxWEBP text", b"RIFFxxxxWAVE text",
    b"ID3\x01\x00\x00\x00\x00\x00\x00", b"ID3\x05\x00\x00\x00\x00\x00\x00",
    b"ID3\x04\xff\x00\x00\x00\x00\x00", b"ID3\x04\x00\x01\x00\x00\x00\x00",
    *[b"ID3\x04\x00\x00" + bytes(0x80 if i == j else 0 for i in range(4)) for j in range(4)],
    b"\x00\x00\x00\x07ftyp", b"\xff\xff\x90\x00", b"\xff\xfe#\x00",
])
def test_e4s_text_kein_medium(kopf):
    # E4-5 / E3-9; Nachbar e4r_ohne_medien_signatur_unveraendert hat
    # keinen falschen Positivtreffer. Nur Textpraefixe sind druckbarer Text;
    # PNG/JPEG/EBML haben bereits nicht druckbare Signaturbytes.
    assert not mr._medien_signatur(kopf)
    b = mr.Belege()
    for text in mr._text_bloecke([kopf + b"\n_runtime/projekt/\nprobe"]):
        b.lesen(text)
    assert b.projekt_genannt(Path("_runtime/projekt/probe"))


def test_e4s_utf16_bom_umbruch_schuetzt():
    # E4-5 / E3-9; Nachbar n5_ascii_quellen hat keinen BOM+Umbruch+MP3-Fall.
    roh = b"\xff\xfe" + "# _runtime/projekt/\nprobe".encode("utf-16-le")
    b = mr.Belege()
    for text in mr._text_bloecke([roh]):
        b.lesen(text)
    assert b.projekt_genannt(Path("_runtime/projekt/probe"))


def test_e4s_alter_blobcache_neu_lesen(repos, tmp_path):
    # E4-5 / E3-9; Nachbar e3b_pfade_alle_quellen_und_cache verwendet
    # keinen vor der Signaturkorrektur falsch gelesenen Blobcache.
    repo = repos[0][0]
    roh = b"ID3,pfad\n_runtime/projekt/\nprobe"
    datei(repo / "beleg.txt", roh)
    g(repo, "add", ".")
    g(repo, "commit", "-m", "Textbeleg")
    oid = g(repo, "rev-parse", "HEAD:beleg.txt").decode().strip()
    alt = {"format": 10, "blobs": {oid: mr.Belege().daten()}}
    pfad = tmp_path / "cache.json"
    pfad.write_text(json.dumps(alt), encoding="utf-8")
    cache = mr._cache_lesen(pfad)
    b = mr.belege_bauen(repos[:1], [], cache, gh=github_leer, jetzt=NOW)
    assert b.projekt_genannt(Path("_runtime/projekt/probe"))


@pytest.mark.parametrize("roh", [b"OggS\x00", b"OggS\x00\x02" + bytes(8),
    b"OggS\x01\x02" + bytes(8), b"OggS\x00\x03" + bytes(8),
    *[b"OggS\x00\x02" + bytes(1 if i == j else 0 for i in range(8)) for j in range(8)]])
def test_e4t_ogg_erste_seite(roh):
    # E4-5 / E3-9; Nachbar e4s_text_kein_medium hat kein OggS+NUL.
    erwartet = roh == b"OggS\x00\x02" + bytes(8)
    assert bool(mr._medien_signatur(roh)) == erwartet
    if not erwartet:
        b = mr.Belege()
        for text in mr._text_bloecke([roh + b"\n_runtime/projekt/\nprobe"]):
            b.lesen(text)
        assert b.projekt_genannt(Path("_runtime/projekt/probe"))


@pytest.mark.parametrize("art", [b"WAVE", b"WEBP"])
@pytest.mark.parametrize("groesse", [0, 8, 9])
def test_e4t_riff_lesarten_last(art, groesse, monkeypatch):
    # E4-5; Nachbar e4r_medien_lesarten_last hat weder WAV noch WEBP.
    kopf = b"RIFF\xff\xff\xff" + bytes([groesse]) + art
    assert bool(mr._medien_signatur(kopf)) == (groesse < 9)
    if groesse < 9:
        test_e4r_medien_lesarten_last(kopf, monkeypatch)


def test_e4t_junction_hinter_junction_schuetzt(auswahl_welt, tmp_path):
    # Beispiel 8 / E4-5; Nachbar e4s_lx_kette hat keine echte Elternjunction.
    root, runs = auswahl_welt
    quelle = tmp_path / "quelle"
    quelle.mkdir()
    paket = tmp_path / "paket"
    link_anlegen(paket, runs[0].parent)
    link_anlegen(quelle / "pnpm", paket / runs[0].name)
    ziele, fehler = set(), []
    mr.linkziele_lesen([quelle], ziele=ziele, fehler=fehler)
    assert not fehler
    assert runs[0].resolve() in ziele
    b = mr.Belege(stand=NOW, linkziele=ziele)
    s = mr.auswahl("42", [root], b, {}, jetzt=NOW, prozesse=[])
    assert not any(e["pfad"].startswith(str(runs[0])) for e in s["entfernbar"])


@pytest.mark.parametrize("roh", [r"\\?\UNC\server\share\ziel", r"\\?\Volume{abc}\ziel",
    r"\\?\D:\ziel"])
def test_e4t_windows_praefix(roh, tmp_path, monkeypatch):
    # Beispiel 8 / Stoerung Ablage unlesbar; Nachbar e4r_wsl_linkziel nur LX.
    link = tmp_path / "link"
    zielordner = tmp_path / "ziel"
    zielordner.mkdir()
    link_anlegen(link, zielordner)
    monkeypatch.setattr(os, "readlink", lambda p: roh)
    if "Volume" in roh:
        with pytest.raises(ValueError, match="Volume"):
            mr._rohes_linkziel(link)
    else:
        ziel = mr._rohes_linkziel(link)
        erwartet = r"\\server\share\ziel" if "UNC" in roh else "D:/ziel"
        assert ziel == Path(os.path.abspath(erwartet))
    if "D:" not in roh:
        original_resolve, original_lstat = Path.resolve, Path.lstat
        def resolve(p, *a, **kw):
            if p == link or str(p).startswith("\\\\server"):
                raise PermissionError("Windows-Ziel nicht lesbar")
            return original_resolve(p, *a, **kw)
        def lstat(p, *a, **kw):
            if str(p).startswith("\\\\server"):
                raise PermissionError("UNC nicht lesbar")
            return original_lstat(p, *a, **kw)
        monkeypatch.setattr(Path, "resolve", resolve)
        monkeypatch.setattr(Path, "lstat", lstat)
        with pytest.raises(mr.LinkzielNichtPruefbar, match="link|server"):
            mr._linkziel(link)  # nie still als totes Ziel zurueckgeben


def test_e4t_windows_lx_kette_schuetzt(auswahl_welt, tmp_path, monkeypatch):
    # Beispiel 8 / E4-5; Nachbar e4s_lx_kette beginnt direkt mit LX.
    root, runs = auswahl_welt
    quelle = tmp_path / "quelle"
    quelle.mkdir()
    lx = tmp_path / "lx"
    lx.mkdir()
    link = quelle / "win"
    link_anlegen(link, lx)
    # LX benutzt POSIX-Ziele; das echte Windows-Laufwerk via /mnt abbilden.
    drive, rest = os.path.splitdrive(str(runs[0]))
    ziel = ("/mnt/" + drive[0].lower() + rest.replace("\\", "/") if drive
            else os.path.relpath(runs[0], lx.parent))
    _e4s_lx(monkeypatch, {lx: ziel})
    ziele = set()
    assert mr._linkziel(link, ziele=ziele) == runs[0].resolve()
    assert runs[0] in ziele
    b = mr.Belege(stand=NOW, linkziele=ziele)
    s = mr.auswahl("42", [root], b, {}, jetzt=NOW, prozesse=[])
    assert not any(e["pfad"].startswith(str(runs[0])) for e in s["entfernbar"])


def _e4s_lx(monkeypatch, ziele):
    # Nur die Windows-Reparse-Systemgrenze emulieren, echte Wegwerf-Pfade.
    import struct
    from types import SimpleNamespace
    original = Path.lstat
    original_resolve = Path.resolve
    def resolve(p, *a, **kw):
        if any(t in ziele for t in (p, *p.parents)):
            raise ValueError("LX-Punkt im Pfad")
        if p.exists() and original_resolve(p) in ziele:
            raise ValueError("Windows-Link endet an LX")
        return original_resolve(p, *a, **kw)
    monkeypatch.setattr(Path, "resolve", resolve)
    def lstat(p, *a, **kw):
        if p in ziele:
            return SimpleNamespace(st_mode=0, st_file_attributes=0x400, st_reparse_tag=mr.LX_SYMLINK)
        return original(p, *a, **kw)
    def puffer(p):
        payload = (2).to_bytes(4, "little") + ziele[p].encode("utf-8")
        return struct.pack("<IHH", mr.LX_SYMLINK, len(payload), 0) + payload
    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(mr, "_reparse_puffer_lesen", puffer)


@pytest.mark.parametrize("ende", ["linux", "windows", "schleife", "limit", "grenze", "ordner"])
def test_e4s_lx_kette(tmp_path, monkeypatch, ende):
    # E3-8 / Stoerung Ablage unlesbar; Nachbar e4r_wsl_linkziel hat nur einen Link.
    a, b = tmp_path / "python3", tmp_path / "python"
    ziel = tmp_path / "ziel"
    ziel.mkdir()
    a.touch()
    b.touch()
    ziele = {a: "python", b: "/usr/bin/python3" if ende == "linux" else "ziel"}
    if ende == "schleife":
        ziele[b] = "python3"
    elif ende in ("limit", "grenze"):
        anzahl = 39 if ende == "limit" else 38  # plus a/b: 41 bzw. genau 40 Links
        for i in range(anzahl):
            p = tmp_path / f"k{i}"
            p.touch()
            ziele[p] = f"k{i+1}" if i < anzahl - 1 else "ziel"
        ziele[b] = "k0"
    elif ende == "ordner":
        # LX als Pfadkomponente darf weder still verschwinden noch durchrutschen.
        ziele[a] = "python/datei"
    _e4s_lx(monkeypatch, ziele)
    gesehen, fehler = set(), []
    mr.linkziele_lesen([tmp_path], ziele=gesehen, fehler=fehler)
    if ende in ("schleife", "limit", "ordner"):
        assert any(str(a) in f for f in fehler)
        if ende == "ordner":
            assert any(str(a) in f and str(b) in f for f in fehler)
    else:
        assert not fehler
        assert b in gesehen  # Auch Zwischenziele schuetzen.
        assert mr._linkziel(a) == (None if ende == "linux" else ziel.resolve())
        assert (ziel in gesehen) == (ende != "linux")


@pytest.mark.parametrize("schreibweise", ["//mnt/{}/ziel", "/mnt/./{}/ziel"])
def test_e4s_lx_mnt_normalisiert(tmp_path, monkeypatch, schreibweise):
    # E3-8 / E4-5; Nachbar e4r_wsl_linkziel prueft nur kanonisches /mnt/d.
    link = tmp_path / "link"
    link.touch()
    laufwerk = tmp_path.drive[:1] or "D"
    _e4s_lx(monkeypatch, {link: schreibweise.format(laufwerk.lower())})
    assert mr._rohes_linkziel(link) == Path(os.path.abspath(laufwerk + ":/ziel"))


@pytest.mark.parametrize("kopf", [b"\x89PNG\r\n\x1a\n", b"\x00\x00\x00\x18ftypisom"])
def test_e4r_medien_lesarten_last(kopf, monkeypatch):
    # E4-5 / E3-2/3: Nachbar test_rest3_git_blob_blockweise prueft nur
    # Blockgroessen, nicht den an text_lesarten weitergegebenen Medienanteil.
    import random
    roh = kopf + random.Random(5401).randbytes(1 << 20)
    menge = 0
    original = mr.text_lesarten
    def lesen(text):
        nonlocal menge
        for lesart in original(text):
            menge += len(lesart)
            yield lesart
    monkeypatch.setattr(mr, "text_lesarten", lesen)
    b = mr.Belege()
    for text in mr._text_bloecke([roh]):
        b.lesen(text)
    # Deterministische Daten und Lesartenzeichen statt Stoppuhr: <= 1/20 Rohtext
    # (grosszuegig gegen das gemessene benoetigte Tempo 11,3 -> 0,5 s/MB).
    assert menge < len(roh) / 20


@pytest.mark.parametrize("kopf", [
    b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff\xe0", b"GIF87a", b"GIF89a",
    b"RIFF\x00\x00\x00\x00WEBP", b"RIFF\x00\x00\x00\x00WAVE",
    b"\x00\x00\x00\x18ftypisom", b"\x00\x00\x00\x14ftypqt  ",
    b"\x1a\x45\xdf\xa3", b"ID3\x04\x00\x00\x00\x00\x00\x00",
    # Auftrag Korrektur 2: nur vollstaendiger OGG-Erstseitenkopf ist ein Medium.
    b"\xff\xfb\x90\x00", b"OggS\x00\x02" + bytes(8), b"fLaC\x00",
])
@pytest.mark.parametrize("encoding", ["ascii", "utf-16-le", "utf-16-be"])
def test_e4r_medien_stuecke_blockrand(kopf, encoding):
    # E4-5 / E3-2/3/9: Nachbar test_n3_text_blockweise_mit_ueberlappung
    # prueft keine Mediensignaturen und keine getrennten kurzen Schluessel.
    text = "20200101T120000Z%2F_" + "ab" * 32
    daten = kopf + b"\x01" * 20 + text.encode(encoding) + b"\x01" * 9
    daten += "runtime".encode(encoding) + b"\x01" * 9
    daten += b"abc123\x01def456\x01"  # Nicht zu einer Pruefsumme verbinden.
    rohformat = kopf.startswith(b"GIF")
    if rohformat:
        # Auftrag Korrektur 3: RIFF mit binaerem Groessenbyte wieder filtern;
        # nur GIF bleibt Rohtext. Die bisherigen
        # Stueck-Assertions bleiben zusaetzlich direkt am Extraktor erhalten.
        assert not mr._medien_signatur(kopf)
        assert list(mr._text_bloecke([daten])) == [daten.decode("latin-1")]
    for breite in (1, 17, 64):  # auch Signatur/UTF-16-Code-Unit getrennt
        b = mr.Belege()
        bloecke = (daten[i:i+breite] for i in range(0, len(daten), breite))
        stuecke = mr._medien_text(bloecke) if rohformat else mr._text_bloecke(bloecke)
        for stueck in stuecke:
            b.lesen(stueck)
        assert b.genannt({"20200101T120000"}) and b.hash_genannt("ab" * 32)
        assert "runtime" in b.schluessel
        assert not b.hash_genannt("abc123def456" + "0" * 52)


@pytest.mark.parametrize("daten", [b"{\"x\": 42}", b"RIFFxxxxAVI ", b"\x00binary\x01without-signature"])
def test_e4r_ohne_medien_signatur_unveraendert(daten):
    # E4-5: Nachbar n3_text_blockweise; nur neu: bytegenaue alte Fenster.
    bloecke = [daten[:5], daten[5:]]
    rest, erwartet = "", []
    import re
    for block in bloecke:
        roh = rest + block.decode("latin-1")
        erwartet.append(roh)
        kompakt = re.sub(r"\x00{2,}", "\x00\x00", roh)
        rest = re.sub(r"[^a-zA-Z0-9%\\&#;\x00]+", "/", kompakt)[-2 * mr.TEXT_UEBERLAPPUNG:]
    assert list(mr._text_bloecke(bloecke)) == erwartet


@pytest.mark.parametrize("zielart", ["relativ", "mnt", "linux", "tot", "pufferfehler", "pufferfehlt", "defekt", "fremdtag"])
def test_e4r_wsl_linkziel(auswahl_welt, tmp_path, monkeypatch, zielart):
    # E3-8 / Stoerung: Ablage unlesbar. Nachbar
    # test_audit_linkziel_datei_fehler_und_nicht_vorhanden hat kein LX-Reparse.
    import struct
    from types import SimpleNamespace
    root, runs = auswahl_welt
    quelle = tmp_path / "wsl-quelle"
    quelle.mkdir()
    link = quelle / "lx-link"
    link.touch()
    tag = 0xA000001D if zielart != "fremdtag" else 0xA0000099
    original = Path.lstat
    def lstat(p, *a, **kw):
        if p == link:
            return SimpleNamespace(st_mode=0, st_file_attributes=0x400, st_reparse_tag=tag)
        if windows_ziel is not None and (p == windows_ziel or p in windows_ziel.parents):
            # POSIX: auch die Existenz-Naht fuer das emulierte Laufwerk
            # samt Elternkette; alle sind normale Ordner, keine Links.
            return original(runs[0], *a, **kw)
        return original(p, *a, **kw)
    monkeypatch.setattr(Path, "lstat", lstat)
    original_resolve = Path.resolve
    windows_ziel = None
    def resolve(p, *a, **kw):
        if p == link:
            raise ValueError("not a symbolic link")
        if windows_ziel is not None and p == windows_ziel:
            # POSIX hat kein Laufwerk: nur die physische Zielaufloesung
            # emulieren, Reparse-Parser und Auswahl bleiben echt.
            return original_resolve(runs[0], *a, **kw)
        return original_resolve(p, *a, **kw)
    monkeypatch.setattr(Path, "resolve", resolve)
    ziel = os.path.relpath(runs[0], quelle).replace("\\", "/")
    if zielart == "mnt":
        laufwerk, rest = os.path.splitdrive(str(runs[0]))
        if not laufwerk:
            laufwerk, rest = "C:", runs[0].as_posix()
            windows_ziel = Path(os.path.abspath(laufwerk + rest))
        ziel = "/mnt/" + laufwerk[0].lower() + rest.replace("\\", "/")
    elif zielart == "linux":
        ziel = "/home/anderes/projekt"
    elif zielart == "tot":
        ziel = "fehlt"
    payload = (2).to_bytes(4, "little") + ziel.encode("utf-8")
    puffer = struct.pack("<IHH", tag, len(payload), 0) + payload
    def puffer_lesen(p):
        assert p == link
        if zielart == "pufferfehler":
            raise OSError("Reparse nicht lesbar")
        if zielart == "pufferfehlt":
            raise FileNotFoundError("Puffer unlesbar trotz vorhandenem Link")
        if zielart == "defekt":
            return puffer[:-1]
        return puffer
    monkeypatch.setattr(mr, "_reparse_puffer_lesen", puffer_lesen, raising=False)
    if windows_ziel is not None:
        assert mr._rohes_linkziel(link) == windows_ziel
    ziele, fehler = set(), []
    mr.linkziele_lesen([quelle], ziele=ziele, fehler=fehler)
    if zielart in ("pufferfehler", "pufferfehlt", "defekt", "fremdtag"):
        assert fehler and str(link) in fehler[0] and f"0x{tag:08X}" in fehler[0]
    else:
        assert not fehler
        if zielart in ("relativ", "mnt"):
            assert runs[0].resolve() in ziele
            b = mr.Belege(stand=NOW, linkziele=ziele)
            s = mr.auswahl("42", [root], b, {}, jetzt=NOW, prozesse=[])
            assert not any(e["pfad"].startswith(str(runs[0])) for e in s["entfernbar"])
        else:
            assert not ziele


@pytest.mark.parametrize("quelle", ["git", "arbeit"])
def test_e4r_medien_git_arbeit(repos, monkeypatch, quelle):
    # E4-5 / E3-2/3: Nachbar test_n5_ascii_quellen hat keine Medien;
    # echter Git-Blob bzw. Arbeitsdatei mit absichtlich falscher Endung.
    monkeypatch.setattr(mr, "BLOCK", 31)
    repo = repos[0][0]
    text = "20200101T120000Z _runtime/probe " + "ab" * 32
    datei(repo / "beleg.json", b"\x89PNG\r\n\x1a\n\x01" + text.encode("utf-16-le") + b"\x01")
    if quelle == "git":
        g(repo, "add", ".")
        g(repo, "commit", "-m", "Medienbeleg")
        b = mr.belege_bauen(repos[:1], [], {}, gh=github_leer, jetzt=NOW)
    else:
        b = mr.Belege()
        mr.arbeitsbelege_lesen(repo, b)
    assert b.genannt({"20200101T120000"}) and b.hash_genannt("ab" * 32)
    assert b.projekt_genannt(Path("_runtime/probe"))


@pytest.mark.parametrize("fehler", [False, True])
def test_e4r_reparse_handle_schliesst(tmp_path, monkeypatch, fehler):
    # Stoerung Ablage unlesbar / E3-8: Nachbar e4r_wsl_linkziel ersetzt
    # den ganzen Leser; nur neu: ABI-Naht mit garantiertem CloseHandle.
    import ctypes
    from types import SimpleNamespace
    geschlossen = []
    def create(*a):
        return 123
    def ioctl(*a):
        if fehler:
            return 0
        ctypes.memmove(a[4], b"Puffer", 6)
        a[6]._obj.value = 6
        return 1
    def close(handle):
        geschlossen.append(handle)
        return 1
    kernel = SimpleNamespace(CreateFileW=create, DeviceIoControl=ioctl, CloseHandle=close)
    monkeypatch.setattr(ctypes, "WinDLL", lambda *a, **kw: kernel, raising=False)
    monkeypatch.setattr(ctypes, "WinError", lambda code: OSError("IOCTL unlesbar"), raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 5, raising=False)
    # Nur die Windows-Systemgrenze emulieren, Path bleibt plattformecht.
    monkeypatch.setattr(mr, "os", SimpleNamespace(name="nt"))
    if fehler:
        with pytest.raises(OSError, match="IOCTL unlesbar"):
            mr._reparse_puffer_lesen(tmp_path / "link")
    else:
        assert mr._reparse_puffer_lesen(tmp_path / "link") == b"Puffer"
    assert geschlossen == [123]


def test_e4r_wsl_echter_reparse_puffer(tmp_path):
    # E3-8 / Stoerung Ablage unlesbar. Nachbar e4r_wsl_linkziel ersetzt den
    # Puffer-Leser; nur hier echtes SET/GET ohne WSL (Windows-Systemgrenze).
    if os.name != "nt":
        with pytest.raises(OSError, match="nur unter Windows"):
            mr._reparse_puffer_lesen(tmp_path / "link")
        return  # Auf POSIX kein Reparse-IOCTL; keine Windows-Zusage.
    import ctypes
    import struct
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                                  w.DWORD, w.DWORD, w.HANDLE)
    kernel.CreateFileW.restype = w.HANDLE
    kernel.DeviceIoControl.argtypes = (w.HANDLE, w.DWORD, w.LPVOID, w.DWORD,
        w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID)
    kernel.DeviceIoControl.restype = w.BOOL
    kernel.CloseHandle.argtypes = (w.HANDLE,)
    kernel.CloseHandle.restype = w.BOOL
    ziel = tmp_path / "target"
    ziel.mkdir()
    link = tmp_path / "link"
    link.touch()
    payload = struct.pack("<I", 2) + b"target"
    data = struct.pack("<IHH", 0xA000001D, len(payload), 0) + payload
    handle = kernel.CreateFileW(str(link), 2, 7, None, 3, 0x02200000, None)
    assert handle != w.HANDLE(-1).value
    try:
        gelesen = w.DWORD()
        puffer = ctypes.create_string_buffer(data)
        # SET: CTL_CODE(FILE_DEVICE_FILE_SYSTEM,41,METHOD_BUFFERED,FILE_SPECIAL_ACCESS).
        ok = kernel.DeviceIoControl(handle, 0x000900A4, puffer, len(data),
                                    None, 0, ctypes.byref(gelesen), None)
        assert ok, f"FSCTL_SET_REPARSE_POINT: {ctypes.WinError(ctypes.get_last_error())}"
    finally:
        assert kernel.CloseHandle(handle)
    assert link.lstat().st_reparse_tag == 0xA000001D
    assert mr._reparse_puffer_lesen(link) == data
    assert mr._linkziel(link) == ziel.resolve()
    ziele = mr.linkziele_lesen([tmp_path])
    assert ziel.resolve() in ziele
    ziel.rmdir()  # Eigener leerer Wegwerf-Ordner: toter LX-Link wie andere.
    assert mr._linkziel(link) is None


@pytest.mark.parametrize("fehlerklasse", [ValueError, TypeError])
@pytest.mark.parametrize("quelle", ["ticket", "steuer", "linklesung", "inventar"])
def test_e4r_lesefehler_nennt_ordner(tmp_path, monkeypatch, fehlerklasse, quelle):
    # E3-4 / Stoerung: Ablage unlesbar. Nachbar
    # test_n3_arbeitsfehler_sperrt_alle_tickets hat nur PermissionError.
    ordner = tmp_path / quelle
    ordner.mkdir()
    if quelle == "inventar":
        # Die Auswahl liest ein echtes Wegwerf-Repo; nur die OS-Lesenaht wirft.
        g(ordner, "init", "-b", "main")
        def inventar(p):
            assert p == ordner
            raise fehlerklasse("unerwartete Form")
        monkeypatch.setattr(mr, "inventar", inventar)
        s = mr.auswahl("42", [ordner], mr.Belege(stand=NOW), {}, jetzt=NOW, prozesse=[])
        assert not s["entfernbar"] and any(str(ordner) in e for e in s["fehler"])
    elif quelle == "linklesung":
        original = os.scandir
        def scandir(p):
            if Path(p) == ordner:
                raise fehlerklasse("unerwartete Form")
            return original(p)
        monkeypatch.setattr(os, "scandir", scandir)
        with pytest.raises(mr.NichtPruefbar, match=str(ordner).replace("\\", "\\\\")):
            mr.linkziele_lesen([ordner])
    else:
        def lesen(*a, **kw):
            raise fehlerklasse("unerwartete Form")
        monkeypatch.setattr(mr, "arbeitsbelege_lesen", lesen)
        b = mr.belege_bauen([], [ordner], {}, gh=lambda _: [], jetzt=NOW)
        assert str(ordner.absolute()) in b.arbeitsfehler
        assert str(ordner) in b.arbeitsfehler[str(ordner.absolute())]

# Ort-Bindung: betroffen sind die sieben Auftragsdateien; Abhaengigkeiten:
# wurzeln.systemorte, orca_ticket.raeum_liste_lesen und Wiederanlauf/Landung.
# Neue Abhaengigkeiten: leer. Tageslauf/Schutzfristen bleiben unveraendert.
@pytest.fixture(autouse=True)
def m1_testort(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import wurzeln
    fremd = tmp_path / "Bau_System.fremd"
    monkeypatch.setitem(M1[0], "wurzel", str(fremd / "RTS-BR"))
    orte = SimpleNamespace(fremd_ordner=fremd,
        arbeitsordner_dach=tmp_path / "Bau_System.worktrees", hauptordner=tmp_path / "haupt")
    monkeypatch.setattr(wurzeln, "systemorte", lambda: orte)
    # E4: alte Low-Level-Welten haben absichtlich keine Projekt-Ablage.
    # Identitaets-Naht fuer diese synthetischen RTS-BR-Wurzeln; Discovery und
    # M1-Guard bleiben echt (E4-Welten liegen unter fremd und nutzen Original).
    original_name = mr._projektname if hasattr(mr, "_projektname") else None
    if original_name is not None:
        def projektname(ws):
            # Attrappen ohne fremd_ordner-Projekt: auch Ticket 43 und die
            # absichtlich gitlose Zusatzwurzel gehoeren zur synthetischen Welt.
            if ws and all((Path(w).parent == tmp_path and Path(w).name in {"42", "43", "repo"})
                          or Path(w) == tmp_path / "ohne_git/_runtime" for w in ws):
                return "RTS-BR"
            return original_name(ws)
        monkeypatch.setattr(mr, "_projektname", projektname)
    return orte


@pytest.fixture
def grundkopie_alt(repos, monkeypatch):
    # E4 verlangt auch in bisherigen Discovery-Tests eine echte Grundkopie.
    # Nur die Remote-Metadaten werden als GitHub-Adresse dargestellt;
    # fetch/Refs/Blobs laufen ausschliesslich gegen lokale Wegwerf-Repos.
    namen = {}
    original = mr.git
    def git(repo, *args):
        if Path(repo) in namen and args == ("remote", "get-url", "origin"):
            return f"https://github.com/owner/{namen[Path(repo)]}.git\n".encode()
        return original(repo, *args)
    monkeypatch.setattr(mr, "git", git)
    def bauen(projekt):
        basis = projekt / "_haupt"
        projekt.mkdir(parents=True, exist_ok=True)
        if basis.is_dir() and not any(basis.iterdir()):
            basis.rmdir()  # Nur der leere Platzhalter im eigenen tmp_path.
        if not basis.exists():
            g(projekt, "clone", "--local", str(repos[0][0]), "_haupt")
            g(basis, "remote", "set-url", "origin", str(basis))
        namen[basis] = projekt.name
        return basis
    return bauen


@pytest.mark.parametrize("abweichung", ["wurzel", "dach", "fehlt", "unpruefbar", "gleich"])
def test_m1_ort_bindet_alle_wirkungswege(auswahl_welt, repos, tmp_path, monkeypatch,
                                        m1_testort, abweichung):
    # E3-1 / Auftrag 1. Naechster: test_plan_drei_freigaben_vor_umbenennen;
    # nur neu: formal gueltiges M1 am falschen/unpruefbaren Ort, auch Rename-Reste.
    root, runs = auswahl_welt
    if abweichung == "wurzel":
        monkeypatch.setitem(M1[0], "wurzel", str(tmp_path / "anders/RTS-BR"))
    elif abweichung == "dach":
        monkeypatch.setattr(m1_testort, "arbeitsordner_dach", tmp_path / "anderes.worktrees")
    elif abweichung == "fehlt":
        monkeypatch.delitem(M1[0], "wurzel")
    elif abweichung == "unpruefbar":
        import wurzeln
        monkeypatch.setattr(wurzeln, "systemorte", lambda: (_ for _ in ()).throw(
            wurzeln.WurzelFehler("Test: Ort unlesbar")))
    else:
        monkeypatch.setitem(M1[0], "wurzel", M1[0]["wurzel"].upper().replace("/", "\\"))
    rest = root / "messprotokoll/rest.raeumen"
    rest.mkdir()
    (rest / "bleibt.txt").write_text("Rest", encoding="utf-8")
    vor = {p.relative_to(root).as_posix() for p in root.rglob("*")}
    s = mr.auswahl("42", [root], mr.Belege(stand=NOW), {}, jetzt=NOW, prozesse=[])
    direkt = mr.raeumen([s], tmp_path / "direkt", M1, True, ausfuehren=True,
                        schnappschuss=list, jetzt=NOW)
    if abweichung != "gleich":
        assert not direkt
        assert not mr._lokaler_wiederanlauf({"42": [root]}, tmp_path / "lokal", M1,
            True, schnappschuss=list, jetzt=NOW)
    result = mr.lauf({"42": [root]}, repos, tmp_path / "rt", ausfuehren=True,
        orte=M1, kern=True, gh=github_leer, schnappschuss=list, jetzt=NOW)
    if abweichung == "gleich":
        assert direkt and not (runs[0] / "roh.bin").exists()
    else:
        assert not result["geraeumt"] and result["geprueft"]
        assert {p.relative_to(root).as_posix() for p in root.rglob("*")} == vor
        grund = next(e for e in result["uebersprungen"] if e["nr"] == "M1")
        assert grund["grund"] == "anderer Ort als freigegeben"
        assert "RTS-BR" in grund["detail"] and "Bau_System.worktrees" in grund["detail"]


@pytest.mark.parametrize("fehler", [
    "wsarecv: An established connection was aborted by the software in your host machine",
    "connection was reset by peer", "connection was refused",
    "A connection attempt failed because the connected party did not properly respond",
    'Get "https://api.github.com/repos/test/probe": EOF',
    "error connecting to api.github.com", "tls: handshake failure",
])
def test_m1_gh_echte_fehlertexte(monkeypatch, kein_echtes_gh, fehler):
    # E3-4 / Auftrag 3. Naechster: test_m1_gh_netzfehler_wiederholt;
    # nur neu: echte Windows-/gh-Kurztexte statt bisheriger enger Muster.
    aufrufe, pausen = [], []
    def run(argv, **kwargs):
        aufrufe.append(argv)
        return subprocess.CompletedProcess(argv, int(len(aufrufe) == 1),
            stdout=b'{"ok": true}', stderr=fehler.encode())
    monkeypatch.setattr(mr.subprocess, "run", run)
    monkeypatch.setattr(mr.time, "sleep", pausen.append)
    monkeypatch.setattr(mr, "_kommando", kein_echtes_gh)
    assert mr.gh_lesen("repos/test/probe") == {"ok": True}
    assert len(aufrufe) == 2 and pausen == [5]


def test_m1_umgebung_falscher_ort_keine_reste(tmp_path, monkeypatch, m1_testort, grundkopie_alt):
    # Auftrag 1 / E3-1. Naechster: test_e3b_audit_wiederanlauf_vor_ticketliste;
    # nur neu: fehlende Ortsfreigabe blockiert Wiederanlauf schon in umgebung().
    import orca_ticket
    fremd = m1_testort.fremd_ordner / "RTS-BR"
    rest = fremd / "42/messprotokoll/20200101T120000Z.raeumen"
    datei(rest / "roh.bin")
    monkeypatch.setitem(M1[0], "wurzel", str(tmp_path / "anders/RTS-BR"))
    monkeypatch.setattr(orca_ticket, "raeum_liste_lesen", lambda: M1)
    monkeypatch.setattr(orca_ticket, "kern_raeum_orte_eingebaut", lambda: True)
    grundkopie_alt(fremd)
    mr.umgebung(gh=lambda _: [], wiederherstellen=True, schnappschuss=list, jetzt=NOW)
    assert (rest / "roh.bin").exists()
    assert not rest.with_suffix("").exists()
    assert not list(tmp_path.rglob("*.jsonl"))


# Einschalten M1: Fehler vorab: einzelner Netzfehler beendet bisher den Abruf.
# Beruehrt: raeum_orte.json, messdaten_raeumen.py, Raeum-Regel, C2-/Messdaten-Tests, 11p.
# Abhaengigkeiten: orca_ticket.raeum_liste_lesen/freigegeben, Worker und Landung;
# deren Code unveraendert. Neue Abhaengigkeiten: leer.
# Naechster Bestand fuer gh-Tests: test_e3_4_gh_fehler_verhindert_jede_wirkung;
# neu: echte gh_lesen/_kommando-Kette statt vorab werfender gh-Attrappe.
@pytest.mark.parametrize("fehler", [
    "context deadline exceeded", "i/o timeout", "TLS handshake timeout",
    "connection reset by peer", "connection aborted", "connection refused",
    "An existing connection was forcibly closed by the remote host",
    "No connection could be made because the target machine actively refused it",
    "no such host", "temporary failure in name resolution", "Name or service not known",
    "unexpected EOF",
    "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504",
])
@pytest.mark.parametrize("fehlschlaege", [1, 3])
def test_m1_gh_netzfehler_wiederholt(monkeypatch, kein_echtes_gh, fehler, fehlschlaege):
    # Auftrag Punkt 4 / E3-4: Erfolg nach voruebergehendem Fehler, keine echte Pause.
    aufrufe, pausen = [], []
    def run(argv, **kwargs):
        aufrufe.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 1 if len(aufrufe) <= fehlschlaege else 0,
            stdout=b'{"ok": true}', stderr=fehler.encode())
    monkeypatch.setattr(mr.subprocess, "run", run)
    monkeypatch.setattr(mr.time, "sleep", pausen.append)
    monkeypatch.setattr(mr, "_kommando", kein_echtes_gh)
    assert mr.gh_lesen("repos/test/probe") == {"ok": True}
    assert len(aufrufe) == fehlschlaege + 1 and pausen == [5, 15, 45][:fehlschlaege]
    assert all(a == ["gh", "api", "repos/test/probe"] for a, _ in aufrufe)
    assert all(k["creationflags"] == (subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
               for _, k in aufrufe)


@pytest.mark.parametrize("fehler", [
    "HTTP 401", "HTTP 403", "HTTP 404", "HTTP 422", "API rate limit exceeded",
    "HTTP 403: rate limit exceeded; upstream HTTP 503", "anderer Fehler",
])
def test_m1_gh_andere_fehler_sofort(monkeypatch, kein_echtes_gh, fehler):
    # Auftrag Punkt 4: keine Wiederholung fuer Rechte/Abruf-Grenze/andere Fehler.
    aufrufe = []
    def run(argv, **kwargs):
        aufrufe.append(argv)
        return subprocess.CompletedProcess(argv, 1, stdout=b"", stderr=fehler.encode())
    monkeypatch.setattr(mr.subprocess, "run", run)
    monkeypatch.setattr(mr.time, "sleep", lambda _: pytest.fail("unerlaubte Pause"))
    monkeypatch.setattr(mr, "_kommando", kein_echtes_gh)
    with pytest.raises(mr.NichtPruefbar, match=fehler):
        mr.gh_lesen("repos/test/probe")
    assert len(aufrufe) == 1


def test_m1_gh_json_sofort(monkeypatch, kein_echtes_gh):
    # Auftrag Punkt 4: unlesbares JSON ist kein Netzfehler, auch mit TLS-Text.
    aufrufe = []
    def run(argv, **kwargs):
        aufrufe.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=b"TLS handshake timeout", stderr=b"")
    monkeypatch.setattr(mr.subprocess, "run", run)
    monkeypatch.setattr(mr.time, "sleep", lambda _: pytest.fail("JSON wiederholt"))
    monkeypatch.setattr(mr, "_kommando", kein_echtes_gh)
    with pytest.raises(json.JSONDecodeError):
        mr.gh_lesen("repos/test/probe")
    assert len(aufrufe) == 1


def test_m1_gh_dauerfehler_nicht_pruefbar(monkeypatch, kein_echtes_gh):
    # E3-4 / Auftrag Punkt 4: genau drei Wiederholungen, danach NichtPruefbar.
    aufrufe, pausen = [], []
    def run(argv, **kwargs):
        aufrufe.append(argv)
        return subprocess.CompletedProcess(argv, 1, stdout=b"", stderr=b"TLS handshake timeout")
    monkeypatch.setattr(mr.subprocess, "run", run)
    monkeypatch.setattr(mr.time, "sleep", pausen.append)
    monkeypatch.setattr(mr, "_kommando", kein_echtes_gh)
    with pytest.raises(mr.NichtPruefbar, match="TLS handshake timeout"):
        mr.gh_lesen("repos/test/probe")
    assert len(aufrufe) == 4 and pausen == [5, 15, 45]


def test_m1_gh_dauerfehler_keine_loeschung(auswahl_welt, repos, tmp_path, monkeypatch):
    # E3-4: echter Retry im Lauf sperrt globale Auswahl ohne Umbenennen/Loeschen.
    # Naechster: test_e3_4_gh_fehler_verhindert_jede_wirkung; neu: Retry ausgeschoepft.
    root, runs = auswahl_welt
    nur_git = mr._kommando
    aufrufe, pausen = [], []
    def kommando(argv):
        if argv[0] == "gh":
            aufrufe.append(argv)
            raise mr.NichtPruefbar("gh: Exit 1: TLS handshake timeout")
        return nur_git(argv)
    monkeypatch.setattr(mr, "_kommando", kommando)
    monkeypatch.setattr(mr.time, "sleep", pausen.append)
    result = mr.lauf({"42": [root]}, repos, tmp_path / "rt", ausfuehren=True,
                     orte=M1, kern=True, gh=mr.gh_lesen, schnappschuss=list, jetzt=NOW)
    assert len(aufrufe) == 4 and pausen == [5, 15, 45]
    assert not result["geraeumt"]
    assert any("TLS handshake timeout" in w for w in result["warnungen"])
    assert all((r / "roh.bin").exists() for r in runs)
    assert not list(root.rglob("*.raeumen"))


# Vor Einschalten: Fehler vorab / Planpunkte 1-10, E3-2/3/7/9/10.
# Beruehrt: Modul, worker_start, Tests, Zeitplan, 11c/11p/Worker-Doku;
# Konsumenten ticket_sitzung/orca/cockpit/lastwaechter bleiben unveraendert.
@pytest.mark.parametrize("trenner", [r"\u201e", "%00", "&#0;"])
def test_vor1_escape_vor_hash(trenner):
    # Naechster n6_trennung_kennungen_hashes: kein Escape unmittelbar vor Hash.
    b = mr.Belege()
    b.lesen(trenner + "ab" * 32 + trenner + "20200101T120000")
    assert b.hash_genannt("ab" * 32)
    assert b.genannt({"20200101T120000"})


def test_vor2_unmoegliches_datum_sperrt_nicht_ticket(auswahl_welt):
    # Naechster e3_8_zeitstempel_im_dateinamen: ungueltiger Ordner fehlt.
    root, runs = auswahl_welt
    p = datei(root / "messprotokoll/20201399T250000Z/roh.bin", gross=True)
    s = waehlen(root)
    assert not s["fehler"] and any(d["pfad"] == str(runs[0] / "roh.bin") for d in s["entfernbar"])
    assert str(p) not in {d["pfad"] for d in s["entfernbar"]}


def test_vor3_weg_ignore_urspruenglicher_name(probe, tmp_path):
    # E3-9; naechster e3b_wiederanlauf_cache: ignoriert den ganzen Elternordner.
    root, projekt = probe
    datei(root / ".gitignore", b"Library/\n")
    (projekt / "Library").rename(projekt / "Library.weg")
    s = waehlen(root)
    assert s["entfernbar"]
    assert raeum(s, tmp_path / "rt")
    assert not (projekt / "Library.weg").exists()


@pytest.mark.parametrize("zusatz", [".weg", ".raeumen"])
@pytest.mark.parametrize("einheit,ignore,schuetzt", [
    ("Library", b"Library/\n", False),
    ("Builds", b"Builds/\n", False),
    ("Library", b"", True),
    ("Unbekannt", b"Unbekannt/\n", True),
])
def test_rest2_cache_rest_kein_eigener_beleg(probe, zusatz, einheit, ignore, schuetzt):
    # E3-9 / Auftrag 2; naechster vor3_weg_ignore prueft Auswahl, nicht Beleg-Lesung.
    root, projekt = probe
    datei(root / ".gitignore", ignore)
    rest = projekt / (einheit + zusatz)
    datei(rest / "beleg.bin", b"_runtime/probe/Library")
    b = mr.Belege()
    mr.arbeitsbelege_lesen(root, b)
    assert b.projekt_genannt(projekt) is schuetzt


def test_rest3_git_blob_blockweise(repos, monkeypatch):
    # E3-9 / Auftrag 3; naechster e3_3_normaler_name_erlaubt_geteilten_schluessel_blob
    # prueft erlaubte Namen, nicht maximale Lesegroesse und Ueberlappung.
    p = repos[0][0]
    payload = b"!" * (mr.BLOCK - 12) + b"_runtime/probe/Library " + b"?" * mr.BLOCK
    datei(p / "gross.bin", payload)
    g(p, "add", "gross.bin")
    g(p, "commit", "-m", "grosser Block")
    oid = g(p, "rev-parse", "HEAD:gross.bin").decode().strip()
    from subprocess import Popen as popen_blob_blockprobe
    gelesen = []
    class Rohr:
        def __init__(self, rohr):
            self.rohr = rohr
        def read(self, n=-1):
            gelesen.append(n)
            assert 0 < n <= mr.BLOCK, "Git-Inhalt wird vollstaendig statt blockweise gelesen"
            return self.rohr.read(n)
        def __getattr__(self, name):
            return getattr(self.rohr, name)
    def starten(*a, **k):
        assert k.pop("creationflags") == (subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        proc = popen_blob_blockprobe(
            *a, **k, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        proc.stdout = Rohr(proc.stdout)
        return proc
    monkeypatch.setattr(mr.subprocess, "Popen", starten)
    b = mr.Belege()
    for _oid, bloecke in mr._blobs(p, [oid]):
        for block in bloecke:
            b.lesen(block)
    assert len(gelesen) >= 3 and b.projekt_genannt(Path("_runtime/probe"))
    # Auch Lesarten sind ein Strom, kein Set voller Textkopien.
    lesarten = mr.text_lesarten(b"a%00b")
    assert iter(lesarten) is lesarten
    assert list(lesarten)


@pytest.mark.parametrize("fehler,anzahl,erfolg", [
    ("cannot lock ref 'refs/remotes/origin/main': is at abc but expected def", 2, True),
    ("cannot lock ref 'refs/remotes/origin/main': File exists", 4, False),
    ("Could not resolve host", 1, False),
])
def test_rest4_fetch_ref_sperre_wiederholung(repos, monkeypatch, fehler, anzahl, erfolg):
    # E3-4 / Auftrag 4; naechster belege_unlesbar_sperrt: bisher kein Ref-Lock-Retry.
    original = mr.git
    aufrufe, pausen = [], []
    def git(repo, *args):
        if args == ("fetch", "origin"):
            aufrufe.append(args)
            if not erfolg or len(aufrufe) == 1:
                raise mr.NichtPruefbar(fehler)
        return original(repo, *args)
    monkeypatch.setattr(mr, "git", git)
    monkeypatch.setattr(mr.time, "sleep", pausen.append)
    if erfolg:
        mr.belege_bauen(repos[:1], [], {}, gh=github_leer, jetzt=NOW)
    else:
        with pytest.raises(mr.NichtPruefbar, match=fehler):
            mr.belege_bauen(repos[:1], [], {}, gh=github_leer, jetzt=NOW)
    assert len(aufrufe) == anzahl
    assert pausen == [0.2] * (anzahl - 1)


def test_rest5_behalten_ticketwurzel(auswahl_welt):
    # E3-8/9 / Auftrag 5; naechster e3_9_uebersprungen_je_ticket_grund_mit_drei_beispielen
    # prueft nur BEHALTEN unterhalb der Ticket-Wurzel.
    root, runs = auswahl_welt
    datei(root / "BEHALTEN")
    datei(runs[0] / "BEHALTEN")
    s = waehlen(root)
    assert not s["entfernbar"]
    assert [e["pfad"] for e in s["uebersprungen"] if e["grund"] == "BEHALTEN"] == [str(root)]


@pytest.mark.parametrize("phase", ["quellen", "loeschen"])
@pytest.mark.parametrize("fehler", [MemoryError("Speicher erschoepft"), RuntimeError("unerwartet")])
def test_rest6_main_unerwartet_json_stoppt(auswahl_welt, tmp_path, monkeypatch, capsys, fehler, phase):
    # E3-4/9 / Auftrag 6; naechster vor8_nachlesefehler: nur NichtPruefbar.
    root, runs = auswahl_welt
    monkeypatch.setattr(mr, "umgebung", lambda *a, **k: ({"42": [root]}, [], tmp_path / "rt", M1, True))
    monkeypatch.setattr(mr, "prozess_schnappschuss", list)
    aufrufe = []
    def kaputt(*a, **k):
        aufrufe.append(phase)
        raise fehler
    if phase == "quellen":
        monkeypatch.setattr(mr, "belege_bauen", kaputt)
        monkeypatch.setattr(mr, "_datei_loeschen", lambda *a: pytest.fail("Loeschen nach Fehler"))
    else:
        datei(runs[0] / "zweite.bin", gross=True)
        original = mr.lauf
        monkeypatch.setattr(mr, "lauf", lambda *a, **k: original(*a, jetzt=NOW, **k))
        monkeypatch.setattr(mr, "belege_bauen", lambda *a, **k: mr.Belege())
        monkeypatch.setattr(mr, "_datei_loeschen", kaputt)
    assert mr.main(["--ausfuehren", "--json"]) == 1
    assert aufrufe == [phase], "Nach dem ersten Fehler darf keine weitere Loeschung beginnen"
    r = json.loads(capsys.readouterr().out)
    assert not r["geraeumt"] and any(str(fehler) in w for w in r["warnungen"])
    assert (runs[0] / "roh.bin").exists()


def test_vor4_bericht_je_einheit(probe, tmp_path):
    # E3-10; naechster e3b_liste_und_trockenlauf_gruppieren: keine Loeschung.
    root, projekt = probe
    datei(projekt / "Library/b.bin")
    s = waehlen(root)
    r = mr.lauf({"42": [root]}, [], tmp_path / "rt", ausfuehren=True,
                orte=M1, kern=True, schnappschuss=list, jetzt=NOW)
    assert r["geprueft"] and len(r["geraeumt"]) == 1
    e = r["geraeumt"][0]
    assert e["nr"] == "42" and e["anzahl"] == s["anzahl"] and e["bytes"] == s["bytes"]
    assert e["einheit"] == str(projekt / "Library")


@pytest.mark.parametrize("quelle", ["direkt", "datei"])
def test_vor6_einzelnes_nul_alle_lesarten(tmp_path, quelle):
    # E3-2/3/9; naechster n6_trennung_kennungen_hashes: kein einzelnes ASCII-NUL.
    a, c = "ab" * 32, "cd" * 32
    text = (a + "\x00" + c + " _runtime/pro\x00be/Library").encode()
    b = mr.Belege()
    bloecke = [text] if quelle == "direkt" else mr._text_datei(datei(tmp_path / "beleg.txt", text))
    for block in bloecke:
        b.lesen(block)
    assert b.hash_genannt(a) and b.hash_genannt(c)
    assert b.projekt_genannt(Path("_runtime/probe"))


def test_vor8_nachlesefehler_exit1(auswahl_welt, tmp_path, monkeypatch, capsys):
    # E3-4; naechster audit_belege_nach_hash_neu_lesen: kein CLI-Exit.
    root, runs = auswahl_welt
    anzahl = 0
    def lesen(*a, **k):
        nonlocal anzahl
        anzahl += 1
        if anzahl == 2:
            raise mr.NichtPruefbar("Nachlesen offline")
        return mr.Belege()
    monkeypatch.setattr(mr, "belege_bauen", lesen)
    monkeypatch.setattr(mr, "prozess_schnappschuss", list)
    monkeypatch.setattr(mr, "umgebung", lambda *a, **k: ({"42": [root]}, [], tmp_path / "rt", M1, True))
    assert mr.main(["--ausfuehren", "--json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert not r["geraeumt"] and any("Nachlesen offline" in w for w in r["warnungen"])
    assert (runs[0] / "roh.bin").exists()


def test_vor9_bruchteile_gleiche_art(auswahl_welt):
    # E3-1; naechster e3_1_art_kennung_zwei_juengste: nur ganze Sekunden.
    root, runs = auswahl_welt
    for i, p in enumerate(runs):
        p.rename(p.with_name(p.name.replace("Z-", f".{i+1}Z-")))
    s = waehlen(root)
    assert s["anzahl"] == 1 and not s["fehler"]


@pytest.mark.parametrize("engine", [False, True])
def test_vor10_kopiemarker_zuletzt(auswahl_welt, tmp_path, monkeypatch, engine):
    # E3-7; naechster plan_abbruch_mittendrin_zweiter_lauf: keine Spielkopie.
    root, runs = auswahl_welt
    kopie = runs[0] / "spiel"
    marker = datei(kopie / ("Engine/marker.bin" if engine else "UnityPlayer.dll"))
    if engine:
        datei(kopie / "spiel.exe")
    datei(kopie / "z.bin")
    original = mr._datei_loeschen
    def loeschen(p, neu, sig):
        if p.name == "z.bin":
            raise KeyboardInterrupt("Abbruch")
        return original(p, neu, sig)
    monkeypatch.setattr(mr, "_datei_loeschen", loeschen)
    with pytest.raises(KeyboardInterrupt):
        raeum(waehlen(root), tmp_path / "rt")
    assert marker.exists()
    assert any(d["pfad"] == str(kopie / "z.bin") for d in waehlen(root)["entfernbar"])


# Letzte Audit-Runde / notwendigkeit: muss. Betroffen: messdaten_raeumen.py,
# diese Tests, Test-Starthelfer in ticket_sitzung_fremd/worker_orte_raeumen,
# 11c/11p; Aufrufer unveraendert, weitere Abhaengigkeiten leer.
# Vorab gefangene Fehler (1-6): fehlende Stash-Eltern, relative Prozesspfade,
# verschwundene Ticketwurzel sperrt global, Nachlese erfindet Kennungen,
# Backslash-u-Ordner verliert Beleg, unmarkierte lokale Quellen fehlen.
@pytest.mark.parametrize("elternteil", [2, 3])
def test_n8_stash_eltern_belege(repos, elternteil):
    # E3-9/Belegquellen; naechster n7_git_zusaetzliche_staende: nur Stash-Baum,
    # hier liegt der einzige Verweis im Index-Elternteil oder unversioniert.
    repo = repos[0][0]
    beleg = b"_runtime/nur_eltern/Library 20200101T120000"
    if elternteil == 2:
        datei(repo / "main.txt", beleg)
        g(repo, "add", "main.txt")
        datei(repo / "main.txt", b"Arbeitsbaum ohne Verweis")
    else:
        datei(repo / "unversioniert.txt", beleg)
    g(repo, "stash", "push", "--include-untracked")
    b = mr.belege_bauen(repos[:1], [], {}, gh=github_leer, jetzt=NOW)
    assert b.projekt_genannt(repo / "_runtime/nur_eltern")
    assert b.genannt({"20200101T120000"})


def test_n8_relative_prozesspfade(auswahl_welt, monkeypatch):
    # E3-6/abgeschlossen; naechster n4_prozess_ende: nur absolute Argumente.
    import psutil
    root, runs = auswahl_welt
    rel = runs[0].relative_to(root).as_posix()
    class Prozess:
        def name(self):
            return "python.exe"
        def cwd(self):
            return str(root)
        def exe(self):
            return str(root.parent / "python.exe")
        def cmdline(self):
            return ["python", "auswerten.py", rel]
    monkeypatch.setattr(psutil, "process_iter", lambda: iter([Prozess()]))
    ps = mr.prozess_schnappschuss()
    s = mr.auswahl("42", [root], mr.Belege(), {}, jetzt=NOW, prozesse=ps)
    assert not s["entfernbar"] and not s["fehler"]
    assert ps[0]["arbeitsordner"] == str(root)
    # Auch ein relativer Schalterwert wird gegen denselben Arbeitsordner gelesen.
    ps[0]["pfade"][-1] = "--output=" + rel
    assert mr._nennt(ps[0], runs[0])
    assert not mr._nennt(ps[0], runs[0].with_name(runs[0].name + "_nachbar"))


@pytest.mark.parametrize("phase", ["arbeit", "links", "auswahl", "git"])
@pytest.mark.parametrize("unter_runtime", [False, True])
def test_n8_verschwundenes_ticket_faellt_heraus(auswahl_welt, tmp_path, monkeypatch, phase, unter_runtime):
    # E3-4/6, Plan: nicht ausfuehrbar != loeschen; naechster n3_linkeintrag_neulesen
    # prueft einen Eintrag, hier verschwindet die gesamte Ticketwurzel.
    root, _ = auswahl_welt
    ticket = tmp_path / "43"
    ticket.mkdir()
    g(ticket, "init", "-b", "main")
    weg = ticket / "_runtime" if unter_runtime else ticket
    datei(weg / "beleg.txt", b"Text")
    verschoben = tmp_path / "geschlossen"
    name = {"arbeit": "arbeitsbelege_lesen", "links": "linkziele_lesen", "auswahl": "auswahl", "git": "git"}[phase]
    ziel_funktion = getattr(mr, name)
    def waehrenddessen(*args, **kwargs):
        trifft = (str(args[0]) == "43" if phase == "auswahl" else
                  weg in args[0] if phase == "links" else Path(args[0]) == weg)
        if trifft and ticket.exists():
            ticket.rename(verschoben)
        return ziel_funktion(*args, **kwargs)
    monkeypatch.setattr(mr, name, waehrenddessen)
    r = mr.lauf({"42": [root], "43": [weg]}, [], tmp_path / "rt",
                schnappschuss=list, jetzt=NOW)
    assert r["geprueft"] and not r["warnungen"]
    assert r["eintraege"]["42"]["anzahl"] > 0
    assert "43" not in r["eintraege"]


@pytest.mark.parametrize("art", ["lauf", "cache", "elternlauf"])
def test_n8_liste_nachlese_gleiche_kennungen(request, tmp_path, art):
    # E3-9/Plan Kennung: nur Laufordner, nicht beliebige Datei-Stempel.
    # Naechster n4_nachlese_einmal zaehlt Aufrufe, prueft nicht Listen-Paritaet.
    if art == "lauf":
        root, runs = request.getfixturevalue("auswahl_welt")
        ort = runs[0]
    else:
        root, projekt = request.getfixturevalue("probe")
        ort = projekt / "Library"
        if art == "elternlauf":
            runs = [root / "messprotokoll" / f"2020010{i}T120000Z" for i in (1, 2, 3)]
            for run in runs:
                datei(run / "klein.bin")
            ziel = runs[0] / "projekt"
            projekt.rename(ziel)
            projekt = ziel
            ort = projekt / "Library"
    stempel = "20210101T120000"
    datei(ort / (stempel + ".bin"))
    if art == "elternlauf":
        # Der umliegende Lauf darf auch eine Kennung ausserhalb des Projekts haben.
        datei(runs[0] / stempel / "klein.bin")
    datei(root / "nachweis.txt", stempel.encode())
    b = mr.Belege()
    mr.arbeitsbelege_lesen(root, b)
    s = waehlen(root, b)
    assert bool(s["entfernbar"]) is (art != "elternlauf")
    r = mr.lauf({"42": [root]}, [], tmp_path / ("rt-" + art), ausfuehren=True,
                orte=M1, kern=True, schnappschuss=list, jetzt=NOW)
    assert r["geprueft"] and not r["warnungen"]
    # V7: Planpunkt 4 zaehlt Berichtseinheiten, Dateien stehen im Protokoll.
    assert sum(e["anzahl"] for e in r["geraeumt"]) == s["anzahl"]
    assert r["eintraege"]["42"]["anzahl"] == s["anzahl"]


@pytest.mark.parametrize("ref", [r"messprotokoll\u2024_lauf\projekt\Library",
                                  r"messprotokoll\u002fprojekt\Library"])
def test_n8_backslash_u_beide_lesarten(probe, ref):
    # E3-9; naechster n6_verschachtelte_pfad_escapes kennt nur Unicode-Escapes,
    # nicht den echten Ordnernamen uXXXX mit Windows-Pfadtrenner davor.
    root, projekt = probe
    ordner = "u2024_lauf" if "u2024" in ref else "u002fprojekt"
    ziel = root / "messprotokoll" / ordner
    if "u2024" in ref:
        ziel /= "projekt"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    projekt.rename(ziel)
    b = mr.Belege()
    b.lesen(ref)
    assert not waehlen(root, b)["entfernbar"]
    if "u002f" in ref:
        assert b.projekt_genannt(root / "messprotokoll/projekt")


def test_n8_lokale_ticketnummer_als_quelle(probe, tmp_path, monkeypatch, grundkopie_alt):
    # E3-9/Plan --nr begrenzt nie Belege; naechster plan_cli_orte_nur_rts_br_nummern
    # hat keinen vorhandenen unmarkierten RTS-BR-Ordner mit fremdem Projekt-Verweis.
    from types import SimpleNamespace

    import orca_ticket
    import wurzeln
    root, _ = probe
    fremd = tmp_path / "fremd"
    ort = fremd / "RTS-BR/42"
    ort.parent.mkdir(parents=True)
    root.rename(ort)
    quelle = fremd / "RTS-BR/43"
    quelle.mkdir()
    g(quelle, "init", "-b", "main")
    datei(quelle / "beleg.txt", b"_runtime/probe/Library")
    monkeypatch.setattr(wurzeln, "systemorte", lambda: SimpleNamespace(
        fremd_ordner=fremd, arbeitsordner_dach=tmp_path / "steuer", hauptordner=tmp_path / "haupt"))
    monkeypatch.setattr(orca_ticket, "raeum_liste_lesen", lambda: M1)
    monkeypatch.setattr(orca_ticket, "kern_raeum_orte_eingebaut", lambda: True)
    grundkopie_alt(fremd / "RTS-BR")
    tickets, _, _, _, _ = mr.umgebung(gh=lambda _: [{"number": 42, "labels": [{"name": "projekt:RTS-BR"}]}])
    assert set(tickets) == {"42", "43"}
    r = mr.lauf(tickets, [], tmp_path / "rt", gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert r["geprueft"] and set(r["eintraege"]) == {"42"}
    assert r["eintraege"]["42"]["anzahl"] == 0
    # Eine unbelegte Quelle ohne Zugriff bleibt global gesperrt, nie wegfiltern.
    def unlesbar(p, *args, **kwargs):
        if Path(p) == quelle:
            raise PermissionError("Quelle gesperrt")
        return mr.Belege()
    monkeypatch.setattr(mr, "arbeitsbelege_lesen", unlesbar)
    r = mr.lauf(tickets, [], tmp_path / "rt2", gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not r["eintraege"]["42"]["entfernbar"] and r["warnungen"]


def test_n8_snapshot_eltern_nur_einmal(probe, monkeypatch):
    # E3-9/Tempo Auftrag 6; naechster plan_inventar_ein_durchgang prueft Inventar,
    # nicht den wiederholten Einheiten-/Projekt-Schnappschuss.
    _, projekt = probe
    for i in range(8):
        datei(projekt / "Library" / str(i) / "cache.bin")
    ort_pruefen = mr._messdaten_ort
    aufrufe = []
    def zaehlen(wurzel, rel, **kwargs):
        aufrufe.append((wurzel, rel))
        return ort_pruefen(wurzel, rel, **kwargs)
    monkeypatch.setattr(mr, "_messdaten_ort", zaehlen)
    stand = mr._snapshot(projekt)
    assert "Library/7/cache.bin" in stand
    assert len(aufrufe) == 1
    # Ein Link in den Eltern bleibt auch bei der schnelleren Lesung gesperrt.
    link = projekt.parent / "verweis"
    link_anlegen(link, projekt)
    with pytest.raises(mr.NichtPruefbar):
        mr._snapshot(link / "Library")


# Vierter Audit / notwendigkeit: muss. Betroffen: messdaten_raeumen.py,
# diese Tests und 11c/11p; Abhaengigkeiten: belege_bauen/auswahl/main,
# Aufrufer ticket_sitzung/worker_orte_raeumen unveraendert; sonst leer.
# Vorab gefangene Fehler: detached HEADs/Stash fehlen als Belegquelle,
# dotnet-Engine baut unbemerkt, lokaler Protokoll-Ausfall wirft statt JSON.
@pytest.mark.parametrize("quelle", ["head", "worktree", "stash"])
def test_n7_git_zusaetzliche_staende(repos, tmp_path, monkeypatch, quelle):
    # E3-2/4/9, Auftrag 1. Naechster: e3_4_refs_nur_offene_zweige_feste_commits;
    # neu: kein Zweig zeigt auf den Beleg, bei Stash auch aelterer Reflog-Eintrag.
    repo = repos[0][0]
    if quelle == "worktree":
        ort = tmp_path / "losgeloest"
        g(repo, "worktree", "add", "--detach", str(ort), "main")
    else:
        ort = repo
        if quelle == "head":
            g(repo, "checkout", "--detach")
    for i in (1, 2):
        datei(ort / "beleg.txt", f"2020010{i}T120000 _runtime/probe{i}/Library".encode())
        g(ort, "add", ".")
        if quelle == "stash":
            g(ort, "stash", "push", "-m", f"Beleg {i}")
        else:
            g(ort, "commit", "-m", f"Beleg {i}")
    erwartet = (g(repo, "reflog", "show", "--format=%H", "refs/stash").decode().splitlines()
                if quelle == "stash" else [g(ort, "rev-parse", "HEAD").decode().strip()])
    original, trees = mr.git, []
    def git(p, *args):
        if args[0] == "ls-tree":
            trees.append(args[-1])
            assert len(args[-1]) == 40 and all(c in "0123456789abcdef" for c in args[-1])
            # Ab hier duerfen die beweglichen Namen den vorher eingefrorenen
            # Stand nicht mehr aendern (nur eigene Wegwerf-Repos).
            if len(trees) == 1:
                if quelle == "stash":
                    g(repo, "stash", "clear")
                else:
                    g(ort, "checkout", "--detach", "main")
        return original(p, *args)
    monkeypatch.setattr(mr, "git", git)
    b = mr.belege_bauen(repos[:1], [], {}, gh=github_leer, jetzt=NOW)
    assert set(erwartet) <= set(trees)
    assert "20200102T120000" in b.kennungen
    assert b.projekt_genannt(repo / "_runtime/probe2")
    if quelle == "stash":
        assert "20200101T120000" in b.kennungen
        assert b.projekt_genannt(repo / "_runtime/probe1")


@pytest.mark.parametrize("tool", ["UnrealBuildTool.dll", "AutomationTool.dll", "unlesbar", "anderes.dll"])
def test_n7_dotnet_engine_sperre(auswahl_welt, monkeypatch, tool):
    # E3-5, Auftrag 2. Naechster: e3_5_prozess_feldrechte_zaehlen_ohne_open_files;
    # neu: dotnet-Host statt Engine-Namen, auch mit nur unlesbarem Aufruf.
    import psutil
    root, _ = auswahl_welt
    class Prozess:
        def name(self):
            return "dotnet.exe"
        def cwd(self):
            return str(root)
        def exe(self):
            return "C:/dotnet/dotnet.exe"
        def cmdline(self):
            if tool == "unlesbar":
                raise psutil.AccessDenied()
            return [self.exe(), f"C:/Unreal/{tool}", f"-project={root}/spiel.uproject"]
    monkeypatch.setattr(psutil, "process_iter", lambda: iter([Prozess()]))
    ps = mr.prozess_schnappschuss()
    s = mr.auswahl("42", [root], mr.Belege(), {}, jetzt=NOW, prozesse=ps)
    assert s["prozess_nicht_lesbar"] == int(tool == "unlesbar")
    assert bool(s["entfernbar"]) is (tool == "anderes.dll")
    assert not s["fehler"]
    # Lesbarer fremder Build sperrt nicht jedes Ticket; unlesbarer bleibt sicher.
    assert mr.engine_haelt(ps, [root.parent / "anderes-ticket"]) is (tool == "unlesbar")


def test_n7_main_lokaler_protokollfehler(tmp_path, monkeypatch, capsys):
    # E3-10, Auftrag 3. Naechster: n6_protokoll_abbruch_teilerfolg;
    # neu: echter Protokoll-Schreibfehler bereits in umgebung vor lauf().
    class PlatteVoll:
        def write(self, text):
            raise OSError("Platte voll beim Wiederanlauf")
    def umgebung(*a, **kw):
        p = mr.Protokoll.__new__(mr.Protokoll)
        p.f = PlatteVoll()
        p.zeile(phase="start")
    monkeypatch.setattr(mr, "umgebung", umgebung)
    monkeypatch.setattr(mr, "lauf", lambda *a, **kw: pytest.fail("Kein Lauf nach Protokollfehler"))
    assert mr.main(["--ausfuehren", "--json"]) == 1
    ausgabe = capsys.readouterr()
    r = json.loads(ausgabe.out)
    assert r["geraeumt"] == [] and not r["eintraege"]
    assert "Platte voll beim Wiederanlauf" in str(r["warnungen"])
    assert not ausgabe.err


# Dritter Audit / notwendigkeit: muss. Betroffen: messdaten_raeumen.py,
# diese Tests und 11c/11p; Konsumenten unveraendert, weitere Aenderungen leer.
# Vorab gefangene Fehler: verschmolzene Kennungen/Hashes, Grossschreibung,
# Cursor-Ueberlappung, verlorene Teilloeschungen, Ausgabe-Encoding,
# Probe-Kopien namens engine_* und Unicode-/Escape-Pfadschutz.
# Naechste Tests: n5_ascii_quellen (keine getrennten Werte),
# e3_4_github_abschnitte_und_fortschritt (keine Seite VOR Cursor),
# e3_10_protokoll_nicht_schreibbar_loescht_nichts (kein Teilerfolg),
# plan_cli_json_trockenlauf_und_liste (kein Encoding),
# e3b_keine_arbeitsprojekte (keine Kopie), n5_schreibweisen (keine Escapes).
@pytest.mark.parametrize("trenner", ["–", "…", "\x00\x00", "%E2%80%93", "%00%00"])
@pytest.mark.parametrize("utf16", [False, True])
def test_n6_trennung_kennungen_hashes(trenner, utf16):
    # E3-2/3: beide Werte bleiben einzeln auffindbar, nicht verschmolzen.
    a, b = "20261225T160136", "20261225T170000"
    text = a + trenner + b + " " + "a" * 64 + trenner + "b" * 64
    belege = mr.Belege()
    belege.lesen(text.encode("utf-16-le") if utf16 else text.encode("utf-8"))
    assert {a, b} <= belege.kennungen
    assert {"a" * 64, "b" * 64} <= belege.summen


def test_n6_messprotokoll_gross(welt):
    # Plan: aeusserster Lauf unter messprotokoll, ohne Fallunterscheidung.
    root, _ = welt
    (root / "messprotokoll").rename(root / "MeSsPrOtOkOlL")
    ds, ls, _ = mr.inventar(root)
    assert len(ls) == 3 and all(d.lauf for d in ds)


@pytest.mark.parametrize("ort", ["_runtime", "messprotokoll"])
@pytest.mark.parametrize("name", ["engine_unity", "engine_unreal"])
def test_n6_engine_probe_kopie(probe, ort, name):
    # E3-9: nur Arbeitsprojekte DIREKT an der Wurzel sind ausgeschlossen.
    root, projekt = probe
    neu = root / ort / "vergleich" / name
    neu.parent.mkdir(parents=True, exist_ok=True)
    projekt.rename(neu)
    assert waehlen(root)["anzahl"] == 1


@pytest.mark.parametrize("name", ["pröbe", "pro\u0308be"])
def test_n6_sonderzeichen_bleiben(probe, name):
    # E3-9, Auftrag 7: unabhaengig von Unicode-Normalform nie raeumen.
    root, projekt = probe
    neu = projekt.with_name(name)
    projekt.rename(neu)
    s = waehlen(root)
    assert not s["entfernbar"]
    assert "Sonderzeichen im Pfad" in s["schutz"]


@pytest.mark.parametrize("ref", [r"_runtime\u002Fprobe", "_runtime&#47;probe",
    "_runtime&#x2F;probe", "_runtime&sol;probe", r"_runtime%5Cu0026sol;probe"])
def test_n6_verschachtelte_pfad_escapes(probe, ref):
    # E3-9: Unicode-/HTML-Escapes, auch URL -> Unicode -> HTML.
    root, _ = probe
    b = mr.Belege()
    b.lesen(ref)
    assert not waehlen(root, b)["entfernbar"]


def test_n6_cursor_ueberlappung(repos):
    # E3-4: volle alte Ueberlappungsseite ist kein Stillstand.
    calls = []
    def gh(url):
        if "issues/comments?" not in url:
            return github_leer(url)
        calls.append(url)
        assert len(calls) <= 4
        if len(calls) == 1:
            return [{"body": "erster", "updated_at": "2020-01-02T00:00:01Z"}] * 100
        if len(calls) == 2:
            return [{"body": "alt", "updated_at": "2020-01-02T00:00:00Z"}] * 100
        assert "page=2" in url and "since=2020-01-02T00:00:00Z" in url
        return [{"body": "20200109T120000", "updated_at": "2020-01-02T00:00:02Z"}]
    b = mr.belege_bauen(repos[:1], [], {}, gh=gh, jetzt=NOW)
    assert "20200109T120000" in b.kennungen


@pytest.mark.parametrize("fehler", ["fsync", "write_und_close"])
def test_n6_protokoll_abbruch_teilerfolg(probe, repos, tmp_path, monkeypatch, capsys, fehler):
    # E3-10: echte Loeschphase, Protokoll-Ausfall nach erster Loeschung.
    root, projekt = probe
    datei(projekt / "Library/zweite.bin")
    unlink, fsync = mr._datei_loeschen, mr.os.fsync
    entfernt = []
    def loeschen(*a):
        unlink(*a)
        entfernt.append(a[0])
    def voll(fd):
        if entfernt:
            raise OSError("Platte voll")
        return fsync(fd)
    monkeypatch.setattr(mr, "_datei_loeschen", loeschen)
    if fehler == "fsync":
        monkeypatch.setattr(mr.os, "fsync", voll)
    else:
        init = mr.Protokoll.__init__
        class VollePlatte:
            def __init__(self, f):
                self.f = f
            def write(self, text):
                if entfernt:
                    raise OSError("Platte voll")
                return self.f.write(text)
            def flush(self):
                return self.f.flush()
            def fileno(self):
                return self.f.fileno()
            def close(self):
                self.f.close()
                raise OSError("Platte voll beim Schliessen")
        def protokoll_init(self, *a, **kw):
            init(self, *a, **kw)
            self.f = VollePlatte(self.f)
        monkeypatch.setattr(mr.Protokoll, "__init__", protokoll_init)
    monkeypatch.setattr(mr, "umgebung", lambda *a, **kw:
        ({"42": [root]}, repos[:1], tmp_path / "rt", M1, True))
    original = mr.lauf
    monkeypatch.setattr(mr, "lauf", lambda *a, **kw:
        original(*a, **kw, gh=github_leer, schnappschuss=list, jetzt=NOW))
    assert mr.main(["--ausfuehren", "--json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert len(entfernt) == len(r["geraeumt"]) == 1
    # V7: Planpunkt 4: Einzelliste nur im Protokoll, Bericht je Einheit.
    assert r["geraeumt"][0]["anzahl"] == 1
    assert r["geraeumt"][0]["bytes"] >= 0
    assert Path(r["geraeumt"][0]["einheit"]) == projekt / "Library"
    zeilen = [json.loads(z) for z in next((tmp_path / "rt").glob("*.jsonl")).read_text().splitlines()]
    assert any(z["phase"] == "vor_loeschen" and Path(z["pfad"]).name == entfernt[0].name for z in zeilen)
    assert "Platte voll" in str(r["warnungen"])
    assert len(list((projekt / "Library.weg").rglob("*.*"))) == 1


def test_n6_ausgabe_utf8(monkeypatch, tmp_path):
    # Plan CLI: cp1252 und nicht darstellbare Pfade duerfen nicht abbrechen.
    import io
    import sys
    puffer = io.BytesIO()
    stream = io.TextIOWrapper(puffer, encoding="ascii")
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(mr, "umgebung", lambda *a, **kw: ({}, [], tmp_path, [], False))
    monkeypatch.setattr(mr, "lauf", lambda *a, **kw: {"ausfuehren": False,
        "eintraege": {}, "warnungen": ["pröbe\udcff"], "geprueft": True})
    assert mr.main([]) == 0
    stream.flush()
    assert stream.encoding == "utf-8" and stream.errors == "backslashreplace"
    assert "pröbe".encode() in puffer.getvalue()


# Zweiter Audit: Fehler vorab: NUL in UTF-8 verliert Kennungen, Windows-
# Pfade mit t/n/r verlieren Projektbelege; .weg verliert Namensschutz;
# Git-loser Nachbar sperrt Ticket; Rueckrename veraltet Eltern-Snapshot;
# Readonly wird nicht erneut versucht. Je Gruppe E3-9 bzw. Plan E3 Schritte 3/4.
# Naechste Tests: n4_text_decoder (nur Arbeitsdatei), n4_pfad_grenzen
# (keine neuen Schreibweisen), n4_weg_wiederanlauf_schutz (kein Beleg),
# n4_projekt_und_lauf_derselbe_lauf (kein Builds-Rest),
# e3_10_unlink_fehler_steht_im_protokoll (kein erfolgreicher Retry).
@pytest.mark.parametrize("quelle", ["git", "arbeit"])
@pytest.mark.parametrize("kodierung", ["nul", "auffuellung", "utf16", "utf16le", "umlaut"])
def test_n5_ascii_quellen(repos, tmp_path, monkeypatch, quelle, kodierung):
    # NUL/UTF-16 muessen im ERSTEN Block liegen: genau dort entschied der
    # alte Decoder die falsche Kodierung. Nur der Umlautfall teilt ein Zeichen.
    monkeypatch.setattr(mr, "BLOCK", 34 if kodierung == "umlaut" else 512)
    text = "x" * 32 + "ö _runtime/pröbe/Library 20200101T120000 " + "a" * 64
    roh = text.encode("utf-8")
    if kodierung == "nul":
        roh = roh.replace(b"2020", b"20\x0020")
    elif kodierung == "auffuellung":
        roh += b"\x00" * 70
    elif kodierung.startswith("utf16"):
        roh = text.encode("utf-16" if kodierung == "utf16" else "utf-16-le")
    repo = repos[0][0]
    datei(repo / "beleg.txt", roh)
    if quelle == "git":
        g(repo, "add", ".")
        g(repo, "commit", "-m", "ASCII Beleg")
        b = mr.belege_bauen(repos[:1], [], {}, gh=github_leer, jetzt=NOW)
    else:
        b = mr.Belege()
        mr.arbeitsbelege_lesen(repo, b)
    assert b.genannt({"20200101T120000"})
    assert b.hash_genannt("a" * 64)
    # V7: Auftrag 7 ersetzt Unicode-Schluessel durch fail-closed Schutz;
    # nicht ASCII-normalisieren, sondern ausdruecklich nicht pruefbar melden.
    with pytest.raises(mr.NichtPruefbar, match="Sonderzeichen im Pfad"):
        b.projekt_genannt(tmp_path / "_runtime/pröbe")


@pytest.mark.parametrize("ref", [
    r"_runtime\takt\rts_probe", r"_runtime\\takt\\rts_probe",
    r"_runtime\nav\rts_probe",
    "_runtime/takt/rts probe", "_runtime/takt/rts%20probe",
    "_runtime%2Ftakt%2Frts_probe", "_runtime%252Ftakt%252Frts_probe",
    "**_runtime/takt/rts_probe**", "_runtime/takt/rts_probe/*",
    "_runtime/takt/rts_probe:12", "_runtime/takt/rts_probe#L10",
    "_runtime/takt/rts_probe,_runtime/anderes", "_runtime/takt/rts_\nprobe",
    "_runtime/takt/rts_pröbe",
])
def test_n5_schreibweisen_schuetzen_alle_einheiten(probe, ref):
    root, projekt = probe
    neu = root / "_runtime" / ("nav" if "nav" in ref else "takt") / ("rts_pröbe" if "ö" in ref else "rts_probe")
    neu.parent.mkdir(parents=True)
    projekt.rename(neu)
    datei(neu / "Builds/a.bin")
    b = mr.Belege()
    b.lesen(ref)
    assert not waehlen(root, b)["entfernbar"]


# E3-9: n4_pfad_grenzen hat keinen nummerierten Elternpfad; der neue
# Schluesselvergleich darf nicht schon bei _runtime/42 schuetzen.
@pytest.mark.parametrize("ref", ["_runtime", "_runtime/42", "_runtime/42/anderes"])
def test_n5_oberhalb_oder_anderes_projekt(probe, ref):
    root, projekt = probe
    neu = root / "_runtime/42/probe"
    neu.parent.mkdir(parents=True)
    projekt.rename(neu)
    b = mr.Belege()
    b.lesen(ref)
    assert waehlen(root, b)["anzahl"] == 1


@pytest.mark.parametrize("spaet", [False, True])
def test_n5_weg_beleg_schuetzt_rest_und_builds(probe, tmp_path, monkeypatch, spaet):
    root, projekt = probe
    (projekt / "Library").rename(projekt / "Library.weg")
    datei(projekt / "Builds/a.bin")
    if not spaet:
        datei(root / "beleg.txt", b"_runtime/probe/Library/tief/cache.cs")
    else:
        original = mr.auswahl
        def auswahl(*a, **kw):
            s = original(*a, **kw)
            datei(root / "beleg.txt", b"_runtime/probe/Library/tief/cache.cs")
            return s
        monkeypatch.setattr(mr, "auswahl", auswahl)
    r = mr.lauf({"42": [root]}, [], tmp_path / "rt", ausfuehren=True,
        orte=M1, kern=True, schnappschuss=list, jetzt=NOW)
    assert not r["warnungen"], r["warnungen"]
    assert not r["geraeumt"]
    assert (projekt / "Library.weg/tief/cache.cs").exists()
    assert (projekt / "Builds/a.bin").exists()


def test_n5_gitlose_wurzel_nur_selbst_ueberspringen(probe, tmp_path):
    root, _ = probe
    fremd = tmp_path / "ohne_git/_runtime"
    datei(fremd / "unbekannt.bin")
    s = mr.auswahl("42", [fremd, root], mr.Belege(), {}, jetzt=NOW, prozesse=[])
    assert s["anzahl"] == 1
    assert {"pfad": str(fremd), "grund": "ohne Git-Verbindung"} in s["uebersprungen"]
    assert not s["fehler"]
    assert len(raeum(s, tmp_path / "rt")) == 1
    assert (fremd / "unbekannt.bin").exists()


@pytest.mark.parametrize("rest", [False, True])
def test_n5_rueckrename_eltern_snapshot(probe, tmp_path, monkeypatch, rest):
    root, projekt = probe
    runs = [root / f"messprotokoll/{jahr}0101T120000Z" for jahr in (2020, 2021, 2022)]
    for run in runs:
        datei(run / "roh.bin", gross=True)
    projekt.rename(runs[0] / "projekt")
    projekt = runs[0] / "projekt"
    if not rest:
        # Builds bleibt wegen Bildinhalt stehen und wird zurueckbenannt.
        datei(projekt / "Builds/a.bin")
        datei(projekt / "Builds/bild.png")
    s = waehlen(root)
    original, rename = Path.unlink, Path.rename
    def umbenennen(p, ziel):
        result = rename(p, ziel)
        # OS-Naht: Windows kann Elternzeiten verzoegert liefern. Die bekannte
        # eigene Rename-Wirkung wird hier sofort sichtbar, ohne sleep/Timeout.
        info = Path(ziel).parent.stat()
        os.utime(Path(ziel).parent, ns=(info.st_atime_ns, info.st_mtime_ns + 1_000_000))
        return result
    monkeypatch.setattr(Path, "rename", umbenennen)
    def unlink(p, *a, **kw):
        if rest and p.name == "cache.cs":
            raise PermissionError("Test: Rest bleibt")
        return original(p, *a, **kw)
    monkeypatch.setattr(Path, "unlink", unlink)
    ds = raeum(s, tmp_path / "rt")
    assert str(runs[0] / "roh.bin") in {d["pfad"] for d in ds}
    assert not (runs[0] / "roh.bin").exists()


@pytest.mark.parametrize("wirkung", ["erfolg", "gesperrt", "geaendert"])
def test_n5_readonly_retry(probe, tmp_path, monkeypatch, wirkung):
    import stat
    root, projekt = probe
    p = datei(projekt / "Builds/readonly.bin")
    os.chmod(p, stat.S_IREAD)
    original = Path.unlink
    versuche = []
    def unlink(q, *a, **kw):
        if q.name == p.name:
            versuche.append(q.stat().st_mode)
            if len(versuche) == 1 or wirkung == "gesperrt":
                if wirkung == "geaendert":
                    os.chmod(q, stat.S_IWRITE)
                    datei(q, b"neuer Stand")
                    os.chmod(q, stat.S_IREAD)
                raise PermissionError("Test: readonly/gesperrt")
        return original(q, *a, **kw)
    with monkeypatch.context() as m:
        m.setattr(Path, "unlink", unlink)
        ds = raeum(waehlen(root), tmp_path / "rt")
    assert len(versuche) == (1 if wirkung == "geaendert" else 2)
    assert (str(p) in {d["pfad"] for d in ds}) == (wirkung == "erfolg")
    if wirkung != "erfolg":
        assert p.exists() and not p.stat().st_mode & stat.S_IWRITE
        assert "readonly/gesperrt" in next((tmp_path / "rt").glob("*.jsonl")).read_text()
        os.chmod(p, stat.S_IWRITE)  # Wegwerf-Test darf auch auf Windows abgebaut werden.


# E3-9: n4_pfad_grenzen prueft nicht die Schluessellaenge oder einen
# ueber mehrere Bloecke nur durch Satzzeichen unterbrochenen Projektpfad.
@pytest.mark.parametrize("laenge", [160, 161])
def test_n5_langer_projektschluessel(probe, laenge, monkeypatch):
    root, projekt = probe
    # V7: gleiche Grenze/Grenze+1 mit kleiner injizierter Konstante;
    # keine >260-Zeichen-Pfade bei Runner-Grundpfaden bis 120 Zeichen.
    monkeypatch.setattr(mr, "SCHLUESSEL_LAENGE", 16)
    name = "p" * (laenge - 144 - len("runtime"))
    neu = projekt.with_name(name)
    projekt.rename(neu)
    s = waehlen(root)
    assert bool(s["entfernbar"]) == (laenge == 160)
    if laenge == 161:
        assert any("nicht pruefbar" in grund for grund in s["schutz"])


def test_n5_pfad_mit_vielen_trennern_an_blockgrenze(probe, tmp_path, monkeypatch):
    root, projekt = probe
    p = datei(tmp_path / "beleg.txt", b"_runtime/" + b" \n" * 500 + b"probe/Builds/a.bin")
    monkeypatch.setattr(mr, "BLOCK", 34)
    b = mr.Belege()
    for block in mr._text_datei(p):
        b.lesen(block)
    assert b.projekt_genannt(projekt)
    assert not waehlen(root, b)["entfernbar"]


# Nachbesserung: betroffen Modul, diese Tests, Doku 11c/11p; Konsumenten
# ticket_sitzung/orca_ticket/worker/cockpit/lastwaechter unveraendert; sonst leer.
# Fehler vorab / naechster Bestand / Rueckverfolgung stehen je Gruppe.
# E3-9: test_e3b_pfad_schuetzt_ganzen_cache hat nur positive Pfade, keine
# uebergeordneten Platzhalter, Text-Endzeichen oder messprotokoll-Aliase.
@pytest.mark.parametrize("ref,bleibt", [
    ("_runtime", False), ("_runtime/...", False), ("_runtime/…", False),
    # V7: Neuer Plan verlangt den vollstaendigen Projekt-Schluessel,
    # nicht mehr den abgeschnittenen Namen des alten Pfad-Lesers.
    ("_runtime/pro", False),
    # V7: Der Plan schuetzt ausdruecklich auch Namensnachbarn mit gleichem Anfang.
    ("_runtime/probe2/Library", True), ("_runtime/anderes/Library", False),
    ("**_runtime/probe/Library**", True), ("_runtime/probe/Library/*", True),
    *[("_runtime/probe/Library" + ende, True) for ende in
      ("|text", "<text", ">text", '"text', "'text", "`text", "]text", r"\ntext", r"\rtext", r"\ttext")],
])
def test_n4_pfad_grenzen(probe, ref, bleibt):
    root, _ = probe
    b = mr.Belege()
    b.lesen(ref)
    assert bool(waehlen(root, b)["entfernbar"]) != bleibt


def test_n4_messprotokoll_alias(probe):
    root, projekt = probe
    neu = root / "_runtime/42/messprotokoll/probe"
    neu.parent.mkdir(parents=True)
    projekt.rename(neu)
    b = mr.Belege()
    b.lesen("messprotokoll/probe/Library/tief/cache.cs")
    assert not waehlen(root, b)["entfernbar"]


# E3-9: test_n3_text_blockweise_mit_ueberlappung hat nur ASCII-Kennungen;
# hier wird ein mehrbyteiger Projektname genau an der Blockkante zerschnitten.
# Plan-Nachzug: Nicht-ASCII wird entfernt, nicht mehr dekodiert.
@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-16-le", "utf-16-be"])
def test_n4_text_decoder(tmp_path, monkeypatch, encoding):
    monkeypatch.setattr(mr, "BLOCK", 34)
    text = "x" * 21 + " _runtime/pröbe/Library/cache.bin "
    p = datei(tmp_path / "beleg.txt", text.encode(encoding))
    b = mr.Belege()
    for block in mr._text_datei(p):
        b.lesen(block)
    assert "runtimeprbelibrarycachebin" in b.schluessel
    # V7: Auftrag 7 verlangt fuer Unicode-Pfade expliziten Schutz statt
    # eines vermeintlich eindeutigen normalisierten Projekt-Schluessels.
    with pytest.raises(mr.NichtPruefbar, match="Sonderzeichen im Pfad"):
        b.projekt_genannt(tmp_path / "_runtime/pröbe")


# E3-9/M1 Nie Ergebnisse: test_e3b_builds_dateiweise hat nur Endungsschutz;
# hier Namen und unabhaengig davon die Neupruefung einer festen Liste.
@pytest.mark.parametrize("name", ["ergebnis.csv", "beleg_1.dat", "lauf.json.tmp"])
@pytest.mark.parametrize("neupruefung", [False, True])
def test_n4_build_namensschutz(probe, tmp_path, name, neupruefung):
    root, projekt = probe
    p = datei(projekt / "Builds" / name)
    s = waehlen(root)
    if neupruefung:
        info = p.stat()
        key = str(p.parent)
        s["einheiten"][key] = {"snapshot": mr._snapshot(p.parent), "wurzel": str(root),
            "projekt": str(projekt), "projektstand": mr._projekt_snapshot(projekt), "rein": False}
        s["entfernbar"] = [{"pfad": str(p), "rel": p.relative_to(root).as_posix(), "einheit": key,
            "bytes": 3, "logische_bytes": 3, "sha256": __import__("hashlib").sha256(b"roh").hexdigest(),
            "signatur": mr.signatur(info), "grund": "c Build"}]
        assert not raeum(s, tmp_path / "rt")
        assert p.exists()
    else:
        assert str(p) not in {d["pfad"] for d in s["entfernbar"]}


# E3-6: test_e3b_projekt_wettlauf prueft nur nackte Argumente, keine
# Prozess-Pfade vor Satzzeichen; Fortsetzung des Ordnernamens darf nicht passen.
@pytest.mark.parametrize("ende", [",", ";", ")", "]", "|", "=", '"', "'"])
def test_n4_prozess_ende(probe, ende):
    root, projekt = probe
    ps = [{"name": "python", "pfade": [str(projekt) + ende + "text"]}]
    assert not mr.auswahl("42", [root], mr.Belege(), {}, jetzt=NOW, prozesse=ps)["entfernbar"]
    assert not mr._nennt({"pfade": [str(projekt) + "_anderes"]}, projekt)


# E3-9/Abbruch: test_e3b_wiederanlauf_cache hat noch keine geloeschte Datei.
# Ein halber Cache darf niemals wieder als Library sichtbar sein.
@pytest.mark.parametrize("abbruch", ["unlink", "prozessabbruch"])
def test_n4_halber_cache_bleibt_weg(probe, tmp_path, monkeypatch, abbruch):
    root, projekt = probe
    datei(projekt / "Library/zweite.bin")
    s = waehlen(root)
    original = Path.unlink
    n = 0
    def unlink(p, *args, **kw):
        nonlocal n
        if p.name in ("cache.cs", "zweite.bin"):
            n += 1
            assert ".weg" in str(p), "Loeschen begann ohne irreversiblen Cache-Namen"
            if n == 2:
                if abbruch == "prozessabbruch":
                    raise KeyboardInterrupt()
                raise PermissionError("Test: zweite Datei gesperrt")
        return original(p, *args, **kw)
    with monkeypatch.context() as m:
        m.setattr(Path, "unlink", unlink)
        if abbruch == "prozessabbruch":
            with pytest.raises(KeyboardInterrupt):
                raeum(s, tmp_path / "rt")
        else:
            raeum(s, tmp_path / "rt")
    assert not (projekt / "Library").exists()
    assert (projekt / "Library.weg").exists()
    # Wiederanlauf ueber den echten Produktionsweg, nur Wegwerf-Repos/gh-Fake.
    result = mr.lauf({"42": [root]}, [], tmp_path / "rt2", ausfuehren=True,
        orte=M1, kern=True, gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not result["warnungen"], result["warnungen"]
    assert not (projekt / "Library.weg").exists()
    assert not (projekt / "Library").exists()


# E3-9/Punkt 7: naechster test_n4_halber_cache_bleibt_weg hat einen Rest;
# hier Abbruch nach letzter unlink-Datei, und die Sicherheitsgrenzen fuer Reste.
@pytest.mark.parametrize("schutz", ["leer", "engine", "prozess", "link", "behalten", "kein_m1", "quellfehler"])
def test_n4_weg_wiederanlauf_schutz(probe, tmp_path, schutz, monkeypatch):
    root, projekt = probe
    weg = projekt / "Library.weg"
    (projekt / "Library").rename(weg)
    if schutz == "leer":
        (weg / "tief/cache.cs").unlink()
        (weg / "tief").rmdir()
    if schutz == "link":
        ziel = datei(tmp_path / "ziel/datei.bin")
        link_anlegen(weg / "link", ziel.parent)
    if schutz == "behalten":
        datei(weg / "BEHALTEN")
    if schutz == "quellfehler":
        original = Path.open
        def offen(p, *a, **kw):
            if p.name == "beleg.md":
                raise PermissionError("Test: Nachweis nicht lesbar")
            return original(p, *a, **kw)
        steuer = tmp_path / "steuer"
        datei(steuer / "beleg.md")
        monkeypatch.setattr(Path, "open", offen)
    ps = []
    if schutz in ("engine", "prozess"):
        ps = [{"name": "Unity.exe" if schutz == "engine" else "python", "pfade": [str(weg)]}]
    mr.lauf({"42": [root]}, [], tmp_path / "rt", ausfuehren=True,
        orte=[] if schutz == "kein_m1" else M1, kern=True,
        papierordner={"42": [steuer]} if schutz == "quellfehler" else {},
        schnappschuss=lambda: ps, jetzt=NOW)
    assert weg.exists() == (schutz != "leer")
    assert not (projekt / "Library").exists()


# Ablauf/Dauer Punkt 8: test_e3b_lauf_nachlese_cache prueft Schutzwirkung,
# nicht die einmalige Belegpruefung je Einheit (E3-9, keine Zeit-Assertion).
def test_n4_nachlese_einmal(probe, tmp_path, monkeypatch):
    root, projekt = probe
    for n in range(12):
        datei(projekt / f"Library/{n}.bin")
    original = mr.Belege.projekt_genannt
    aufrufe = []
    def genannt(self, p, *a, **kw):
        aufrufe.append(str(p))
        return original(self, p, *a, **kw)
    monkeypatch.setattr(mr.Belege, "projekt_genannt", genannt)
    result = mr.lauf({"42": [root]}, [], tmp_path / "rt", ausfuehren=True,
        orte=M1, kern=True, gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not result["warnungen"], result["warnungen"]
    assert len(aufrufe) == 2  # einmal Auswahl, einmal Nachlese fuer Library
    # V7: Planpunkt 4 ersetzt Dateibericht durch Einheit samt Dateizahl.
    assert len(result["geraeumt"]) == 1 and result["geraeumt"][0]["anzahl"] == 13


# JSON Punkt 9: test_e3b_liste_und_trockenlauf_gruppieren prueft Mengen,
# nicht die unerwuenschte Ausgabe grosser interner Schnappschuesse.
def test_n4_json_ohne_snapshot(probe, tmp_path):
    root, _ = probe
    result = mr.lauf({"42": [root]}, [], tmp_path / "rt", schnappschuss=list, jetzt=NOW)
    assert '"snapshot"' not in json.dumps(result)
    assert '"projektstand"' not in json.dumps(result)


# E3-9/E3-1 Punkt 10: test_e3b_mehrere_einheiten_projektstand hat keinen
# umschliessenden Lauf, dessen Snapshot durch eigenes Raeumen veraltet.
def test_n4_projekt_und_lauf_derselbe_lauf(probe, tmp_path):
    root, projekt = probe
    runs = [root / f"messprotokoll/{jahr}0101T120000Z" for jahr in (2020, 2021, 2022)]
    for run in runs:
        datei(run / "roh.bin", gross=True)
    projekt.rename(runs[0] / "projekt")
    s = waehlen(root)
    ds = raeum(s, tmp_path / "rt")
    assert len(ds) == 2
    assert not (runs[0] / "roh.bin").exists()
    protokoll = next((tmp_path / "rt").glob("*.jsonl")).read_text()
    assert "Stand seit Liste geaendert" not in protokoll


# Quellen Punkt 11: test_e3b_audit_steuerquelle_ohne_runtime hat Git;
# verwaiste Steuerquelle darf ohne Git, aber nie ohne lesbare Dateien gelten.
def test_n4_steuer_ohne_git(probe, tmp_path):
    root, _ = probe
    steuer = tmp_path / "steuer/42"
    datei(steuer / "beleg.md", b"_runtime/probe/Library")
    datei(steuer / "_runtime/ignorieren.md", b"_runtime/anderes/Library")
    b = mr.Belege()
    mr.arbeitsbelege_lesen(steuer, b)
    assert "runtimeprobelibrary" in b.schluessel
    assert "runtimeandereslibrary" not in b.schluessel
    result = mr.lauf({"42": [root]}, [], tmp_path / "rt", papierordner={"42": [steuer]},
        ausfuehren=True, orte=M1, kern=True, schnappschuss=list, jetzt=NOW)
    assert not result["warnungen"], result["warnungen"]
    assert not result["geraeumt"]


# Neue Gruppen beziehen sich auf E3-9 bzw. die E3b-Plan-Saetze.
# Bestand test_plan_umbenennen_scheitert_an_offener_datei testet nur Lauf-Rename;
# neu: Aenderung/Halter ausserhalb der Einheit sperrt das gesamte Projekt.
@pytest.mark.parametrize("nachher", [False, True])
@pytest.mark.parametrize("wirkung", ["datei", "halter", "behalten"])
def test_e3b_projekt_wettlauf(probe, tmp_path, nachher, wirkung):
    root, projekt = probe
    datei(projekt / "obj/zweite.bin")
    s = waehlen(root)
    aufrufe = 0
    def ps():
        nonlocal aufrufe
        aufrufe += 1
        if aufrufe == (2 if nachher else 1):
            if wirkung == "datei":
                datei(projekt / "Assets/neu.cs", b"Neue Arbeit")
            elif wirkung == "behalten":
                datei(projekt / "BEHALTEN")
        if wirkung == "halter" and aufrufe >= (2 if nachher else 1):
            return [{"name": "probe", "pfade": [str(projekt / "Assets")]}]
        return []
    assert not mr.raeumen([s], tmp_path / "rt", M1, True, ausfuehren=True,
                          schnappschuss=ps, jetzt=NOW)
    assert (projekt / "Library/tief/cache.cs").exists()
    assert (projekt / "obj/zweite.bin").exists()


# Naechster Bestand E3-8 BEHALTEN/Links schuetzt einzelne Laufdateien;
# E3b schuetzt die komplette Cache-Einheit, einschliesslich ungenannter Dateien.
@pytest.mark.parametrize("schutz", ["BEHALTEN", "versioniert", "nicht_ignoriert", "link", "linkziel"])
def test_e3b_cache_unteilbar(probe, tmp_path, schutz):
    root, projekt = probe
    if schutz == "BEHALTEN":
        datei(projekt / "Library/tief/BEHALTEN")
    elif schutz == "versioniert":
        g(root, "add", "-f", "_runtime/probe/Library/tief/cache.cs")
    elif schutz == "nicht_ignoriert":
        datei(root / ".gitignore", b"_runtime/*\n!_runtime/probe/\n_runtime/probe/*\n!_runtime/probe/Library/\n")
    elif schutz == "link":
        ziel = tmp_path / "aussen"
        ziel.mkdir()
        link_anlegen(projekt / "Library/verknuepfung", ziel)
    b = mr.Belege()
    if schutz == "linkziel":
        b.linkziele.add(projekt / "Library/tief/cache.cs")
    s = waehlen(root, b)
    assert not s["entfernbar"]
    assert (projekt / "Library/tief/cache.cs").exists()


@pytest.mark.parametrize("mit_source", [False, True])
def test_e3b_unreal_abschliessende_liste(tmp_path, mit_source):
    root = tmp_path / "42"
    root.mkdir()
    g(root, "init", "-b", "main")
    datei(root / ".gitignore", b"messprotokoll/\n")
    projekt = root / "messprotokoll/unreal"
    datei(projekt / "Spiel.uproject")
    if mit_source:
        datei(projekt / "Source/Spiel.cpp")
    for name in ("Intermediate", "DerivedDataCache", "Binaries", "Saved", "Logs", "UserSettings", "Anderes"):
        datei(projekt / name / "cache.bin")
    s = waehlen(root)
    assert {Path(d["einheit"]).name for d in s["entfernbar"]} == (
        {"Intermediate", "DerivedDataCache", "Binaries"} if mit_source else {"Intermediate", "DerivedDataCache"})


@pytest.mark.parametrize("ort", ["anders/probe", "engine_unity", "engine_unreal"])
def test_e3b_keine_arbeitsprojekte(tmp_path, ort):
    root = tmp_path / "42"
    root.mkdir()
    g(root, "init", "-b", "main")
    datei(root / ".gitignore", b"*\n")
    p = root / ort
    (p / "Assets").mkdir(parents=True)
    datei(p / "ProjectSettings/ProjectVersion.txt")
    datei(p / "Library/cache.bin", gross=True)
    assert not waehlen(root)["entfernbar"]


@pytest.mark.parametrize("schutz", ["frisch", "prozess", "engine", "lauf"])
def test_e3b_abgeschlossen_ist_ganzes_projekt(probe, schutz):
    root, projekt = probe
    jetzt, ps = NOW, []
    if schutz == "frisch":
        jetzt = __import__("time").time()
    if schutz in ("prozess", "engine"):
        ps = [{"name": "Unity.exe" if schutz == "engine" else "python", "pfade": [str(projekt / "Assets")]}]
    if schutz == "lauf":
        neu = root / "messprotokoll/20200101T120000Z/projekt"
        neu.parent.mkdir(parents=True)
        projekt.rename(neu)  # einziger und damit einer der zwei juengsten Laeufe
    s = mr.auswahl("42", [root], mr.Belege(), {}, jetzt=jetzt, prozesse=ps)
    assert not s["entfernbar"]


def test_e3b_unity_lock_in_gebrauch(probe):
    root, projekt = probe
    lock = datei(projekt / "Temp/UnityLockfile", b"x")
    with lock.open("r+b") as f:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            assert not waehlen(root)["entfernbar"]
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    assert waehlen(root)["entfernbar"]


# Nachbar test_e3_2_3_git_refs_arbeitsdateien_kommentare_und_cache prueft nur
# Kennungen/Hashes; neu: Projektschluessel aus Blob/Kommentar/Arbeitsdatei, Format 6.
def test_e3b_pfade_alle_quellen_und_cache(repos, tmp_path):
    repo = repos[0][0]
    datei(repo / "main.txt", b"_runtime/probe/Library/tief/cache.cs")
    g(repo, "add", ".")
    g(repo, "commit", "-m", "Pfad")
    datei(repo / "neu.txt", b"messprotokoll/probe/Builds/a.bin")
    def gh(_):
        return [{"body": "_runtime/probe/obj", "updated_at": "2020-01-01T00:00:00Z"}]
    cache = {}
    b = mr.belege_bauen(repos, [repo], cache, gh=gh, jetzt=NOW)
    assert {"runtimeprobelibrarytiefcachecs", "runtimeprobeobj",
            "messprotokollprobebuildsabin"} <= b.schluessel
    mr._cache_schreiben(tmp_path / "cache.json", cache)
    gelesen = mr._cache_lesen(tmp_path / "cache.json")
    assert mr.Belege.aus_daten(gelesen["belege"]).schluessel == b.schluessel
    assert mr.belege_bauen(repos, [repo], gelesen, gh=gh, jetzt=NOW).schluessel == b.schluessel


# Auditrest: Nachbar test_audit_status_neulesen_und_ignoriertes_unterrepo
# hat keine fehlende versionierte Unter-Repo-Datei (git ls-files -d).
def test_e3b_audit_unterrepo_fehlende_versionierte_datei(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    g(root, "init", "-b", "main")
    unter = root / "unter"
    unter.mkdir()
    g(unter, "init", "-b", "main")
    fehlt = datei(unter / "alt.txt", b"alter Inhalt")
    g(unter, "add", ".")
    fehlt.unlink()
    datei(unter / "beleg.txt", b"20200101T120000")
    b = mr.Belege()
    mr.arbeitsbelege_lesen(root, b)
    assert b.genannt({"20200101T120000"})


# Auditrest: Nachbar test_audit_wiederanlauf_vor_github startet erst lauf(),
# neu: umgebung holt die Ticketliste, die ebenfalls schon offline sein kann.
def test_e3b_audit_wiederanlauf_vor_ticketliste(tmp_path, monkeypatch, grundkopie_alt):
    from types import SimpleNamespace

    import orca_ticket
    import wurzeln
    fremd = tmp_path / "fremd/RTS-BR"
    root = fremd / "42"
    alt = root / "messprotokoll/20200101T120000Z"
    datei(alt / "roh.bin")
    neu = alt.with_name(alt.name + ".raeumen")
    alt.rename(neu)
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    # M1-Attrappe jetzt mit passender Wurzel und kanonischem Steuer-Dach.
    monkeypatch.setitem(M1[0], "wurzel", str(fremd))
    monkeypatch.setattr(wurzeln, "systemorte", lambda: SimpleNamespace(
        fremd_ordner=fremd.parent, hauptordner=haupt,
        arbeitsordner_dach=tmp_path / "Bau_System.worktrees"))
    monkeypatch.setattr(orca_ticket, "raeum_liste_lesen", lambda: M1)
    monkeypatch.setattr(orca_ticket, "kern_raeum_orte_eingebaut", lambda: True)
    def offline(_):
        assert alt.exists() and not neu.exists(), "Ticketliste kam vor Wiederanlauf"
        raise mr.NichtPruefbar("offline nach Wiederanlauf")
    grundkopie_alt(fremd)
    umgebung = mr.umgebung
    monkeypatch.setattr(mr, "umgebung", lambda *a, **kw: umgebung(*a, gh=offline, **kw))
    monkeypatch.setattr(mr, "prozess_schnappschuss", list)
    assert mr.main(["--ausfuehren", "--json"]) == 1
    assert alt.exists() and not neu.exists()


# Auditrest: test_plan_trockenlauf_nur_cache_und_liste_streng_lesend prueft Dateien,
# nicht den Tagesbericht-Vertrag: Summen sind keine offenen Faelle.
def test_e3b_audit_summen_nicht_melden(auswahl_welt, repos, tmp_path):
    root, _ = auswahl_welt
    r = mr.lauf({"42": [root]}, repos, tmp_path / "rt", gh=github_leer,
        schnappschuss=lambda: [{"name": "python", "pfade": [], "nicht_lesbar": True}], jetzt=NOW)
    assert not r["melden"]
    assert r["eintraege"]["42"]["prozess_nicht_lesbar"] == 1
    assert r["summen"]


# Auditrest: Nachbar test_n3_arbeitsfehler_sperrt_alle_tickets hat _runtime;
# neu: Steuer-Belegquelle bleibt erhalten, wenn dieser Unterordner fehlt.
def test_e3b_audit_steuerquelle_ohne_runtime(auswahl_welt, repos, tmp_path, monkeypatch, grundkopie_alt):
    from types import SimpleNamespace

    import orca_ticket
    import wurzeln
    root, runs = auswahl_welt
    fremd = tmp_path / "fremd/RTS-BR"
    fremd.mkdir(parents=True)
    ziel = fremd / "42"
    root.rename(ziel)
    steuer = tmp_path / "steuer/42"
    steuer.mkdir(parents=True)
    g(steuer, "init", "-b", "main")
    datei(steuer / "beleg.md", b"20200101T120000")
    monkeypatch.setattr(wurzeln, "systemorte", lambda: SimpleNamespace(
        fremd_ordner=fremd.parent, hauptordner=repos[0][0], arbeitsordner_dach=steuer.parent))
    monkeypatch.setattr(orca_ticket, "raeum_liste_lesen", lambda: M1)
    monkeypatch.setattr(orca_ticket, "kern_raeum_orte_eingebaut", lambda: True)
    grundkopie_alt(fremd)
    tickets, _, _, _, _ = mr.umgebung(gh=lambda _: [{"number": 42, "labels": [{"name": "projekt:RTS-BR"}]}])
    r = mr.lauf(tickets, repos, tmp_path / "rt", gh=github_leer, schnappschuss=list, jetzt=NOW)
    s = r["eintraege"]["42"]
    assert s["schutz"]["Lauf-Kennung genannt"]["anzahl"] >= 1
    assert not s["entfernbar"] and not (steuer / "_runtime").exists()
    assert (ziel / runs[0].relative_to(root) / "roh.bin").exists()


# Naechster Bestand test_audit_belege_nach_hash_neu_lesen prueft Kennungen/Hash,
# neu: E3b muss bei spaetem Datei-Pfad die GANZE Cache-Einheit behalten.
@pytest.mark.parametrize("spaeter_beleg", ["pfad", "hash"])
def test_e3b_lauf_nachlese_cache(probe, repos, tmp_path, spaeter_beleg):
    import hashlib
    root, projekt = probe
    aufrufe = 0
    def gh(_):
        nonlocal aufrufe
        aufrufe += 1
        text = ("_runtime/probe/Library/tief/cache.cs" if spaeter_beleg == "pfad"
                else hashlib.sha256(b"Engine Quelle").hexdigest())
        return [{"body": text if aufrufe > 6 else "neutral", "updated_at": "2020-01-01T00:00:00Z"}]
    rt = tmp_path / "rt"
    r = mr.lauf({"42": [root]}, repos, rt, ausfuehren=True, orte=M1, kern=True,
                gh=gh, schnappschuss=list, jetzt=NOW)
    assert r.get("geprueft"), r["warnungen"]
    assert bool(r["geraeumt"]) == (spaeter_beleg == "hash")
    assert (projekt / "Library").exists() == (spaeter_beleg == "pfad")
    protokoll = [json.loads(z) for p in rt.glob("*.jsonl") for z in p.read_text().splitlines()]
    if spaeter_beleg == "hash":
        assert [z["pfad"] for z in protokoll if z["phase"] == "vor_loeschen"] == [str(projekt / "Library/tief/cache.cs")]
        assert any(z["phase"] == "ende" and "frei_nachher" in z for z in protokoll)


# Bestand test_plan_trockenlauf_nur_cache_und_liste_streng_lesend hat kein E3b;
# Plan E3b: je Einheit eine Zeile mit Dateizahl und Groesse, kein neuer Hash.
def test_e3b_liste_und_trockenlauf_gruppieren(probe, repos, tmp_path, monkeypatch):
    root, projekt = probe
    datei(projekt / "Library/zweite.png", b"bild")
    datei(projekt / "Builds/a.bin", b"Build")
    datei(projekt / "Builds/b.bin", b"Build")
    rt = tmp_path / "rt"
    monkeypatch.setattr(mr, "pruefsumme", lambda *a, **k: None if k.get("nur_cache") else "a" * 64)
    s = mr.messdaten_liste("42", [root], rt, jetzt=NOW, schnappschuss=list)
    assert not rt.exists()
    assert len(s["entfernbar"]) == 2
    assert {d["grund"]: d["anzahl"] for d in s["entfernbar"]} == {"c Zwischenspeicher": 2, "c Build": 2}
    assert not mr.raeumen([s], rt, M1, True, ausfuehren=True, schnappschuss=list, jetzt=NOW)
    r = mr.lauf({"42": [root]}, repos, rt, gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert r["eintraege"]["42"]["e3a"]["anzahl"] == 0
    assert len(r["eintraege"]["42"]["entfernbar"]) == 2
    assert {p.name for p in rt.iterdir()} <= {"cache.json", "raeumen.lock"}
    assert (projekt / "Library/zweite.png").exists()


@pytest.mark.parametrize("neue_arbeit", [False, True])
def test_e3b_mehrere_einheiten_projektstand(probe, tmp_path, monkeypatch, neue_arbeit):
    root, projekt = probe
    datei(projekt / "obj/cache.bin")
    s = waehlen(root)
    original = mr.Protokoll.zeile
    def zeile(self, **daten):
        original(self, **daten)
        if neue_arbeit and daten.get("ergebnis") == "geloescht":
            datei(projekt / "Assets/neu.cs", b"Start nach erster Einheit")
    monkeypatch.setattr(mr.Protokoll, "zeile", zeile)
    ds = mr.raeumen([s], tmp_path / "rt", M1, True, ausfuehren=True, schnappschuss=list, jetzt=NOW)
    assert len(ds) == (1 if neue_arbeit else 2)
    assert (projekt / "obj/cache.bin").exists() == neue_arbeit


# Naechster Bestand test_plan_abbruch_nach_rename_wiederanlauf kennt nur Laeufe;
# E3b nutzt denselben Wiederanlauf fuer die abschliessende Einheitenliste.
@pytest.mark.parametrize("belegt", [False, True])
def test_e3b_wiederanlauf_cache(probe, tmp_path, belegt):
    root, projekt = probe
    alt = projekt / "Library"
    neu = projekt / "Library.raeumen"
    alt.rename(neu)
    if belegt:
        datei(alt / "neue_arbeit.bin")
    rt = tmp_path / "rt"
    rt.mkdir()
    p = mr.Protokoll(rt, NOW)
    try:
        with mr.lauf_sperre(rt, "raeumen.lock"):
            mr.wiederanlauf([root], p)
    finally:
        p.close()
    assert (alt / "tief/cache.cs").exists() != belegt
    assert neu.exists() == belegt
    if belegt:
        assert (alt / "neue_arbeit.bin").exists()


@pytest.mark.parametrize("pfad", ["_runtime/probe", "_runtime/probe/Builds"])
def test_e3b_build_pfad_schuetzt_einheit(probe, pfad):
    root, projekt = probe
    datei(projekt / "Builds/a.bin")
    datei(projekt / "Builds/b.bin")
    b = mr.Belege()
    b.lesen("_runtime/probe/Library " + pfad)
    assert not waehlen(root, b)["entfernbar"]


# E3b-Abhaengigkeiten: Auswahl/Belege/Rename im selben Modul, Konsumenten
# ticket_sitzung/worker unveraendert; Doku 11c/11p. Weitere Dateien: leer.
# Verify RED: bisher ignoriert die Auswahl alte Library-Dateien ohne Lauf.
# Naechster Test: test_e3_1_7_8_auswahl_schutz_und_summen prueft Laeufe,
# nicht Projekt-Erkennung, atomare Caches oder Builds (E3-9/Plan E3b Tests).
@pytest.fixture
def probe(tmp_path):
    root = tmp_path / "42"
    root.mkdir()
    g(root, "init", "-b", "main")
    datei(root / ".gitignore", b"_runtime/\nmessprotokoll/\n")
    projekt = root / "_runtime" / "probe"
    (projekt / "Assets").mkdir(parents=True)
    datei(projekt / "ProjectSettings/ProjectVersion.txt", b"Unity")
    datei(projekt / "Library/tief/cache.cs", b"Engine Quelle")
    return root, projekt


def test_e3b_cache_ganz_ohne_hash(probe, tmp_path, monkeypatch):
    root, projekt = probe
    b = mr.Belege()
    b.lesen(__import__("hashlib").sha256(b"Engine Quelle").hexdigest())
    bild = datei(projekt / "Library/engine.png", b"Bild der Engine")
    original_open = Path.open
    def offen(p, *a, **kw):
        assert p != bild and p.name != "cache.cs", "Cache-Inhalt gelesen"
        return original_open(p, *a, **kw)
    monkeypatch.setattr(Path, "open", offen)
    monkeypatch.setattr(mr, "pruefsumme", lambda *a, **k: pytest.fail("Cache gelesen"))
    s = waehlen(root, b)
    assert [d["grund"] for d in s["entfernbar"]] == ["c Zwischenspeicher"] * 2
    assert s["e3b"][0]["anzahl"] == 2
    mr.raeumen([s], tmp_path / "rt", M1, True, ausfuehren=True,
               schnappschuss=list, jetzt=NOW)
    assert not (projekt / "Library").exists()
    assert (projekt / "ProjectSettings/ProjectVersion.txt").exists()


@pytest.mark.parametrize("pfad", ["_runtime/probe", "_runtime/probe/Library",
    "_runtime/probe/Library/tief/cache.cs", "_runtime/probe/Libra",
    "_runtime/probe/Library/tief/cache.cs.", "_runtime/probe/Library/mit leerzeichen"])
def test_e3b_pfad_schuetzt_ganzen_cache(probe, pfad):
    root, _ = probe
    b = mr.Belege()
    b.lesen("Beleg: " + pfad.replace("/", "%252F").upper() + "\x00")
    assert not waehlen(root, b)["entfernbar"]


def test_e3b_builds_dateiweise(probe, tmp_path):
    import hashlib
    root, projekt = probe
    cache = projekt / "Library"
    # V7: Plan E3b schuetzt nun Builds GANZ bei jedem Projekt-Verweis.
    # Dieser Test prueft weiter dateiweise Hash-/Endungs-/Leerdateischutz;
    # Pfad-Gesamtschutz separat in test_n5_schreibweisen_schuetzen_alle_einheiten.
    b = mr.Belege()
    b.lesen(hashlib.sha256(b"Summe").hexdigest() + "\n" + hashlib.sha256(b"Pfad").hexdigest()
            + "\n" + hashlib.sha256(b"").hexdigest())
    for name, inhalt in {"hash.bin": b"Summe", "pfad.bin": b"Pfad", "leer.bin": b"",
                         "weg/tief.bin": b"weg", "bild.png": b"Bild", "stand.json": b"{}",
                         "quelle.cs": b"Quelltext", "bleibt.log": b"log"}.items():
        datei(projekt / "Builds" / name, inhalt)
    s = waehlen(root, b)
    assert {Path(d["pfad"]).name for d in s["entfernbar"]} == {"cache.cs", "leer.bin", "tief.bin"}
    mr.raeumen([s], tmp_path / "rt", M1, True, ausfuehren=True, schnappschuss=list, jetzt=NOW)
    assert not (projekt / "Builds/weg").exists()
    assert not (projekt / "Builds/leer.bin").exists()
    assert (projekt / "Builds/hash.bin").exists() and not cache.exists()


# Auditrest E3a: Nachbar test_audit_status_neulesen_und_ignoriertes_unterrepo
# hat keine AD/MD/RD/CD/DD-Loeschung; UD/DU bleiben lesbare Konfliktquellen.
@pytest.mark.parametrize("code", ["AD", "MD", "RD", "CD", "DD", "UD", "DU"])
def test_e3b_audit_status_geloescht(tmp_path, monkeypatch, code):
    root = tmp_path / "repo"
    root.mkdir()
    p = root / "beleg.txt"
    if code in ("UD", "DU"):
        datei(p, b"20200101T120000")
    def git(repo, *args):
        if args[0] == "rev-parse":
            return str(root).encode()
        assert args[:2] == ("--no-optional-locks", "status")
        return (code + " beleg.txt\0" + ("alt.txt\0" if code[0] in "RC" else "")).encode()
    monkeypatch.setattr(mr, "git", git)
    b = mr.Belege()
    mr.arbeitsbelege_lesen(root, b)
    assert b.genannt({"20200101T120000"}) == (code in ("UD", "DU"))



# E4a: nur die sechs Auftragsdateien; Abhaengigkeiten wurzeln/orca_ticket,
# Git-/GH-Grenzen, M1 und Nachlauf; neue Abhaengigkeiten: leer.
# Vorab gefangene Fehler P1..6: feste RTS-BR-Suche; Dachwurzel abgewiesen;
# verschwundene Quelle vergessen; main-false ignoriert; Spielname ignoriert;
# fehlende Projektdatei warnt (P6 in test_ticket_sitzung_fremd).
@pytest.fixture
def e4welt(tmp_path, monkeypatch, m1_testort, repos):
    from collections import namedtuple

    import orca_ticket
    fremd = m1_testort.fremd_ordner
    for name, nr in (("RTS-BR", "42"), ("Neu-Spiel", "43")):
        basis = fremd / name / "_haupt"
        basis.parent.mkdir(parents=True)
        g(tmp_path, "clone", "--local", str(repos[1][0]), str(basis))
        g(basis, "remote", "set-url", "origin", str(basis))
        root = fremd / name / nr
        root.mkdir()
        g(root, "init", "-b", "main")
        datei(root / ".gitignore", b"messprotokoll/\n")
        for i in (1, 2, 3):
            datei(root / "messprotokoll" / f"2020010{i}T120000Z" / "roh.bin", gross=True)
    original = mr.git
    def git(repo, *args):
        if args == ("remote", "get-url", "origin"):
            return f"https://github.com/Test/{Path(repo).parent.name}.git\n".encode()
        return original(repo, *args)
    monkeypatch.setattr(mr, "git", git)
    monkeypatch.setattr(orca_ticket, "raeum_liste_lesen", lambda: M1)
    monkeypatch.setattr(orca_ticket, "kern_raeum_orte_eingebaut", lambda: True)
    # Das Hauptrepo ist ebenfalls ein echter Wegwerf-Klon, kein Bestand.
    m1_testort.hauptordner = repos[0][0]
    def gh(url):
        if "labels=" in url:
            if "projekt%3ANeu-Spiel" in url:
                return [{"number": 43, "labels": [{"name": "projekt:Neu-Spiel"}]}]
            if "projekt%3ARTS-BR" in url:
                return [{"number": 42, "labels": [{"name": "projekt:RTS-BR"}]}]
            return []
        return github_leer(url)
    return namedtuple("E4Welt", "orte gh")(m1_testort, gh)


# Nachbesserung E4a: nur dieses Blatt und scripts/messdaten_raeumen.py;
# Abhaengigkeiten Dateisystem/Git/GH unveraendert, neue: leer.
# Verify RED 1: ein nicht erreichbarer Projekt-Eintrag wird still verworfen.
# Verify RED 2: neue Quellen waehrend der Sperrwartezeit werden nicht gelesen.
@pytest.mark.parametrize("weg", ["umgebung", "zusatzquellen"])
@pytest.mark.parametrize("fehler", ["link", "rechte", "auflisten"])
def test_e4_n4_projekt_unerreichbar(e4welt, monkeypatch, fehler, weg):
    # E4-4, Stoerungszeile Grundkopie; Nachbar e4_4_quellenfehler_sperrt_alles:
    # neu: Ausfall schon bei der Entdeckung, vor der Repo-Pruefung.
    orte, gh = e4welt
    tickets, repos, *_ = mr.umgebung(gh=gh)
    p = orte.fremd_ordner / "Unlesbar"
    p.mkdir()
    lstat, is_dir, iterdir = Path.lstat, Path.is_dir, Path.iterdir
    def kaputt(self, *args, **kwargs):
        if self == p:
            if fehler == "rechte":
                raise PermissionError("Testrechte")
            info = lstat(self, *args, **kwargs)
            from types import SimpleNamespace
            return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
        return lstat(self, *args, **kwargs)
    def liste(self):
        if self == orte.fremd_ordner and fehler == "auflisten":
            raise PermissionError("Testliste")
        return iterdir(self)
    monkeypatch.setattr(Path, "lstat", kaputt)
    monkeypatch.setattr(Path, "is_dir", lambda self: False if self == p else is_dir(self))
    monkeypatch.setattr(Path, "iterdir", liste)
    with pytest.raises(mr.NichtPruefbar, match="pruefen"):
        if weg == "umgebung":
            mr.umgebung(gh=gh)
        else:
            mr.zusatzquellen(tickets, repos)


@pytest.mark.parametrize("quelle", ["projekt", "ticket", "papier", "steuer", "weg"])
def test_e4_n4_quelle_waehrend_warten(e4welt, monkeypatch, quelle):
    # E4-4/E4-5, Nachbar e4_5_alle_oertlichen_quellen: neu Sperrwartefenster.
    from contextlib import contextmanager
    orte, gh = e4welt
    tickets, repos, runtime, m1, kern = mr.umgebung(gh=gh)
    alt = orte.fremd_ordner / "RTS-BR" / "99"
    alt.mkdir()
    # Vorheriger Bestand muss in der Ausgangsmenge stehen.
    tickets, repos, runtime, m1, kern = mr.umgebung(gh=gh)
    neu = {"projekt": orte.fremd_ordner / "Neues-Projekt",
           "ticket": orte.fremd_ordner / "RTS-BR" / "98",
           "papier": orte.fremd_ordner / "kalter-stern" / "98",
           "steuer": orte.arbeitsordner_dach / "98"}
    @contextmanager
    def sperre(*args, **kwargs):
        if quelle == "weg":
            alt.rmdir()
        else:
            neu[quelle].mkdir(parents=True)
        yield
    monkeypatch.setattr(mr, "lauf_sperre", sperre)
    r = mr.lauf(tickets, repos, runtime, ausfuehren=True, orte=m1, kern=kern,
                gh=gh, schnappschuss=list, jetzt=NOW)
    if quelle == "weg":
        assert r.get("geprueft") is True, r["warnungen"]
        assert r["geraeumt"]
    else:
        assert not r["geraeumt"]
        assert any(gruppe["grund"] == "belegt" and "Quelle während des Wartens dazugekommen, nächster Lauf räumt" in gruppe["detail"]
                   for gruppe in r["uebersprungen"])
        assert not list(runtime.glob("*.jsonl"))


# Nachbesserung: betroffen scripts/messdaten_raeumen.py, diese Tests und
# docs/tech/scripts/11p_worker_orte_raeumen.md; Abhaengigkeiten unveraendert:
# Git/GH, wurzeln/orca_ticket, Dateisystem. Neue Abhaengigkeiten: leer.
# Verify RED: Eigentumerwechsel sperrt global; lesende Doppelnummer verliert
# einen Ordner; ausschliesslich gestoerte freigegebene Projekte melden Erfolg.
@pytest.mark.parametrize("alt", ["AlterOwner/rTs-bR", "Test/Alter-Name"])
def test_e4_review1_historie_repo_name(e4welt, alt):
    # E4-4/verschwundene Quelle; Nachbar e4_4_historie_ohne_cache:
    # neu Eigentumerwechsel und konkreter Handgriff bei Umbenennung.
    orte, _ = e4welt
    runtime = orte.hauptordner / "_runtime/messdaten_raeumen"
    runtime.mkdir(parents=True)
    datei(runtime / "alt.jsonl", (json.dumps({"phase": "quellen",
        "quellen": [{"repo": alt}]}) + "\n").encode())
    r = _e4_lauf(e4welt)
    if alt.endswith("Alter-Name"):
        assert not r["geprueft"] and not r["geraeumt"]
        meldung = "; ".join(r["warnungen"])
        assert "Ordner" in meldung and "Alter-Name" in meldung and "AUFGEGEBEN" in meldung
        datei(orte.fremd_ordner / "Alter-Name/AUFGEGEBEN", b"")
        r = _e4_lauf(e4welt)
    assert r["geprueft"] and {e["nr"] for e in r["geraeumt"]} == {"42"}, r["warnungen"]


def test_e4_review2_lesend_doppelnummer(e4welt):
    # E4-5/E4-9; Nachbar e4_5_alle_oertlichen_quellen[doppelnummer]:
    # neu lesende Ziel-Liste statt nur Belegschutz, gemeinsame Wurzel nur einmal.
    orte, _ = e4welt
    zweiter = orte.fremd_ordner / "Neu-Spiel/42"
    zweiter.mkdir()
    steuer_runtime = orte.arbeitsordner_dach / "42/_runtime"
    steuer_runtime.mkdir(parents=True)
    tickets, *_ = mr.umgebung(42, lesend=True)
    assert set(tickets) == {"42"}
    assert set(tickets["42"]) == {zweiter, orte.fremd_ordner / "RTS-BR/42", steuer_runtime}
    assert len(tickets["42"]) == 3


@pytest.mark.parametrize("scharf", [False, True])
@pytest.mark.parametrize("breit", [False, True])
@pytest.mark.parametrize("stoerung", ["ticketliste", "name", "einstellung", "false"])
def test_e4_review3_stillstand_ist_rot(e4welt, monkeypatch, capsys, scharf, breit, stoerung):
    # E4-2/E4-3, Tabelle Zeilen 1-2; Nachbar e4_3_nur_ein_projekt_gesperrt:
    # neu alle freigegebenen Projekte gestoert, Trockenlauf und CLI-Exit.
    orte = e4welt.orte
    if breit:
        monkeypatch.setitem(M1[0], "wurzel", str(orte.fremd_ordner))
    if stoerung in {"einstellung", "false"}:
        _e4_einstellung(e4welt, "RTS-BR", b'{"nach_landen_raeumen":true}'
                        if stoerung == "einstellung" else b'{"nach_landen_raeumen":false}')
    elif stoerung == "name":
        original = mr.git
        def git(repo, *args):
            if Path(repo).parent.name == "RTS-BR" and args == ("remote", "get-url", "origin"):
                return b"git@github.com:Test/Anderer-Name.git\n"
            return original(repo, *args)
        monkeypatch.setattr(mr, "git", git)
    def lesen(url):
        if stoerung == "ticketliste" and "labels=projekt%3ARTS-BR" in url:
            raise mr.NichtPruefbar("Ticketliste offline")
        return e4welt.gh(url)
    umwelt = mr.umgebung(gh=lesen)
    tickets, repos, runtime, freigaben, kern = umwelt
    r = mr.lauf(tickets, repos, runtime, ausfuehren=scharf, orte=freigaben,
                kern=kern, gh=lesen, schnappschuss=list, jetzt=NOW)
    gesund = breit or stoerung == "false"
    assert r["geprueft"] is gesund, r["warnungen"]
    if stoerung != "false":
        assert any("RTS-BR" in w for w in r["warnungen"])
    assert (orte.fremd_ordner / "RTS-BR/42/messprotokoll/20200101T120000Z/roh.bin").exists()
    # Nur die CLI-Systemgrenze ersetzt: der echte Lauf oben liefert das Ergebnis.
    monkeypatch.setattr(mr, "umgebung", lambda *a, **kw: umwelt)
    monkeypatch.setattr(mr, "lauf", lambda *a, **kw: r)
    assert mr.main(["--json"]) == (0 if gesund else 1)
    capsys.readouterr()


def test_e4_1_projekte_selbst_finden(e4welt):
    # P1/E4-1; Nachbar cli_orte_nur_rts_br_nummern: kein zweites gesundes Repo.
    orte, gh = e4welt
    tickets, repos, *_ = mr.umgebung(gh=gh)
    assert "43" in tickets and orte.fremd_ordner / "Neu-Spiel/43" in tickets["43"]
    assert any(repo == "Test/Neu-Spiel" for _, repo in repos)


def test_e4_7_dachwurzel_erlaubt(e4welt, monkeypatch):
    # P2/E4-7; Nachbar m1_ort_bindet_alle_wirkungswege: nur Einzelwurzel.
    orte, _ = e4welt
    monkeypatch.setitem(M1[0], "wurzel", str(orte.fremd_ordner))
    assert mr.freigegeben(M1, True)


def test_e4_4_verschwundene_quelle(auswahl_welt, repos, tmp_path):
    # P3/Tabellenzeile verschwundene Quelle; Nachbar cache_defekt: keine Historie.
    root, runs = auswahl_welt
    runtime = tmp_path / "rt"
    runtime.mkdir()
    datei(runtime / "alt.jsonl", b'{"phase":"quellen","quellen":[{"repo":"Test/Verschwunden"}]}\n')
    r = mr.lauf({"42": [root]}, repos, runtime, ausfuehren=True,
                orte=M1, kern=True, gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not r["geraeumt"] and (runs[0] / "roh.bin").exists()
    assert any("Verschwunden" in w and "AUFGEGEBEN" in w for w in r["warnungen"])


def test_e4_2_main_false_schaltet_ab(e4welt):
    # P4/E4-2; Nachbar gh_fehler_verhindert_jede_wirkung: keine Einstellung.
    orte, gh = e4welt
    basis = orte.fremd_ordner / "RTS-BR/_haupt"
    g(basis, "config", "user.name", "Test")
    g(basis, "config", "user.email", "test@example.invalid")
    datei(basis / "ks-projekt.json", b'{"nach_landen_raeumen":false}')
    g(basis, "add", ".")
    g(basis, "commit", "-m", "Einstellung")
    tickets, repos, runtime, orte_m1, kern = mr.umgebung(gh=gh)
    r = mr.lauf(tickets, repos, runtime, ausfuehren=True, orte=orte_m1, kern=kern,
                gh=gh, schnappschuss=list, jetzt=NOW)
    assert r["geprueft"], r["warnungen"]
    assert not r["geraeumt"]
    assert any("RTS-BR" in str(w) and "abgeschaltet" in str(w)
               for w in [*r["warnungen"], *r["uebersprungen"]])


def test_e4_engine_name_als_text(e4welt):
    # P5/E3-5 auf E4; Nachbar engine_ticket_sperre: nur feste Engine-Namen.
    orte, _ = e4welt
    root = orte.fremd_ordner / "Neu-Spiel/43"
    assert mr.engine_haelt([{"name": "NeuSpiel.exe", "pfade": [str(root)]}], [root])
    root = orte.fremd_ordner / "A.+-Spiel/44"
    assert mr.engine_haelt([{"name": "A.+Spiel.exe", "pfade": [str(root)]}], [root])
    assert not mr.engine_haelt([{"name": "AbcSpiel.exe", "pfade": [str(root)]}], [root])


def _e4_lauf(e4welt, *, scharf=True, gh=None):
    _, standard_gh = e4welt
    gh = standard_gh if gh is None else gh
    tickets, repos, runtime, orte, kern = mr.umgebung(gh=gh)
    return mr.lauf(tickets, repos, runtime, ausfuehren=scharf, orte=orte, kern=kern,
                   gh=gh, schnappschuss=list, jetzt=NOW)


def _e4_einstellung(e4welt, name, inhalt, zweig=None):
    basis = e4welt[0].fremd_ordner / name / "_haupt"
    g(basis, "config", "user.name", "Test")
    g(basis, "config", "user.email", "test@example.invalid")
    if zweig is not None:
        g(basis, "checkout", "-b", zweig)
    datei(basis / "ks-projekt.json", inhalt)
    g(basis, "add", ".")
    g(basis, "commit", "-m", "Test-Einstellung")
    return basis


def test_e4_1_neues_projekt_tageslauf_ohne_feld(e4welt, monkeypatch):
    # E4-1/P1; Nachbar e4_1_projekte_selbst_finden: findet nur, loescht nicht.
    orte, _ = e4welt
    monkeypatch.setitem(M1[0], "wurzel", str(orte.fremd_ordner))
    r = _e4_lauf(e4welt)
    assert r["geprueft"], r["warnungen"]
    assert {e["nr"] for e in r["geraeumt"]} == {"42", "43"}
    for name, nr in (("RTS-BR", "42"), ("Neu-Spiel", "43")):
        root = orte.fremd_ordner / name / nr / "messprotokoll"
        assert not (root / "20200101T120000Z/roh.bin").exists()
        assert (root / "20200102T120000Z/roh.bin").exists()


def test_e4_9_m1_zaehlt_alle_loescht_nur_rts(e4welt):
    # E4-9/P2; Nachbar m1_ort_bindet_alle_wirkungswege: kein fremdes Ziel.
    r = _e4_lauf(e4welt)
    assert r["geprueft"], r["warnungen"]
    assert {e["nr"] for e in r["geraeumt"]} == {"42"}
    assert r["eintraege"]["43"]["anzahl"] == 1
    assert r["eintraege"]["43"]["projekt"] == "Neu-Spiel"
    assert not r["eintraege"]["43"]["loeschen_erlaubt"]
    assert r["eintraege"]["42"]["loeschen_erlaubt"]
    assert (e4welt[0].fremd_ordner / "Neu-Spiel/43/messprotokoll/20200101T120000Z/roh.bin").exists()


@pytest.mark.parametrize("stoerung", ["ticketliste", "name", "einstellung"])
def test_e4_3_nur_ein_projekt_gesperrt(e4welt, monkeypatch, stoerung):
    # E4-3/Tabellenzeilen 1-2; Nachbar e4_2_main_false: kein defektes Projekt.
    orte = e4welt.orte
    monkeypatch.setitem(M1[0], "wurzel", str(orte.fremd_ordner))
    if stoerung == "einstellung":
        _e4_einstellung(e4welt, "Neu-Spiel", b'{"nach_landen_raeumen":true}')
    elif stoerung == "name":
        original = mr.git
        def git(repo, *args):
            if Path(repo).parent.name == "Neu-Spiel" and args == ("remote", "get-url", "origin"):
                return b"git@github.com:Test/Anderer-Name.git\n"
            return original(repo, *args)
        monkeypatch.setattr(mr, "git", git)
    def lesen(url):
        if stoerung == "ticketliste" and "labels=projekt%3ANeu-Spiel" in url:
            raise mr.NichtPruefbar("Ticketliste offline")
        return e4welt.gh(url)
    # Selbst ein gesperrtes Projekt liefert weiterhin schuetzende Belege.
    datei(orte.fremd_ordner / "Neu-Spiel/43/beleg.txt", b"20200102T120000")
    r = _e4_lauf(e4welt, gh=lesen)
    assert r["geprueft"], r["warnungen"]
    assert {e["nr"] for e in r["geraeumt"]} == {"42"}
    assert any("Neu-Spiel" in w for w in r["warnungen"])
    assert (orte.fremd_ordner / "Neu-Spiel/43/messprotokoll/20200101T120000Z/roh.bin").exists()


@pytest.mark.parametrize("fehler", ["grundkopie", "adresse", "commit", "fetch", "gh", "rechte"])
def test_e4_4_quellenfehler_sperrt_alles(e4welt, monkeypatch, fehler):
    # E4-4/Tabellenzeilen 3+6; Nachbar e3_4_gh_seite_und_ref_unlesbar:
    # neu Projekt ohne Tickets, Discovery-Fehler und Projekt/Handgriff in Meldung.
    orte = e4welt.orte
    basis = orte.fremd_ordner / "Neu-Spiel/_haupt"
    if fehler in {"grundkopie", "commit"}:
        basis.rename(orte.hauptordner.parent / "geparkte-grundkopie")
        if fehler == "grundkopie":
            (basis.parent / "43").rename(orte.hauptordner.parent / "geparktes-ticket")
        if fehler == "commit":
            basis.mkdir()
            g(basis, "init", "-b", "main")
    original = mr.git
    def git(repo, *args):
        if Path(repo) == basis:
            if fehler == "adresse" and args == ("remote", "get-url", "origin"):
                return b"https://example.invalid/kein-github.git"
            if (fehler == "fetch" and args[:1] == ("fetch",)) or fehler == "rechte":
                raise mr.NichtPruefbar("Zugriff verweigert")
        return original(repo, *args)
    monkeypatch.setattr(mr, "git", git)
    def lesen(url):
        if fehler == "gh" and "Test/Neu-Spiel/" in url:
            raise mr.NichtPruefbar("HTTP 404: Repo nicht sichtbar")
        return e4welt.gh(url)
    try:
        r = _e4_lauf(e4welt, gh=lesen)
    except mr.NichtPruefbar as exc:
        meldung = str(exc)
    else:
        assert not r["geraeumt"] and not r["geprueft"]
        meldung = "; ".join(r["warnungen"])
    assert "Neu-Spiel" in meldung and "pruefen" in meldung
    assert (orte.fremd_ordner / "RTS-BR/42/messprotokoll/20200101T120000Z/roh.bin").exists()


@pytest.mark.parametrize("modus", ["fehlt", "cache_defekt", "protokoll_defekt", "verzeichnis_unlesbar", "ohne_quellen", "case", "aufgegeben", "aufgegeben_mit_haupt"])
def test_e4_4_historie_ohne_cache(e4welt, monkeypatch, modus):
    # E4-4/Tabellenzeilen 4-5, Verschwundene Quelle; Nachbar
    # e4_4_verschwundene_quelle prueft nur einen gueltigen Alt-Eintrag.
    orte, _ = e4welt
    runtime = orte.hauptordner / "_runtime/messdaten_raeumen"
    runtime.mkdir(parents=True)
    repo = "tEsT/rTs-bR" if modus == "case" else "Test/Alt-Spiel"
    inhalt = json.dumps({"phase": "quellen", "quellen": [{"repo": repo}]}).encode()
    if modus == "protokoll_defekt":
        inhalt = b"kaputt"
    elif modus == "ohne_quellen":
        inhalt = b'{"phase":"start"}'
    datei(runtime / "alt.jsonl", inhalt + b"\n")
    if modus == "cache_defekt":
        datei(runtime / "cache.json", b"kaputt")
    if modus == "verzeichnis_unlesbar":
        original_iterdir = Path.iterdir
        def iterdir(p):
            if p == runtime:
                raise PermissionError("Protokollverzeichnis unlesbar")
            return original_iterdir(p)
        monkeypatch.setattr(Path, "iterdir", iterdir)
    if modus.startswith("aufgegeben"):
        datei(orte.fremd_ordner / "Alt-Spiel/AUFGEGEBEN", b"")
        if modus == "aufgegeben_mit_haupt":
            g(orte.fremd_ordner / "Alt-Spiel", "clone", "--local",
              str(orte.fremd_ordner / "RTS-BR/_haupt"), "_haupt")
    sperrt = modus in {"fehlt", "cache_defekt", "protokoll_defekt", "verzeichnis_unlesbar"}
    try:
        r = _e4_lauf(e4welt)
    except mr.NichtPruefbar as exc:
        assert sperrt and ("Alt-Spiel" in str(exc) or "alt.jsonl" in str(exc)
                           or "Protokollverzeichnis unlesbar" in str(exc))
    else:
        assert bool(r["geraeumt"]) is not sperrt, r["warnungen"]
        if modus == "aufgegeben_mit_haupt":
            assert any(q.get("repo") == "Test/Alt-Spiel" for q in
                       mr._cache_lesen(runtime / "cache.json")["belege"]["quellen"])
    if sperrt:
        assert (orte.fremd_ordner / "RTS-BR/42/messprotokoll/20200101T120000Z/roh.bin").exists()


@pytest.mark.parametrize("stoerung", ["false", "ticketliste"])
def test_e4_5_fremde_belege_schuetzen_weiter(e4welt, stoerung):
    # E4-2/E4-5; Nachbar n8_lokale_ticketnummer_als_quelle: nur RTS-BR.
    orte = e4welt.orte
    if stoerung == "false":
        _e4_einstellung(e4welt, "Neu-Spiel", b'{"nach_landen_raeumen":false}')
    datei(orte.fremd_ordner / "Neu-Spiel/43/beleg.txt", b"20200101T120000")
    def lesen(url):
        if stoerung == "ticketliste" and "labels=projekt%3ANeu-Spiel" in url:
            raise mr.NichtPruefbar("Ticketliste offline")
        return e4welt.gh(url)
    r = _e4_lauf(e4welt, gh=lesen)
    assert r["geprueft"] and not r["geraeumt"], r["warnungen"]
    assert r["eintraege"]["42"]["anzahl"] == 0


@pytest.mark.parametrize("quelle", ["papier", "steuer", "doppelnummer"])
def test_e4_5_alle_oertlichen_quellen(e4welt, quelle):
    # E4-5/Entschieden 1+3; Nachbar n2_nr_laesst_alle_quellen:
    # neu unmarkierte Papier-/Steuerordner und gleiche Nummer in fremdem Projekt.
    orte, _ = e4welt
    if quelle == "papier":
        ort = orte.fremd_ordner / "kalter-stern/99"
    elif quelle == "steuer":
        ort = orte.arbeitsordner_dach / "99"
    else:
        ort = orte.fremd_ordner / "Neu-Spiel/42"
    ort.mkdir(parents=True)
    g(ort, "init", "-b", "main")
    datei(ort / "beleg.txt", b"20200101T120000")
    r = _e4_lauf(e4welt)
    assert r["geprueft"] and not r["geraeumt"], r["warnungen"]
    assert r["eintraege"]["42"]["anzahl"] == 0
    assert ort not in map(Path, r["eintraege"]["42"]["wurzeln"])


@pytest.mark.parametrize("inhalt", [b"kaputt", b"[]", b'{"nach_landen_raeumen":null}', b'{"nach_landen_raeumen":0}', b'{"nach_landen_raeumen":[]}'])
def test_e4_einstellung_ungueltig_nur_ein_projekt(e4welt, inhalt):
    # Tabellenzeile 2; Nachbar e4_3_nur_ein_projekt_gesperrt: nur true.
    _e4_einstellung(e4welt, "RTS-BR", inhalt)
    r = _e4_lauf(e4welt)
    # Review 3: Das einzige freigegebene Projekt ist gestoert, daher Exit 1.
    assert not r["geprueft"] and not r["geraeumt"]
    assert any("RTS-BR" in w and "ungueltig" in w for w in r["warnungen"])
    assert r["eintraege"]["43"]["anzahl"] == 1


@pytest.mark.parametrize("inhalt", [b'{"nach_landen_raeumen":false}', b'kaputt'])
def test_e4_einstellung_nach_zweitem_fetch(e4welt, monkeypatch, inhalt):
    # Entschieden 2 / Nachlesen; Nachbar e4_2_main_false liest einen festen main.
    # Nur neu: waehrend der Auswahl gelandetes Abschalten/defektes JSON gilt sofort.
    basis = e4welt[0].fremd_ordner / "RTS-BR/_haupt"
    original, anzahl = mr._fetch, 0
    def fetch(repo):
        nonlocal anzahl
        if Path(repo) == basis:
            anzahl += 1
            if anzahl == 2:
                _e4_einstellung(e4welt, "RTS-BR", inhalt)
        return original(repo)
    monkeypatch.setattr(mr, "_fetch", fetch)
    r = _e4_lauf(e4welt)
    # Review 3: Abschalten bleibt gesund, defektes JSON sperrt ganz RTS-BR.
    assert anzahl == 2 and r["geprueft"] is (inhalt != b'kaputt') and not r["geraeumt"], r["warnungen"]
    assert any("abgeschaltet" in str(w) or "ungueltig" in str(w)
               for w in [*r["warnungen"], *r["uebersprungen"]])


def test_e4_ticketzweig_einstellung_ignoriert(e4welt):
    # Entschieden 2/P4; Nachbar e4_2_main_false: main statt Ticketzweig.
    _e4_einstellung(e4welt, "RTS-BR", b'{"nach_landen_raeumen":false}', zweig="ticket")
    r = _e4_lauf(e4welt)
    assert r["geprueft"] and {e["nr"] for e in r["geraeumt"]} == {"42"}


def test_e4_9_wiederanlauf_ausserhalb_m1_bleibt(e4welt):
    # E4-9/P2; Nachbar audit_wiederanlauf_vor_github: nur freigegebene Wurzel.
    root = e4welt[0].fremd_ordner / "Neu-Spiel/43"
    alt = root / "messprotokoll/20200101T120000Z"
    rest = alt.with_name(alt.name + ".raeumen")
    alt.rename(rest)
    r = _e4_lauf(e4welt)
    assert r["geprueft"] and r["geraeumt"], r["warnungen"]
    assert rest.exists() and not alt.exists() and (rest / "roh.bin").exists()
    s = mr.auswahl("43", [root], mr.Belege(), {}, jetzt=NOW, prozesse=[])
    assert not mr.raeumen([s], root.parent / "test-runtime", M1, True,
                          ausfuehren=True, schnappschuss=list, jetzt=NOW)
    assert not mr._lokaler_wiederanlauf({"43": [root]}, root.parent / "test-runtime",
        M1, True, schnappschuss=list, jetzt=NOW)
    assert rest.exists() and (rest / "roh.bin").exists()


@pytest.mark.parametrize("inhalt", [b'{}', b'{"nach_landen_raeumen":{}}',
                                    b'{"nach_landen_raeumen":{"pfade":["unbekannt"],"ab_mb":1}}'])
def test_e4_objektinhalt_aendert_tagesauswahl_nicht(e4welt, inhalt):
    # Entschieden 2; Nachbar e4_ticketzweig_einstellung_ignoriert: Zweig statt Objektinhalt.
    _e4_einstellung(e4welt, "RTS-BR", inhalt)
    r = _e4_lauf(e4welt)
    assert r["geprueft"] and {e["nr"] for e in r["geraeumt"]} == {"42"}


def test_e4_7_falsche_m1_wurzel_sperrt_alles(e4welt, monkeypatch):
    # E4-7; Nachbar m1_ort_bindet_alle_wirkungswege: keine Mehrprojekt-Discovery.
    monkeypatch.setitem(M1[0], "wurzel", str(e4welt[0].fremd_ordner / "Neu-Spiel"))
    r = _e4_lauf(e4welt)
    assert r["geprueft"] and not r["geraeumt"]
    assert set(r["eintraege"]) == {"42", "43"}
    assert any(e["grund"] == "anderer Ort als freigegeben" for e in r["uebersprungen"])


def test_e4_6_unbekannte_ablage_bleibt(e4welt):
    # E4-6; Nachbar e3_1_7_8_auswahl_schutz_und_summen: nur manuelle Auswahl.
    p = datei(e4welt[0].fremd_ordner / "RTS-BR/42/messprotokoll/fest/roh.bin", gross=True)
    r = _e4_lauf(e4welt)
    assert r["geprueft"] and r["geraeumt"]
    assert p.exists() and all(d["pfad"] != str(p) for d in r["eintraege"]["42"]["entfernbar"])


def test_e4_8_rts_alt_neu_gleiche_liste(e4welt):
    # E4-8; Nachbar e3_1_7_8_auswahl_schutz_und_summen: keine Discovery.
    # Alter Weg: feste RTS-BR-Zuordnung, identische Belege/Bestand, reine Zaehlliste.
    root = e4welt[0].fremd_ordner / "RTS-BR/42"
    alt = mr.auswahl("42", [root], mr.Belege(stand=NOW), {}, jetzt=NOW, prozesse=[])
    neu = _e4_lauf(e4welt, scharf=False)["eintraege"]["42"]
    vergleich = lambda s: {(d["pfad"], d["bytes"]) for d in s["entfernbar"]}
    assert vergleich(alt) == vergleich(neu) and vergleich(alt)


@pytest.mark.parametrize("nachlesung", [False, True])
def test_e4_n1_quellenfehler_nennt_nur_verursacher(e4welt, nachlesung):
    # E4-4/Tabellenzeile Repo unlesbar. Nachbar e4_4_quellenfehler_sperrt_alles
    # prueft nicht, dass andere gesunde Repos NICHT im Fehler genannt werden.
    lesungen = 0
    def lesen(url):
        nonlocal lesungen
        if "Test/RTS-BR/issues/comments?" in url and "sort=" in url:
            lesungen += 1
            if lesungen == (2 if nachlesung else 1):
                raise mr.NichtPruefbar("Ursprung offline")
        return e4welt.gh(url)
    r = _e4_lauf(e4welt, gh=lesen)
    assert not r["geraeumt"] and not r["geprueft"]
    assert len(r["warnungen"]) == 1
    meldung = r["warnungen"][0]
    assert "Test/RTS-BR" in meldung and "pruefen" in meldung
    assert "Test/Neu-Spiel" not in meldung and "kalter-stern" not in meldung
    assert meldung.endswith("Ursprung offline")


@pytest.mark.parametrize("alle_ordner", [True, False])
def test_e4_n2_drei_marken_nur_ticket_sperren(e4welt, monkeypatch, alle_ordner):
    # E4-3/Zielmarken. Nachbar e4_3_nur_ein_projekt_gesperrt sperrt
    # ein ganzes Projekt, nicht ein doppelt markiertes Ticket in drei Projekten.
    orte = e4welt.orte
    dritt = orte.fremd_ordner / "ZZ-Spiel"
    dritt.mkdir()
    g(dritt, "clone", "--local", str(orte.fremd_ordner / "RTS-BR/_haupt"), "_haupt")
    g(dritt / "_haupt", "remote", "set-url", "origin", str(dritt / "_haupt"))
    namen = ("Neu-Spiel", "RTS-BR", "ZZ-Spiel") if alle_ordner else ("Neu-Spiel",)
    for name in namen:
        ort = orte.fremd_ordner / name / "44"
        ort.mkdir()
        g(ort, "init", "-b", "main")
        datei(ort / "beleg.txt", b"20200102T120000")
    def lesen(url):
        if "labels=" in url:
            return [*e4welt.gh(url), {"number": 44, "labels": []}]
        return e4welt.gh(url)
    monkeypatch.setitem(M1[0], "wurzel", str(orte.fremd_ordner))
    tickets, repos, runtime, orte_m1, kern = mr.umgebung(gh=lesen)
    assert "44" not in tickets.ziele and "44" not in tickets.projekte
    assert "44" not in tickets.raeum_nummern
    assert {orte.fremd_ordner / name / "44" for name in namen} <= set(tickets["44"])
    assert any("44" in w and "Projekt-Marken" in w for w in tickets.wiederanlauf_warnungen)
    r = mr.lauf(tickets, repos, runtime, ausfuehren=True, orte=orte_m1, kern=kern,
                gh=lesen, schnappschuss=list, jetzt=NOW)
    assert r["geprueft"] and {s["nr"] for s in r["geraeumt"]} == {"42", "43"}
    assert "44" not in r["eintraege"]
    assert all((orte.fremd_ordner / name / "44/beleg.txt").exists() for name in namen)


@pytest.mark.parametrize("zustand", ["wurzelfehler", "attribut_fehlt", "osfehler"])
def test_e4_n3_unbestimmbarer_ort_zaehlt_nur(auswahl_welt, tmp_path, monkeypatch, zustand):
    # E4-7. Nachbar m1_ort_bindet_alle_wirkungswege trifft nicht direkt
    # Projektname/Projektfreigabe und feste Engine-Namen bei unlesbaren Orten.
    from types import SimpleNamespace
    root, runs = auswahl_welt
    if zustand == "attribut_fehlt":
        monkeypatch.setattr(mr.wurzeln, "systemorte", lambda: SimpleNamespace())
    else:
        fehler = mr.wurzeln.WurzelFehler("Ort fehlt") if zustand == "wurzelfehler" else OSError("Ort unlesbar")
        def unlesbar():
            raise fehler
        monkeypatch.setattr(mr.wurzeln, "systemorte", unlesbar)
    # Nicht die alte synthetische RTS-BR-Naht treffen.
    ws = [root, tmp_path / "anderer-ort"]
    assert mr._projektname(ws) is None
    assert not mr.projekt_freigegeben(M1, True, "RTS-BR")
    assert mr.engine_haelt([{"name": "Unity.exe", "pfade": [str(root)]}], ws)
    s = mr.auswahl("42", ws, mr.Belege(), {}, jetzt=NOW, prozesse=[])
    assert s["anzahl"] == 1
    assert not mr.raeumen([s], tmp_path / "rt", M1, True, ausfuehren=True,
                          schnappschuss=list, jetzt=NOW)
    assert (runs[0] / "roh.bin").exists()


# Nachbesserung 1-8: nur Auftragsdateien; Abhaengigkeiten Git/GH,
# wurzeln/orca_ticket, Dateisystem und Sperre. Neue Abhaengigkeiten: leer.
# Verify RED: Jeder Test nennt vorab den bisher ungefangenen Fehler.
@pytest.mark.parametrize("zweite", ["fehlt", "gestoert", "aufgegeben"])
def test_e4_fix1_eigene_marken_sperren(e4welt, zweite):
    # E4-3/Zielmarken; Nachbar e4_n2_drei_marken_nur_ticket_sperren:
    # nur neu: zweite Marke ohne erfolgreich gelesene zweite Ticketliste.
    orte = e4welt.orte
    name = "Neu-Spiel" if zweite == "gestoert" else "Nicht-Lokal"
    if zweite == "aufgegeben":
        datei(orte.fremd_ordner / name / "AUFGEGEBEN", b"")
    def lesen(url):
        if "labels=projekt%3ARTS-BR" in url:
            return [{"number": 42, "labels": [{"name": "projekt:RTS-BR"},
                                                   {"name": "projekt:" + name}]}]
        if zweite == "gestoert" and "labels=projekt%3ANeu-Spiel" in url:
            raise mr.NichtPruefbar("offline")
        return e4welt.gh(url)
    r = _e4_lauf(e4welt, gh=lesen)
    assert r["geprueft"] and not r["geraeumt"], r["warnungen"]
    assert "42" not in r["eintraege"]
    assert (orte.fremd_ordner / "RTS-BR/42/messprotokoll/20200101T120000Z/roh.bin").exists()


@pytest.mark.parametrize("labels", [None, "kaputt", [None], [{}], [{"name": 42}]])
def test_e4_fix1_unlesbare_marken_sperren_projekt(e4welt, labels):
    # Tabellenzeile Ticketliste; Nachbar e4_3_nur_ein_projekt_gesperrt:
    # nur neu: erfolgreiche Antwort mit unlesbarem labels statt Abruffehler.
    def lesen(url):
        if "labels=projekt%3ARTS-BR" in url:
            d = {"number": 42}
            if labels is not None:
                d["labels"] = labels
            return [d]
        return e4welt.gh(url)
    tickets, *_ = mr.umgebung(gh=lesen)
    assert "RTS-BR" in tickets.projekt_fehler
    assert "42" not in tickets.ziele and "43" in tickets.ziele


@pytest.mark.parametrize("freigabe", ["alle", "rts", "keine"])
def test_e4_fix2_ein_wiederanlauf_protokoll(e4welt, monkeypatch, freigabe):
    # E4-9; Nachbar e4_9_wiederanlauf_ausserhalb_m1_bleibt:
    # nur neu: fester Uhrtakt, mehrere Projekte, hoechstens ein Protokoll.
    orte, gh = e4welt
    monkeypatch.setitem(M1[0], "wurzel", str(orte.fremd_ordner if freigabe == "alle"
        else orte.fremd_ordner / ("RTS-BR" if freigabe == "rts" else "Nicht-Frei")))
    _, _, runtime, *_ = mr.umgebung(gh=gh, wiederherstellen=True,
                                    schnappschuss=list, jetzt=NOW)
    assert len(list(runtime.glob("*.jsonl"))) == (0 if freigabe == "keine" else 1)


def test_e4_fix2_protokoll_kollision(tmp_path):
    # E3-10; Nachbar e4_fix2_ein_wiederanlauf_protokoll:
    # nur neu: verschiedene Aufrufe im selben Uhrtakt bleiben exklusiv/eindeutig.
    a = mr.Protokoll(tmp_path, NOW)
    try:
        a.zeile(phase="start")
        vorher = a.pfad.read_bytes()
        b = mr.Protokoll(tmp_path, NOW)
        b.close()
        assert a.pfad != b.pfad and a.pfad.read_bytes() == vorher
    finally:
        a.close()


@pytest.mark.parametrize("stoerung", ["repo", "historie", "historie_direkt", "github", "eigener_name"])
def test_e4_fix3_wiederanlauf_vor_globaler_sperre(e4welt, monkeypatch, stoerung):
    # E4-4/E4-9; Nachbar audit_wiederanlauf_vor_github:
    # nur neu: Discovery-/Historienfehler; oertlicher falscher Name bleibt liegen.
    orte, gh = e4welt
    alt = orte.fremd_ordner / "RTS-BR/42/messprotokoll/20200101T120000Z"
    rest = alt.with_name(alt.name + ".raeumen")
    alt.rename(rest)
    if stoerung == "repo":
        (orte.fremd_ordner / "Neu-Spiel/_haupt").rename(orte.hauptordner.parent / "geparkt")
    if stoerung in {"historie", "historie_direkt"}:
        datei(orte.hauptordner / "_runtime/messdaten_raeumen/alt.jsonl", b"kaputt\n")
    original = mr.git
    def git(repo, *args):
        if stoerung == "eigener_name" and Path(repo).parent.name == "RTS-BR" and args == ("remote", "get-url", "origin"):
            return b"https://github.com/Test/Falsch.git\n"
        return original(repo, *args)
    monkeypatch.setattr(mr, "git", git)
    def lesen(url):
        assert alt.exists() and not rest.exists()
        raise mr.NichtPruefbar("GitHub offline")
    try:
        tickets, repos, runtime, m1, kern = mr.umgebung(gh=lesen if stoerung == "github" else gh,
            wiederherstellen=stoerung != "historie_direkt", schnappschuss=list, jetzt=NOW)
        if stoerung in {"historie", "historie_direkt"}:
            r = mr.lauf(tickets, repos, runtime, ausfuehren=True, orte=m1, kern=kern,
                        gh=gh, schnappschuss=list, jetzt=NOW)
            assert not r["geprueft"] and not r["geraeumt"]
    except mr.NichtPruefbar:
        assert stoerung == "repo"
    assert alt.exists() is (stoerung != "eigener_name")
    assert rest.exists() is (stoerung == "eigener_name")


def test_e4_fix4_historie_nur_unter_sperre(e4welt, monkeypatch):
    # Tabellenzeile Protokoll; Nachbar e4_4_historie_ohne_cache:
    # nur neu: jede Historienlesung verlangt die echte umgebende OS-Sperre.
    from contextlib import contextmanager
    original, lesen = mr.lauf_sperre, mr._quellen_historie
    gehalten, aufrufe = [], []
    @contextmanager
    def sperre(*a, **kw):
        with original(*a, **kw):
            gehalten.append(True)
            try:
                yield
            finally:
                gehalten.pop()
    def historie(*a, **kw):
        assert gehalten, "Historie ohne raeumen.lock"
        aufrufe.append(True)
        return lesen(*a, **kw)
    monkeypatch.setattr(mr, "lauf_sperre", sperre)
    monkeypatch.setattr(mr, "_quellen_historie", historie)
    r = _e4_lauf(e4welt)
    assert r["geprueft"] and r["geraeumt"] and len(aufrufe) == 2


@pytest.mark.parametrize("rest,sperrt", [(b'{"phase":', False), (b'\xff', False),
    (b'kaputt\n', True), (b'kaputt\n{"phase":', True)])
def test_e4_fix5_halbe_letzte_zeile(e4welt, rest, sperrt):
    # Tabellenzeile Protokoll; Nachbar e4_4_historie_ohne_cache:
    # nur neu: abgebrochene letzte Zeile ist ungeschrieben, mittlere bleibt fatal.
    rt = e4welt[0].hauptordner / "_runtime/messdaten_raeumen"
    datei(rt / "alt.jsonl", b'{"phase":"quellen","quellen":[{"repo":"Test/RTS-BR"}]}\n' + rest)
    r = _e4_lauf(e4welt)
    assert r["geprueft"] is not sperrt, r["warnungen"]
    assert bool(r["geraeumt"]) is not sperrt


def test_e4_fix6_reparierte_einstellung_bleibt_gesperrt(e4welt, monkeypatch):
    # Tabellenzeile Einstellung; Nachbar e4_einstellung_nach_zweitem_fetch:
    # nur neu: ungueltig -> gueltig darf weder KeyError noch Freigabe ergeben.
    monkeypatch.setitem(M1[0], "wurzel", str(e4welt[0].fremd_ordner))
    basis = _e4_einstellung(e4welt, "Neu-Spiel", b'{"nach_landen_raeumen":true}')
    original, anzahl = mr._fetch, 0
    def fetch(repo):
        nonlocal anzahl
        if Path(repo) == basis:
            anzahl += 1
            if anzahl == 2:
                _e4_einstellung(e4welt, "Neu-Spiel", b'{}')
        return original(repo)
    monkeypatch.setattr(mr, "_fetch", fetch)
    r = _e4_lauf(e4welt)
    assert anzahl == 2 and r["geprueft"], r["warnungen"]
    assert {s["nr"] for s in r["geraeumt"]} == {"42"}
    assert (e4welt[0].fremd_ordner / "Neu-Spiel/43/messprotokoll/20200101T120000Z/roh.bin").exists()


def test_e4_fix7_gh_json_nennt_repo(e4welt):
    # Tabellenzeile Repo; Nachbar e4_n1_quellenfehler_nennt_nur_verursacher:
    # nur neu: JSONDecodeError an der GH-Grenze statt NichtPruefbar.
    def lesen(url):
        if "Test/RTS-BR/issues/comments?" in url:
            return json.loads("kaputt")
        return e4welt.gh(url)
    r = _e4_lauf(e4welt, gh=lesen)
    assert not r["geprueft"] and not r["geraeumt"]
    assert any("Test/RTS-BR" in w and "pruefen" in w for w in r["warnungen"])


def test_e4_fix8_steuerquelle_einmal(e4welt, monkeypatch):
    # E4-5; Nachbar e4_5_alle_oertlichen_quellen: nur neu zweimaliger
    # Steuerpfad aus Discovery/Ergaenzung und normalisiertes Duplikat.
    orte, gh = e4welt
    steuer = orte.arbeitsordner_dach / "42"
    steuer.mkdir(parents=True)
    tickets, *_ = mr.umgebung(gh=gh)
    assert tickets.quellen["42"] == [steuer]
    gesehen = []
    monkeypatch.setattr(mr, "linkziele_lesen", lambda ws, **kw: gesehen.extend(ws))
    b = mr.Belege()
    mr._quellschutz({}, {"42": [steuer, steuer / ".." / "42"]}, b)
    assert gesehen == [steuer]


def datei(p, inhalt=b"roh", gross=False):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("wb") as f:
        f.write(inhalt)
        if gross:
            f.truncate(mr.MB)
    return p


@pytest.fixture(autouse=True)
def kein_echtes_gh(monkeypatch):
    original = mr._kommando
    belege_bauen, umgebung = mr.belege_bauen, mr.umgebung
    def begrenzen(gh):
        # Testseiten duerfen bei einer Pagination-Regression nicht endlos sein.
        # 1500 > zwei Repos * drei Quellen * zwei Abschnitte * 100 Seiten.
        aufrufe = 0
        def begrenzt(url):
            nonlocal aufrufe
            aufrufe += 1
            assert aufrufe <= 1500, "gh-Testseiten enden nicht"
            return gh(url)
        return begrenzt
    def mit_gh_grenze(*args, gh=mr.gh_lesen, **kwargs):
        return belege_bauen(*args, gh=begrenzen(gh), **kwargs)
    def umgebung_mit_grenze(*args, gh=mr.gh_lesen, **kwargs):
        return umgebung(*args, gh=begrenzen(gh), **kwargs)
    monkeypatch.setattr(mr, "belege_bauen", mit_gh_grenze)
    monkeypatch.setattr(mr, "umgebung", umgebung_mit_grenze)
    def nur_git(argv):
        assert argv[0] == "git", "Tests duerfen kein echtes gh/Netz aufrufen"
        return original(argv)
    monkeypatch.setattr(mr, "_kommando", nur_git)
    # Neue gh_lesen-Tests nutzen das Original nur hinter ersetztem subprocess.run.
    return original


@pytest.fixture
def welt(tmp_path):
    root = tmp_path / "42"
    root.mkdir()
    runs = [root / "messprotokoll" / f"2020010{i}T120000Z-abcdef123456" for i in (1, 2, 3)]
    for r in runs:
        datei(r / "roh.bin", gross=True)
    return root, runs


# E3a dritte Nachbesserung: betroffen sind messdaten_raeumen, ticket_sitzung,
# beide Testdateien und 11c/11p. Worker/Orca/Workflow bleiben unveraendert (leer).
# Notwendigkeit: muss. Belege-Schutz und Listen-/Startvertrag, keine neue Faehigkeit.
# Blockwert 1 MiB: Bauplan; Ueberlappung 256 Zeichen: > 64 Hex bzw.
# 2 * 64 UTF-16-Bytes plus URL-Trenner; kein Datei-Groessenlimit.


# E3-4: Nachbar audit_arbeitsdateien_lesbar_oder_global_gesperrt hat keinen echten
# Lesefehler mit fremdem Loeschziel; neu: Erst- UND Nachlesung sperren global.
@pytest.mark.parametrize("spaet", [False, True])
def test_n3_arbeitsfehler_sperrt_alle_tickets(auswahl_welt, repos, tmp_path, monkeypatch, spaet):
    root, runs = auswahl_welt
    andere = tmp_path / "43"
    andere.mkdir()
    g(andere, "init", "-b", "main")
    beleg = datei(andere / "beleg.txt", b"20200101T120000")
    original, aufrufe = mr.belege_bauen, 0
    def lesen(*a, **kw):
        nonlocal aufrufe
        aufrufe += 1
        return original(*a, **kw)
    monkeypatch.setattr(mr, "belege_bauen", lesen)
    original_open = Path.open
    def offen(p, *a, **kw):
        if p == beleg and (not spaet or aufrufe >= 2):
            raise PermissionError("Beleg gesperrt")
        return original_open(p, *a, **kw)
    monkeypatch.setattr(Path, "open", offen)
    # Spaeter Fehler: erste Lesung neutral, Nachlesung unlesbar; ihr
    # unbekannter aktueller Inhalt koennte inzwischen einen Beleg enthalten.
    if spaet:
        beleg.write_bytes(b"neutral")
    r = mr.lauf({"42": [root], "43": [andere]}, repos[:1], tmp_path / "rt",
                ausfuehren=True, orte=M1, kern=True, gh=github_leer,
                schnappschuss=list, jetzt=NOW)
    assert not r["geraeumt"] and (runs[0] / "roh.bin").exists()
    assert any(str(andere) in w and "Beleg gesperrt" in w for w in r["warnungen"])


# E3-2/3: Nachbar r2_nachweis_schreibweisen liest kleine Dateien komplett;
# neu: beschraenkte read-Aufrufe und Kennung/Hash ueber Blockgrenze.
@pytest.mark.parametrize("kodierung", ["utf-8", "utf-16-le", "utf-16-be"])
@pytest.mark.parametrize("grenze", ["url", "kennung", "hash"])
def test_n3_text_blockweise_mit_ueberlappung(tmp_path, monkeypatch, kodierung, grenze):
    repo = tmp_path / "repo"
    repo.mkdir()
    g(repo, "init", "-b", "main")
    text = "https://ort/messprotokoll%2F20200101T120000Z " + "ab" * 32
    stelle = {"url": text.index("%2F") + 2, "kennung": text.index("2020") + 7,
              "hash": text.index("abab") + 23}[grenze]
    # UTF-16 faellt zusaetzlich mitten in die Code-Unit; keine BOM-Annahme.
    vor = len(text[:stelle].encode(kodierung)) + int(kodierung != "utf-8")
    prefix = b" " * (mr.BLOCK - vor)
    p = datei(repo / "beleg.txt", prefix + text.encode(kodierung) + b" " * (2 * mr.BLOCK))
    original, groessen = Path.open, []
    class Leser:
        def __init__(self, f):
            self.f = f
        def __enter__(self):
            return self
        def __exit__(self, *a):
            self.f.close()
        def read(self, n=-1):
            assert 0 < n <= mr.BLOCK, "Arbeitsdateien nie komplett einlesen"
            groessen.append(n)
            return self.f.read(n)
    def offen(pfad, *a, **kw):
        f = original(pfad, *a, **kw)
        return Leser(f) if pfad == p else f
    monkeypatch.setattr(Path, "open", offen)
    b = mr.Belege()
    mr.arbeitsbelege_lesen(repo, b)
    assert b.genannt({"20200101T120000"}) and b.hash_genannt("ab" * 32)
    assert len(groessen) >= 3


# E3-8: Nachbar audit_linkziel_datei_fehler betrifft Ziel, nicht den beim
# lstat verschwundenen Eintrag; Eltern-Neulesung muss dessen Fehlen belegen.
@pytest.mark.parametrize("bleibt", [False, True])
def test_n3_linkeintrag_neulesen(tmp_path, monkeypatch, bleibt):
    root = tmp_path / "42"
    root.mkdir()
    p = datei(root / "fluechtig")
    original_stat, original_scan = Path.lstat, mr.os.scandir
    scans = []
    def lesen(ort):
        scans.append(Path(ort))
        return original_scan(ort)
    def lstat(ort, *a, **kw):
        if ort == p:
            if not bleibt:
                p.unlink(missing_ok=True)
            raise FileNotFoundError("zwischen Liste und Lesen")
        return original_stat(ort, *a, **kw)
    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(mr.os, "scandir", lesen)
    fehler = []
    mr.linkziele_lesen([root], fehler=fehler)
    assert bool(fehler) is bleibt
    assert scans.count(root) >= 2


# E3-7: Nachbar audit_engine_datei hat falschen Marker im Unterordner;
# neu: echter Spielmarker direkt im Lauf erteilt keine Klein-Datei-Erlaubnis.
def test_n3_lauf_selbst_ist_keine_spielkopie(auswahl_welt):
    root, runs = auswahl_welt
    datei(runs[0] / "UnityPlayer.dll")
    datei(runs[0] / "klein.dat")
    assert {Path(d["pfad"]).name for d in waehlen(root)["entfernbar"]} == {"roh.bin"}


# Plan Liste/Obergrenze: Nachbar trockenlauf_nur_cache hat gesunde Belege;
# neu: gestriger Arbeitsfehler ist kein aktueller Auswahlfehler; kein Schreiben.
def test_n3_liste_alte_arbeitsfehler_nur_historisch(auswahl_welt, tmp_path):
    root, _ = auswahl_welt
    rt = tmp_path / "rt"
    rt.mkdir()
    b = mr.Belege(stand=NOW-50, arbeitsfehler={str(root): "gestern gesperrt"})
    mr._cache_schreiben(rt / "cache.json", {"format": mr.CACHE_FORMAT, "belege": b.daten()})
    vorher = (rt / "cache.json").read_bytes()
    s = mr.messdaten_liste("42", [root], rt, jetzt=NOW, schnappschuss=list)
    assert s["anzahl"] == 1 and not s["fehler"] and s["obergrenze"]
    assert (rt / "cache.json").read_bytes() == vorher


# Nachbesserung 6 / E3-2/3: Nachbar genannte_kennung_oder_hash prueft
# nur Grossbuchstaben; klein geschriebene Kennungen verloren ihren Schutz.
def test_n2_kennungen_und_hash_beidseitig_ohne_grossschreibung():
    b = mr.Belege()
    b.lesen("20261201t1015 " + "AB" * 32)
    assert b.genannt({"20261201T101500"})
    assert b.genannt({"20261201t101500z"})
    assert b.hash_genannt("AB" * 32)
    assert b.daten()["kennungen"] == ["20261201T1015"]


# Nachbesserung 4 / E3-4: Nachbar github_abschnitte prueft Fortschritt,
# nicht den seit-Stand bei vorgehender lokaler Uhr und leerem Folgelauf.
def test_n2_since_nur_github_zeit(repos):
    cache, urls = {}, []
    def gh(url):
        urls.append(url)
        return [{"body": "20200101t1200", "updated_at": "2020-01-01T00:00:00Z"}]
    mr.belege_bauen(repos[:1], [], cache, gh=gh, jetzt=NOW)
    key = "owner/repo1/issues/comments?"
    assert cache["kommentare"][key]["stand"] == 1577836800
    urls.clear()
    mr.belege_bauen(repos[:1], [], cache, gh=lambda u: urls.append(u) or [], jetzt=NOW+99)
    assert cache["kommentare"][key]["stand"] == 1577836800
    assert all("since=2019-12-31T23:59:59Z" in u for u in urls)


# Nachbesserung 5 / E3-4: Nachbar stille_leere_kommentare hat keinen
# gescheiterten Erstversuch im Cache und prueft keine erlaubte leere Quelle.
@pytest.mark.parametrize("quelle", ["issues/comments?", "pulls/comments?", "issues?state=all&"])
@pytest.mark.parametrize("widerspruch", [False, True])
def test_n2_leere_erstlesung_nach_fehler(repos, quelle, widerspruch):
    cache, urls = {}, []
    def offline(url):
        if quelle in url:
            raise mr.NichtPruefbar("offline")
        return github_leer(url)
    with pytest.raises(mr.NichtPruefbar, match="offline"):
        mr.belege_bauen(repos[:1], [], cache, gh=offline, jetzt=NOW)
    def gh(url):
        if quelle not in url:
            return github_leer(url)
        urls.append(url)
        if "sort=" not in url and widerspruch:
            return [{"body": "20200101T1200", "updated_at": "2020-01-01T00:00:00Z"}]
        return []
    if widerspruch:
        with pytest.raises(mr.NichtPruefbar, match="leer"):
            mr.belege_bauen(repos[:1], [], cache, gh=gh, jetzt=NOW+1)
    else:
        mr.belege_bauen(repos[:1], [], cache, gh=gh, jetzt=NOW+1)
        assert cache["kommentare"]["owner/repo1/" + quelle]["vollstaendig"]
    assert any("sort=" not in u and "since=" not in u for u in urls)


# Nachbesserung 5 / E3-4: Nachbar leere_erstlesung_nach_fehler nutzt eine
# unbekannte leere Quelle; hier alle drei ausdruecklichen Nie-leer-Ausnahmen.
@pytest.mark.parametrize("github,quelle", [
    ("owner/kalter-stern", "issues/comments?"),
    ("owner/kalter-stern", "issues?state=all&"),
    ("owner/RTS-BR", "issues?state=all&"),
])
def test_n2_bekannt_nie_leere_quellen_sperren_nach_fehler(repos, github, quelle):
    cache = {}
    def gh(url):
        if quelle in url:
            raise mr.NichtPruefbar("offline")
        return github_leer(url)
    with pytest.raises(mr.NichtPruefbar, match="offline"):
        mr.belege_bauen([(repos[0][0], github)], [], cache, gh=gh, jetzt=NOW)
    with pytest.raises(mr.NichtPruefbar, match="0 Eintraege"):
        mr.belege_bauen([(repos[0][0], github)], [], cache,
                        gh=lambda u: [] if quelle in u else github_leer(u), jetzt=NOW+1)


# Nachbesserung 4 / E3-4: Nachbar since_nur_github_zeit hat gueltige
# Zeitstempel; neu darf ein fehlender/kaputter Wert keinen Lese-Stand erzeugen.
@pytest.mark.parametrize("zeit", [None, "2020-99-01T00:00:00Z"])
def test_n2_unbrauchbare_github_zeit_sperrt(repos, zeit):
    cache = {}
    with pytest.raises(mr.NichtPruefbar, match="updated_at"):
        mr.belege_bauen(repos[:1], [], cache,
                        gh=lambda _: [{"body": "", "updated_at": zeit}], jetzt=NOW)
    assert "belege" not in cache
    assert not cache["kommentare"]["owner/repo1/issues/comments?"]["vollstaendig"]


# Nachbesserung 5 / E3-4: leere_erstlesung_nach_fehler hat kein ks-bau
# und keinen Cache-Roundtrip; neu bleiben dessen drei leere Quellen gueltig.
def test_n2_ks_bau_leer_cache_wiederverwendbar(repos, tmp_path):
    cache = {}
    repo = [(repos[0][0], "owner/ks-bau")]
    mr.belege_bauen(repo, [], cache, gh=lambda _: [], jetzt=NOW)
    mr._cache_schreiben(tmp_path / "cache.json", cache)
    geladen = mr._cache_lesen(tmp_path / "cache.json")
    assert geladen and all(b["vollstaendig"] for b in geladen["kommentare"].values())
    mr.belege_bauen(repo, [], geladen, gh=lambda _: [], jetzt=NOW+1)
    assert all(b["stand"] is None for b in geladen["kommentare"].values())


# Nachbesserung 2 / E3-8: Nachbar linkziel_in_anderem_ticket prueft
# Tageslauf ohne --nr; neu echter CLI-Pfad mit eingeschraenktem Raeumziel.
@pytest.mark.parametrize("quelle", ["link", "arbeit", "papier"])
def test_n2_nr_laesst_alle_quellen_lesen(auswahl_welt, repos, tmp_path, monkeypatch, capsys, quelle):
    root, runs = auswahl_welt
    andere = tmp_path / "fremd/RTS-BR/43"
    andere.mkdir(parents=True)
    g(andere, "init", "-b", "main")
    if quelle == "link":
        datei(andere / ".gitignore", b"verweis\n")
        _test_link(andere / "verweis", runs[0])
    elif quelle == "arbeit":
        datei(andere / "beleg.txt", b"20200101t1200")
    else:
        papier = tmp_path / "fremd/kalter-stern/43"
        papier.mkdir(parents=True)
        g(papier, "init", "-b", "main")
        datei(papier / "beleg.txt", b"20200101t1200")
    monkeypatch.setattr(mr, "umgebung", lambda *a, **k: (
        {"42": [root], "43": [andere]}, repos, tmp_path / "rt", M1, True))
    monkeypatch.setattr(mr, "gh_lesen", github_leer)
    original = mr.lauf
    def starten(*a, **kw):
        # Die alte synthetische Ablage liegt nicht in systemorte().fremd_ordner;
        # Papier als explizite Systemgrenze einspeisen statt Bestand zu suchen.
        if quelle == "papier":
            kw["papierordner"] = {"43": [papier]}
        return original(*a, **kw, gh=github_leer, schnappschuss=list, jetzt=NOW)
    monkeypatch.setattr(mr, "lauf", starten)
    assert mr.main(["--nr", "42", "--ausfuehren", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert set(result["eintraege"]) == {"42"}
    assert not result["geraeumt"] and (runs[0] / "roh.bin").exists()


def _test_link(p, ziel):
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(ziel), str(p))
    else:
        p.symlink_to(ziel, target_is_directory=True)


# Nachbesserung 3 / E3-4/8: Nachbar linkziel_datei_fehler testet nur
# einen kaputten Link, nicht fruehe Ziele und Geschwister nach Lesefehler.
def test_n2_linkfehler_liest_weiter_sperrt_global(auswahl_welt, repos, tmp_path, monkeypatch):
    root, runs = auswahl_welt
    andere = tmp_path / "43"
    andere.mkdir()
    _test_link(andere / "a", runs[0])
    (andere / "b").mkdir()
    _test_link(andere / "c", runs[1])
    original = mr.os.scandir
    def lesen(p):
        if Path(p) == andere / "b":
            raise PermissionError("Lesefehler b")
        return original(p)
    monkeypatch.setattr(mr.os, "scandir", lesen)
    b = mr.Belege()
    mr._quellschutz({"42": [root], "43": [andere]}, {}, b)
    assert {runs[0].resolve(), runs[1].resolve()} <= b.linkziele
    r = mr.lauf({"42": [root], "43": [andere]}, repos, tmp_path / "rt",
                ausfuehren=True, orte=M1, kern=True, gh=github_leer,
                schnappschuss=list, jetzt=NOW)
    assert not r["geraeumt"]
    assert any("Lesefehler b" in w and str(andere) in w for w in r["warnungen"])


# Nachbesserung 8 / Plan Abbruch: Nachbar wiederanlauf_vor_github prueft
# Reihenfolge, nicht einen unlesbaren Unterordner vor einem gesunden Rest.
def test_n2_wiederanlauf_je_unterordner(tmp_path, monkeypatch):
    root = tmp_path / "messprotokoll"
    (root / "a").mkdir(parents=True)
    rest = root / "20200101T120000Z.raeumen"
    rest.mkdir()
    original = mr._messdaten_ort
    def lesen(p, rel, **kw):
        if Path(p) / rel == root / "a":
            raise PermissionError("Unterordner unlesbar")
        return original(p, rel, **kw)
    monkeypatch.setattr(mr, "_messdaten_ort", lesen)
    warnungen = []
    p = mr.Protokoll(tmp_path, NOW, warnungen)
    try:
        mr.wiederanlauf([root], p)
    finally:
        p.close()
    assert rest.with_name("20200101T120000Z").is_dir() and not rest.exists()
    assert any("Unterordner unlesbar" in w for w in warnungen)


# Nachbesserung 9 / Plan Zwischenspeicher: Nachbar cache_bei_abbruch
# prueft Fortschritt bei Abbruch, nicht die Zahl der Voll-Serialisierungen.
def test_n2_cache_nur_alle_20_seiten(repos):
    cache, gespeichert = {}, []
    from urllib.parse import parse_qs, urlsplit
    def gh(url):
        if "/issues/comments?" not in url:
            return github_leer(url)
        q = parse_qs(urlsplit(url).query)
        sek = 0 if "since" not in q else int(q["since"][0][17:19]) + 1
        if sek >= 22:
            return []
        return [{"body": "", "updated_at": f"2020-01-01T00:00:{sek+1:02d}Z"}] * 100
    mr.belege_bauen(repos[:1], [], cache, gh=gh, jetzt=NOW,
                    speichern=lambda: gespeichert.append(json.loads(json.dumps(cache))))
    assert len(gespeichert) == 5  # Git, Seite 20, drei Quellenenden


# Nachbesserung 9 / E3-4: Nachbar cache_bei_abbruch faehrt lauf();
# neu wird auch ein Abbruch der zweiten/direkten Quellenlesung gesichert.
def test_n2_cache_auch_abbruch_direkter_quelle(repos):
    cache, gespeichert = {}, []
    def gh(url):
        if "since=" in url:
            raise KeyboardInterrupt("Abbruch")
        return [{"body": "20200101T1200", "updated_at": "2020-01-01T00:00:00Z"}] * 100
    with pytest.raises(KeyboardInterrupt):
        mr.belege_bauen(repos[:1], [], cache, gh=gh, jetzt=NOW,
                        speichern=lambda: gespeichert.append(json.loads(json.dumps(cache))))
    assert gespeichert[-1]["kommentare"]["owner/repo1/issues/comments?"]["fortsetzung"] is not None
    assert "belege" not in gespeichert[-1]


# Nachbesserung 7 / E3-4/8: Nachbar cli_orte_nur_rts_br hat nur gesunde
# Wurzeln; neu darf eine unbrauchbare Wurzel nicht alle Zaehlungen abbrechen.
@pytest.mark.parametrize("kaputt", ["link", "unlesbar"])
def test_n2_umgebung_unbrauchbares_ticket_sperrt_global(auswahl_welt, repos, tmp_path, monkeypatch, kaputt, grundkopie_alt):
    from types import SimpleNamespace

    import orca_ticket
    import wurzeln
    root, _ = auswahl_welt
    fremd = tmp_path / "fremd"
    schlecht = fremd / "RTS-BR/41"
    schlecht.parent.mkdir(parents=True)
    if kaputt == "link":
        _test_link(schlecht, root)
    else:
        schlecht.mkdir()
        original = mr._messdaten_ort
        def lesen(p, rel, **kw):
            if Path(p) / rel == schlecht:
                raise PermissionError("Ticket unlesbar")
            return original(p, rel, **kw)
        monkeypatch.setattr(mr, "_messdaten_ort", lesen)
    # Das gesunde Ticket ist ein echter eigener Wegwerf-Gitordner.
    steuer = tmp_path / "steuer"
    (steuer / "42").mkdir(parents=True)
    root.rename(steuer / "42/_runtime")
    monkeypatch.setattr(wurzeln, "systemorte", lambda: SimpleNamespace(
        fremd_ordner=fremd, arbeitsordner_dach=steuer, hauptordner=tmp_path / "haupt"))
    monkeypatch.setattr(orca_ticket, "raeum_liste_lesen", lambda: M1)
    monkeypatch.setattr(orca_ticket, "kern_raeum_orte_eingebaut", lambda: True)
    grundkopie_alt(fremd / "RTS-BR")
    tickets, _, _, _, _ = mr.umgebung(gh=lambda _: [{"number": n, "labels": []} for n in (41, 42)])
    assert set(tickets) == {"41", "42"}
    assert set(mr.umgebung("42", gh=lambda _: [{"number": n, "labels": []} for n in (41, 42)])[0]) == set(tickets)
    # Auch --nr darf die unbrauchbare Quelle nicht abschneiden.
    r = mr.lauf(tickets, repos, tmp_path / "rt", gh=github_leer,
                schnappschuss=list, jetzt=NOW)
    # Dritte Nachbesserung: eine unlesbare Quelle kann Belege fuer 42
    # enthalten; die bisherige lokale Fehlersperre war nicht ausreichend.
    assert r["eintraege"]["42"]["anzahl"] == 0
    assert r["eintraege"]["42"]["fehler"] and not r["geraeumt"]
    assert any(str(schlecht) in w for w in r["warnungen"])


# Nachbesserung 10 / Plan Restrisiko Review-Zusammenfassung: Nachbar
# cache_formatnummer prueft keine Aussage im Konsumenten-Handbuch.
@pytest.mark.parametrize("blatt", ["11c_ticket_sitzung.md", "11p_worker_orte_raeumen.md"])
def test_n2_doku_nennt_review_luecke_und_format(blatt):
    text = (Path(__file__).parents[1] / "docs/tech/scripts" / blatt).read_text(encoding="utf-8")
    # V7: Planpunkte 1/6 verlangen alle Lesarten auch fuer Kennungen/Hashes.
    # Format 11 muss auch bisher als Medien verkannte Textbelege neu lesen.
    assert mr.CACHE_FORMAT == 11
    assert f"Cache-Format {mr.CACHE_FORMAT}" in text
    assert "Review-Haupttexte" in text and "nicht gelesen" in text
    assert "saemtliche Issue" not in text and "sämtliche Issue" not in text


def test_e3_1_art_kennung_zwei_juengste_abgeschlossen(welt):
    root, runs = welt
    ds, ls, _ = mr.inventar(root)
    assert len({l.art for l in ls.values()}) == 1
    assert mr.zwei_juengste(ls) == {r.relative_to(root).as_posix() for r in runs[1:]}
    assert all(l.neu < NOW - mr.TAG for l in ls.values())
    assert len(ds) == 3
    assert mr.lauf_kennung("messprotokoll/x/abnahme_takt_20200101T120000/sub/20200102T120000/a")[0].endswith("abnahme_takt_20200101T120000")


def test_e3_7_spielkopie_und_e3_8_schutz(welt):
    root, runs = welt
    datei(runs[0] / "spiel/UnityPlayer.dll")
    datei(runs[0] / "spiel/bild.png")
    datei(runs[0] / "merken/BEHALTEN")
    datei(runs[0] / "merken/gross.bin", gross=True)
    datei(root / "fest/roh.bin", gross=True)
    ds, _, schutz = mr.inventar(root)
    assert any(d.kopie and d.pfad.name == "UnityPlayer.dll" for d in ds)
    # Metadaten geschuetzter Dateien zaehlen mit, ihre Inhalte werden nie gelesen.
    assert next(d for d in ds if d.pfad.name == "gross.bin").schutz == "BEHALTEN"
    assert any(s["grund"] == "BEHALTEN" for s in schutz)
    assert mr.geschuetzt("a/bild.png") and mr.geschuetzt("a/lauf.json.tmp")
    assert mr.geschuetzt("a/" + "." + "env.secret") and mr.geschuetzt("a/source.cs")
    assert next(d for d in ds if d.rel == "fest/roh.bin").lauf is None


def test_e3_8_verknuepfung_ohne_ziel_lesung(welt, tmp_path):
    root, runs = welt
    ziel = tmp_path / "aussen"
    datei(ziel / "fremd.bin")
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(runs[0] / "link"), str(ziel)],
                       check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=30,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    else:
        (runs[0] / "link").symlink_to(ziel, target_is_directory=True)
    ds, _, schutz = mr.inventar(root)
    assert not any("fremd.bin" in d.rel for d in ds)
    assert any(s["grund"] == "Verknuepfung" for s in schutz)
    assert (ziel / "fremd.bin").read_bytes() == b"roh"


def g(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=30,
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0).stdout


@pytest.fixture
def repos(tmp_path):
    result = []
    for i in (1, 2):
        p = tmp_path / f"repo{i}"
        p.mkdir()
        g(p, "init", "-b", "main")
        g(p, "config", "user.name", "Test")
        g(p, "config", "user.email", "test@example.invalid")
        datei(p / "main.txt", b"Hauptzweig ohne Messlauf-Verweis")
        g(p, "add", ".")
        g(p, "commit", "-m", "main")
        g(p, "remote", "add", "origin", str(p))
        result.append((p, f"owner/repo{i}"))
    return result


@pytest.mark.parametrize("quelle", [
    "main", "zweig", "index", "index-ohne-arbeitsdatei", "index-voll", "index-voll-ohne-arbeitsdatei"])
def test_audit_versionierter_laufpfad_schuetzt(repos, auswahl_welt, quelle):
    # E3-2: naechster e3_2_3_git_refs: Kennung nur im Inhalt, nicht im Pfad.
    repo = repos[0][0]
    root, runs = auswahl_welt
    name = f"messprotokoll/{runs[0].name}/lauf.json"
    if quelle == "zweig":
        g(repo, "checkout", "-b", "beleg")
    datei(repo / name, b"neutral")
    g(repo, "add", name)
    if quelle in ("main", "zweig"):
        g(repo, "commit", "-m", "Laufpfad")
        if quelle == "zweig":
            g(repo, "checkout", "main")
    if quelle.endswith("ohne-arbeitsdatei"):
        (repo / name).unlink()  # Index-Beleg bleibt auch ohne Arbeitskopie gueltig.
    voll = quelle.startswith("index-voll")
    b = mr.belege_bauen(repos[:1], [] if voll else [repo], {}, gh=github_leer, jetzt=NOW)
    if voll:
        mr.arbeitsbelege_lesen(repo, b, alle=True)  # Lesepfad der Unter-Repos.
    assert b.genannt({runs[0].name[:15]})
    assert str(runs[0] / "roh.bin") not in {d["pfad"] for d in waehlen(root, b)["entfernbar"]}


def test_audit_git_pfade_einmal_ohne_projekt_selbstschutz(repos, monkeypatch):
    # E3-9: naechster e3b_cache_ganz_ohne_hash hat keine versionierten Quellen.
    repo = repos[0][0]
    projekt = repo / "_runtime/probe"
    datei(repo / ".gitignore", b"Library/\n")
    datei(projekt / "Assets/quelle.cs", b"neutral")
    datei(projekt / "ProjectSettings/ProjectVersion.txt", b"Unity")
    datei(projekt / "Library/cache.bin")
    g(repo, "add", ".")
    g(repo, "commit", "-m", "Projektquellen")
    for i in range(3):
        g(repo, "branch", f"beleg{i}")
        g(repo, "update-ref", f"refs/heads/beleg{i}",
          g(repo, "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", f"beleg{i}").decode().strip())
    original_git, original_findall = mr.git, mr.STEMPEL.findall
    baum_aufrufe, pfad_lesungen = [], []
    class Stempel:
        def findall(self, text):
            if text == "_runtime/probe/Assets/quelle.cs":
                pfad_lesungen.append(text)
            return original_findall(text)
    def git(repo, *args):
        if args[:1] == ("ls-tree",):
            baum_aufrufe.append(args)
        return original_git(repo, *args)
    monkeypatch.setattr(mr, "STEMPEL", Stempel())
    monkeypatch.setattr(mr, "git", git)
    # Auch ein im Index geaenderter, bereits gelesener Pfad zaehlt nur einmal.
    datei(projekt / "Assets/quelle.cs", b"neutral aktualisiert")
    g(repo, "add", "_runtime/probe/Assets/quelle.cs")
    b = mr.belege_bauen(repos[:1], [repo], {}, gh=github_leer, jetzt=NOW)
    assert len(baum_aufrufe) == 4  # nur die bestehenden ls-tree-Aufrufe je Ref
    assert pfad_lesungen == ["_runtime/probe/Assets/quelle.cs"]
    assert not b.projekt_genannt(projekt)
    assert str(projekt / "Library/cache.bin") in {d["pfad"] for d in waehlen(repo, b)["entfernbar"]}


def test_audit_unversionierter_laufpfad_kein_selbstschutz(auswahl_welt):
    # E3-1: naechster e3_1_7_8_auswahl liest keine Arbeitsbelege.
    root, runs = auswahl_welt
    datei(root / ".gitignore", b"*.bin\n")
    datei(runs[0] / "lauf.json", b"neutral")
    b = mr.Belege()
    mr.arbeitsbelege_lesen(root, b)
    assert not b.genannt({runs[0].name[:15]})
    assert str(runs[0] / "roh.bin") in {d["pfad"] for d in waehlen(root, b)["entfernbar"]}


@pytest.mark.parametrize("quelle", ["main", "index"])
def test_audit_geheimer_git_pfad_keine_kennung(repos, quelle):
    # Plan: Schluessel-Namen bleiben ausgeschlossen, auch deren Pfad-Kennungen.
    repo = repos[0][0]
    name = "messprotokoll/20200109T120000Z/" + ".env.test"
    datei(repo / name, b"neutral")
    g(repo, "add", name)
    if quelle == "main":
        g(repo, "commit", "-m", "Geschuetzter Name")
    b = mr.belege_bauen(repos[:1], [repo], {}, gh=github_leer, jetzt=NOW)
    assert not b.genannt({"20200109T120000"})


def test_e3_2_3_git_refs_arbeitsdateien_kommentare_und_cache(repos):
    # E2 las nur Dateinamen im eigenen Index; hier echte Blobs beider Repos.
    # Nur dieser Beleg-Test setzt absichtlich den Verweis auf den alten Lauf.
    datei(repos[0][0] / "main.txt", b"20200101T1200")
    g(repos[0][0], "add", ".")
    g(repos[0][0], "commit", "-m", "Beleg")
    p = repos[1][0]
    g(p, "checkout", "-b", "lokal")
    datei(p / "zweig.txt", b"20200102T1200 " + b"a" * 12)
    g(p, "add", ".")
    g(p, "commit", "-m", "zweig")
    g(p, "checkout", "main")
    datei(p / "neu.txt", b"20200103T1200")
    cache, calls = {}, []
    def gh(url):
        calls.append(url)
        return [{"body": "https://x/messprotokoll%2F20200104T120000%2Fx", "title": "20200105T1200",
                 "updated_at": "2020-01-01T00:00:00Z"}]
    b = mr.belege_bauen(repos, [p], cache, gh=gh, jetzt=NOW)
    assert b.genannt({"20200101T120000", "20200102T120000"})
    assert {f"2020010{i}T1200" for i in (1, 2, 3, 5)} <= b.kennungen
    assert "20200104T120000" in b.kennungen
    assert b.hash_genannt("a" * 64)
    # Drei verschiedene Inhalte: ungenannter Hauptzweig, genannter Hauptzweig, Zweigbeleg.
    assert len(calls) == 6 and len(cache["blobs"]) == 3
    calls.clear()
    b2 = mr.belege_bauen(repos, [p], cache, gh=gh, jetzt=NOW+1)
    assert all("since=" in c for c in calls)
    assert b.kennungen == b2.kennungen


def test_e3_4_gh_seite_und_ref_unlesbar(repos):
    calls = []
    def gh(url):
        calls.append(url)
        if "page=2" in url:
            raise mr.NichtPruefbar("gh Seite 2 offline")
        return [{"body": "", "updated_at": "2020-01-01T00:00:00Z"}] * 100
    with pytest.raises(mr.NichtPruefbar, match="Seite 2"):
        mr.belege_bauen(repos, [], {}, gh=gh, jetzt=NOW)
    # Audit 1: Cursor-Seite 1 ueberlappt vor Seite 2; keine Pruefung entfaellt.
    assert len(calls) == 3
    # Fehlende origin/main ist keine leere Belegmenge.
    g(repos[0][0], "remote", "remove", "origin")
    with pytest.raises(mr.NichtPruefbar, match="fetch"):
        mr.belege_bauen(repos, [], {}, gh=lambda _: [], jetzt=NOW)


def test_plan_schluessel_dateien_nie_oeffnen(repos, monkeypatch):
    p = repos[0][0]
    secret = p / ("." + "env.test")
    datei(secret, b"20200109T1200")
    g(p, "add", ".")
    g(p, "commit", "-m", "secret fixture")
    original = Path.open
    def bewacht(self, *a, **kw):
        assert self != secret, "Schluessel-Datei geoeffnet"
        return original(self, *a, **kw)
    monkeypatch.setattr(Path, "open", bewacht)
    b = mr.belege_bauen(repos, [p], {}, gh=github_leer, jetzt=NOW)
    assert "20200109T1200" not in b.kennungen


def test_e3_3_hash_cache_und_aenderung(welt, monkeypatch):
    root, runs = welt
    p = runs[0] / "roh.bin"
    cache = {}
    h = mr.pruefsumme(p, p.stat(), cache)
    assert len(h) == 64
    monkeypatch.setattr(Path, "open", lambda *a, **k: pytest.fail("Hash-Cache nicht benutzt"))
    assert mr.pruefsumme(p, p.stat(), cache) == h
    assert mr.pruefsumme(root / "fehlt", p.stat(), cache, nur_cache=True) is None


@pytest.fixture
def auswahl_welt(welt):
    root, runs = welt
    g(root, "init", "-b", "main")
    datei(root / ".gitignore", b"messprotokoll/\n")
    return root, runs


def waehlen(root, belege=None, **kw):
    return mr.auswahl("42", [root], mr.Belege() if belege is None else belege,
                      {}, jetzt=NOW, prozesse=[], **kw)


def test_e3_1_7_8_auswahl_schutz_und_summen(auswahl_welt):
    root, runs = auswahl_welt
    datei(runs[0] / "klein.bin")
    datei(runs[0] / "quelle.cs", gross=True)
    datei(runs[0] / "ergebnis.bin", gross=True)
    datei(runs[0] / "spiel/UnityPlayer.dll")
    datei(runs[0] / "spiel/klein.dat")
    datei(runs[0] / "spiel/bild.png")
    datei(runs[0] / "merken/BEHALTEN")
    datei(runs[0] / "merken/a.bin", gross=True)
    datei(root / "messprotokoll/unbekannt/a.bin", gross=True)
    datei(runs[0] / "versioniert.bin", gross=True)
    g(root, "add", "-f", str(runs[0] / "versioniert.bin"))
    s = waehlen(root)
    assert not s["fehler"]
    assert {Path(d["pfad"]).name for d in s["entfernbar"]} == {"roh.bin", "UnityPlayer.dll", "klein.dat"}
    assert s["anzahl"] == 3 and s["bytes"] == sum(d["bytes"] for d in s["entfernbar"])
    assert s["schutz"]["zwei juengste je Art"]["anzahl"] == 2
    assert "in keinem Lauf" in s["schutz"]
    assert any(x["grund"] == "BEHALTEN" for x in s["uebersprungen"])


def test_e3_2_3_genannte_kennung_oder_hash(auswahl_welt):
    root, runs = auswahl_welt
    b = mr.Belege()
    b.lesen("messprotokoll%2F20200101T1200%2Ffile")
    assert not waehlen(root, b)["entfernbar"]
    b = mr.Belege()
    h = mr.pruefsumme(runs[0] / "roh.bin", (runs[0] / "roh.bin").stat(), {})
    b.lesen(h[:12])
    s = waehlen(root, b)
    assert not s["entfernbar"] and "Pruefsumme genannt" in s["schutz"]


def test_e3_1_frische_und_e3_5_engine_ticket_sperre(auswahl_welt):
    root, runs = auswahl_welt
    os.utime(runs[0] / "roh.bin", (NOW, NOW))
    assert not waehlen(root)["entfernbar"]
    s = mr.auswahl("42", [root], mr.Belege(), {}, jetzt=NOW,
                   prozesse=[{"name": "UnrealEditor-Cmd.exe", "pfade": [str(root / "projekt")]}])
    assert not s["entfernbar"] and "Engine im Ticket" in s["uebersprungen"]


def test_e3_4_hash_lesefehler_sperrt_einheit(auswahl_welt, monkeypatch):
    root, _ = auswahl_welt
    def kaputt(*a, **k):
        raise OSError("Hash nicht lesbar")
    monkeypatch.setattr(mr, "pruefsumme", kaputt)
    s = waehlen(root)
    assert not s["entfernbar"] and "Hash nicht lesbar" in s["fehler"][0]


M1 = [{"id": "M1", "stellung": "raeumen", "go": "Hans #5401", "mechanik": "messdaten"}]


def raeum(s, runtime, **kw):
    return mr.raeumen([s], runtime, M1, True, ausfuehren=True,
                      schnappschuss=list, jetzt=NOW, **kw)


@pytest.mark.parametrize("ausfuehren,orte,kern", [(False, M1, True), (True, [], True),
    (True, [{"go": " "}], True), (True, [{"stellung": "melden"}], True),
    (True, M1, False)])
def test_plan_drei_freigaben_vor_umbenennen(auswahl_welt, tmp_path, ausfuehren, orte, kern):
    # Erst nach m1_testort kopieren, damit nur die jeweilige Freigabe abweicht.
    orte = [{**M1[0], **ort} for ort in orte]
    root, runs = auswahl_welt
    s = waehlen(root)
    rt = tmp_path / "runtime"
    assert mr.raeumen([s], rt, orte, kern, ausfuehren=ausfuehren) == []
    assert not rt.exists()
    assert all((r / "roh.bin").exists() for r in runs)


def test_e3_1_7_10_loeschen_und_protokoll(auswahl_welt, tmp_path):
    root, runs = auswahl_welt
    datei(runs[0] / "spiel/UnityPlayer.dll")
    datei(runs[0] / "spiel/klein.dat")
    datei(runs[0] / "spiel/bild.png")
    datei(runs[0] / "quelle.py")
    s = waehlen(root)
    rt = tmp_path / "runtime"
    result = raeum(s, rt)
    assert len(result) == 3
    assert not (runs[0] / "roh.bin").exists()
    assert not (runs[0] / "spiel/UnityPlayer.dll").exists()
    assert (runs[0] / "spiel/bild.png").exists() and (runs[0] / "quelle.py").exists()
    assert (runs[1] / "roh.bin").exists()
    zeilen = [json.loads(z) for z in next(rt.glob("*.jsonl")).read_text().splitlines()]
    assert "frei_vorher" in zeilen[0] and "frei_nachher" in zeilen[-1]
    vorher = [z for z in zeilen if z["phase"] == "vor_loeschen"]
    assert len(vorher) == 3
    assert all({"pfad", "bytes", "logische_bytes", "sha256", "grund"} <= z.keys() for z in vorher)
    assert all(len(z["sha256"]) == 64 for z in vorher)
    assert not list(root.rglob("*.raeumen"))


def test_plan_neuer_dateistand_nach_liste(auswahl_welt, tmp_path):
    root, runs = auswahl_welt
    s = waehlen(root)
    datei(runs[0] / "neu.bin")
    assert raeum(s, tmp_path / "runtime") == []
    assert (runs[0] / "roh.bin").exists() and (runs[0] / "neu.bin").exists()


def test_plan_umbenennen_scheitert_an_offener_datei(auswahl_welt, tmp_path, monkeypatch):
    root, runs = auswahl_welt
    s = waehlen(root)
    # Windows realer offener Handle; POSIX hat keinen solchen Rename-Schutz,
    # deshalb dort dieselbe OS-Fehlergrenze injizieren, nicht den Schutz ersetzen.
    original = Path.rename
    def gesperrt(self, ziel):
        if self == runs[0]:
            raise PermissionError("offene Datei")
        return original(self, ziel)
    if os.name != "nt":
        monkeypatch.setattr(Path, "rename", gesperrt)
    with (runs[0] / "roh.bin").open("rb"):
        assert raeum(s, tmp_path / "runtime") == []
    assert (runs[0] / "roh.bin").exists()


@pytest.mark.parametrize("art", ["alter_pfad", "neuer_pfad", "BEHALTEN", "neue_datei", "engine", "fehler"])
def test_e3_6_neupruefung_nach_umbenennen(auswahl_welt, tmp_path, art):
    root, runs = auswahl_welt
    s = waehlen(root)
    neu = runs[0].with_name(runs[0].name + ".raeumen")
    def frisch():
        if not neu.exists():
            return []  # erster Schnappschuss vor dem Umbenennen
        assert neu.is_dir() and not runs[0].exists()
        if art == "BEHALTEN":
            datei(neu / "BEHALTEN")
        if art == "neue_datei":
            datei(neu / "neu.bin")
        if art == "fehler":
            raise mr.NichtPruefbar("Prozess-Liste unlesbar")
        if art in ("alter_pfad", "neuer_pfad", "engine"):
            return [{"name": "Unity.exe" if art == "engine" else "python.exe",
                     "pfade": [str(runs[0] if art == "alter_pfad" else neu)]}]
        return []
    assert mr.raeumen([s], tmp_path / "runtime", M1, True, ausfuehren=True,
                     schnappschuss=frisch, jetzt=NOW) == []
    assert (runs[0] / "roh.bin").exists() and not neu.exists()


def test_plan_abbruch_mittendrin_zweiter_lauf(auswahl_welt, tmp_path, monkeypatch):
    root, runs = auswahl_welt
    datei(runs[0] / "z.bin", gross=True)
    original = Path.unlink
    n = 0
    def abbrechen(self, *a, **k):
        nonlocal n
        if self.name.endswith(".bin"):
            n += 1
            if n == 2:
                raise KeyboardInterrupt("Abbruch")
        return original(self, *a, **k)
    monkeypatch.setattr(Path, "unlink", abbrechen)
    with pytest.raises(KeyboardInterrupt):
        raeum(waehlen(root), tmp_path / "rt1")
    assert runs[0].exists() and len(list(runs[0].glob("*.bin"))) == 1
    monkeypatch.setattr(Path, "unlink", original)
    assert len(raeum(waehlen(root), tmp_path / "rt2")) == 1


@pytest.mark.parametrize("belegt", [False, True])
def test_plan_abbruch_nach_rename_wiederanlauf(auswahl_welt, tmp_path, belegt):
    root, runs = auswahl_welt
    neu = runs[0].with_name(runs[0].name + ".raeumen")
    runs[0].rename(neu)
    if belegt:
        runs[0].mkdir()
    rt = tmp_path / "runtime"
    rt.mkdir()
    p = mr.Protokoll(rt, NOW)
    try:
        mr.wiederanlauf([root], p)
    finally:
        p.close()
    assert runs[0].exists()
    assert neu.exists() == belegt
    if belegt:
        assert (neu / "roh.bin").exists()
        assert "alter Name belegt" in p.pfad.read_text()
    else:
        assert (runs[0] / "roh.bin").exists()


def test_e3_10_protokoll_nicht_schreibbar_loescht_nichts(auswahl_welt, tmp_path, monkeypatch):
    root, runs = auswahl_welt
    def kaputt(self, **kw):
        raise OSError("Protokoll voll")
    monkeypatch.setattr(mr.Protokoll, "zeile", kaputt)
    with pytest.raises(OSError, match="Protokoll voll"):
        raeum(waehlen(root), tmp_path / "runtime")
    assert all((r / "roh.bin").exists() for r in runs)


def test_e3_9_uebersprungen_je_ticket_grund_mit_drei_beispielen(probe, repos, tmp_path):
    # E3-8/9: Bestand test_e3_1_7_8_auswahl_schutz_und_summen prueft
    # Schutz, aber weder Berichtsgroesse noch oberste BEHALTEN-Ordner.
    root, projekt = probe
    for i in range(5):
        ort = projekt / f"merken{i}"
        datei(ort / "BEHALTEN")
        datei(ort / "tief/noch_tiefer/BEHALTEN")
        datei(ort / "tief/noch_tiefer/bleibt.bin")
    result = mr.lauf({"42": [root], "43": [root]}, repos, tmp_path / "rt",
                     gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not result["warnungen"]
    for nr in ("42", "43"):
        gruppen = [s for s in result["uebersprungen"] if s["nr"] == nr]
        assert len(gruppen) == 1
        gruppe = gruppen[0]
        assert gruppe["grund"] == "BEHALTEN"
        assert gruppe["anzahl"] == 5
        assert len(gruppe["beispiele"]) == 3
        assert set(gruppe["beispiele"]) <= {str(projekt / f"merken{i}") for i in range(5)}
        assert all("tief" not in p for p in gruppe["beispiele"])
    assert all((projekt / f"merken{i}/tief/noch_tiefer/bleibt.bin").exists() for i in range(5))


def test_plan_trockenlauf_nur_cache_und_liste_streng_lesend(auswahl_welt, repos, tmp_path, monkeypatch):
    root, runs = auswahl_welt
    rt = tmp_path / "runtime"
    vorher = mr._snapshot(root)
    result = mr.lauf({"42": [root]}, repos, rt, gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not result["warnungen"] and not result["geraeumt"]
    assert result["eintraege"]["42"]["anzahl"] == 1
    assert mr._snapshot(root) == vorher
    assert {p.name for p in rt.iterdir()} == {"cache.json", "raeumen.lock"}
    stand = {p: p.read_bytes() for p in rt.iterdir()}
    original_git = mr.git
    def nur_lesend(repo, *args):
        assert args[0] == "ls-files", "Liste darf kein fetch/status/gh ausfuehren"
        return original_git(repo, *args)
    monkeypatch.setattr(mr, "git", nur_lesend)
    monkeypatch.setattr(mr, "gh_lesen", lambda _: pytest.fail("gh in Liste"))
    original_open = Path.open
    def kein_hash(self, *a, **k):
        assert self.suffix != ".bin", "Liste darf keine neue Pruefsumme bilden"
        return original_open(self, *a, **k)
    monkeypatch.setattr(Path, "open", kein_hash)
    s = mr.messdaten_liste("42", [root], rt, jetzt=NOW+1, schnappschuss=list)
    assert s["belege_geprueft"] and s["beleg_alter_s"] == 1 and s["obergrenze"]
    assert [d["pfad"] for d in s["entfernbar"]] == [str(runs[0] / "roh.bin")]
    assert {p: p.read_bytes() for p in rt.iterdir()} == stand
    assert mr._snapshot(root) == vorher
    fehlend = mr.messdaten_liste("42", [root], tmp_path / "kein-cache", jetzt=NOW, schnappschuss=list)
    assert not fehlend["belege_geprueft"] and fehlend["obergrenze"]
    assert not (tmp_path / "kein-cache").exists()


def test_e3_4_gh_fehler_verhindert_jede_wirkung(auswahl_welt, repos, tmp_path):
    root, runs = auswahl_welt
    def offline(_):
        raise mr.NichtPruefbar("gh nicht erreichbar")
    result = mr.lauf({"42": [root]}, repos, tmp_path / "rt", ausfuehren=True,
                     orte=M1, kern=True, gh=offline, schnappschuss=list, jetzt=NOW)
    # E4-4 verlangt Repo + Handgriff, Ursprungstext bleibt am Ende.
    assert not result["geraeumt"] and result["warnungen"] == [
        "Projekt/Repo owner/repo1: Repo/Zugriff/Grundkopie pruefen: gh nicht erreichbar"]
    assert all((r / "roh.bin").exists() for r in runs)
    assert not list(root.rglob("*.raeumen"))


def test_e3_5_engine_ein_ticket_andere_raeumen(auswahl_welt, repos, tmp_path):
    root, runs = auswahl_welt
    other = tmp_path / "43"
    other.mkdir()
    g(other, "init", "-b", "main")
    datei(other / ".gitignore", b"messprotokoll/\n")
    p = other / "messprotokoll"
    for i in (1, 2, 3):
        datei(p / f"2020010{i}T120000Z" / "roh.bin", gross=True)
    def ps():
        return [{"name": "Unity.exe", "pfade": [str(root / "spiel")]}]
    result = mr.lauf({"42": [root], "43": [other]}, repos, tmp_path / "rt",
                     ausfuehren=True, orte=M1, kern=True, gh=github_leer, schnappschuss=ps, jetzt=NOW)
    assert not result["warnungen"]
    assert len(result["geraeumt"]) == 1 and result["geraeumt"][0]["nr"] == "43"
    assert all((r / "roh.bin").exists() for r in runs)
    assert not (p / "20200101T120000Z/roh.bin").exists()


def test_plan_lauf_wiederanlauf_und_konflikt(auswahl_welt, repos, tmp_path):
    root, runs = auswahl_welt
    neu = runs[0].with_name(runs[0].name + ".raeumen")
    runs[0].rename(neu)
    runs[0].mkdir()
    r = mr.lauf({"42": [root]}, repos, tmp_path / "rt", ausfuehren=True,
                orte=M1, kern=True, gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not r["geraeumt"] and (neu / "roh.bin").exists() and runs[0].exists()
    runs[0].rmdir()
    r = mr.lauf({"42": [root]}, repos, tmp_path / "rt", ausfuehren=True,
                orte=M1, kern=True, gh=github_leer, schnappschuss=list, jetzt=NOW+1)
    assert len(r["geraeumt"]) == 1 and not neu.exists()


def test_plan_cache_defekt_wird_neu_gelesen(auswahl_welt, repos, tmp_path):
    root, _ = auswahl_welt
    rt = tmp_path / "rt"
    rt.mkdir()
    datei(rt / "cache.json", b'{"belege": {}}')
    r = mr.lauf({"42": [root]}, repos, rt, gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not r["warnungen"] and r["eintraege"]["42"]["anzahl"] == 1


def test_plan_cli_json_trockenlauf_und_liste(auswahl_welt, repos, tmp_path, monkeypatch, capsys):
    root, _ = auswahl_welt
    rt = tmp_path / "rt"
    monkeypatch.setattr(mr, "umgebung", lambda nr, **kw: ({"42": [root]}, repos, rt, M1, True))
    original_lauf = mr.lauf
    monkeypatch.setattr(mr, "lauf", lambda *a, **kw: original_lauf(*a, **kw, gh=github_leer,
                       schnappschuss=list, jetzt=NOW))
    assert mr.main(["--nr", "42", "--json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["routine"] == "orte-raeumen" and not r["ausfuehren"] and not r["geraeumt"]
    original_liste = mr.messdaten_liste
    monkeypatch.setattr(mr, "messdaten_liste", lambda *a: original_liste(*a, schnappschuss=list, jetzt=NOW))
    assert mr.main(["--nr", "42", "--messdaten-liste", "--ausfuehren", "--json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert not r["ausfuehren"] and r["eintraege"]["42"]["obergrenze"]


def test_e3_6_neuer_lauf_kommt_nicht_in_feste_liste(auswahl_welt, tmp_path):
    root, runs = auswahl_welt
    s = waehlen(root)
    frisch = root / "messprotokoll/20200104T120000Z-abcdef123456/roh.bin"
    datei(frisch, gross=True)
    assert len(raeum(s, tmp_path / "rt")) == 1
    assert frisch.exists() and not (runs[0] / "roh.bin").exists()


def test_e3_6_alter_name_neu_belegt_bleibt_beides(auswahl_welt, tmp_path):
    root, runs = auswahl_welt
    s = waehlen(root)
    neu = runs[0].with_name(runs[0].name + ".raeumen")
    def frisch():
        if neu.exists():
            datei(runs[0] / "neu.bin")
        return []
    assert mr.raeumen([s], tmp_path / "rt", M1, True, ausfuehren=True,
                     schnappschuss=frisch, jetzt=NOW) == []
    assert (neu / "roh.bin").exists() and (runs[0] / "neu.bin").exists()


def test_plan_sperre_belegt_landung_ueberspringt(auswahl_welt, tmp_path):
    root, runs = auswahl_welt
    rt = tmp_path / "rt"
    rt.mkdir()
    with mr.lauf_sperre(rt, "raeumen.lock"):
        r = mr.lauf({"42": [root]}, [], rt, warten=False, jetzt=NOW)
    assert r["uebersprungen"][0]["grund"] == "belegt" and not r["geraeumt"]
    assert all((p / "roh.bin").exists() for p in runs)
    assert not (rt / "cache.json").exists()


def test_plan_stand_direkt_vor_datei_loeschen(auswahl_welt, tmp_path, monkeypatch):
    root, runs = auswahl_welt
    s = waehlen(root)
    original = mr.Protokoll.zeile
    neu = runs[0].with_name(runs[0].name + ".raeumen")
    def schreiben(self, **daten):
        original(self, **daten)
        if daten["phase"] == "vor_loeschen":
            datei(neu / "roh.bin", b"neuer Stand")
    monkeypatch.setattr(mr.Protokoll, "zeile", schreiben)
    assert raeum(s, tmp_path / "rt") == []
    assert (runs[0] / "roh.bin").read_bytes() == b"neuer Stand"


def test_e3_1_frische_auch_unter_behalten_sperrt_lauf(auswahl_welt):
    root, runs = auswahl_welt
    datei(runs[0] / "merken/BEHALTEN")
    p = datei(runs[0] / "merken/frisch.txt")
    os.utime(p, (NOW, NOW))
    s = waehlen(root)
    assert not s["entfernbar"] and "unter 24 h" in s["schutz"]


def test_e3_4_prozessliste_fehler_ist_keine_freigabe(monkeypatch):
    import psutil
    class Prozess:
        pid = 123
        def name(self):
            raise psutil.AccessDenied(self.pid)
    monkeypatch.setattr(psutil, "process_iter", lambda: iter([Prozess()]))
    with pytest.raises(mr.NichtPruefbar, match="Prozess-Liste PID"):
        mr.prozess_schnappschuss()


def test_plan_engine_verhindert_auch_wiederanlauf(auswahl_welt, repos, tmp_path):
    root, runs = auswahl_welt
    neu = runs[0].with_name(runs[0].name + ".raeumen")
    runs[0].rename(neu)
    def ps():
        return [{"name": "Unity.exe", "pfade": [str(root)]}]
    r = mr.lauf({"42": [root]}, repos, tmp_path / "rt", ausfuehren=True,
                orte=M1, kern=True, gh=github_leer, schnappschuss=ps, jetzt=NOW)
    assert not r["geraeumt"] and neu.exists() and not runs[0].exists()


def test_e3_8_zeitstempel_im_dateinamen_ist_kein_lauf(auswahl_welt):
    root, _ = auswahl_welt
    for i in (1, 2, 3):
        datei(root / f"messprotokoll/anders_2021010{i}T120000.bin", gross=True)
    s = waehlen(root)
    assert len(s["entfernbar"]) == 1
    assert all("anders" not in d["pfad"] for d in s["entfernbar"])
    assert s["schutz"]["in keinem Lauf"]["anzahl"] == 3


def test_e3_3_pruefsumme_auf_zweig_schuetzt_echte_datei(auswahl_welt, repos, tmp_path):
    root, runs = auswahl_welt
    h = mr.pruefsumme(runs[0] / "roh.bin", (runs[0] / "roh.bin").stat(), {})
    p = repos[1][0]
    g(p, "checkout", "-b", "beleg")
    datei(p / "nachweis.txt", h[:12].encode())
    g(p, "add", ".")
    g(p, "commit", "-m", "Pruefsumme")
    g(p, "checkout", "main")
    r = mr.lauf({"42": [root]}, repos, tmp_path / "rt", ausfuehren=True,
                orte=M1, kern=True, gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not r["warnungen"] and not r["geraeumt"]
    assert (runs[0] / "roh.bin").exists()
    assert "Pruefsumme genannt" in r["eintraege"]["42"]["schutz"]


def test_e3_6_engine_startet_keine_weitere_einheit(auswahl_welt, tmp_path):
    root, runs = auswahl_welt
    datei(root / "messprotokoll/20200104T120000Z-abcdef123456/roh.bin", gross=True)
    s = waehlen(root)
    assert len(s["entfernbar"]) == 2
    def ps():
        alt = runs[0] / "roh.bin"
        neu = runs[0].with_name(runs[0].name + ".raeumen") / "roh.bin"
        # Engine startet erst nachdem die erste Datei wirklich verschwunden ist.
        return [] if alt.exists() or neu.exists() else [{"name": "Unity.exe", "pfade": [str(root)]}]
    result = mr.raeumen([s], tmp_path / "rt", M1, True, ausfuehren=True,
                       schnappschuss=ps, jetzt=NOW)
    assert len(result) == 1 and (runs[1] / "roh.bin").exists()
    assert not (runs[0] / "roh.bin").exists()


def test_e3_10_unlink_fehler_steht_im_protokoll(auswahl_welt, tmp_path, monkeypatch):
    root, runs = auswahl_welt
    original = Path.unlink
    def gesperrt(self, *a, **k):
        if self.name == "roh.bin":
            raise PermissionError("Datei gesperrt")
        return original(self, *a, **k)
    monkeypatch.setattr(Path, "unlink", gesperrt)
    rt = tmp_path / "rt"
    assert raeum(waehlen(root), rt) == []
    assert (runs[0] / "roh.bin").exists()
    assert "Datei gesperrt" in next(rt.glob("*.jsonl")).read_text()


# Nachbesserung: E3-4 begrenzt Refs auf offene Zweige und friert OIDs ein;
# Bestand test_e3_2_3_git_refs_arbeitsdateien_kommentare_und_cache prueft keine
# kurzlebigen Checkpoints oder waehrend ls-tree geloeschten Zweige.
def test_e3_4_refs_nur_offene_zweige_feste_commits(repos, monkeypatch):
    p = repos[0][0]
    g(p, "checkout", "-b", "offen")
    datei(p / "zweig.txt", b"20200108T1200")
    g(p, "add", ".")
    g(p, "commit", "-m", "offener Zweig")
    oid = g(p, "rev-parse", "HEAD").decode().strip()
    g(p, "checkout", "main")
    g(p, "update-ref", "refs/orca/checkpoints/probe", oid)
    original = mr.git
    trees = []
    def git(repo, *args):
        if args[0] == "ls-tree":
            trees.append(args[-1])
            assert not args[-1].startswith(("refs/", "origin/")), "Ref statt eingefrorener OID"
        data = original(repo, *args)
        # V7: Neue Stash-Existenzabfrage hat absichtlich keine Zweigfilter.
        # Die unveraenderte Zweig-Zusicherung gilt fuer die Objectname-Abfrage.
        if args[:2] == ("for-each-ref", "--format=%(objectname)") and repo == p:
            assert "refs/heads" in args and "refs/remotes/origin" in args
            assert "--no-merged" in args
            g(p, "branch", "-D", "offen")
        return data
    monkeypatch.setattr(mr, "git", git)
    b = mr.belege_bauen(repos, [], {}, gh=github_leer, jetzt=NOW)
    assert "20200108T1200" in b.kennungen
    assert len(trees) == 3


def github_leer(url):
    # V7: Happy-Path-Fakes enthalten jetzt ein neutrales Issue statt [];
    # Erstlesung mit 0 ist nicht pruefbar. Assertions bleiben unveraendert.
    # Ein leeres Issue-Repository ist laut Auftrag nicht pruefbar.
    # Audit 2: Issue-Kommentare duerfen bei Erstlesung nicht still leer sein;
    # Review-Kommentare werden leer und ohne sort/since gegengelesen.
    return [{"body": "", "updated_at": "2020-01-01T00:00:00Z"}] if "/issues" in url else []


# E3-4: Bestand test_e3_4_gh_seite_und_ref_unlesbar prueft Fehlercodes,
# nicht den stillen Erfolg mit leerer Erstlesung.
def test_e3_4_issues_erstlesung_ohne_since_null_sperrt(repos):
    urls = []
    def gh(url):
        urls.append(url)
        assert "since=" not in url
        return []
    with pytest.raises(mr.NichtPruefbar, match="Issues.*0"):
        # Punkt 5 praezisiert: nur gemessen nie leere Quellen sind zwingend
        # gesperrt; owner/repo1 darf dagegen nach Gegenlesung leer sein.
        mr.belege_bauen([(repos[0][0], "owner/kalter-stern")], [], {}, gh=gh, jetzt=NOW)
    assert len(urls) == 2  # Auch hier Gegenlesung ohne sort/since vor Sperre.


# E3-4: Bestand Seite-2-Fehler deckt weder 100-Seiten-Neustart noch Stillstand.
@pytest.mark.parametrize("stillstand", [False, True])
def test_e3_4_github_abschnitte_und_fortschritt(repos, stillstand):
    from urllib.parse import parse_qs, urlsplit
    calls = []
    def gh(url):
        q = parse_qs(urlsplit(url).query)
        # Audit 2: leere Review-Quelle braucht eine Gegenlesung ohne sort.
        if "sort" in q:
            assert q["sort"] == ["updated"] and q["direction"] == ["asc"]
        assert int(q["page"][0]) <= 100
        calls.append(url)
        if "issues/comments?" not in url:
            return github_leer(url)
        if "since" in q and not stillstand:
            return [{"body": "20200109T1200", "updated_at": "2020-01-02T00:00:00Z"}]
        return [{"body": "20200108T1200", "updated_at": "2020-01-01T00:00:00Z"}] * 100
    if stillstand:
        with pytest.raises(mr.NichtPruefbar, match="kommt nicht voran"):
            mr.belege_bauen(repos[:1], [], {}, gh=gh, jetzt=NOW)
    else:
        b = mr.belege_bauen(repos[:1], [], {}, gh=gh, jetzt=NOW)
        assert {"20200108T1200", "20200109T1200"} <= b.kennungen
    assert any("since=" in u and "page=1" in u for u in calls)


# E3-4: Bestand gh_fehler_verhindert_jede_wirkung prueft keine Wiederaufnahme.
def test_e3_4_cache_bei_abbruch_je_repo_und_abschnitt(repos, tmp_path, monkeypatch):
    rt = tmp_path / "runtime"
    checkpoints = []
    original = mr._cache_schreiben
    def speichern(p, data):
        original(p, data)
        checkpoints.append(json.loads(p.read_text()))
    monkeypatch.setattr(mr, "_cache_schreiben", speichern)
    def gh(url):
        if "since=" in url:
            raise mr.NichtPruefbar("Abschnitt offline")
        return [{"body": "20200108T1200", "updated_at": "2020-01-01T00:00:00Z"}] * 100
    r = mr.lauf({}, repos, rt, gh=gh, schnappschuss=list, jetzt=NOW)
    # E4-4 verlangt Repo + Handgriff statt nacktem Ursprungstext.
    assert r["warnungen"] == [
        "Projekt/Repo owner/repo1: Repo/Zugriff/Grundkopie pruefen: Abschnitt offline"]
    assert checkpoints and checkpoints[0]["blobs"]
    cache = mr._cache_lesen(rt / "cache.json")
    assert "belege" not in cache
    source = cache["kommentare"]["owner/repo1/issues/comments?"]
    assert source["vollstaendig"] is False and source["stand"] is None
    assert source["fortsetzung"] is not None
    monkeypatch.setattr(mr, "_blobs", lambda *a: pytest.fail("bereits gelesene Blobs erneut gelesen"))
    # Nur Repo 1 ist vor dem Ausfall komplett als Git-Quelle gelesen worden.
    urls = []
    def wieder(url):
        urls.append(url)
        return github_leer(url)
    b = mr.belege_bauen(repos[:1], [], cache, gh=wieder, jetzt=NOW+1)
    assert "since=" in urls[0] and "20200108T1200" in b.kennungen


# E3-5: Bestand prozessliste_fehler prueft den Namen, hier Feld-AccessDenied;
# kein open_files mehr, unbekannte Engine-Pfade sperren jedes Ticket.
@pytest.mark.parametrize("engine", [False, True])
def test_e3_5_prozess_feldrechte_zaehlen_ohne_open_files(auswahl_welt, monkeypatch, engine):
    import psutil
    root, _ = auswahl_welt
    class Prozess:
        pid = 0
        def name(self):
            return "Unity.exe" if engine else "System"
        def cwd(self):
            raise psutil.AccessDenied(self.pid)
        exe = cwd
        cmdline = cwd
        def open_files(self):
            pytest.fail("open_files darf nicht aufgerufen werden")
    monkeypatch.setattr(psutil, "process_iter", lambda: iter([Prozess()]))
    ps = mr.prozess_schnappschuss()
    s = mr.auswahl("42", [root], mr.Belege(), {}, jetzt=NOW, prozesse=ps)
    assert s["prozess_nicht_lesbar"] == 1
    assert bool(s["entfernbar"]) is not engine
    assert not s["fehler"]


# E3-6: Bestand neuer_dateistand_nach_liste prueft erst nach der Auswahl;
# hier darf eine fremde laufende SQLite-Datei die Auswahl nicht sperren.
def test_e3_6_fremde_aenderung_sperrt_nicht_ticket(auswahl_welt, monkeypatch):
    root, runs = auswahl_welt
    fremd = datei(root / "graph_checkpoints.sqlite-shm")
    original = mr.inventar
    def inventar(w):
        result = original(w)
        datei(fremd, b"geaendert")
        return result
    monkeypatch.setattr(mr, "inventar", inventar)
    s = waehlen(root)
    assert not s["fehler"] and [d["pfad"] for d in s["entfernbar"]] == [str(runs[0] / "roh.bin")]


def test_e3_6_kandidat_geaendert_sperrt_nur_seine_einheit(auswahl_welt, monkeypatch):
    root, runs = auswahl_welt
    datei(root / "messprotokoll/20200104T120000Z-abcdef123456/roh.bin", gross=True)
    original = mr.inventar
    def inventar(w):
        result = original(w)
        datei(runs[0] / "roh.bin", b"geaendert", gross=True)
        return result
    monkeypatch.setattr(mr, "inventar", inventar)
    s = waehlen(root)
    assert s["fehler"] and [d["pfad"] for d in s["entfernbar"]] == [str(runs[1] / "roh.bin")]


# E3-8/Plan Metadaten-Zaehlen: Bestand inventar-Schutz testet kein lineares
# Traversieren und keine teuren Platz-Abfragen fuer kleine Dateien.
def test_plan_inventar_ein_durchgang_kleine_dateien(auswahl_welt, monkeypatch):
    root, _ = auswahl_welt
    for i in range(400):
        datei(root / "klein" / f"{i}.txt")
    original = mr._messdaten_ort
    calls = []
    def ort(*a, **kw):
        calls.append(a)
        return original(*a, **kw)
    monkeypatch.setattr(mr, "_messdaten_ort", ort)
    platz = mr.belegter_platz
    def belegt(p, info):
        assert info.st_size >= mr.MB, "teure Platz-Abfrage bei kleiner Datei"
        return platz(p, info)
    monkeypatch.setattr(mr, "belegter_platz", belegt)
    ds, _, _ = mr.inventar(root)
    assert len(ds) >= 403 and len(calls) <= 2


# E3-3/Schluessel-Verbot: Bestand schluessel_dateien prueft keine identischen
# Blobs unter erlaubtem UND verbotenem Namen.
def test_e3_3_normaler_name_erlaubt_geteilten_schluessel_blob(repos, monkeypatch):
    p = repos[0][0]
    datei(p / "normal.txt", b"20200109T1200")
    # Synthetische Schluessel-Namen im Wegwerf-Repo, keine echten Secrets.
    datei(p / ".env.test", b"20200109T1200")
    datei(p / "nur.key", b"20200107T1200")
    g(p, "add", ".")
    g(p, "commit", "-m", "synthetische Blob-Namen")
    verboten = g(p, "rev-parse", "HEAD:nur.key").decode().strip()
    original = mr._blobs
    def blobs(repo, oids):
        assert verboten not in oids
        yield from original(repo, oids)
    monkeypatch.setattr(mr, "_blobs", blobs)
    b = mr.belege_bauen(repos, [], {}, gh=github_leer, jetzt=NOW)
    assert "20200109T1200" in b.kennungen and "20200107T1200" not in b.kennungen


def test_plan_cli_orte_nur_rts_br_nummern(tmp_path, monkeypatch, grundkopie_alt):
    from types import SimpleNamespace

    import orca_ticket
    import wurzeln

    fremd, steuer, haupt = tmp_path / "fremd", tmp_path / "steuer", tmp_path / "haupt"
    for p in (fremd / "RTS-BR/42", fremd / "RTS-BR/_haupt", fremd / "anders/45",
              steuer / "42/_runtime", steuer / "44/_runtime", steuer / "45/_runtime"):
        p.mkdir(parents=True)
    monkeypatch.setattr(wurzeln, "systemorte", lambda: SimpleNamespace(
        fremd_ordner=str(fremd), arbeitsordner_dach=str(steuer), hauptordner=str(haupt)))
    monkeypatch.setattr(orca_ticket, "raeum_liste_lesen", lambda: M1)
    monkeypatch.setattr(orca_ticket, "kern_raeum_orte_eingebaut", lambda: True)
    grundkopie_alt(fremd / "RTS-BR")
    grundkopie_alt(fremd / "anders")
    def gh(url):
        if "labels=projekt%3Aanders" in url:
            return []
        assert "labels=projekt%3ARTS-BR" in url
        return [{"number": 42, "labels": []}, {"number": 44, "labels": []}, {"number": 99, "pull_request": {}}]
    tickets, repos, runtime, orte, kern = mr.umgebung(gh=gh)
    # V7: E4 liest auch andere lokale Quellen; nur Marken waehlen Ziele.
    assert set(tickets) == {"42", "44", "45"} and set(tickets.ziele) == {"42", "44"}
    assert tickets["42"] == [fremd / "RTS-BR/42", steuer / "42/_runtime"]
    assert tickets["44"] == [steuer / "44/_runtime"]
    assert runtime == haupt / "_runtime/messdaten_raeumen" and not runtime.exists()
    assert {p for p, _ in repos} == {haupt, fremd / "RTS-BR/_haupt", fremd / "anders/_haupt"}
    # Ersetzt die fruehere Index-1-Pruefung gleich stark, ohne Sortierannahme:
    assert dict(repos)[fremd / "RTS-BR/_haupt"] == "owner/RTS-BR"
    assert orte == M1 and kern
    # Nur-Lese-Abruf braucht nicht einmal die Raeum-Liste/Kern-Pruefung.
    monkeypatch.setattr(orca_ticket, "raeum_liste_lesen", lambda: pytest.fail("Liste liest Raeum-Freigabe"))
    assert set(mr.umgebung("42", lesend=True)[0]) == {"42"}
    def kaputt():
        raise orca_ticket.Abbruch("ungueltige Raeum-Liste")
    monkeypatch.setattr(orca_ticket, "raeum_liste_lesen", kaputt)
    with pytest.raises(mr.NichtPruefbar, match="Raeum-Liste unlesbar"):
        mr.umgebung(gh=gh)


# E3-6/Inventar: anders als kandidat_geaendert erfolgt das Verschwinden
# waehrend scandir, noch vor der Metadaten-Lesung.
@pytest.mark.parametrize("im_lauf", [False, True])
def test_e3_6_inventar_verschwinden_sperrt_nur_lauf(auswahl_welt, monkeypatch, im_lauf):
    from contextlib import contextmanager
    root, runs = auswahl_welt
    ziel = datei((runs[0] if im_lauf else root) / "fluechtig.txt")
    original = mr.os.scandir
    verschwunden = False
    @contextmanager
    def scandir(p):
        nonlocal verschwunden
        with original(p) as it:
            entries = list(it)
        if Path(p) == ziel.parent and not verschwunden:
            ziel.unlink()
            verschwunden = True
        yield iter(entries)
    monkeypatch.setattr(mr.os, "scandir", scandir)
    s = waehlen(root)
    assert verschwunden
    assert bool(s["fehler"]) is im_lauf
    assert bool(s["entfernbar"]) is not im_lauf
    assert (runs[0] / "roh.bin").exists()


# E3-4: anders als cache_bei_abbruch prueft dies den Fehler schon auf
# Seite 2 und ein altes vollstaendiges Verzeichnis im Zwischenspeicher.
def test_e3_4_teilseite_entwertet_alten_belegstand(auswahl_welt, repos, tmp_path):
    root, runs = auswahl_welt
    rt = tmp_path / "rt"
    rt.mkdir()
    mr._cache_schreiben(rt / "cache.json", {"belege": mr.Belege(stand=NOW-1).daten()})
    calls = 0
    def gh(url):
        nonlocal calls
        calls += 1
        # Audit 1: eine ueberlappende Cursor-Seite 1 vor Seite 2 ist notwendig.
        assert calls <= 3, "Seite-2-Fehler muss den Aufbau abbrechen"
        if "page=2" in url:
            raise mr.NichtPruefbar("Teilseite offline")
        return [{"body": "", "updated_at": "2020-01-01T00:00:00Z"}] * 100
    r = mr.lauf({"42": [root]}, repos, rt, ausfuehren=True, orte=M1,
                kern=True, gh=gh, schnappschuss=list, jetzt=NOW)
    # E4-4 verlangt Repo + Handgriff, auch bei einer Teilseite.
    assert r["warnungen"] == [
        "Projekt/Repo owner/repo1: Repo/Zugriff/Grundkopie pruefen: Teilseite offline"]
    assert not r["eintraege"] and not r["geraeumt"]
    cache = mr._cache_lesen(rt / "cache.json")
    assert "belege" not in cache
    source = cache["kommentare"]["owner/repo1/issues/comments?"]
    assert source["vollstaendig"] is False and source["stand"] is None
    assert (runs[0] / "roh.bin").exists()


# Plan streng lesende Obergrenze: anders als trockenlauf_nur_cache besitzt
# die Liste bereits einen Hash; auch damit darf sie nie Loeschauftrag sein.
def test_plan_obergrenze_mit_hash_bleibt_nicht_ausfuehrbar(auswahl_welt, tmp_path):
    root, runs = auswahl_welt
    cache = {}
    p = runs[0] / "roh.bin"
    mr.pruefsumme(p, p.stat(), cache)
    s = mr.auswahl("42", [root], mr.Belege(), cache, jetzt=NOW,
                   prozesse=[], nur_cache=True)
    assert s["entfernbar"][0]["sha256"] is not None
    assert not raeum(s, tmp_path / "rt")
    assert p.exists()


# E3-6: kandidat_geaendert aendert vor der Hash-Lesung. Hier tritt die
# Aenderung erst bei der abschliessenden Hardlink-Zaehlschleife ein.
def test_e3_6_dateistand_nach_snapshot_sperrt_nur_einheit(auswahl_welt, monkeypatch):
    root, runs = auswahl_welt
    datei(root / "messprotokoll/20200104T120000Z-abcdef123456/roh.bin", gross=True)
    original = mr._snapshot
    def snapshot(w):
        data = original(w)
        if Path(w) == runs[0]:
            datei(runs[0] / "roh.bin", b"geaendert", gross=True)
        return data
    monkeypatch.setattr(mr, "_snapshot", snapshot)
    s = waehlen(root)
    assert s["fehler"]
    assert [d["pfad"] for d in s["entfernbar"]] == [str(runs[1] / "roh.bin")]


# E3-4: github_abschnitte prueft nur verschiedene Zeitstempel. GitHub
# definiert since exklusiv; gleiche Sekunde am Schnitt darf nicht verloren gehen.
def test_e3_4_abschnitt_schuetzt_gleiche_letzte_sekunde(repos):
    from urllib.parse import parse_qs, urlsplit
    # Echte REST-Eintraege haben eindeutige IDs; gleiche Texte sind erlaubt.
    zeilen = ([{"id": i, "body": "", "updated_at": "2020-01-01T00:00:00Z"} for i in range(9999)] +
              [{"body": "", "updated_at": "2020-01-02T00:00:00Z"},
               {"body": "20200109T1200", "updated_at": "2020-01-02T00:00:00Z"}])
    def gh(url):
        if "issues/comments?" not in url:
            return github_leer(url)
        q = parse_qs(urlsplit(url).query)
        daten = zeilen if "since" not in q else [
            x for x in zeilen if x["updated_at"] > q["since"][0]]
        start = (int(q["page"][0]) - 1) * 100
        return daten[start:start+100]
    b = mr.belege_bauen(repos[:1], [], {}, gh=gh, jetzt=NOW)
    assert "20200109T1200" in b.kennungen


# E3-4/Cache: cache_defekt prueft Syntax/Grundfelder, nicht einen alten
# scheinbar vollstaendigen Source-Cache ohne Vollstaendigkeits-Nachweis.
def test_e3_4_alter_quellcache_wird_voll_neu_gelesen(repos, tmp_path):
    rt = tmp_path / "rt"
    rt.mkdir()
    alt = mr.Belege(stand=NOW-1).daten()
    mr._cache_schreiben(rt / "cache.json", {"belege": alt, "kommentare": {
        "owner/repo1/issues?state=all&": alt}})
    urls = []
    def gh(url):
        urls.append(url)
        return github_leer(url)
    r = mr.lauf({}, repos[:1], rt, gh=gh, schnappschuss=list, jetzt=NOW)
    assert not r["warnungen"]
    assert all("since=" not in u for u in urls)


# Audit 1 / E3-2: naechster Abschnittstest hat keine wandernden Eintraege.
def test_audit_wandernder_kommentar_fehlt_nicht(repos):
    from urllib.parse import parse_qs, urlsplit
    zeilen = [{"body": f"20200101T12{i:04d}",
               "updated_at": f"2020-01-01T00:{i // 60:02d}:{i % 60:02d}Z"} for i in range(150)]
    calls = 0
    def gh(url):
        nonlocal calls
        if "issues/comments?" not in url:
            return github_leer(url)
        q = parse_qs(urlsplit(url).query)
        calls += 1
        if calls == 2:
            zeilen[0]["updated_at"] = "2020-01-02T00:00:00Z"
        daten = sorted([x for x in zeilen if x["updated_at"] > q.get("since", [""])[0]],
                       key=lambda x: x["updated_at"])
        start = (int(q["page"][0])-1)*100
        return daten[start:start+100]
    b = mr.belege_bauen(repos[:1], [], {}, gh=gh, jetzt=NOW)
    assert {x["body"] for x in zeilen} <= b.kennungen


# Audit 2 / E3-4: naechster issues-Nulltest prueft keine Kommentar-Endpunkte.
@pytest.mark.parametrize("quelle", ["issues/comments?", "pulls/comments?"])
def test_audit_stille_leere_kommentare_sperren(repos, quelle):
    def gh(url):
        if quelle in url:
            return [] if "sort=" in url else [{"body": "20200101T1200"}]
        return github_leer(url)
    with pytest.raises(mr.NichtPruefbar):
        mr.belege_bauen(repos[:1], [], {}, gh=gh, jetzt=NOW)


# Audit 3 / E3-4: naechster alter_quellcache prueft fehlende Quellfelder,
# hier einen sonst vollstaendigen Altstand ohne Formatnummer.
def test_audit_cache_formatnummer(tmp_path):
    p = tmp_path / "cache.json"
    mr._cache_schreiben(p, {"belege": mr.Belege(stand=NOW).daten()})
    assert not mr._cache_lesen(p)


# Audit 4 / E3-2/3/4: naechster gh_fehler prueft nur die erste Lesung.
@pytest.mark.parametrize("spaet", ["kommentar", "arbeitsdatei", "hash", "zweig", "offline"])
def test_audit_belege_nach_hash_neu_lesen(auswahl_welt, repos, tmp_path, monkeypatch, spaet):
    root, runs = auswahl_welt
    fertig = False
    original = mr.auswahl
    def auswahl(*a, **kw):
        nonlocal fertig
        s = original(*a, **kw)
        fertig = True
        if spaet == "arbeitsdatei":
            datei(root / "spaet.txt", b"20200101T1200")
        if spaet == "zweig":
            repo = repos[0][0]
            g(repo, "checkout", "-b", "spaet")
            datei(repo / "spaet.txt", b"20200101T1200")
            g(repo, "add", ".")
            g(repo, "commit", "-m", "Spaeter Beleg")
        return s
    monkeypatch.setattr(mr, "auswahl", auswahl)
    def gh(url):
        if fertig and spaet == "offline":
            raise mr.NichtPruefbar("Nachlesen offline")
        if fertig and spaet in ("kommentar", "hash"):
            text = "20200101T1200" if spaet == "kommentar" else mr.pruefsumme(
                runs[0] / "roh.bin", (runs[0] / "roh.bin").stat(), {})
            return [{"body": text, "updated_at": "2020-01-01T00:00:00Z"}]
        return github_leer(url)
    r = mr.lauf({"42": [root]}, repos[:1], tmp_path / "rt", ausfuehren=True,
                orte=M1, kern=True, gh=gh, schnappschuss=list, jetzt=NOW)
    assert not r["geraeumt"] and (runs[0] / "roh.bin").exists()
    if spaet == "offline":
        assert any("Nachlesen offline" in w for w in r["warnungen"])


def link_anlegen(link, ziel):
    if os.name == "nt" and ziel.is_dir():
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(ziel)],
                       check=True, capture_output=True, stdin=subprocess.DEVNULL,
                       timeout=30, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    else:
        link.symlink_to(ziel, target_is_directory=ziel.is_dir())


# Audit 5 / E3-8: naechster verknuepfung-Test hat nur ein externes Ziel.
def test_audit_linkziel_in_anderem_ticket(auswahl_welt, repos, tmp_path):
    root, runs = auswahl_welt
    anderes = tmp_path / "43"
    anderes.mkdir()
    g(anderes, "init", "-b", "main")
    link_anlegen(anderes / "spiel", runs[0])
    r = mr.lauf({"42": [root], "43": [anderes]}, repos[:1], tmp_path / "rt",
                gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not r["eintraege"]["42"]["entfernbar"]


# E3-2/4/8: Nachbar n3_arbeitsfehler testet echte Unlesbarkeit. Hier muessen
# lesbare Konflikte, Links und (geschachtelte) Unter-Repos Belege schuetzen;
# nur bleibend verschwundene Dateien sperren mit Fehler den ganzen Lauf.
@pytest.mark.parametrize("stoerung", ["subrepo", "subrepo_index", "subrepo_versioniert", "link", "verschwunden", "konflikt"])
def test_audit_arbeitsdateien_lesbar_oder_global_gesperrt(auswahl_welt, repos, tmp_path, monkeypatch, stoerung):
    root, runs = auswahl_welt
    schlecht = tmp_path / "43"
    schlecht.mkdir()
    g(schlecht, "init", "-b", "main")
    if stoerung.startswith("subrepo"):
        (schlecht / "sub").mkdir()
        g(schlecht / "sub", "init", "-b", "main")
        datei(schlecht / "sub/a.txt", b"20200101T120000" if stoerung == "subrepo_versioniert" else b"neutral")
        g(schlecht / "sub", "add", "a.txt")
        g(schlecht / "sub", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "Quelle")
        tief = schlecht / "sub/tief"
        tief.mkdir()
        g(tief, "init", "-b", "main")
        datei(tief / "beleg.txt", b"20200101T120000" if stoerung != "subrepo_versioniert" else b"neutral")
        if stoerung == "subrepo_index":
            g(tief, "add", "beleg.txt")
    elif stoerung == "link":
        link_anlegen(schlecht / "link", runs[0])
    elif stoerung == "konflikt":
        datei(schlecht / "konflikt.txt", b"<<<<<<< ours\n20200101T120000\n=======\n>>>>>>> theirs")
    original = mr.git
    def git(repo, *a):
        if Path(repo) == schlecht and a[:2] == ("--no-optional-locks", "status"):
            if stoerung == "verschwunden":
                return b"?? fehlt.txt\x00"
            if stoerung == "konflikt":
                return b"UU konflikt.txt\x00"
        return original(repo, *a)
    monkeypatch.setattr(mr, "git", git)
    r = mr.lauf({"42": [root], "43": [schlecht]}, repos[:1], tmp_path / "rt",
                gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert not r["eintraege"]["42"]["entfernbar"]
    assert bool(r["warnungen"]) is (stoerung == "verschwunden")
    assert not r["eintraege"]["43"]["entfernbar"]
    assert (runs[0] / "roh.bin").exists()


# Audit 9 / E3-10: naechster unlink-Test prueft nur das Protokoll.
@pytest.mark.parametrize("phase", ["umbenennen", "unlink", "zurueck"])
def test_audit_raeumfehler_im_bericht(auswahl_welt, repos, tmp_path, monkeypatch, phase):
    root, _ = auswahl_welt
    rename, unlink = Path.rename, Path.unlink
    def umbenennen(p, ziel):
        if ((phase == "umbenennen" and str(ziel).endswith(".raeumen")) or
                (phase == "zurueck" and str(p).endswith(".raeumen"))):
            raise PermissionError("Audit " + phase)
        return rename(p, ziel)
    def loeschen(p, *a, **kw):
        if phase == "unlink" and p.name == "roh.bin":
            raise PermissionError("Audit unlink")
        return unlink(p, *a, **kw)
    monkeypatch.setattr(Path, "rename", umbenennen)
    monkeypatch.setattr(Path, "unlink", loeschen)
    r = mr.lauf({"42": [root]}, repos[:1], tmp_path / "rt", ausfuehren=True,
                orte=M1, kern=True, gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert any("Audit " + phase in str(w) for w in r["warnungen"] + r["uebersprungen"])


# Audit 10 / Plan Wiederanlauf: naechster Lauf-Test hat erreichbares GitHub.
def test_audit_wiederanlauf_vor_github(auswahl_welt, repos, tmp_path):
    root, runs = auswahl_welt
    neu = runs[0].with_name(runs[0].name + ".raeumen")
    runs[0].rename(neu)
    def offline(url):
        assert runs[0].exists() and not neu.exists()
        raise mr.NichtPruefbar("offline")
    r = mr.lauf({"42": [root]}, repos[:1], tmp_path / "rt", ausfuehren=True,
                orte=M1, kern=True, gh=offline, schnappschuss=list, jetzt=NOW)
    # E4-4 verlangt Repo + Handgriff; Wiederanlauf-Assert vor gh bleibt.
    assert r["warnungen"] == [
        "Projekt/Repo owner/repo1: Repo/Zugriff/Grundkopie pruefen: offline"] and runs[0].exists()


# Audit 11 / Plan beide Ordner: naechster pfad-Test hat nur Werkstueck.
def test_audit_pfade_nicht_auf_steuer_runtime(auswahl_welt, tmp_path):
    root, _ = auswahl_welt
    steuer = tmp_path / "steuer"
    steuer.mkdir()
    g(steuer, "init", "-b", "main")
    datei(steuer / ".gitignore", b"_runtime/\n")
    runtime = steuer / "_runtime"
    for i in (1, 2, 3):
        datei(runtime / "42/x/messprotokoll" / f"2020010{i}T120000Z" / "roh.bin", gross=True)
    a = mr.auswahl("42", [root, runtime], mr.Belege(), {}, jetzt=NOW, prozesse=[])
    b = mr.auswahl("42", [root, runtime], mr.Belege(), {}, jetzt=NOW, prozesse=[], pfade=["messprotokoll"])
    assert a["anzahl"] == b["anzahl"] == 2


# Audit 12 / E3-7: naechster Spielkopie-Test nutzt UnityPlayer.dll.
def test_audit_engine_datei_ist_keine_spielkopie(auswahl_welt):
    root, runs = auswahl_welt
    datei(runs[0] / "spiel/Engine")
    datei(runs[0] / "spiel/spiel.exe")
    datei(runs[0] / "spiel/klein.dat")
    assert {Path(d["pfad"]).name for d in waehlen(root)["entfernbar"]} == {"roh.bin"}


# Audit 6 / E3-2/3: naechster git_refs-Test hat weder Papierablage noch ks-bau.
@pytest.mark.parametrize("quelle", ["papier", "zweig", "kommentar"])
def test_audit_papierablage_und_drittes_repo(auswahl_welt, repos, tmp_path, quelle,
                                           monkeypatch, m1_testort, grundkopie_alt):
    root, _ = auswahl_welt
    fremd = tmp_path / "fremd"
    monkeypatch.setattr(m1_testort, "fremd_ordner", fremd)
    monkeypatch.setitem(M1[0], "wurzel", str(fremd / "RTS-BR"))
    werk = fremd / "RTS-BR/42"
    werk.parent.mkdir(parents=True)
    root.rename(werk)
    papier = fremd / "kalter-stern/42"
    papier.mkdir(parents=True)
    g(papier, "init", "-b", "main")
    if quelle == "papier":
        datei(papier / "beleg.md", b"20200101T1200")
    klon = fremd / "ks-bau/_haupt"
    klon.parent.mkdir(parents=True)
    g(tmp_path, "clone", "--local", str(repos[1][0]), str(klon))
    g(klon, "remote", "set-url", "origin", str(klon))
    g(klon, "config", "user.name", "Test")
    g(klon, "config", "user.email", "test@example.invalid")
    grundkopie_alt(fremd / "RTS-BR")
    grundkopie_alt(klon.parent)
    if quelle == "zweig":
        g(klon, "checkout", "-b", "beleg")
        datei(klon / "beleg.md", b"20200101T1200")
        g(klon, "add", ".")
        g(klon, "commit", "-m", "Beleg")
    urls = []
    def gh(url):
        urls.append(url)
        if quelle == "kommentar" and "/ks-bau/" in url:
            return [{"body": "20200101T1200", "updated_at": "2020-01-01T00:00:00Z"}]
        return github_leer(url)
    vorher = {p.relative_to(papier).as_posix(): p.stat().st_mtime_ns
              for p in papier.rglob("*") if p.is_file()}
    r = mr.lauf({"42": [werk]}, repos[:1], tmp_path / "rt", gh=gh,
                schnappschuss=list, jetzt=NOW)
    assert not r["warnungen"]
    assert not r["eintraege"]["42"]["entfernbar"]
    assert any("/ks-bau/" in url for url in urls)
    assert r["eintraege"]["42"]["wurzeln"] == [str(werk)]
    assert vorher == {p.relative_to(papier).as_posix(): p.stat().st_mtime_ns
                      for p in papier.rglob("*") if p.is_file()}


# Audit 12 / E3-4: naechster cli_orte-Test hat nur korrekte API-Objekte.
@pytest.mark.parametrize("eintrag", [None, "kaputt", 3, []])
def test_audit_ticketliste_keine_objekte(tmp_path, monkeypatch, capsys, eintrag, grundkopie_alt):
    from types import SimpleNamespace

    import wurzeln
    monkeypatch.setattr(wurzeln, "systemorte", lambda: SimpleNamespace(
        fremd_ordner=tmp_path / "fremd", arbeitsordner_dach=tmp_path / "steuer",
        hauptordner=tmp_path / "haupt"))
    grundkopie_alt(tmp_path / "fremd/RTS-BR")
    # V7: E4 macht eine unlesbare Ticketliste zum lokalen Projektfehler;
    # das ungueltige Objekt darf weiter nie ein Raeumziel erzeugen.
    tickets, *_ = mr.umgebung(gh=lambda _: [eintrag])
    assert not tickets.ziele and "Ticketliste unlesbar" in tickets.projekt_fehler["RTS-BR"]
    monkeypatch.setattr(mr, "umgebung", lambda *a, **k: (_ for _ in ()).throw(
        mr.NichtPruefbar("RTS-BR-Ticketliste unlesbar")))
    assert mr.main(["--json"]) == 1
    assert "Ticketliste unlesbar" in json.loads(capsys.readouterr().out)["warnungen"][0]


# Audit 7 / Plan Arbeitsdateien: naechster Fehlerfall bleibt verschwunden;
# hier ist die einmalige Status-Neulesung erfolgreich, Ignoriertes bleibt frei.
def test_audit_status_neulesen_und_ignoriertes_unterrepo(auswahl_welt, repos, tmp_path, monkeypatch):
    root, _ = auswahl_welt
    sub = root / "messprotokoll/sub"
    sub.mkdir()
    g(sub, "init", "-b", "main")
    datei(sub / "a.txt", b"nicht lesen")
    original = mr.git
    status = 0
    def git(repo, *a):
        nonlocal status
        if Path(repo) == root and a[:2] == ("--no-optional-locks", "status"):
            status += 1
            if status == 1:
                return b"?? fehlt.txt\x00"
        return original(repo, *a)
    monkeypatch.setattr(mr, "git", git)
    r = mr.lauf({"42": [root]}, repos[:1], tmp_path / "rt", gh=github_leer,
                schnappschuss=list, jetzt=NOW)
    assert status == 2 and not r["warnungen"]
    assert r["eintraege"]["42"]["entfernbar"]


# Audit 5 / E3-8: naechster Linkziel-Test hat ein lesbares Ordnerziel.
@pytest.mark.parametrize("zustand", ["datei", "unaufloesbar", "weg"])
def test_audit_linkziel_datei_fehler_und_nicht_vorhanden(auswahl_welt, repos, tmp_path, monkeypatch, zustand):
    root, runs = auswahl_welt
    quell = tmp_path / "43"
    quell.mkdir()
    g(quell, "init", "-b", "main")
    # Ignorierter Link: Arbeitsdatei-Schutz sperrt nicht schon die Quelllesung.
    datei(quell / ".gitignore", b"link\n")
    link = quell / "link"
    link_anlegen(link, runs[0])
    original = Path.resolve
    original_readlink = os.readlink
    def resolve(p, *a, **kw):
        if p == link:
            # Auftrag Korrektur 1: Windows zuerst per resolve; die OS-Naht
            # an diese Stelle zuruecksetzen, Schutz-Assertions unveraendert.
            if zustand == "datei":
                return runs[0] / "roh.bin"
            if zustand == "unaufloesbar":
                raise PermissionError("Zielrechte fehlen")
            raise FileNotFoundError("Ziel existiert nicht mehr")
        return original(p, *a, **kw)
    def readlink(p, *a, **kw):
        if Path(p) == link and zustand == "unaufloesbar":
            raise PermissionError("Zielrechte fehlen")
        return original_readlink(p, *a, **kw)
    monkeypatch.setattr(Path, "resolve", resolve)
    monkeypatch.setattr(os, "readlink", readlink)
    neutral = tmp_path / "44"
    neutral.mkdir()
    g(neutral, "init", "-b", "main")
    r = mr.lauf({"42": [root], "43": [quell], "44": [neutral]}, repos[:1],
                tmp_path / "rt", gh=github_leer, schnappschuss=list, jetzt=NOW)
    assert bool(r["eintraege"]["42"]["entfernbar"]) is (zustand == "weg")
    # Auch ein neutrales Ticket bekommt die globale Quellen-Sperre, wenn
    # die Link-Lesung unvollstaendig ist (dritte Nachbesserung, E3-4/8).
    assert bool(r["eintraege"]["44"]["fehler"]) is (zustand == "unaufloesbar")
    if zustand == "unaufloesbar":
        assert any("Zielrechte fehlen" in w for w in r["warnungen"])
    else:
        assert not r["warnungen"]
