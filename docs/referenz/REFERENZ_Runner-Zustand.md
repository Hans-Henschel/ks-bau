# Runner-Zustand — Wechsel am Prüf-PC

Nach einer Änderung am Prüf-PC muss ein Kontroll-Lauf zeigen, ob Tests jetzt
unbeabsichtigt übersprungen werden. Er liest den veröffentlichten Skip-Stand,
ersetzt ihn aber nicht. Die automatische Zustands-Erfassung meldet Abweichungen,
färbt aber nie rot: der Beobachter darf die Warteschlange nicht sperren.

## Wechsel-Ablauf

1. Die Warteschlange nach Möglichkeit vorher leer lassen. Änderung am Prüf-PC durchführen.
2. Nach der Änderung, bevor neue Pull-Requests in die Warteschlange gehen, starten:

   ```powershell
   gh workflow run ks-tests-pc.yml --ref main -f weg=lokal -f kontroll=true
   ```

3. Den Lauf bis zum grünen Ergebnis verfolgen. Neue Skips ohne `bewusst:` werden
   im Modus `scharf` rot, im Modus `melden` als Warnung ausgegeben. Warnungen lesen
   und ihren Grund klären; auch die Zeilen `Runner-Zustand` lesen.
   Auch neue Zeilen mit `bewusst:` im Log mit dem letzten Stand vergleichen und lesen:
   Ein neuer `bewusst:`-Skip nach einer PC-Änderung ist ein Befund, kein Entwarnungszeichen.
   Danach diese Zustandsdatei nachziehen. Bei Fehlern erst Ursache beheben und erneut prüfen.
4. Erst danach neue Pull-Requests in die Warteschlange geben. Bereits eingereihte
   laufen unverändert weiter (`max_parallel_checks: 1`, `batch_size: 1`).

`kontroll=true` erzwingt die Teststufe `voll`, unabhängig von `KS_TESTSTUFE`
(auch bei `leicht` oder `aus` bleiben alle Testjobs eingeschaltet).
Es schaltet Bootstrap aus, holt und lädt den letzten Skip-Stand und
unterdrückt das Sichern. Das Artefakt `skip-stand` behält Inhalt und Zeitstempel.
Der Bootstrap bleibt ein eigener Handlauf **ohne** `kontroll`:
`gh workflow run ks-tests-pc.yml --ref main -f weg=lokal`.

Die Reihenfolge ist ein Vorgehen, keine automatische Warteschlangen-Sperre.
Nach der Landung ist die Handprobe noch auszuführen: Kontroll-Lauf-Link und
unveränderten Inhalt/Zeitstempel des veröffentlichten Artefakts hier nachtragen.

## Beschriebener Zustand

Quelle für den lokalen Stand: Kontroll-Lauf 51720785121, 2026-12-25;
beide Testteile melden dieselben Werte, nur der Job-Ordner unter den Probe-Pfaden weicht ab. Hans' Konto ist dafür kein Beleg.
`dienstzahl` und `bash` stehen noch auf Kontroll-Lauf 46744661847, 2026-12-01: Der neue Lauf
meldet 22 Dienste und `bash` 5.3.20 `ok` (Git-Bash), `tests/test_runner_zustand.py` hält die alten Werte fest.
2026-12-25, #3639: LangGraph-Familie und `langsmith` gehoben, vierzehn ungenutzte Pakete entfernt,
[Kontroll-Lauf grün](https://github.com/Hans-Henschel/kalter-stern/actions/runs/51720785121).
Für `github` fehlen weiterhin Messwerte. `im ersten Lauf nachzutragen` erzeugt je Feld
die Warnung „Soll unvollstaendig“, statt einen unbekannten Wert zu erfinden.
Pflicht: Python, Git, gh, Windows PowerShell und die Pakete aus dem Workflow-Schritt
„Umgebung pruefen“. Optional (Tests können bewusst überspringen): pwsh, node,
npm, bash, gitleaks, pi. Quelle des lokalen Kontos:
`docs/belege/pclast/gegenprobe_a4_ergebnis.md`, Abfrage 2026-11-12.
Das Konto wird über `konto_sid` verglichen (NetworkService: `S-1-5-20`);
`konto` ist nur ein Anzeigename und wird nicht verglichen. `whoami /user /fo csv /nh`
liefert Name und SID; die Windows-Ausgabe wird strikt mit der OEM-Codepage dekodiert.
Der Anzeigename unten ist die Namensausgabe des Kontroll-Laufs 51720785121.
Lokal fordert der Workflow die Schreibsperre auf G:, hosted entfällt diese.
Nur seine aktive Schreibprobe belegt Rechte; die lesende Erfassung behauptet
keinen ACL-Beweis. Das Feld `schreibsperre` ist in Soll und Ist nur der Verweis
„aktive Probe im Schritt Umgebung pruefen“ und wird nicht abgeglichen; es ist
kein offener Bootstrap-Wert. Probe-Pfade werden per `stat` geprüft, nie geöffnet.

```runner-zustand
{
  "lokal": {
     "konto": "nt-autorität\\netzwerkdienst",
    "konto_sid": "S-1-5-20",
    "dienstzahl": 12,
    "programme": {
      "python": {"pfad": "C:\\ks-runner-py\\Scripts\\python.exe", "zustand": "ok", "version": "3.12.10"},
      "git": {"pfad": "C:\\Program Files\\Git\\cmd\\git.EXE", "zustand": "ok", "version": "2.56.1"},
      "gh": {"pfad": "C:\\Program Files\\GitHub CLI\\gh.EXE", "zustand": "ok", "version": "2.106.1"},
      "powershell": {"pfad": "C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.EXE", "zustand": "ok", "version": "5.1.26100.10248"},
      "pwsh": {"pfad": "C:\\Program Files\\PowerShell\\7\\pwsh.EXE", "zustand": "ok", "version": "7.6.11"},
      "node": {"pfad": "C:\\Program Files\\nodejs\\node.EXE", "zustand": "ok", "version": "26.14.0"},
      "npm": {"pfad": "C:\\Program Files\\nodejs\\npm.CMD", "zustand": "ok", "version": "11.21.3"},
      "bash": {"pfad": "C:\\Windows\\system32\\bash.EXE", "zustand": "nicht startbar: Exit 1", "version": null},
      "gitleaks": {"pfad": null, "zustand": "nicht gefunden", "version": null},
      "pi": {"pfad": null, "zustand": "nicht gefunden", "version": null}
    },
    "pakete": {
      "pytest": "9.1.1",
      "pytest-xdist": "3.8.0",
      "pytest-timeout": "2.4.0",
      "langsmith": "0.18.2",
      "langfuse": "5.0.2",
      "filelock": "4.3.0",
      "tenacity": "9.1.4"
    },
    "schreibsperre": "aktive Probe im Schritt Umgebung pruefen",
    "probe_pfade": {"D:/00_AI_Projekte/01_Bau_System": "fehlt"}
  },
  "github": {
    "konto": "im ersten Lauf nachzutragen",
    "konto_sid": "im ersten Lauf nachzutragen",
    "dienstzahl": "im ersten Lauf nachzutragen",
    "programme": {
      "python": {"zustand": "ok", "version": "im ersten Lauf nachzutragen"},
      "git": {"zustand": "ok", "version": "im ersten Lauf nachzutragen"},
      "gh": {"zustand": "ok", "version": "im ersten Lauf nachzutragen"},
      "powershell": {"zustand": "ok", "version": "im ersten Lauf nachzutragen"},
      "pwsh": "im ersten Lauf nachzutragen",
      "node": "im ersten Lauf nachzutragen",
      "npm": "im ersten Lauf nachzutragen",
      "bash": "im ersten Lauf nachzutragen",
      "gitleaks": "im ersten Lauf nachzutragen",
      "pi": "im ersten Lauf nachzutragen"
    },
    "pakete": {
      "pytest": "im ersten Lauf nachzutragen",
      "pytest-xdist": "im ersten Lauf nachzutragen",
      "pytest-timeout": "im ersten Lauf nachzutragen",
      "langsmith": "im ersten Lauf nachzutragen",
      "langfuse": "im ersten Lauf nachzutragen",
      "filelock": "im ersten Lauf nachzutragen",
      "tenacity": "im ersten Lauf nachzutragen"
    },
    "schreibsperre": "aktive Probe im Schritt Umgebung pruefen",
    "probe_pfade": {"D:/00_AI_Projekte/01_Bau_System": "fehlt"}
  }
}
```

### Erfassung und Grenzen

Bekannter Ist-Zustand aus dem Kontroll-Lauf: `bash: nicht startbar: Exit 1`.
Runner-PATH ohne `C:\Program Files\Git\bin`; Tests mit `shutil.which('bash')`
treffen den WSL-Platzhalter `C:\Windows\system32\bash.EXE` vor Git-Bash.
Der Eintrag dokumentiert diesen Befund, nicht ein Soll „ok“; der Abgleich meldet
ihn weiterhin als Warnung, auch bei unverändertem Zustand.

`python scripts/runner_zustand.py ist` liefert JSON. Der Unterbefehl
`abgleich --weg lokal|github --soll docs/referenz/REFERENZ_Runner-Zustand.md`
schreibt den Ist-Stand ins Log und nach `GITHUB_STEP_SUMMARY`, falls gesetzt.
Nur dieser Ausgabe-Pfad wird aus der Umgebung gelesen, keine Umgebungswerte
werden inventarisiert. Je Abweichung erscheint `::warning::`, Exit immer 0,
auch bei eigenen Fehlern einschließlich des Ladens der Starthilfe. Beide
Workflow-Aufrufe verwerfen zusätzlich einen fehlerhaften Beobachter-Exit;
die nachfolgenden Prüfungen behalten ihren eigenen Exit-Code.
30 s je endlicher Metadaten-Abfrage (Quelle: E1-Startprobe)
begrenzen Hänger; Überschreitung bedeutet „nicht messbar“, nicht rot.
Die Programm-Auswahl ist oben fest benannt, keine vollständige Software-Inventur.
Ein darin gefundenes Programm außerhalb des Soll-Blocks wird als Zusatz gemeldet.
Paketversionen sind Metadaten; erfasst werden nur die sieben Pflicht-Pakete des
Workflow-Schritts „Umgebung pruefen“, keine vollständige Paket-Inventur.
Nach dem ersten Kontroll-Lauf Versionen, Pfade, Dienstzahl und optionale Programme
aus dem Runner-Log übernehmen, nie aus einem Lauf unter Hans' Konto.
