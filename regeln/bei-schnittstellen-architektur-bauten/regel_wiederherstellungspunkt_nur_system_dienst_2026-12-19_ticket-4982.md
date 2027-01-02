---
name: Wiederherstellungspunkt nur bei System und Dienst
description: "[P2] ENTWURF - Bei system/dienst Punkt-Deckung vor Ausfuehrung pruefen; 24-Stunden-Standard, Messzeile und Vorher-Sicherung."
type: regel
lagen:
  - Bei Schnittstellen-/Architektur-Bauten
bindung: P2
maschinell geprüft: ""
---

# ENTWURF — Wiederherstellungspunkt im Freigabe-Weg

Im Betrieb des Freigabe-Wrappers entsteht ein Wiederherstellungspunkt nur bei
Klasse `system` oder `dienst`. Vor jedem solchen Lauf wird der Computerschutz
auf C: geprüft: `an`, `aus` oder `unbekannt`. Nur `an` und belegte Punkt-Deckung
lassen die Ausführung zu; `aus`, `unbekannt` oder ein nicht belegbar angelegter
Punkt bedeuten „ungedeckt: <Grund>“, keine Ausführung, Freigabe bleibt liegen.

Der Windows-Standard bleibt unverändert: Liegt bereits ein Punkt jünger als
24 Stunden vor, entsteht kein zweiter. Das Protokoll nennt „gedeckt durch Punkt
vom <Zeit>“, im Ergebnis steht `punkt: gedeckt <Zeit>`. Sonst wird ein Punkt
angelegt und danach seine Entstehung geprüft; das Ergebnis nennt
`punkt: angelegt <Zeit>`. Eine Registry-Änderung zur Verkürzung der 24 Stunden
ist nicht Bestandteil dieses Wegs.

Bei der Anlage steht im Protokoll:
`Messung Punkt: Computerschutz=<an|aus|unbekannt> Dauer=<s> Platz=<vorher>-><nachher> Zeit=<ISO UTC>`.
Platz ist die gemessene Schattenspeicher-Belegung vor und nach dem Aufruf,
kein versprochener Speicherbedarf des einzelnen Punkts. Der Registry-Lese-Weg
für den Schutzstand ist undokumentiert; unbekannt bleibt ohne Ausführung.
Seine Messung am echten C: und unter SYSTEM liegt in B5 E2.

Bei `paket`, `firewall`, `aufgabe` und `sonst` entsteht kein Punkt; das Ergebnis
nennt `keiner (Klasse <k>)` und das Protokoll den Rückgängig-Weg der Freigabe.
Für Paket, Firewall und Aufgabe sichert der Wrapper den Vorher-Zustand nach
`arbeit/<antrag-id>/vorher/` (Paketliste, Firewall-Export, Aufgaben-XML).
Fehlende Sicherung erlaubt keinen Lauf; der Pfad steht im Protokoll.

Kosten/Nutzen (Hauptplan E6, Ziel Z3): Ein Punkt kostet Zeit und Platz und
stellt Systemdateien, Registry und Programme wieder her, nicht Benutzerdaten.
Nur System-/Dienst-Eingriffe brauchen diese Deckung; die übrigen Klassen
tragen ihren Rückweg und ihre Vorher-Sicherung, statt Schutz vorzutäuschen.
Die Schattenspeicher-Obergrenze von bis 5 % oder 10 GB ist kein Wert je Punkt
und wird durch diesen Entwurf nicht gesetzt.

Dieser Text ist nur ein Entwurf, keine angewendete Regel. Halt-4-Protokoll und
Diff-Vorlage erfolgen durch den Router. Bezug: SYS-REVIEWBOT-01, Hauptplan E6,
Wellen-Bauplan B4 F5/F12/F16; Implementierung in
`scripts/freigabe/ks_freigabe_wrapper.ps1`, Tests in
`tests/test_ks_freigabe_wiederherstellung.py`.
