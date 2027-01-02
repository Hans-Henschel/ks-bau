# Referenz — Lastmessung mit zwei Quellen und Entscheid bei Doppel-Ausfall (SYS-PCLAST-01 GL-12)

> **Stand:** dauerhaft gültig (Referenz, kein Datum) · **Quelle:** `BAUPLAN_SYS-PCLAST-01_GL-12.md` (archiviert mit #2986) · **Code:** `scripts/lastsicht.py` (`host_cpu_lesen`), `scripts/ci_testweg.py` (`last_lesen`, `waehle`), `scripts/startkoordination.py` (`messen`, `entscheiden`)

**Laien-Kurz:** Die Lastzahl des PCs kam nur aus dem Messdienst (Prometheus). Unter Volllast fällt der Messdienst aus, und gerade dann brauchen CI-Weiche und Einlass-Tor die Zahl. Deshalb wird die Last immer auch direkt vom Rechner gelesen, der höhere Wert gilt, und bei völligem Ausfall wartet das Tor und die CI weicht nach Kosten und Budget aus.

**Technik:** `host_cpu_lesen` liest Prometheus (`host_cpu_prozent`) und `psutil.cpu_percent(interval=0.5)`, nimmt das Maximum (Gleichstand: Prometheus) und meldet die Quelle des Entscheiders (`prometheus`, `psutil`, `keine`).

## Warum (Diagnose, Vorfall 2026-11-28)

- Der Messdienst-Abruf (`windows_exporter`, Zeitlimit 10 s) dauerte unter Last 9,5 bis 48,8 s (`up=0`); der Sammler `process` brauchte 9,5 s, der Sammler `cpu` unter 1 s. Ohne frische Messpunkte ist `rate(windows_cpu_time_total[1m])` leer: `host_cpu_prozent` fehlte bei 41 % der 15-s-Schritte im Vorfall-Fenster, sonst bei 2,9 %.
- Der 2-s-Timeout der Abfrage war nicht die Ursache (Abfrage 0,016 bis 0,4 s).
- Folge war „unbekannt → lokal“ in der CI (`ci_testweg.py`) und „unbekannt → einlassen“ im Tor (`startkoordination.py`): 19 Einlässe in 18 Minuten.

## Regeln (Wert · Quelle · Folge)

| Regel | Wert | Quelle | Folge |
|---|---|---|---|
| psutil-Fenster | 0,5 s | Messung 0,56 bis 0,59 s je Aufruf, `docs/belege/pclast/gl12_lastquellen_vergleich.md` Abschnitt A | +0,5 s je Lesen (Tor: je Zyklus des Vordersten, CI-Vorlauf) |
| Maximum aus beiden Quellen | höherer gilt | Gleichzeit-Messung, Abschnitt H (24 Zeitpunkte; Mittel Prometheus 51,7 %, psutil 54,8 %) | sichere Richtung; Unterlesung von Prometheus unter Volllast ungemessen |
| Doppel-Ausfall im Testweg | GitHub, außer Sperre, Sperrstand unbekannt oder Budget ≥ 90 %/unlesbar | Set-Entscheid 2026-11-28, Hans-Wort vom selben Tag (Beispiel 3 aus W3-E6 abgelöst) | rund 0,47 $ je hosted Lauf; ohne Budget keine Monatsobergrenze |
| Doppel-Ausfall im Tor | wartet mit `grenze`, misst je Zyklus (15 s) neu, kein Zeitlimit | Set-Entscheid 2026-11-28 | Dauerausfall wird laut über `fehler.jsonl` (Art `messung`) gemeldet; Vorrang und Beobachtungsmodus unverändert |

## Messwege

- CI: Artefakt `ks-weg-befund` (`last_zustand`, `last_grund`, `weg`) und das Vorlauf-Log (`Last: … (gelesen, psutil; …)`).
- Tor: `status()["fehler_total"]["messung"]` und im Einlass-Ereignis `messquelle`, `prometheus_fehlt` (`%ProgramData%\ks_startkoordination\ereignisse.jsonl`).
- Quellenvergleich unter Volllast: `docs/belege/pclast/gl12_gleichzeit_messung.py` in der nächsten Volllast-Phase (offen, keine künstliche Last).

## Falle

- Eine Test-Attrappe `psutil.Error("…")` hat ein leeres `str(exc)`; Texte im Fehlerpfad nur mit `psutil.AccessDenied(msg="…")` prüfbar.
- `typeperf` und `Get-Counter` brauchen den sprachabhängigen Zählernamen (de-DE: `\Prozessor(_Total)\Prozessorzeit (%)`); psutil nicht.
