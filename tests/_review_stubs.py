"""Gemeinsame Test-Hilfen für test_review_lage und test_review_konsument (SYS-REVIEWBOT-01 B3; keine Kindprozesse)."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

import review_antrag as ra
import review_lage as rl

JETZT = datetime(2026, 12, 19, 12, 30, tzinfo=UTC)
REPO = ra.REPO
KARTE_URL = f"https://github.com/{REPO}/issues/4980#issuecomment-555"
KARTE_TEXT = "## Ziel-Karte\r\nKernziel Z1\rZeile\n"


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def sha(daten):
    return hashlib.sha256(daten).hexdigest()


class FakeGh:
    """Zustandsbehaftet: ein gepostetes ``## Bot-Entscheid`` erscheint beim nächsten ``issue list``."""

    def __init__(self):
        self.aufrufe = []
        self.tickets = {}  # nummer -> {"labels": set, "comments": [{"body","url"}]}
        self.karten = {555: KARTE_TEXT}
        self.naechste = 900

    def antrag(self, ticket, text):
        t = self.tickets.setdefault(ticket, {"labels": {ra.LABEL}, "comments": []})
        self.naechste += 1
        t["comments"].append({"body": text, "url": f"https://github.com/{REPO}/issues/{ticket}#issuecomment-{self.naechste}"})

    def __call__(self, args, eingabe=None):
        self.aufrufe.append((list(args), eingabe))
        if args[:2] == ["issue", "list"]:
            return json.dumps([{"number": n, "comments": t["comments"]}
                               for n, t in self.tickets.items() if ra.LABEL in t["labels"]])
        if args[0] == "api" and args[1].startswith(f"repos/{REPO}/issues/comments/") and "-X" not in args:
            return json.dumps({"body": self.karten[int(args[1].rsplit("/", 1)[1])]})
        if args[:2] == ["issue", "view"] and "comments" in args:
            return json.dumps({"comments": self.tickets[int(args[2])]["comments"]})
        if args[:2] == ["issue", "view"]:
            return json.dumps({"body": self.karten[int(args[2])]})
        if args[:2] == ["issue", "comment"]:
            ticket = int(args[2])
            self.antrag(ticket, eingabe)
            self.tickets[ticket]["comments"][-1]["viewerDidAuthor"] = True  # Feld wie `gh issue view`
            return self.tickets[ticket]["comments"][-1]["url"] + "\n"
        if args[:3] == ["api", "-X", "PATCH"]:
            cid = int(args[3].rsplit("/", 1)[1])
            for t in self.tickets.values():
                for c in t["comments"]:
                    if c["url"].endswith(f"issuecomment-{cid}"):
                        c["body"] = json.loads(eingabe)["body"]
            return "{}"
        if args[:2] == ["issue", "edit"] and "--add-label" in args:
            self.tickets[int(args[2])]["labels"].add(ra.LABEL)
            return ""
        raise AssertionError(f"unerwarteter gh-Aufruf: {args}")

    def entscheide(self, ticket):
        return [c["body"] for c in self.tickets[ticket]["comments"] if c["body"].startswith("## Bot-Entscheid")]

    def aufrufe_mit(self, *teil):
        return [a for a, _ in self.aufrufe if list(teil) == a[:len(teil)]]


def schalter(w, stand="an", zeit=None):
    verlauf = [{"zeit": iso(zeit or JETZT - timedelta(hours=12)), "stand": stand}]
    (w / "vertretung.json").write_text(json.dumps({"version": 1, "verlauf": verlauf}), encoding="utf-8")


def modell_stub(monkeypatch, welt_, antwort):
    """antwort: dict (Schema-Antwort) oder str (rohe Ausgabe) oder Exception."""
    def stub(prompt, soul, schema):
        welt_.modell.append({"prompt": prompt, "soul": soul, "schema": schema})
        if isinstance(antwort, Exception):
            raise antwort
        if isinstance(antwort, str):
            return antwort
        return json.dumps({"type": "result", "is_error": False, "structured_output": antwort})
    monkeypatch.setattr(rl, "claude_lauf", stub)


def cswap_antwort(switched=False, reason="already-best", von=2, nach=2):
    """JSON-Form von `cswap switch --json` (claude-swap 1.4.0); die Adressen dürfen nie im Protokoll landen."""
    return {"schemaVersion": 1, "switched": switched, "reason": reason,
            "from": {"number": von, "email": "eins@example.invalid"},
            "to": {"number": nach, "email": "zwei@example.invalid"},
            "message": "Account eins@example.invalid", "warnings": ["zwei@example.invalid"]}


def cswap_stub(monkeypatch, welt_, **antworten):
    """Doppel der Naht `cswap_lauf`, damit kein Test das echte `cswap` startet. Je Strategie (`best`,
    `next_available`): dict (JSON, Exit 0), (Exit, Text) oder Exception; ohne Angabe „already-best“."""
    welt_.cswap = []

    def stub(strategie):
        welt_.cswap.append(strategie)
        a = antworten.get(strategie.replace("-", "_"), cswap_antwort())
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, tuple) else (0, json.dumps(a))
    # raising=False: auf einem Stand ohne die Naht laufen die übrigen Tests trotzdem.
    monkeypatch.setattr(rl, "cswap_lauf", stub, raising=False)


def frei(begruendung="Alles in Ordnung", rueckgaengig="Rückgängig per Ticket"):
    return {"urteil": "freigegeben", "grund": None, "begruendung": begruendung, "rueckgaengig": rueckgaengig}


def zielkarten_antrag(aid="4980-karte-1", karte=KARTE_URL, **ueber):
    zeilen = {"Art": "zielkarte", "Antrag-Id": aid, "Gegenstand": "Karte abnehmen", "Karte": karte}
    zeilen.update(ueber)
    return "## Antrag an Review-Bot\n" + "\n".join(f"{k}: {v}" for k, v in zeilen.items() if v is not None)


def admin_antrag(w, aid="4980-adm-1", klasse="paket", skript=b"Write-Host 'x'\r\n", deps=(), **ueber):
    ordner = w / "eingang" / aid
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "skript.ps1").write_bytes(skript)
    for name, inhalt in deps:
        (ordner / name).write_bytes(inhalt)
    abh = "; ".join(f"{n} sha256:{sha(i)}" for n, i in deps) or "keine"
    zeilen = {"Art": "admin", "Antrag-Id": aid, "Gegenstand": "Paket installieren", "Klasse": klasse,
              "Skript": f"eingang\\{aid}\\skript.ps1", "Abhaengigkeiten": abh, "Hash": sha(skript),
              "Begründung": "Werkzeug fehlt", "Rückgängig": "winget uninstall"}
    zeilen.update(ueber)
    return "## Antrag an Review-Bot\n" + "\n".join(f"{k}: {v}" for k, v in zeilen.items() if v is not None)


def tor_log(w):
    p = w / "stempel" / "tor.log"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def sperre_halten(welt_, pid, start, lebenszeichen=None):
    """Der Test spielt einen laufenden Arbeiter: hält die echte Datei-Sperre, Lebenszeichen mit seiner PID."""
    halter = rl.sperre_nehmen(welt_.w)
    assert halter is not None
    welt_.halter.append(halter)
    if lebenszeichen is not None:
        (welt_.w / "stempel" / "lebenszeichen.json").write_text(
            json.dumps({"zeit": iso(lebenszeichen), "schritt": "Antrag gelesen", "antrag_id": "x", "pid": pid,
                        "start": iso(start)}), encoding="utf-8")


def sperre_frei(welt_):
    for halter in welt_.halter:
        rl.sperre_loesen(halter)
    welt_.halter.clear()


def sperre_ist_frei(w):
    halter = rl.sperre_nehmen(w)
    if halter is None:
        return False
    rl.sperre_loesen(halter)
    return True


class Prozesse:
    def __init__(self, monkeypatch, lebt=True, beenden_ok=True, start_pid=4242, bei_beenden=None):
        self.gestartet, self.beendet = [], []
        monkeypatch.setattr(rl, "arbeiter_starten", lambda w: self.gestartet.append(w) or start_pid)
        monkeypatch.setattr(rl, "prozess_lebt", lebt if callable(lebt) else (lambda pid, start=None: lebt))

        def beenden(pid):
            self.beendet.append(pid)
            if beenden_ok and bei_beenden:
                bei_beenden()  # ein beendeter Prozess gibt seine Betriebssystem-Sperre frei
            return beenden_ok
        monkeypatch.setattr(rl, "prozess_beenden", beenden)


# ---------------------------------------------------------------- Tor
