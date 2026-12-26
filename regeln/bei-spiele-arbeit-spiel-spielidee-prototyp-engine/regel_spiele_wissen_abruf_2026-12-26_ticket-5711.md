---
name: Spiele-Wissen abrufen — Basis-Abgleich vor dem Plan
description: "[P1] Vor dem Plan eines Spiels die Spiele-Wissens-Sammlung per lesendem Helfer gegen das Vorhaben lesen und das Ergebnis als Zeile am Ticket nachweisen; Einträge sind Angebot."
metadata:
  type: regel
lagen:
  - Bei Spiele-Arbeit (Spiel, Spielidee, Prototyp, Engine)
bindung: P1
maschinell geprüft: ""
---
# Spiele-Wissen abrufen

**Auslöser.** Start oder Planung eines Spiels, einer Spielidee, eines Prototyps oder einer Engine-Frage für ein Spiel. Pflicht ist der Abgleich, nicht das Übernehmen.

**Eingang: das Vorhaben.** Der Spiel-Plan, falls einer da ist, sonst Ziel und Rahmen aus `Auftrag.md` bzw. dem Ticket-Text. Der Abgleich läuft vor dem Plan; legt ein späterer Plan wesentlich mehr fest, darf er wiederholt werden (Angebot).

**Sammlung.** `docs/referenz/REFERENZ_Spiele-Wissen*.md` im Repo `Hans-Henschel/kalter-stern`, Einstieg https://github.com/Hans-Henschel/kalter-stern/blob/main/docs/referenz/REFERENZ_Spiele-Wissen.md

**Ablauf.**
1. Kopie holen (der Helfer darf nur lesen), Git Bash im Ticket-Ordner. Endet der Block nicht mit ‚Dateien geholt‘, wird der Ordner nicht verwendet.

```bash
(
  set -euo pipefail
  d=_runtime/spiele-wissen
  n=$d.neu
  r=repos/Hans-Henschel/kalter-stern/contents/docs/referenz
  trap '[ $? -eq 0 ] || echo "ABBRUCH: Ordner $d nicht verwenden" >&2' EXIT
  mkdir -p "$d" "$n"
  rm -f "$n"/REFERENZ_Spiele-Wissen*
  liste=$(gh api "$r" --jq '.[].name | select(startswith("REFERENZ_Spiele-Wissen"))')
  [ -n "$liste" ] || { echo "keine Sammlungs-Datei gelistet" >&2; exit 1; }
  for f in $liste; do
    gh api "$r/$f" -H "Accept: application/vnd.github.raw" > "$n/$f"
    [ -s "$n/$f" ] || { echo "$f ist leer" >&2; exit 1; }
  done
  rm -f "$d"/REFERENZ_Spiele-Wissen*
  mv "$n"/REFERENZ_Spiele-Wissen* "$d"/
  echo "$(echo "$liste" | wc -l) Dateien geholt"
)
```

2. Vorhaben immer als `_runtime/spiele-wissen/vorhaben.md` ablegen: Kopie des Plans, sonst Ziel und Rahmen. Der Helfer liest nur im Arbeitsordner. Auftrag unten in eine Datei schreiben, Pfade absolut.
3. Lauf mit kleinem Modell: `python scripts/cli_adapter.py run --cli claude --model <Modell> --prompt-file <Auftrag> --claude-werkzeuge Read,Grep,Glob --helfer-lauf --lauf-rolle spaeher`. Als `<Modell>` `claude-haiku-5-5` (gemessen 7/8 und 7/8). `gpt-6-luna` hier nicht verwenden, bis neu gemessen (mit der Fassung „Weitere höchstens 20“ nur 2/8). Er ist getrennt vom Kontra-Lauf; `kontra.py` und `gegencheck.py` bleiben unberührt.
4. Das Ergebnis ist eine Hinweisliste, kein Filter: In den Messungen kamen falsche und unpassende Treffer vor. Der Plan-Autor prüft die ausführlichen Treffer einzeln gegen sein Vorhaben und übernimmt, verwirft (mit Grund) oder ergänzt sichtbar. „Weitere“ ist eine Nachschlage-Liste zum Überfliegen, keine Prüfpflicht Stück für Stück.
5. Ticket-Kommentar, eine Zeile: `Spiele-Wissen-Abruf: <JJJJ-MM-TT> · übernommen: <Kennungen|keine> · ergänzt: <Kennungen|keine> · verworfen: <Kennung mit Grund|keine> · Showcase zuerst: <Vorschlag|keiner, weil …>`. Ohne diese Zeile gilt „nicht abgerufen“.

**Auftrag an den Helfer.**

```text
# Basis-Abgleich Spiele-Wissen (nur lesen)
Lies das Vorhaben <Vorhaben> (vollständig; ein Spiel-Plan oder nur Ziel und Rahmen) und die Wissens-Sammlung im Ordner <Sammlung>.
Einstiegsseite: REFERENZ_Spiele-Wissen.md (Themenkarte); Themen-Dateien: REFERENZ_Spiele-Wissen_T*.md.
Lies die Einstiegsseite (Themenkarte). Lies die Themen-Dateien NICHT ganz (zusammen rund 750 kB). Gehe so vor:
1. Hole aus JEDER der 22 Themen-Dateien die Eintrags-Liste mit Grep: Muster ^(kennung|was): , output_mode content, -n true, head_limit 0, ein Aufruf je Datei.
2. Wähle aus den Listen die Einträge, die das Vorhaben betreffen könnten.
3. Lies nur diese Einträge nach (Read mit offset ab der Zeile der Kennung, limit 16), bevor du sie ausführlich nennst.
Lies sonst keine Dateien außer dem Vorhaben und der Sammlung. Ändere nichts.

Frage: Wo übersieht das Vorhaben etwas aus der Sammlung oder widerspricht ihm, mit Folge für das Vorhaben? Welche Spielprobe oder welcher Praxistest kommt vor dem großen Bau zuerst?

Regeln für das Ergebnis:
- HÖCHSTENS zehn ausführliche Zeilen, nach Folge für das Vorhaben geordnet (größte Folge zuerst). Zehn ist eine Obergrenze, kein Ziel.
- Ausführlich nur Einträge, die das Vorhaben übersieht oder denen es widerspricht.
- Keine "passt nicht"-Zeilen und keine Liste der übrigen Einträge.
- "Sammlung gelesen, nichts passt" ist ein GUTES Ergebnis; fülle nichts auf, um Treffer zu haben.
- Beachte den Stand des Vorhabens: Für erledigte Wellen schlägst du keine Spielprobe vor.
- Zitiere zu jedem Treffer die Stelle im Vorhaben, die er betrifft; fehlt sie, schreibe „im Vorhaben fehlt“ und nenne, woran im Vorhaben du erkennst, dass der Eintrag gilt.
- Nenne ausschließlich Kennungen der Form SW-Txx-nn, die wörtlich in gelesenen Dateien stehen. Keine Regel-Kennungen, keine Regel-Hinweise.
- Vor dem Schreiben ordnest du JEDEN Eintrag jeder Liste genau einem Fach zu: ausführliche Zeile, "Weitere", "Schon im Vorhaben berücksichtigt" oder trifft nicht zu (nicht aufführen). "Weitere" hat keine Obergrenze: Jeder Eintrag, der zutreffen könnte und keine ausführliche Zeile hat, steht dort.
- Kein Vorspann: Die Antwort beginnt mit dem ersten Treffer.

Ergebnis (Deutsch, höchstens 15 Zeilen):
- je Treffer eine Zeile: Eintrag-Kennung · Bezug (Stelle im Vorhaben) · Hinweis
- danach eine Zeile "Weitere, die zutreffen könnten: <Kennungen|keine>"
- danach eine Zeile "Schon im Vorhaben berücksichtigt: <Kennungen|keine>"
- dazu eine Zeile "Showcase zuerst: …" oder "keiner, weil …"
- letzte Zeile: "Gelesen: <Dateinamen>"
Kein Spiel-Entwurf. Einträge sind Angebot.
```

**Messstand (2026-12-26, `_runtime/w2/praxistest/BERICHT_5.md`):** Sammlung mit 1.055 Einträgen, `claude-haiku-5-5`, je Fall ein Lauf: breiter Plan 7/8, Ticket-Text ohne Plan 7/8, keine erfundene Kennung, „Weitere“ 54 bis 205 Kennungen. Grenzen: Einzelläufe, Solllisten per Stichwort-Suche gebaut, Richtigkeit der Hinweise nicht belegt. Neu messen, wenn die Sammlung sich wieder verdoppelt oder ein Abgleich Kennungen erfindet.

Höchstens zehn ausführliche Zeilen: Wert 10 · Quelle: erster Praxistest (ohne Grenze 24 bis 43 von 44) und Nachmessung · Folge: weitere Treffer stehen nur als Kennung unter „Weitere“.
