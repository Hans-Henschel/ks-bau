---
name: ks-erklaeren
description: "Auslöser, wenn Hans „erklär …“ fragt: Antwort in Text; hilft ein Bild, nennt das Modell Modus (Nerd, Überblick, Frei) und Bild, fragt vorher nach und zieht oder zeichnet im Regelfall nach Hans' Ja; fragt Hans selbst nach einem Bild, entfällt die Frage. Nicht bei „erklär kurz in einem Satz“ und nicht bei reinen Status-Fragen. Nerd- und Überblick-Bilder kommen aus scripts/code_bild.py, das Modell zeichnet dort im Regelfall keine Linie; ein Frei-Schema sagt im Bild, dass es kein Code-Beleg ist."
---

# ks-erklaeren — Zeiger

Lies `regeln/bei-orientierung-im-projekt-setup-strategie-hintergrund/regel_erklaeren_bild_modi_vertrag_2026-11-15_ticket-1978.md` und folge ihr. Kurz:

0. Abwägen, ob ein Bild die Antwort spürbar leichter macht. Nein: Text, keine Frage. Ja: in einem Satz Modus (Nerd, Überblick, Frei; Wahl nach „Bild-Modi“ der Regel) und Bild nennen und als Text fragen; Zieher oder Zeichnung im Regelfall nach Hans' Ja. Fragt Hans selbst nach einem Bild oder hat er zu diesem Gegenstand abgelehnt: keine Frage.
1. Frage auf einen Gegenstand eingrenzen.
2. Nerd, Überblick: `python scripts/code_bild.py <graph|fokus|diff|lauf|sitzung|marken> …` aufrufen. Frei: kein Zieher-Aufruf, Zeichnung aus der genannten Herkunft.
3. Nerd: den Rahmen `*.widget.html` im Regelfall unverändert an `show_widget` geben; fehlt `show_widget`, den Pfad zur `*.widget.html` nennen. Überblick und Frei: Darstellung und Kennzeichnung nach der Regel („Darstellung“, „Bild-Modi“).
4. In zwei bis fünf Sätzen erklären, mit Fundstellen; Lücken und Handangaben nennen; „Lesung des Modells“ vom Zieher trennen.

Kein Zieher-Ergebnis (Exit ≠ 0): im Regelfall kein Nerd- oder Überblick-Bild, nur Text und der Grund. In diesen Bildern ergänzt das Modell im Regelfall keine Linie und lässt den Nerd-Bildtext im Regelfall unverändert.
