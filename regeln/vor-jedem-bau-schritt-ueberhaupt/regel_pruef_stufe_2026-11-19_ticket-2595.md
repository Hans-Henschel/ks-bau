---
name: Prüf-Stufe — Einstufung, Klassen, Schwelle und Tore je Stufe
description: "[P1] Jedes Bau-Ticket trägt eine Prüf-Stufe (leicht, mittel, schwer) nach Rückholbarkeit und Reichweite; sie bestimmt Prüferzahl und Einwände, nicht Runden; Hinweis: Außenblick bei neuer Wegfrage, auch vor Praxistest; Weg-Empfehlung trägt „Von außen geprüft: …“ oder „nicht geprüft, weil …“."
metadata:
  type: regel
lagen:
  - Vor jedem Bau-Schritt überhaupt
  - Bevor ein Bau-Plan an Hans geht
  - Bei Auditor-Lauf-Prüfung
  - Bei Messungen, Spikes und Belegen
bindung: P1
maschinell geprüft: ""
---

# Prüf-Stufe — Einstufung, Klassen, Schwelle und Tore je Stufe

Jedes Ticket mit Bau-Arbeit trägt eine Prüf-Stufe: **leicht · mittel · schwer**. Sie legt fest, wie viele Prüfer laufen und welche Einwand-Klassen das Ticket aufhalten. Sie legt nie eine Rundenzahl fest und wird von keinem festen Halt gelesen. Nicht zu verwechseln mit „Stufe klein/mittel/groß“ der Ziel-Karte (Aufwand, anderes Ding).

**Wirksam ab:** Einstufung, Vorschlag und Start-Meldung gelten ab der Landung von W1 (#2594, `scripts/pruef_stufe.py`). Prüferzahl, Klassen und Schwelle gelten erst ab der Landung von W3 (#2596, Prüfer-Auftrag mit Klassen, Prüferzahl je Stufe).

## Einstufung — genau zwei Fragen

1. **Rückholbar?** Lässt sich alles, was die Arbeit tut, mit einem Handgriff zurückholen (Zweig verwerfen, Datei zurücksetzen)? Wenn nein: **schwer**. Das ist die Linie der festen Halte (Löschung, Nachricht nach außen, Zugangsdaten).
2. **Reichweite?** Wie viele andere Teile benutzen das Ergebnis später: **keiner oder kaum** (nur dieses Ticket) · **innerhalb der Initiative** · **über Initiativen hinweg** (Skript-Kette, Hooks, Regeln, Plattform-Bauteile). Die Zahl nennt die Abhängigkeitsanalyse (`regel_abhaengigkeitsanalyse_vor_aenderung`).

| Rückholbar | Reichweite | Stufe |
|---|---|---|
| ja | keiner oder kaum | **leicht** |
| ja | innerhalb der Initiative | **mittel** |
| ja | über Initiativen hinweg | **schwer** |
| nein | egal | **schwer** |

Die Größe der Arbeit zählt nicht für die Stufe; für den Hinweis „Aufwand als Hinweis“ zählt die Größen-Klasse des Vorhabens. **Untergrenze schwer:** Eine Änderung an Regeln, Kern, Hooks, Skills oder den Einstellungen des Werkzeugs ist immer schwer (Grund: Sie wirken über Initiativen hinweg, siehe „Reichweite“ oben); das Werkzeug liest sie aus der Liste der Regel-Pfade (`REGEL_PFADE`) und der Zusatzliste `UNTERGRENZE_ZUSATZ` (`opencode.json`), das Set darf nur darüber gehen.

## Aufwand als Hinweis

Zusätzlich zur Stufe nennt `python scripts/pruef_stufe.py vorschlagen … --anlass <wert>` eine Faustregel nach der Größen-Klasse des Vorhabens, damit ein Ziel nicht ohne Alternativen steht und nichts neu gebaut wird, was es schon gibt. Die Stufe bleibt davon unberührt.

| Anlass (`--anlass`, sonst Urteil der Sitzung) | Hinweis |
|---|---|
| `initiative`, `ziel-karte` | Blick nach außen samt Alternativen zum eigenen Weg |
| `neue-faehigkeit` | Blick nach außen samt Fremdlösung (`WFB-FVE-01`) |
| neue Wegfrage im laufenden Vorhaben | Blick nach außen vor Praxistest und Empfehlung |
| `reparatur`, Kleinkram, ohne erkannten Anlass | kein Hinweis |

Der Hinweis ist eine Untergrenze und hat keine Obergrenze: Wer mehr Recherche, mehr Alternativen oder einen weiteren Außenblick für nützlich hält, tut das. **Recherche ist überall erlaubt, sobald sie nützt, auch bei einer kleinen Reparatur;** keine Stufe und kein Anlass begrenzt sie. **Neue Wegfrage mitten im Vorhaben:** Auch dort schaut das Set nach außen (Fall #5191), damit nicht nur der Start Alternativen sieht. Neu ist eine Wegfrage, wenn Hans oder das Set nach einem Weg, Workflow oder einer Werkzeug-Kette zu einem Ziel fragt, für das mehr als ein Weg denkbar ist und das im Vorhaben noch kein Außenblick gedeckt hat; Parameter- oder Form-Wahl innerhalb eines gewählten Wegs und eine Reparatur mit klarem Ziel sind keine. Im Regelfall läuft der Außenblick vor Praxistest und Empfehlung, durch einen Helfer neben der Arbeit; jede Weg-Empfehlung trägt „Von außen geprüft: <Kandidaten mit Quelle>“ oder „nicht geprüft, weil <Grund>“. Wer den Außenblick bei Initiative, Ziel-Karte oder neuer Wegfrage auslässt, sagt, warum; die Abweichung steht als Zeile in der Bilanz (`regel_hinweis_statt_grenze`, „Ausweis der Abweichung“). Bei einer neuen Fähigkeit gilt der Fremdlösungs-Nachweis `WFB-FVE-01` wie bisher verbindlich; der Hinweis ändert ihn nicht. Der Hinweis hält nichts an: kein Halt, kein Tor und kein Prüfer liest ihn. Modelle schätzen Aufwand schlecht; darum nennt der Hinweis Zweck und Anlass und gibt keine Zahl vor. Das Skript leitet den Anlass nur aus einem Titel mit „PLAN:“ ab (`scripts/ticket_sitzung.py`, `_pruef_anlass()`); jeden anderen Anlass setzt die Sitzung selbst.

## Wechsel

- **Vorschlag am Start:** Das Set schlägt die Stufe mit Grund vor (`python scripts/pruef_stufe.py vorschlagen`); die Start-Meldung nennt sie. Hans' Wort zur Stufe gilt sofort; herunter setzt er sie selbst (siehe „Herunter"). Bei Initiative, Ziel-Karte oder neuer Fähigkeit ergänzt das Set `--anlass <wert>` (siehe „Aufwand als Hinweis“); `Auftrag.md` trägt `--anlass initiative`, wenn der Ticket-Titel „PLAN:“ trägt.
- **Hoch:** Das Set darf jederzeit hochstufen (`setzen`), mit Grund-Zeile am Ticket. Berührt die Arbeit unterwegs Nicht-Rückholbares, stuft es hoch.
- **Herunter:** Nur Hans, als Handgriff im eigenen Terminal (`pruef_stufe.py herabsetzen --grund …`). Der Sperr-Eintrag in `scripts/hooks/deny_policy.json` verbietet dem Set diesen Aufruf; es legt Hans die Handgriff-Zeile vor (`halte_tafel.py handgriff --fester-halt urteil`). Wo die Sperre nicht gilt (OpenCode-Rollen mit eigener Bash-Freigabe, dort überstimmt die Freigabe den Deny), setzt das Set nie herab (Regel, nicht Mechanik).
- **Nie von der Stufe abhängig:** die festen Grenzen des Kerns (Klassen der Prüffrage in `regel_hinweis_statt_grenze`, Halte-Liste in `AGENTS.md`). Kein Halt der Halte-Liste liest die Stufe. Es gibt keinen Runden-Deckel; kein Lauf hält an, weil er „zu oft“ lief (Halt (5) nach Gewicht, `regel_plan_gegencheck_dreizehn_regeln` Nr. 9).

## Klassen und Schwelle

Ein Prüfer ordnet jeden Einwand einer Klasse zu, im Plan-Gegencheck wie im Audit. Je Stufe halten nur die Klassen auf, die dort „bindet“ tragen; der Rest steht in der Bilanz (Einwand · Klasse · warum darunter, `regel_welle_bilanz_stopp_inhalt`).

| Klasse | Bedeutung | leicht | mittel | schwer |
|---|---|---|---|---|
| Ziel | würde Kernziel oder Ziel-Karten-Feld ändern | bindet (an Hans, Halt 5) | bindet | bindet |
| Nicht-rückholbar | löst Nicht-Rückholbares aus | bindet, fest | bindet | bindet |
| Pflichtfrage | verletzt Halt-Liste, Wege-Suche oder Fremdlösungs-Nachweis | bindet | bindet | bindet |
| Kern | falsche Aussage, Ziel im Normalbetrieb verfehlt | bindet | bindet | bindet |
| Schaden | falsche Aussage mit benanntem Schaden an Abhängigen | Bilanz | bindet | bindet |
| Rand | falsche Aussage nur im Randfall, Härtung, Zahl | Bilanz | Bilanz | bindet |
| Lücke | fehlende Detailtiefe, Form, neue Forderung, keine falsche Aussage | Bilanz | Bilanz | Bilanz |

Unsicher ordnet der Prüfer höher ein; fehlt die Klasse am Einwand, gilt er als Kern. Der Router stuft keinen Einwand herunter (`regel_plan_gegencheck_dreizehn_regeln` Nr. 10).

## Tore je Stufe

| Tor | leicht | mittel | schwer |
|---|---|---|---|
| Kontra | einmal | einmal | einmal |
| Treue | läuft | läuft | läuft |
| Plan-Gegencheck | ein Prüfer (andere Familie als der Autor), Schwelle leicht | zwei Prüfer aus zwei Familien, Schwelle mittel | zwei Prüfer aus zwei Familien, Schwelle schwer |
| Audit nach Code-Bau | ein Lauf am Bau-Ende, ein Prüfer, Schwelle leicht | zwei Prüfer, Schwelle mittel | zwei Prüfer, Schwelle schwer |
| Bau in Etappen | eine Welle ohne Etappen-Zerlegung | Etappen, wo eine Etappe eigene `notwendigkeit` braucht | Etappen und Wellen-Bauplan bei eigenem Design-Detail |
| Feste Halte, Löschungs-Tor, Zugangsdaten | gelten | gelten | gelten |

Wo eine andere Regel für den Plan-Gegencheck oder das Audit „zwei Prüfer aus zwei Familien“ nennt (Plan-Gegencheck Nr. 2, 6, 7 und 12, Plan-Gegencheck-Ablauf, Bau-Weg, Audit-Tor, Kern), gilt das nur für mittel und schwer; bei leicht läuft dort ein Prüfer, und „beide Prüfer“ heißt dort „alle Prüfer der Stufe“; Nr. 6 (Ausfall: einmal wiederholen, dann Ersatz-Prüfer) gilt sinngemäß für ihn, im Plan-Gegencheck aus anderer Familie als der Autor, im Audit ohne das Bau-Modell. Kontra und Treue sind nicht gemeint: ihre Prüferzahl liest die Stufe nie, sie bleiben bei zwei Familien. „Leicht“ heißt nicht automatisch „ohne Plan-Gegencheck“: wo `regel_plan_gegencheck_dreizehn_regeln` Nr. 1 greift, läuft er in jeder Stufe.

> **Schalter `familien`:** Steht er auf `aus` und fehlt die Vielfalt, gelten in allen Regeln die Forderungen „zwei Familien“, „andere Familie als der Autor“ und „ohne das Bau-Modell“ nicht: Die Plätze füllen sich mit derselben Familie, bevorzugt einem anderen Modell oder einem frischen Lauf. Das gilt auch für Kontra und Treue. Die Prüferzahl ändert sich nicht.

**Herkunft (Entscheidung mit Begründung, 2026-11-19):**
Abgelöst am 2026-12-25 (#5574), Grund: Handgriff nennt den festen Halt, Herabsetzen bleibt Hans vorbehalten (Plan E3 Kleiner Nachzug); alter Wortlaut: „(`halte_tafel.py handgriff`)“.
Hans hat die Ziel-Karte der Initiative SYS-PRUEF-MASS-01 am 2026-11-19 abgenommen (Ticket #2567, Entscheid-Kommentar 6996299853): Maßstab Rückholbarkeit und Reichweite statt Größe, Set stuft vor, unterwegs nur hoch, Stufe bestimmt Prüf-Tore und Einwand-Schwelle ohne Runden-Deckel, „leicht“ heißt nicht automatisch ohne Plan-Gegencheck. Begründung der Tabellen und Probe an vier Ketten: `_archive/vorhaben/BAUPLAN_SYS-PRUEF-MASS-01.md`, Ebene A.

Alter Wortlaut (W6-E3b 2026-11-30): „Bis dahin gelten Prüferzahl und Bindung unverändert (zwei Prüfer aus zwei Familien, im Audit `WIRKUNG: Kern|Rand`).“ (Absatz „Wirksam ab“; überholt: W3 (#2596) ist gelandet, `scripts/gegencheck.py` `pruefer_zahl` liest die Stufe).
Abgelöst am 2026-12-02 (W8), Grund: F6: die `description` sagt „Jedes Ticket trägt eine Prüf-Stufe“, der Regelteil (erster Satz) sagt „Jedes Ticket mit Bau-Arbeit trägt eine Prüf-Stufe“; `description` auf den Regelteil gebracht; alter Wortlaut: „[P1] Jedes Ticket trägt eine Prüf-Stufe (leicht, mittel, schwer) nach zwei Fragen (rückholbar? Reichweite?); sie bestimmt Prüferzahl und welche Einwand-Klassen aufhalten, nie die Runden und nie einen festen Halt.“
