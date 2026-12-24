"""#3236: definierte Audit-Eingaben fuer Tests ANDERER Ticket-Vertraege.

Kein Produktionsschalter. E9-Verbrauchertests benutzen diese Vorgabe nicht.
"""
import re

import pruef_zeilen as pz


def inventar_kommentar(modul, ordner, nr):
    """Fundfreie, abgeschlossene Audit-Antwort mit dem Stand der Testwelt."""
    daten = dict(
        schema=1, ticket=str(nr), lauf="testwelt", basis="a" * 40,
        kopf="b" * 40, bereich=["."],
        baum=modul._audit_baum(ordner, ["."]),
        baum_vertrag=pz.AUDIT_BAUM_VERTRAG, abgeschlossen=True,
        quellen={"code-review": dict(
            status="erfolgreich", bericht="Testwelt/code_review.md", fund_ids=[])})
    return pz.baue_kommentar(
        station="audit", pruef_kennung="testwelt", fingerabdruck="a" * 64,
        plan_paare=[("Testwelt/plan.md", "a" * 64)],
        urteile=[("Testwelt", "GO")], fundstelle="Testwelt/audit.md",
        einwaende=[], antwort=[pz.audit_inventar_text(daten)])


def ticket_vorgabe(modul, patch):
    """Lesegrenze hermetisch; der echte Mengen-/Aktualitaetsabgleich bleibt aktiv.

    V4-Abweichung: Alt-Tests pruefen andere Tore, nicht die Herkunft des
    Audit-Inventars. Ihr Audit ist zum Zeitpunkt des Abgleichs abgeschlossen
    und fundfrei. E9-eigene Tests liefern ihre Inventare selbst.
    """
    echt = modul._audit_funde_maengel

    def abgleich(ordner, nr, uebergabe, kommentare, hinweise=None, funde=None):
        kommentar = inventar_kommentar(modul, ordner, nr)
        # Nur die E9-Eingabe ersetzen, keine Alt-Abschnitte oder Assertions.
        text = re.sub(r"(?ms)^## Prüf-Funde\s*\n.*?(?=^## |\Z)", "", uebergabe or "")
        text += "\n## Prüf-Funde\nkeine Funde\n"
        return echt(ordner, nr, text, [{"body": kommentar}], hinweise=hinweise, funde=funde)

    patch.setattr(modul, "_audit_kommentare_lesen", lambda nr: [])
    patch.setattr(modul, "_audit_funde_maengel", abgleich)
    # V4-Abweichung wie oben: dieser Test hat keinen eigenen Audit-Zeitpunkt.
    # Fester Stand auf BEIDEN Seiten des echten Aktualitaetsvergleichs; keine
    # zusaetzlichen Git-Aufrufe in Welten, deren Prozessprotokoll Pruefziel ist.
    patch.setattr(modul, "_audit_baum", lambda ordner, bereich: "c" * 64)
    # V4-Abweichung wie oben: Regel-Papier braucht echte Git-Lesungen; diese
    # Welten pruefen andere Tore und fuehren dafuer kein Git-Repo.
    patch.setattr(modul, "_audit_regel_papier", lambda ordner, letztes: [])
    # Alte, handgeschriebene Uebergaben bekommen nur das neue Eingabefeld.
    # Pflichtfeld-Konstanten und alle anderen Abschnitte bleiben unveraendert.
    zerlegen = modul._abschnitte_zerlegen

    def mit_fundabschnitt(text):
        teile = zerlegen(text)
        if "Prüf-Funde" not in teile:
            teile["Prüf-Funde"] = ["keine Funde"]
        return teile

    patch.setattr(modul, "_abschnitte_zerlegen", mit_fundabschnitt)


def gegencheck_vorgabe(modul, patch):
    """Wie die vorhandene test_gegencheck-Fixture: E9 ist hier nicht Pruefziel."""
    patch.setattr(modul, "_audit_start", lambda *args: None)
