# `_runtime/` — der Wegwerf-Ort

> Diese Beschreibung liegt bewusst **eine Ebene über** dem Ordner, den sie beschreibt:
> `/_runtime/` (am Wurzel-Ordner des Arbeitsbaums) ist vollständig unversioniert,
> eine Datei darin wäre in den anderen Arbeitskopien gar nicht vorhanden.
> Angelegt am 2026-08-06 mit `SYS-REPO-RUNTIME-01/A1`.

## Warum im Ordner eine `.gitignore` liegt

Git versioniert keine leeren Ordner. Ohne diese eine Datei existierte
`_runtime/` nur dort, wo zufällig schon jemand hineingeschrieben hat — und in
allen anderen Arbeitskopien scheiterte der erste Schreibversuch.

**Das ist nicht theoretisch:** Beim ersten Realeinsatz am 2026-08-06 lief ein
Prüfer-Lauf mit `> _runtime/<welle>_audit_r1.log` — genau der Aufruf, den die
Lehre `11bc` vorschreibt — ins Leere. Die Shell meldete
`DirectoryNotFoundException`, der Hintergrund-Task meldete trotzdem **Erfolg**. Ein
Prüfer-Urteil war weg, und der stille Erfolg war genau die Fehlerklasse, gegen die
`11bc` gebaut wurde.

Die Datei ignoriert **alles** (`*`) und nimmt einzig sich selbst aus. Der Grundsatz
„ein ganzer Ordner, keine Ausnahmen" bleibt damit gewahrt: Es gibt keine
Muster-Ausnahme für Inhalte.

## Was hier hineingehört

Alles, was während der Arbeit anfällt und danach niemanden mehr interessiert:

- Prüfer-Protokolle (`*_gegencheck_*.log`, `*_planpruefung*`, `*_codecheck*`)
- Berichts-Anhänge von Subagenten (`<auftrag_slug>_<datum>.md`)
- Rohausgaben von Fremdmodellen, Sandbox-Skripte, Zwischenstände

## Die drei Regeln

**1 · Nichts hier ist Beleg.** Der Ordner wird nicht versioniert. Was hier liegt,
kann jederzeit verschwinden — durch einen Aufräumlauf, einen frischen Checkout oder
schlicht dadurch, dass die Datei in keiner anderen Arbeitskopie existiert. **Wer
sich auf eine Datei aus diesem Ordner beruft, beruft sich auf nichts.**

**2 · Was Beleg sein soll, wird zitiert, nicht verlinkt.** Ein bindendes
Prüfer-Urteil, ein Vertrag, ein Schema, eine Messung, auf die später jemand zeigen
wird: Der tragende Satz gehört **wörtlich** in das Plan-, Konzept- oder
Protokoll-Dokument der Welle. Das Protokoll im Wegwerf-Ort trägt den Lauf, das
Zitat trägt die Entscheidung.

*Das ist die Antwort auf einen echten Zielkonflikt:* Die Lehre `11bc`
(Archiv: `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`) ordnet an, jeden Prüferlauf in eine Datei zu
schreiben, weil am 2026-08-05 zwei Prüfer-Urteile unwiederbringlich verloren
gingen. Dieselben Dateien sind am Folgetag als Wegwerf klassifiziert worden — sie
machen mehr als die Hälfte des Zuwachses aus. Aufgelöst über die **Frist**, nicht
über den Ort: Die Datei darf vergehen, das Zitat bleibt.

**3 · Der Ort für Betriebsdaten ist `_runtime/temp_reports/`** (gitignoriert, also
ebenfalls Wegwerf): PID-Dateien, Logs und Zwischenstände, die laufender Code schreibt
und liest. Verträge oder Schemas, auf die verwiesen wird, gehören nicht hierher,
sondern versioniert nach `docs/belege/`. Alles andere gehört hierher.

## Aufräumen

Es gibt **keine Aufräumpflicht am Session-Ende** mehr. Der Ordner wird gar nicht
erst mitversioniert — das genügt. Eine maschinelle Bereinigung nach Alter und Größe war
als Welle `A5` geplant und ist **gestrichen** (Hans 2026-08-11): Sie löst ein Problem,
das nach der Ortstrennung keinen Vergleichs-Abstand mehr erzeugt. Begründung und die
übrigen bewusst nicht gebauten Teile:
[REFERENZ_Runtime-Artefakte-und-Doc-Fluss](../referenz/REFERENZ_Runtime-Artefakte-und-Doc-Fluss.md) §5.

Die alte Regel — *„Am Session-Ende prüft der Router, welche Reports archiviert und
welche gelöscht werden"* — war seit Monaten wirkungslos, weil sie verlangte, jede
Datei einzeln zu bewerten. Genau deshalb gibt es diesen Ort.
