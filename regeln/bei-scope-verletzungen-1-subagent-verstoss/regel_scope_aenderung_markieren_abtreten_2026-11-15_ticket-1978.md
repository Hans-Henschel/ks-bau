---
name: Scope-Änderung — markieren, Werte, Übernahme und Abtretung
description: "[P0] Das Set entscheidet Scope-Änderungen und macht sie sichtbar; Hans' Wort gilt sofort. Pflicht (melden, markieren), Werte rein/verworfen/geparkt, Abtretung."
type: regel
lagen:
  - Bei Scope-Verletzungen / >1 Subagent-Verstoß
bindung: P0
maschinell geprüft: ""
---
# Scope-Änderung — markieren, Werte, Übernahme und Abtretung

Nimmt eine Planung etwas in den Scope hinein oder heraus, wird es am Ende der Stopp-Zusammenfassung unter „⚠ SCOPE-ÄNDERUNG“ mit genau einem von drei Werten markiert (`rein` · `verworfen` · `geparkt`); Übernahme und Abtretung folgen den Abschnitten unten (`AGENTS.md`, „Weitere P0-Regeln“, Punkt „Scope“). Die Kurzfassung steht in `AGENTS.md` (P0-Block „Scope-Änderung ist sichtbar und muss markiert werden"). Diese Regel trägt die ausformulierten Pflichtfelder.

## 1 · Die Regel

Nimmt eine Planung etwas in den Scope **hinein** oder **heraus** — egal auf welchem Weg: eigener Entschluss, Prüfer-Einwand, Zuschnitt-Wechsel, Übernahme in den eigenen Scope, Abtretung an ein anderes Set, „gehört woandershin", „bleibt bewusst draußen" —, entscheidet das **Set**; es legt die Änderung Hans nicht zur Antwort vor, macht sie aber sichtbar — **greift Hans ein, gilt sein Wort sofort.** Kernziele, Ziel-Karten-Felder und kreative Stoff-Entscheidungen setzt weiter Hans; ist seine Absicht echt mehrdeutig, fragt das Set (Kern „Bei Mehrdeutigkeit fragen").

Zwei getrennte Pflichten, beide zwingend:

**(1) Rechtzeitig melden.** Die Änderung steht, sobald sie bekannt ist, schon in der Start-Meldung vor dem Bau — als **Meldung**, nicht als Frage: kein Warten, kein Freigabe-Fenster, kein Timer, damit ein Eingriff von Hans noch wirkt. Scope wird nie durch einen Relevanzfilter versteckt.

**(2) Markieren.** Jede Scope-Änderung steht am **Ende** der Stopp-Zusammenfassung unter einer eigenen, sichtbaren Überschrift **„⚠ SCOPE-ÄNDERUNG"**. Eine Erwähnung mitten im Fließtext erfüllt die Pflicht **nicht**.

Gilt für Konzepte, Baupläne, Wellen-Zuschnitte und Ticket-Schnitte gleichermaßen.

**Ziel-Karte:** Eine Änderung an einem der Felder der Ziel-Karte — wer tut danach was anders · Messgröße · Ausgangswert · Prüftermin — gehört zu Hans' Absicht: nur mit seiner ausdrücklichen Abnahme (bei mehrdeutiger Absicht Klärungsfall, Kern „Bei Mehrdeutigkeit fragen"), markiert unter „⚠ SCOPE-ÄNDERUNG" (Form der Karte: Regel zur Ziel-Karte, `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md`).

## 2 · Die drei Werte

**`rein`** — kommt neu in den Scope. Felder: was · Grund. Übernahme ist ein gleichwertiger Vorschlag neben Abtretung; es gibt keine Gebiets- oder Besitzgrenze. Das Set entscheidet und meldet vor der Umsetzung (Start-Meldung, kein Warten). **`rein (Pannenhilfe)`:** ein kleiner fremder Fehler, der die eigene Arbeit oder das Landen blockiert und nach `regel_pannenhilfe` repariert wird, steht als `- rein: Pannenhilfe · <was, Datei> · <Grund> · fremdes Ticket #<n>`; der Wert bleibt `rein`, es gibt keinen vierten Wert.

**`verworfen`** — fällt weg und kommt **nicht** wieder. Felder: was · Grund.

**`geparkt`** — bleibt Arbeit, nur nicht jetzt. Dieser Wert löst die Park-Regel des Kerns aus (`AGENTS.md`, Abschnitt „Fund-Triage und Parken"); damit gilt deren voller Feld-Satz — Grund · Nutzen · Risiko-wenn-nicht · Trigger · Messweg des Triggers · Review-Datum (`AGENTS.md` §„Fund-Triage und Parken“). Das Review-Datum ist kein Gefühlswert: Der Abstand kommt aus dem Tempo-Werkzeug (`python scripts/tempo_ableitung.py datum --von <Park-Tag>` schlägt es vor, `pruefen --datum <Datum>` prüft ein genanntes); Regeltext nennt dafür keine feste Zahl.

**Die Pflicht, die dieser Wert erzeugt: ein Park-Artefakt.** Entweder ein **eigenes Ticket** oder eine **benannte Welle in einer bestehenden Initiative**. Nur im Chat oder nur in einer Zusammenfassung geparkt gibt es nicht.

**Was in der Markierung selbst steht** (drei Felder, kurz):
- **wer** macht es weiter,
- **welcher Trigger** holt es zurück,
- **welches Park-Artefakt** trägt es (Ticket-ID oder Welle + Bauplan).

Die übrigen fünf Park-Felder (Grund · Nutzen · Risiko-wenn-nicht · Messweg des Triggers · Review-Datum) stehen **im Artefakt**, nicht in der Zusammenfassung. Der **Trigger** steht in beidem: er ist die Rückhol-Bedingung und muss schon in der Markierung sichtbar sein.

**Ohne Artefakt kein `geparkt`.** Dann ist der Punkt **entweder jetzt zu erledigen oder zu verwerfen**. Es gibt keinen dritten Ausgang.

**Bei Abtretung zusätzlich:** wohin · Handoff abgesetzt ja/nein · die vier Abwägungs-Punkte belegt beantwortet (Abschnitt 3).

## 3 · Übernahme und Abtretung

Für den eigenen Bau benötigte Arbeit zur Übernahme vorschlagen; kein Handoff allein wegen einer früheren Set-Zuordnung. Abtretung ist wirksam nur mit allen drei Bedingungen:

0. die **vier Abwägungs-Punkte** sind im Plan **belegt beantwortet** (unten), **und**
1. das Set hat die Abtretung als Vorschlag sichtbar gemacht (Hans' Eingriff gilt sofort), **und**
2. der Handoff ist als Kommentar am Ziel-Ticket tatsächlich abgesetzt und vom Empfänger angenommen.

„Gehört zu Set-X" ist kein Abtretungsgrund. Ohne sichtbaren Vorschlag und abgesetzten, angenommenen Handoff ist keine Abtretung wirksam; die Arbeit bleibt beim abgebenden Set. Fehlt die Abwägung (0), ebenso. Die Abwägung tritt vor die Kanal-Bedingung (1, 2).

**Sperr-Lesart:** Gesperrt ist nur, was der Kern oder ein Werkzeug ausdrücklich sperrt (Hauptordner nie mit der Hand editieren, Schlüssel-Dateien, Löschungs-Tor, Draft-first; `AGENTS.md`, „Weitere P0-Regeln“); es gibt keinen Gebiets- oder Initiativen-Besitz. Alle übrigen Prozess- und Sicherheits-Tore bleiben unberührt.

### Die Abtretungs-Abwägung

Die Regel gilt für **alle Sitzungen** gleich. Die vier Punkte fangen die häufigsten Fehl-Abtretungen ab; jeder wird **mit Beleg im Plan** beantwortet:

1. **Initiative-Integrität.** Reißt die Abtretung eine Initiative auseinander? Initiativen werden **nicht aus banalen Gründen** getrennt. Antwort: `nein` (Grund) · `ja, gerechtfertigt` (belegter, nicht-banaler Grund) · `ja` → die Trennung selbst ist die Scope-Änderung, die das Set sichtbar macht (Hans' Eingriff gilt sofort).
2. **Gleiche Datei ≠ gleiche Aufgabe.** Hat das Zielset an derselben Datei einen **anderen** Bauauftrag? Datei-Überschneidung ist **kein** Abtretungsgrund. Beleg: laufende Ticket-Arbeit und konkreter Bauauftrag des Zielsets; eine Zone zeigt keinen Besitz. Fasst das Zielset die Datei aus anderem Grund an, rechtfertigt die Überschneidung die Abtretung **nicht**.
3. **Rest-Träger.** Wer trägt nach der Abtretung den **Rest** der Initiative? Der Rest braucht einen benannten Träger, sonst ist er stiller Verlust. Antwort: benannter Träger (Set/Ticket) · oder „kein Rest, ganze Initiative geht über".
4. **Blockade ist kein Grund.** „Bloß blockiert" (fremder Lock, wartender Vorlauf) ist **kein hinreichender** Abtretungsgrund. Ist Blockade der einzige Grund → **keine Abtretung**. Übernahme als gleichwertigen Vorschlag machen und sichtbar halten; bei aktiver fremder Arbeit nicht in den Weg schreiben, Blockade melden und den Konflikt beim Landen lösen.

Die Rangfolge der vier Ursachen ist vermutet, nicht gemessen — läuft eine Frage im Betrieb leer, wird sie gestrichen.

**Herkunft (ungeprüfte Praxis, 2026-11-15):** Datum aus dem Dateinamen; erste Aufnahme unter diesem Namen `afcc2b36e0` (2026-11-15).
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:48 @ 85375dc621` (Park-Felder einschließlich „Messweg des Triggers“), alter Wortlaut: „damit gilt deren voller Feld-Satz — Grund · Nutzen · Risiko-wenn-nicht · Trigger · Review-Datum.“ · „Die übrigen vier Park-Felder (Grund · Nutzen · Risiko-wenn-nicht · Review-Datum) stehen **im Artefakt**“.
Abgelöst am 2026-12-01, Grund: Eine „benannte Ausnahmen-Liste“ der Sperren gibt es im Repo nicht (`grep -rn "Ausnahmen-Liste" regeln scripts/hooks AGENTS.md` ohne Archiv: 0 Treffer), gesperrt ist, was Kern oder Werkzeug sperren (`AGENTS.md`, „Weitere P0-Regeln“); alter Wortlaut: „Gesperrt ist nur, was eine Sperre der benannten Ausnahmen-Liste hält; es gibt keinen Gebiets- oder Initiativen-Besitz.“
