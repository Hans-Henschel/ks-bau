---
name: Papier im Hintergrund, kleine Modelle und passende Prüfung
description: "[P1] Papier im Hintergrund: einfache Aufgaben (Nachzug, Recherche, Lesen) an kleine Modelle, Helfer mit gesetztem Modell; kein Audit für reinen Stand-Nachzug"
type: feedback
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P1
maschinell geprüft: ""
---

# Papier im Hintergrund, kleine Modelle und passende Prüfung

**Priorität:** P1 — bei Aufgaben-Zuordnung, Helfer-Versand, Papier-Nachzug und Audit-Auswahl; gilt in jeder Ticket-Sitzung.

**Leitgedanke:** Papier wird unsichtbar und beständig im Hintergrund mitgezogen. Stand-Nachzug ist eine Sache von Minuten neben der praktischen Arbeit, keine eigene Aufräum-Welle danach.

## R1 — Aufgaben und Modelle
**Einfach:** Plan-Stand und Ticket-Zeilen nachziehen; Verweise/Index pflegen; Recherche und Lese-Läufe (IST-Stand, Späher-Aufträge, Zählungen); Mitschriften und Werkzeug-Ausgaben auswerten; fertige Berichte ablegen. Dafür kleine, schnelle Modelle aus der Modell-Liste der Auswahl-Engine (Luna, Haiku, DeepSeek Flash, GLM 5.3 Flash, Qwen Flash; welche davon freigegeben sind, sagt die Modell-Liste). Ein großes Modell für eine einfache Aufgabe braucht einen triftigen, benannten Grund und ist die seltene Ausnahme. Grund: Der Aufwand jedes Gates und jeder Disziplin folgt dem Nutzen (`AGENTS.md` §„Kein Prozess zum Selbstzweck (Anti-Ritual-Reissleine)“). Nur tatsächlich verfügbare, freigegebene Runner einsetzen.

**Nicht einfach:** Pläne und Konzepte entwerfen, Regeltexte formulieren, Papier mit neuem Inhalt schreiben, prüfen und bauen. Dafür gilt unverändert die Auswahl-Engine mit ihren Freigaben; neu ist allein, dass einfache Aufgaben nicht an große Modelle gehen. Plan-Nachzug übernimmt feststehende Ergebnisse; neue Entscheidung, Befund-Aussage oder Regel-Satz ist kein Nachzug. Kleine Recherche-Helfer liefern Quellen/IST-Material, keine Plan- oder Regelentscheidung. Wird ein Auftrag inhaltlich Prüf-/Planarbeit, entsprechend neu zuschneiden, nicht still als Recherche weiterführen.

## R2–R4 — Parallel, Hintergrund und Versand
Helfer laufen parallel, wo es Zeit spart. Empfohlen: getrennte Dokumente an getrennte Helfer; kurze zusammengehörige Nachträge darf ein Helfer bündeln — das Maß ist die Zeit bis zum fertigen Papier, nicht die Zahl der Aufträge. Fest gilt: nie zwei Helfer an derselben Datei; Etappen einer Sitzung nacheinander. Gemeinsame Schnittstellen vor parallelem Bau wörtlich festlegen; echte Ergebnis-Abhängigkeiten bleiben sequenziell. Keine konkurrierenden Gesamtplan-Entwürfe als Ersatz für einen fokussierten Plan.

Papier-Nachzug läuft bei einem Helfer im Hintergrund; der Router arbeitet vorn weiter und liefert Absichts-Sätze (Hans-Wortlaut, Entscheidungsgrund, was offen bleibt und warum). Vor einer Handlung, die den fertigen Papier-Stand voraussetzt, dessen Fertigstellung abwarten.

Helfer einsetzen ist der Normalfall, nicht die Ausnahme. Wege: `scripts/cli_adapter.py`, Datei-Bau: `scripts/build.py`, und der eingebaute Helfer des Werkzeugs stehen gleichberechtigt in der Kandidaten-Menge (Kern `AGENTS.md` §„Arbeitsmodus“); sein Modell wird immer ausdrücklich gesetzt, nie vom Router geerbt. Lässt ein Werkzeug die Modellwahl dort nicht zu, läuft die einfache Aufgabe über den CLI-Adapter. Ein großes Modell für eine einfache Aufgabe braucht einen triftigen, benannten Grund. Runner-Fähigkeit, Secret-Härtung und Brief-Build bleiben bindend.

## R5 — Audit-Auslöser
Kein Audit für reinen Stand-Nachzug aus feststehenden Ergebnissen. Audit bleibt bei Code, Papier mit neuem Inhalt (Befund, Regel-Satz, Entscheidung), Konzepten und großen Änderungen, auch wenn ein Cross-Check grün ist. Gemischte Aufträge bleiben audit-pflichtig für ihren neuen Inhalt; nicht das ganze Paket als Stand-Nachzug deklarieren. Die Plan-Prüfreihe greift an ihrer bestehenden Schwelle, nicht bei jeder Standard-Überarbeitung.

Vorhandene technische Tore nicht umgehen, kein Audit-Go erfinden. Der Bau-Graph fährt die Station `pruefung` (Audit) in jedem Teil, der sie enthält; Regeltext schaltet sie nicht aus (`regeln/vor-jedem-bau-schritt-ueberhaupt/regel_bau_weg_ticket_graph_2026-11-15_ticket-1978.md`, Stationstabelle und Teile-Tabelle; `config/steuer_profil.json` enthält keinen Audit-Schalter). Form und Veröffentlichungsbedingungen bleiben bestehen, soweit nicht ausdrücklich neu geregelt.
**Herkunft (ungeprüfte Praxis, 2026-10-10):** Datum aus dem Dateinamen. Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Zweifel B 11 und B 12): Zuschreibung „von Hans genannt" zur Liste der kleinen Modelle (Hans-Wortlaut am Ticket nicht belegt, Schreibregel „Hans-Wortlaut gehört ans Ticket") · Abgelöst am 2026-12-01, Grund: gemessener Graph-Stand (`config/steuer_profil.json` ohne Audit-Schalter; Stationstabelle in `regel_bau_weg_ticket_graph`), alter Wortlaut: „Der noch audit-gebundene Bau-Graph braucht die Werkzeug-Anpassung; Regeltext schaltet ihn nicht aus."
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:82 @ ed0034cdf1` („gleichberechtigt in der Kandidaten-Menge“), alter Wortlaut: „Bevorzugter Weg: `scripts/cli_adapter.py`, Datei-Bau: `scripts/build.py`. Der eingebaute Helfer des Werkzeugs ist ebenso erlaubt; sein Modell“
