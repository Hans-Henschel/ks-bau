---
routine: fixdienst
skript: scripts/worker_fixdienst.py
modell: nein       # kein Modell, nur Zahlen aus dem festen Skript
meldeziel: @@{FIXDIENST_TICKET}
wecken: ja         # neue Faelle wecken die Sitzung ueber den Herzschlag
---

# Fixdienst — taeglicher Eigen-Blick

## 1. Zweck und Zustaendigkeit

Taeglich um 06:30 zaehlt `scripts/fixdienst_zaehlen.py` ueber den Adapter
`scripts/worker_fixdienst.py` neue Befund-Akten, Fix-Tickets und Park-Treffer.
Die Sitzung #@@{FIXDIENST_TICKET} triagiert mit `Triage <kennung>: sofort|nächster Durchgang|verwerfen (<grund>)`.
Der Wecker triagiert nie; Ausfall-Zuwachs steht nur als Zahl im Bericht.

## 2. Grundstand und Meldung

Der erste Lauf legt nur den Grundstand fest: kein Kommentar, kein Wecken,
keine Einzelmeldung und keine offenen Faelle. In Ablage und ERGEBNIS-Block steht
`Erstlauf: Grundstand <n> unsortiert, nicht einzeln gemeldet`.
Ab dem zweiten Lauf werden nur Funde ausserhalb dieses unveraenderten Grundstands
gemeldet, die nicht schon im letzten Bericht standen. Kein Kommentar ohne neue Funde.
Bei neuen Funden beginnt der Kommentar an #@@{FIXDIENST_TICKET} mit `HANDLUNGSBEDARF: n neue Fälle`.
Zaehlfehler ergeben einen lauten Fehlerlauf, nie einen Kommentar mit halben Zahlen.

## 3. Start und Doppelstart

Im Zeitplan traegt fixdienst `bot: ks-waechter`. Nach @@{EIGENTUEMER_NAME}' Ja legt eine Sitzung den Orca-Wecker
`KS-Worker-fixdienst` ueber `worker_automationen.py anlegen --bot ks-waechter --routine fixdienst`
an, nicht automatisch. Der Wecker wird ausgeschaltet angelegt und muss in Orca eingeschaltet werden.
Die bisherige Windows-Aufgabe ist damit ueberholt; `fixdienst.task.xml` bleibt als Altbestand erhalten.
`worker_tafel.py anleitung` legt fuer jede aktive Routine der Gruppe einen
Chat-Wecker `KS-Worker:<routine>` an, auch ohne `bot`. Zusaetzlich zum Orca-Bot-Wecker
kann daher ein zweiter Start am selben Tag entstehen (harmlos: dann nichts Neues,
kein Kommentar). Kein Umbau dieses bestehenden Wegs.

Wert `cron "30 6 * * *"` aus Plan W-FIX-8: taeglich statt woechentlich wegen rund
15 neuer Akten je Tag; Folge: hoechstens ein Tag Verzug. `tage=7` bleibt Vorgabe
des Zaehlwegs W-FIX-7. `toleranz_min=120` und `lauf_frist_min=240` sind unveraenderte
Werte aus `zeitplan.json`. Ab `seit` erwartet die Tafel einen Lauf; solange die
Orca-Wecker nicht angelegt und eingeschaltet ist, wird die Routine bewusst als ausgeblieben sichtbar.
