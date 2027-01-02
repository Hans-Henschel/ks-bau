---
name: Nachweise schuldet die Sitzung, Hans' Ja reicht
description: Fehlt ein Nachweis, liefert ihn die Sitzung; Hans' „ja“ oder „1“ gilt ohne Wiederholung. Vor jeder Frage an Hans anwenden.
metadata:
  type: feedback
lagen:
  - Bevor ein Bau-Plan an Hans geht
  - Bei mehrdeutigen Hans-Aussagen
bindung: P2
maschinell geprüft: ""
---

Einen fehlenden Nachweis schuldet die Sitzung, und Hans' Zustimmung gilt, wie er sie gibt.

1. Fehlt ein Nachweis, liefert ihn die Sitzung. Sie reicht die Lücke nicht an Hans weiter.
2. Ein „ja“ oder „1“ von Hans gilt immer; niemand bittet ihn, es in eigenen Worten zu wiederholen. Sein Ja ersetzt aber keinen Nachweis, den die Sitzung schuldet.
3. Einwände der Prüfer bekommt Hans vollständig, auch den Teil, den die Sitzung selbst erledigen kann. Ob ein Einwand als Frage an Hans geht, regelt weiter Halt (5) im Kern.
4. Eine Empfehlung der Sitzung, der Hans zustimmt, ist Ausschlussweg 3 (belegter Schaden, Messweg, Hans' Wort), nie Weg 2 (Hans' eigener Verzicht, von ihm aus gesagt). Siehe `regeln/bei-konzept-und-planungsarbeit/regel_fremdloesung_vor_eigenbau_2026-11-15_ticket-1978.md`.

**Why:** Hans soll keine Nachweise liefern müssen, die die Sitzung schuldet, und sein Ja nicht zweimal geben.

**How to apply:** Vor einer Frage an Hans prüfen: Was fehlt, und kann die Sitzung es selbst liefern? Dann liefern statt fragen.

**Herkunft (ungeprüfte Praxis, 2027-01-02):**

Hans wörtlich (Chat #867, 02.01.2027, https://github.com/Hans-Henschel/kalter-stern/issues/4823#issuecomment-8305658765):

- „Ein Verzicht muss begründet werden und zwar von der Session, nicht von mir. … Die Regeln selbst klingen mir richtig.“
- „Abgekoppelt davon gilt bei uns aber sonst, dass ein ja oder 1 immer gilt und ausreicht.“
- „Der Prüfer verlangt eine Begründung und der Chat legt es mir so vor, als müsste ich diese liefern“

Fall #6182 (Backup-Plan): Die Sitzung empfahl, Veeam, Dateiversionsverlauf und Personal Backup ohne Test wegzulassen, Hans sagte „ja“ (https://github.com/Hans-Henschel/kalter-stern/issues/6182#issuecomment-8292530314). Der Plan-Gegencheck sah darin keinen eigenen Verzicht nach Weg 2, und für Weg 3 fehlte der Schadensbeleg (https://github.com/Hans-Henschel/kalter-stern/issues/6182#issuecomment-8292796516). An Hans ging nur die Bitte, es kurz in seinen Worten zu schreiben, ohne den Hinweis, dass auch ein Beleg der Sitzung den Einwand gelöst hätte. Hans: „ja. und ein ja reicht“ (https://github.com/Hans-Henschel/kalter-stern/issues/6182#issuecomment-8294797281).

Zweiter Beleg zu Punkt 2: #6038 wartete auf ein ausgeschriebenes „ja“, weil `go_lesen()` in `scripts/sperren_abgleich.py:234` @ c2c66361 Hans' „1“ als zu kurz ablehnt (Mindestlänge 2 Zeichen). Auch der Planer gab die Bitte so weiter; die Werkzeug-Stelle klärt #6038.
