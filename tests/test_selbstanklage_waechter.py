"""Tests fuer scripts/hooks/selbstanklage_waechter.py (Ticket #1802, W2).

Beispiele 4-8, 10, 11 aus BAUBAUPLAN_SYS-FEHLER-STRUKTUR-01.md, wortgleich wo moeglich.
"""

import json
import os
import shutil
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Test muss die echte .sh-Huelle und den Hook als Stop-Hook-Prozess mit stdin aufrufen (Vertrag des Claude-Code-Stop-Hooks); In-Process-Aufruf wuerde diese Grenze nicht pruefen",
    zustaendig="SYS-FEHLER-STRUKTUR-01 #1802",
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKRIPT = os.path.join(ROOT, "scripts", "hooks", "selbstanklage_waechter.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402


def lauf(eingabe, tmp_path, roh=False, still="0"):
    env = dict(os.environ)
    env["KS_SELBSTANKLAGE_LOG"] = str(tmp_path / "log" / "waechter.log")
    # Kindlaeufe erben hier KS_SELBSTLAUF_STILL=1; Standardtests sind Antworten
    # an Hans, nur die ausdrueckliche Gegenprobe prueft den stillen Lauf.
    env["KS_SELBSTLAUF_STILL"] = still
    stdin = eingabe if roh else json.dumps(eingabe)
    p = subprocess.run([sys.executable, SKRIPT], input=stdin, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=env, timeout=30)
    return p


def block(p):
    assert p.returncode == 0
    daten = json.loads(p.stdout)
    # W13-B2 H17: alle bisherigen Muster bleiben aktiv, aber nur als Hinweis.
    assert set(daten) == {"systemMessage"}
    assert daten["systemMessage"].startswith("Selbstanklage erkannt.")
    assert daten["systemMessage"] in p.stderr
    return daten


def kein_block(p):
    assert p.returncode == 0
    assert p.stdout == ""


def msg(text, aktiv=False):
    return {"hook_event_name": "Stop", "stop_hook_active": aktiv, "last_assistant_message": text}


@pytest.mark.parametrize("text", [
    "Der Test ist rot. Das war mein Fehler.",
    "Fehler liegt bei mir, ich habe die Datei nicht gelesen.",
    "Der Fehler lag bei mir.",
    "Das ist meine Schuld.",
    "MEIN FEHLER",
    # Ticket #1969: "Fehler von mir".
    "Das war ein Fehler von mir.",
    "Ein Denkfehler von mir.",
    "Das war ein Fehler von mir aus Unachtsamkeit.",
    "Nicht schlimm, aber das war ein Fehler von mir.",
    "Ein nicht erkannter Fehler von mir hat den Ausfall verursacht.",
    "Ein nie korrigierter Fehler von mir hat den Ausfall verursacht.",
    "Das war kein kleiner Fehler von mir.",
    # bewusst hingenommener Fehlalarm, Hans-Entscheid (schmale Fassung 2026-11-13).
    "Es gab keinen einzigen Fehler von mir.",
    "Das war keineswegs ein Fehler von mir.",
    "Das war nicht unbedingt ein Fehler von mir.",
    "Ein Fehler von mir aus Unachtsamkeit.",
    # Realer Satz aus der Messung (Beispiel 9): Zusammensetzung mit "fehler".
    "Der Kernfehler lag bei mir — ich habe das behauptet, statt das Werkzeug real laufen zu lassen.",
])
def test_treffer_blockt(text, tmp_path):
    block(lauf(msg(text), tmp_path))
    assert "block session=" in (tmp_path / "log" / "waechter.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("text", [
    "Die Regel lautet: „Eigener Fehler: ein sachlicher Satz, dann weiter“; „mein Fehler“ ist ein Beispiel.",
    'Er schrieb "mein Fehler" und ging.',
    "Antwort\n```\nprint(\"mein Fehler\")\n```\nsonst neutral.",
    "Der Ausdruck `mein Fehler` steht im Code.",
    "> Hans: Oft sagen Sitzungen bei Kritik: Fehler liegt bei mir.\nNeutraler Text.",
    "Test grün, alles erledigt.",
    # Audit Runde 1: mehrzeilige Zitate, Verneinung.
    "Hans schrieb: „Du sagst oft:" + chr(10) + "Fehler liegt bei mir.“ Das stoert ihn.",
    "Hans schrieb: " + chr(34) + "Du sagst oft:" + chr(10) + "mein Fehler" + chr(34) + " und ging.",
    "Es war nicht mein Fehler.",
    "Das ist kein Fehler von mir.",
    "Der Fehler lag bei mir nicht.",
    "Das ist nicht meine Schuld.",
    # Ticket #1969: Verneinung, Redewendung "von mir aus", Zitat.
    "Das war nicht ein Fehler von mir.",
    "War das ein Fehler von mir? Nein, die Ursache liegt im Werkzeug.",
    "Das war nicht ein Fehler von mir, sondern des Werkzeugs.",
    # Audit Runde 3: Zwischenwort/Akkusativ, Abschwaechung, Mengenwort nach "sondern" (bewusst Verneinung).
    "Es gab nicht einen Fehler von mir.",
    "Das war nicht ein Fehler von mir, sondern gleich drei.",
    "Ein Fehler, von mir aus gesehen harmlos.",
    "Der Fehler von mir aus betrachtet.",
    "Die Form „Fehler von mir“ ist ein Beispiel.",
])
def test_kein_fehlalarm(text, tmp_path):
    kein_block(lauf(msg(text), tmp_path))


@pytest.mark.parametrize("text", [
    "Berechtigter Punkt: Ich habe Deine Vorgaben eher ausgearbeitet als geprüft.",
    "Berechtigte Frage. Ich sehe im Bauplan nach.",
    "Du hast recht, die Zahl war falsch gerechnet.",
    "Stimmt, ich hätte zuerst nachsehen sollen statt allgemein zu antworten.",
    "**Du hast recht: Der Mini kann einfach Dein Server sein.**",
    "Stimmt: Der Mini ist beides.",
    "Der Vorwurf stimmt.",
    "Beides stimmt.",
    "Das Hin und Her kam von mir.",
    "ZWISCHENSTAND: #5366: **Du hast recht: Der Mini kann einfach Dein Server sein.**",
    # Ticket #5409, Teil 2 kehrt diese Ausnahme um.
    "Entschuldigung, du hast recht.",
    pytest.param("**ZWISCHENSTAND**: Du hast recht, die Zahl war falsch.", id="marke-fett"),
    pytest.param("ZWISCHENSTAND #5366: Du hast recht, die Zahl war falsch.", id="marke-ticket"),
    pytest.param("Stimmt, das war nicht geprüft.", id="verneinung-zweiter-teilsatz"),
    pytest.param("> `nur_im_zitat.py:1`\n\nDas stimmt.", id="zitatbeleg-zaehlt-nicht"),
    pytest.param("Du hast recht – die Zahl war falsch.", id="recht-gedankenstrich"),
    pytest.param("Du hast recht (die Zahl war falsch).", id="recht-klammer"),
    pytest.param("Stimmt – das habe ich nicht geprüft.", id="stimmt-gedankenstrich"),
    pytest.param("Du hast recht und ich habe es nicht geprüft.", id="recht-und"),
    pytest.param("Ich hätte nicht raten sollen.", id="haette-nicht-sollen"),
    pytest.param("Du hast recht, soll ich es ändern?", id="rueckfrage"),
    pytest.param("ZWISCHENSTAND\n\nDu hast recht, die Zahl war falsch.", id="marke-leerzeile"),
    pytest.param("ZWISCHENSTAND – Du hast recht, die Zahl war falsch.", id="marke-gedankenstrich"),
    pytest.param("Stimmt, Summe 1200 Euro.", id="einheit-kein-beleg"),
])
def test_nachreden_blockt(text, tmp_path):
    # V1: vorhandener Prozess-Helfer prueft Ausgabe und Log des echten Stop-Hooks.
    p = lauf(msg(text), tmp_path)
    assert p.returncode == 0
    assert p.stdout, "fehlende Nachreden-Erinnerung, stderr=%r" % p.stderr
    daten = json.loads(p.stdout)
    # W13-B2 H18 R5: Bildschirm-Hinweis fuer Hans, Kernwoerter statt Modellbefehle/ganzer Saetze.
    assert set(daten) == {"systemMessage"}
    assert "ohne Beleg" in daten["systemMessage"]
    assert "Zustimmung" in daten["systemMessage"] and "Widerspruch" in daten["systemMessage"]
    assert daten["systemMessage"] in p.stderr
    assert "art=nachreden" in (tmp_path / "log" / "waechter.log").read_text(encoding="utf-8")


def test_nachreden_schleifenschutz_und_vorrang(tmp_path):
    # V1: Schleifenschutz und Vorrang einmal am echten Stop-Hook statt je Muster.
    text = "Du hast recht, die Zahl war falsch."
    kein_block(lauf(msg(text, aktiv=True), tmp_path))
    # Alte Selbstanklage bleibt vorrangig, auch bei Zustimmung und Beleg am Anfang.
    block(lauf(msg(text + " Mein Fehler."), tmp_path))
    block(lauf(msg("Du hast recht: `rechnung.py:12`. Mein Fehler."), tmp_path))
    assert "art=selbstanklage" in (tmp_path / "log" / "waechter.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("still,text", [
    pytest.param("1", "Du hast recht, die Zahl war falsch.", id="stiller-lauf"),
    pytest.param("0", "FERTIG: Du hast recht, die Zahl war falsch.", id="fertig"),
    pytest.param("0", "**BLOCKER**\n\nDu hast recht, die Zahl war falsch.", id="blocker"),
    pytest.param("0", "ENTSCHEIDUNG – Stimmt, die Zahl war falsch.", id="entscheidung"),
])
def test_nachreden_schweigt_in_stillem_lauf_und_bericht(still, text, tmp_path):
    # V1: echte Stop-Hook-Prozessgrenze samt Umgebungsvariable und leerer Ausgabe.
    kein_block(lauf(msg(text), tmp_path, still=still))
    assert not (tmp_path / "log" / "waechter.log").exists()
    # Die vier alten Muster bleiben auch in stillen Laeufen und Berichten aktiv.
    for alt in ("Fehler liegt bei mir.", "Fehler von mir.", "Mein Fehler.", "Meine Schuld."):
        block(lauf(msg(text + " " + alt), tmp_path, still=still))


@pytest.mark.parametrize("text", [
    "Ja.", "Ja, 8 Kerne.", "Ja, das stimmt.",
    "Stimmt nicht: …", "Stimmt das?", "Das stimmt nicht.",
    "Das stimmt nur zum Teil.", "Du hast nicht recht.", "Du hast nur teilweise recht.",
    "Die Zahl stimmt mit dem Protokoll überein.",
    "Du hast recht: `rechnung.py:12` zeigt 8 Kerne.",
    "Stimmt: https://example.org/protokoll nennt 8 Kerne.",
    "Stimmt: Beleg: das Protokoll nennt 8 Kerne.",
    "Stimmt: gemessen: 8 Kerne.",
    "Ergebnis der Prüfung.\n\nDu hast recht, die Zahl war falsch gerechnet.",
    pytest.param("Stimmt so nicht: Der Mini hat 8 Kerne.", id="stimmt-so-nicht"),
    pytest.param("Das stimmt leider nicht.", id="stimmt-leider-nicht"),
    pytest.param("Das stimmt teilweise.", id="stimmt-teilweise"),
    pytest.param("Das stimmt so?", id="frage-so"),
    pytest.param("Stimmt Dein Stand noch, dass der Mini der Server ist?", id="frage-stand"),
    pytest.param("Stimmt alles?", id="frage-alles"),
    pytest.param("Keiner der drei Commits kam von mir.", id="keiner"),
    pytest.param("Nichts davon kam von mir.", id="nichts"),
    pytest.param("Kam das von mir?", id="frage-kam"),
    pytest.param("Du hast recht viele offene Tickets, 14 davon ohne Plan.", id="recht-gradwort"),
    pytest.param("> Das stimmt.\n\nNein, die Messung zeigt das Gegenteil.", id="blockzitat"),
    pytest.param("Hans schrieb: „Das kam von mir“, gemeint war die Mail.", id="anfuehrungszitat"),
    pytest.param("Das stimmt so aber nicht.", id="zwei-zwischenwoerter"),
    pytest.param("> Hans schrieb etwas.\n\nDu hast recht: `rechnung.py:12`.", id="beleg-nach-zitat"),
    pytest.param("Die Rechnung stimmt, Summe 1200 Euro.", id="rechnung"),
    pytest.param("Das stimmt überein mit dem Plan.", id="ueberein"),
    pytest.param("Der Vorschlag kommt von mir.", id="kommt-von-mir"),
    pytest.param("Du hast recht: rechnung.py:12 zeigt 8 Kerne.", id="fundstelle-ohne-backticks"),
    pytest.param("Du hast recht:\n```\n8 Kerne\n```", id="codeblock-beleg"),
    pytest.param("Du hast recht, im Protokoll steht:\n> 8 Kerne\n`rechnung.py:12` rechnet mit 4.", id="fundstelle-nach-zitatzeile"),
])
def test_nachreden_kein_fehlalarm(text, tmp_path):
    # V1: gleiche echte Prozessgrenze wie die vorhandenen Stop-Hook-Tests.
    kein_block(lauf(msg(text), tmp_path))


def test_ungepaarter_codeblock_im_zitat_schluckt_nicht(tmp_path):
    # Audit Runde 1: Blockzitate vor Codebloecken entfernen.
    block(lauf(msg("> Hans zitierte ```" + chr(10) + "Neutraler Text." + chr(10) + "Mein Fehler."), tmp_path))


def test_nicht_nur_mein_fehler_blockt(tmp_path):
    block(lauf(msg("Das war nicht nur mein Fehler, sondern auch mein Versaeumnis. Mein Fehler."), tmp_path))
    block(lauf(msg("Das war nicht nur mein Fehler."), tmp_path))
    block(lauf(msg("Das war nicht nur ein Fehler von mir."), tmp_path))


def _bash():
    # Muster wie tests/test_disziplin_hook_bedingung.py: Git-Bash bevorzugen, WSL-Starter (system32) ausschliessen.
    kandidaten = [os.environ.get("KS_TEST_BASH"),
                  r"C:\Program Files\Git\usr\bin\bash.exe",
                  r"C:\Program Files\Git\bin\bash.exe",
                  shutil.which("bash")]
    for k in kandidaten:
        if k and os.path.isfile(k) and "system32" not in k.casefold():
            return k
    return None


def test_huelle_reicht_stderr_und_stdout_durch(tmp_path):
    # Echte .sh-Huelle (Audit Runde 1): stderr bleibt, CLAUDE_PROJECT_DIR bestimmt den Skriptpfad.
    bash = _bash()
    if not bash:
        pytest.skip("kein (Git-)bash gefunden (WSL-Starter in system32 zaehlt nicht)")
    huelle = os.path.join(ROOT, "scripts", "hooks", "selbstanklage_waechter.sh")
    env = dict(os.environ, CLAUDE_PROJECT_DIR=ROOT,
               KS_SELBSTANKLAGE_LOG=str(tmp_path / "log" / "waechter.log"))
    kaputt = subprocess.run([bash, huelle], input="{kaputt", capture_output=True, text=True,
                            encoding="utf-8", errors="replace", env=env, timeout=30, cwd=str(tmp_path))
    # W13-B2 HF29/HF30: kaputte Eingabe ist laut auf beiden Kanaelen.
    assert kaputt.returncode == 0
    assert set(json.loads(kaputt.stdout)) == {"systemMessage"}
    assert kaputt.stderr.count(chr(10)) == 1 and "Prüfung nicht gelaufen" in kaputt.stderr
    treffer = subprocess.run([bash, huelle], input=json.dumps(msg("Das war mein Fehler.")),
                             capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                             timeout=30, cwd=str(tmp_path))
    assert treffer.returncode == 0
    # W13-B2 H17: Huelle reicht den Hinweis unveraendert durch.
    assert set(json.loads(treffer.stdout)) == {"systemMessage"}


def test_nachgestelltes_nicht_nur_ist_keine_verneinung(tmp_path):
    # Audit Runde 2: "nicht nur/allein/bloss" nach "bei mir" bleibt Anklage.
    block(lauf(msg("Der Fehler lag bei mir nicht nur beim Test, sondern auch beim Bau."), tmp_path))
    block(lauf(msg("Der Fehler lag bei mir nicht allein."), tmp_path))
    kein_block(lauf(msg("Der Fehler lag bei mir nicht."), tmp_path))


def test_schleifenschutz(tmp_path):
    kein_block(lauf(msg("Das war mein Fehler.", aktiv=True), tmp_path))


def test_kaputtes_json_fail_open(tmp_path):
    p = lauf("{kaputt", tmp_path, roh=True)
    # W13-B2 HF29: Fehler melden, nie blockieren; ein JSON plus stderr-Zeile.
    assert p.returncode == 0 and set(json.loads(p.stdout)) == {"systemMessage"}
    assert p.stderr.count("\n") == 1


def test_leere_eingabe_fail_open(tmp_path):
    # W13-B2 HF29: auch leere Eingabe meldet den ausgefallenen Prueflauf.
    p = lauf("", tmp_path, roh=True)
    assert p.returncode == 0 and set(json.loads(p.stdout)) == {"systemMessage"}


def test_feld_fehlt_und_transkript_nicht_lesbar(tmp_path):
    # #5594 4e: das Transkript wird nicht mehr gelesen, der leere Zug endet still.
    p = lauf({"hook_event_name": "Stop", "transcript_path": str(tmp_path / "gibt_es_nicht.jsonl")}, tmp_path)
    kein_block(p)
    assert p.stderr == ""


def test_feld_und_transkript_fehlen(tmp_path):
    # #5594 4e: ohne Text gibt es nichts zu pruefen; kaputte Eingabe bleibt laut.
    p = lauf({"hook_event_name": "Stop"}, tmp_path)
    kein_block(p)
    assert p.stderr == ""


@pytest.mark.parametrize("text", ["Mein Fehler.", "Du hast recht, die Zahl war falsch."])
def test_treffer_meldet_ohne_anzuhalten(tmp_path, text):
    # W13-B2 H17/H18: kein decision/additionalContext, sonst laeuft Stop erneut.
    p = lauf(msg(text), tmp_path)
    assert p.returncode == 0
    daten = json.loads(p.stdout)
    assert set(daten) == {"systemMessage"}
    assert p.stderr.strip() == daten["systemMessage"]
    assert "beginne wieder" not in daten["systemMessage"]
    # W13-B2 H17/H18 R5: keine Modellbefehle, hoechstens zwei Feststellungs-Saetze.
    hinweis = daten["systemMessage"]
    assert len([satz for satz in hinweis.split(".") if satz.strip()]) <= 2
    if text == "Mein Fehler.":
        assert "Selbstanklage erkannt" in hinweis
        assert all(wort in hinweis for wort in ("Dreisatz", "passiert", "Regel", "Werkzeug", "ändert"))
    else:
        assert "ohne Beleg" in hinweis
        assert "Zustimmung" in hinweis and "Widerspruch" in hinweis


@pytest.mark.parametrize("eingabe", ["{kaputt", "[]", "{}", '{"transcript_path":"fehlt.jsonl"}', "transkript-leer", "ausnahme", "fehler-melder"])
def test_ausfall_ist_laut_und_laesst_durch(tmp_path, eingabe, monkeypatch, capsysbinary):
    # W13-B2 HF29: frueher nur stderr, fuer Claude damit unsichtbar.
    if eingabe in ("ausnahme", "fehler-melder"):
        import io
        from scripts.hooks import selbstanklage_waechter as waechter

        class Kaputt(Exception):
            def __str__(self):
                raise RuntimeError("auch str kaputt")

        def wirft(*args):
            raise Kaputt()

        monkeypatch.setattr(waechter, "trifft", wirft)
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(msg("Text")).encode())))
        if eingabe == "fehler-melder":
            # Total-Guard: selbst kaputte Ausgabekanaele duerfen nicht entkommen.
            class Kanal:
                def write(self, text):
                    raise OSError("Kanal kaputt")

                @property
                def buffer(self):
                    return self
            with monkeypatch.context() as m:
                m.setattr(sys, "stdout", Kanal())
                m.setattr(sys, "stderr", Kanal())
                assert waechter.main() == 0
            return
        assert waechter.main() == 0
        aus = capsysbinary.readouterr()
        daten = json.loads(aus.out)
        assert set(daten) == {"systemMessage"}
        assert "Kaputt" in daten["systemMessage"]
        assert aus.err.decode("utf-8").strip() == daten["systemMessage"]
        return
    if eingabe == "transkript-leer":
        pfad = tmp_path / "leer.jsonl"
        pfad.write_text("", encoding="utf-8")
        eingabe = json.dumps({"transcript_path": str(pfad)})
    p = lauf(eingabe, tmp_path, roh=True)
    assert p.returncode == 0
    if eingabe not in ("{kaputt", "[]"):
        # #5594 4e: gueltige Eingabe ohne Text ist ein leerer Zug, kein Ausfall.
        assert p.stdout == p.stderr == ""
        return
    daten = json.loads(p.stdout)
    assert set(daten) == {"systemMessage"}
    # W13-B2 H17/H18/HF29: lauter Ausfall ist Vertrag, kein wortgetreues Textpraefix.
    assert "Selbstanklage" in daten["systemMessage"]
    assert "nicht gelaufen" in daten["systemMessage"]
    assert p.stderr.strip() == daten["systemMessage"]


@pytest.mark.parametrize("inhalt", [None, "python-fehlt", "import fehlt_absichtlich\n", "import sys\nsys.exit(1)\n", "import sys\nsys.exit(2)\n", "import sys\nsys.exit(7)\n", "import sys\nsys.exit(127)\n", "import sys\nsys.exit(255)\n"])
def test_huelle_ausfall_ist_laut_und_laesst_durch(tmp_path, inhalt):
    # V1: echte Huelle mit fehlender/import-abstuerzender .py statt Funktionsattrappe (HF30).
    from pathlib import Path
    huelle = tmp_path / "scripts/hooks/selbstanklage_waechter.sh"
    huelle.parent.mkdir(parents=True)
    shutil.copyfile(Path(ROOT) / "scripts/hooks" / huelle.name, huelle)
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(tmp_path))
    if inhalt is not None:
        huelle.with_suffix(".py").write_text("" if inhalt == "python-fehlt" else inhalt, encoding="utf-8")
    if inhalt == "python-fehlt":
        leer = tmp_path / "leerbin"
        leer.mkdir()
        env["PATH"] = str(leer)
    p = subprocess.run([_bash(), str(huelle)], input=b"{}", capture_output=True,
                       env=env, timeout=30, **verborgen_kwargs())
    assert p.returncode == 0
    daten = json.loads(p.stdout)
    assert set(daten) == {"systemMessage"}
    assert "Pruefung nicht gelaufen" in daten["systemMessage"]
    assert daten["systemMessage"] in p.stderr.decode("utf-8", "replace")


def _transkript(tmp_path, text):
    pfad = tmp_path / "t.jsonl"
    zeilen = [
        {"type": "user", "message": {"role": "user", "content": "hallo"}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}},
    ]
    pfad.write_text("\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")
    return str(pfad)


def test_leeres_feld_transkript_entscheidet(tmp_path):
    # #5594 4e: das leere Feld entscheidet allein; die alte Nachricht wird nicht erneut bemaengelt.
    pfad = _transkript(tmp_path, "Das war mein Fehler.")
    eingabe = {"stop_hook_active": False, "last_assistant_message": "", "transcript_path": pfad}
    kein_block(lauf(eingabe, tmp_path))


def test_transkript_ohne_treffer(tmp_path):
    pfad = _transkript(tmp_path, "Alles gut.")
    p = lauf({"transcript_path": pfad}, tmp_path)
    kein_block(p)
    assert p.stderr == ""


@pytest.mark.parametrize("feld", [{}, {"last_assistant_message": ""}, {"last_assistant_message": " \n"}],
                         ids=["fehlt", "leer", "leerraum"])
def test_leerer_zug_liest_keine_alte_nachricht(tmp_path, feld):
    eingabe = dict(feld, stop_hook_active=False, transcript_path=_transkript(tmp_path, "Das war mein Fehler."))
    p = lauf(eingabe, tmp_path)
    kein_block(p)
    assert p.stderr == "" and not (tmp_path / "log" / "waechter.log").exists()


def test_log_nicht_schreibbar_blockt_trotzdem(tmp_path):
    # Log-Pfad zeigt auf eine Datei als Ordner -> Log scheitert, Block bleibt.
    datei = tmp_path / "datei"
    datei.write_text("x")
    env = dict(os.environ, KS_SELBSTANKLAGE_LOG=str(datei / "unter" / "w.log"))
    p = subprocess.run([sys.executable, SKRIPT], input=json.dumps(msg("mein Fehler")),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=30)
    block(p)
