---
name: Hinweis statt Grenze — Prüffrage, feste Klassen, Hinweis-Form, Ausweis der Abweichung
description: "Regeln sind Erfahrung mit Zweck und abwägbar; eine neue feste Grenze entsteht nur aus den Klassen der Prüffrage (Unrückholbares, Zugangsdaten, Halt, Ziel-Hoheit, stehendes Prozess-Tor, eindeutig Prüfbares mit durchsetzendem Programm); eine Abweichung steht als Zeile in der Bilanz."
type: regel
lagen:
  - Bei Regel-, Kern- und Memory-Pflege
bindung: P2
maschinell geprüft: ""
---

# Hinweis statt Grenze

Regeln sind Erfahrung mit Zweck. Wer den Zweck kennt, wägt im Einzelfall besser ab als ein starres Wort; ein hartes Wort an der falschen Stelle kostet Rückfragen und Umwege und schwächt die Grenzen, die wirklich hart sind. Was dagegen ein Programm eindeutig prüfen kann und immer gelten soll, setzt ein Programm hart durch; darüber muss niemand abwägen. Darum entsteht eine neue feste Grenze nur aus einer Klasse der Prüffrage, alles andere ist Hinweis.

**Prüffrage.** Beim Schreiben einer Regel und bei jeder Durchsicht: Fällt sie in eine dieser Klassen?

1. Unrückholbares nach Halt (2) im Kern (`AGENTS.md` §„Halte-Liste“: Löschung statt Verschiebung, Nachricht nach außen, jeweils mit den dort genannten Ausnahmen)
2. Zugangsdaten (Umfang und Ausnahmen wie in `AGENTS.md` §„Halte-Liste“)
3. Halt (die Halte-Liste im Kern und das Wort „Halt“ im Chat)
4. Ziel-Hoheit (echte Mehrdeutigkeit in Hans' Absicht, Ziel-Karten-Abnahme)
5. stehendes Prozess-Tor (Audit, Kontra, Treue, Plan-Gegencheck, Brief-Build, dazu Draft-first und Halt 4)
6. eindeutig Prüfbares: Ein Programm kann es ohne Urteil entscheiden, und es soll immer gelten (Kernziel Z1)

Ja: feste Grenze mit harten Wörtern, wenn möglich als Hook oder Skript; P0 oder P1 nach `regel_prioritaeten_skala_p0_p3`. Nein: Hinweis in der Form unten, P2, ohne harte Wörter. „Soll immer gelten“ zählt nur zusammen mit dem eindeutigen Prüfen (Klasse 6); eine andere Begründung („schwerer Schaden“ ohne Klasse) macht keine neue feste Grenze.

**Klasse 6.** Zwei Fragen, beide mit Ja: Entscheidet ein Programm es eindeutig? Soll es immer gelten, ohne berechtigte Ausnahme außer einem benannten Ausweg? Hart ist es erst, wenn ein Programm es durchsetzt; dessen Meldung nennt den Ausweg. Fehlt das Programm noch, bleibt der Satz Hinweis, und die Lücke steht offen dabei. Trifft die Prüfung bekanntermaßen zu Unrecht, wird zuerst der Fehlalarm behoben, dann hart gestellt. Teilt sich ein Satz, wird der eindeutige Teil hart und der Rest Hinweis. Fund und Ausfall sind zwei Dinge: Fällt die Prüfung selbst aus, läuft es laut gemeldet weiter; nur bei Unrückholbarem, Zugangsdaten und einem Tor, das ein Urteil fällt oder einen Halt sichert, sperrt auch der Ausfall.

Die Frage gilt für neue Regeln und für jede Durchsicht. Bestehende harte Sätze ohne Klasse (etwa im Kern) bleiben bis zu ihrer Durchsicht unverändert stehen; sie sind damit Durchsicht- oder Park-Kandidaten und werden als solche offen ausgewiesen, nicht stillschweigend als fest behandelt. Vor jeder Rückstufung wird Klasse 6 gefragt.

**Hinweis-Form.** Ein Hinweis leitet dort, wo Urteil nötig ist. Er nennt den Zweck („damit …“), den Anlass („bei …“) und was im Regelfall zu tun ist. Er kommt ohne „muss“, „nie“, „Pflicht“ und „zwingend“ aus. Passen Zweck oder Anlass im Einzelfall nicht, entscheidet das Set selbst, handelt anders und weist es aus; nichts hält deswegen an.

**Ausweis der Abweichung.** Die Zeile steht in der Welle-Bilanz oder Stopp-Zusammenfassung (Merkliste in `regel_welle_bilanz_stopp_inhalt`), eine Zeile je Abweichung:

`Regel · Zweck · Abweichung · Grund`

Beispiel zur Form (erfunden, kein Ereignis): `regel_plan_doc_ablage_namen_schichten · Ebene A bleibt frei von Dateipfaden · ein Pfad steht in Ebene A · Hans nennt den Pfad selbst im Auftrag`. Liest Hans die Zeile und widerspricht, gilt sein Wort sofort. Ohne Zeile wäre die Abweichung still, und still umgehen benennt `regel_regelhaltung_hinterfragen_halt4` („Nie still umgehen“) als den Fehler.

**Was diese Regel nicht ändert.** Die festen Halte, das Löschungs-Tor, Draft-first, die Ziel-Karten-Felder und der Konflikt-Weg zwischen widersprüchlichen Regeln bleiben, wie sie in `AGENTS.md` und in `regel_regelhaltung_hinterfragen_halt4` stehen. Halt (2) gilt mit dem Maßstab des Kerns (`AGENTS.md` §„Halte-Liste“): Der Halt nennt den Effekt, der ihn begründet, und ein Ermessen bei „nicht rückholbar“ wird offen ausgewiesen; die bloße Möglichkeit einer Gefahr reicht nicht (`AGENTS.md` §„Streng in der Disziplin, nicht vorsichtig“).

**Schreiben und Durchsehen.** Eine neue Regel trägt das Ergebnis der Prüffrage in ihrer Bindung. Die Durchsicht bestehender P0- und P1-Regeln folgt derselben Frage; vor jeder Rückstufung wird Klasse 6 gefragt, und eine Regel ohne feste Klasse wird per Entwurf (Halt 4) auf die Hinweis-Form gebracht. Früher zurückgestufte Regeln werden durch Klasse 6 nicht von selbst wieder hart.

**Herkunft (Entscheidung mit Begründung, 2026-12-18):**
Kernziel Z1 der Ziel-Karte von SYS-REGELN-RICHTUNG-01, von Hans am 2026-12-18 abgenommen (Ticket #4823, Entscheid-Kommentar 7825688250). Prüffrage nach Memo R1 §7 Punkt 2, geschärft im Wellen-Bauplan W2 (Ticket #4847).
Zusatz am 2027-01-01 (#6455), Grund: neues Kernziel Z1, von Hans am 2026-12-31 abgenommen (https://github.com/Hans-Henschel/kalter-stern/issues/4823#issuecomment-8259535804). Alter Wortlaut: „Eine andere Begründung („null Ausnahmen“, „schwerer Schaden“ ohne Klasse) macht keine neue feste Grenze.“
