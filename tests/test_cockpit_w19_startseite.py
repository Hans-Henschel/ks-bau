"""#6597: Handgriffe auf der Startseite wie auf der Detailseite."""
import cockpit_quellen as cq
import test_cockpit_bereich1 as bereich1
from test_cockpit_bereich1 import b1_daten, browser_laden, kachel, text

b1 = bereich1.b1
b1_instanz = bereich1.b1_instanz
b1_browser = bereich1.b1_browser
pytestmark = bereich1.pytestmark


def test_w19_kachel_zeigt_kurzzeile_wie_detailseite(b1):
    # Bestand S3 prüft Rohtext/title, nicht Kurzfassung und Frischemarken.
    d = b1_daten()
    rows = d['halte']['handgriffe']
    for row, kurz, aktuell in zip((rows[0], rows[1], rows[2], rows[5]), ['Kurz gültig', 'Kurz alt', '', None],
                                   [True, False, True, None]):
        row.update(kurz_text=kurz, kurz_aktuell=aktuell)
    cq.halte_auswahl(d['halte'])
    p = b1(d)
    for tr in kachel(p, 'hg_tab').select('tbody tr'):
        cells = tr.select('td')
        nr = int(text(cells[0]).split()[0][1:])
        row = next(r for r in rows if r['nr'] == nr)
        kurz = row['kurz_text']
        gueltig = bool(kurz) and row['kurz_aktuell'] is True
        assert text(cells[1].select_one('.b1-zelle')) == (kurz if gueltig else row['text'].strip())
        assert cells[1]['title'] == row['text']
        marken = cells[1].select('.dl-marke')
        assert [text(m) for m in marken] == ([] if gueltig else ['Kurzfassung veraltet' if kurz else 'Rohtext'])
        assert all(m.parent is cells[1] for m in marken)
    # Auch ein fehlender oder null-Frischestand macht eine Kurzfassung veraltet.
    for stand in (None, 'fehlt'):
        rows[0]['kurz_aktuell'] = stand
        if stand == 'fehlt':
            del rows[0]['kurz_aktuell']
        cq.halte_auswahl(d['halte'])
        p = b1(d)
        zelle = next(tr.select('td')[1] for tr in kachel(p, 'hg_tab').select('tbody tr')
                     if text(tr.select('td')[0]).startswith('#1 '))
        assert text(zelle.select_one('.b1-zelle')) == rows[0]['text'].strip()
        assert text(zelle.select_one('.dl-marke')) == 'Kurzfassung veraltet'


def test_w19_kurzzeile_und_marke_ganz_sichtbar(b1, b1_browser):
    # Bestand S3 misst nur begrenzte Rohzellen, keine langen gültigen Kurzzeilen.
    d = b1_daten()
    rows = d['halte']['handgriffe']
    rows[0].update(kurz_text='W' * 120, kurz_aktuell=True)
    rows[1].update(text='Ein sehr langer Rohtext. ' * 40, kurz_text='Alt', kurz_aktuell=False)
    cq.halte_auswahl(d['halte'])
    p = b1(d)
    page = b1_browser
    browser_laden(page, p)
    table = page.locator('#p-hg_tab tbody tr')
    kurz = table.filter(has_text='#1').locator('td').nth(1).locator('.b1-zelle')
    assert kurz.inner_text() == rows[0]['kurz_text'].strip()
    assert kurz.evaluate('n => n.scrollHeight <= n.clientHeight + 1')
    assert kurz.bounding_box()['height'] > 36
    marke = table.filter(has_text='#2').locator('td').nth(1).locator('.dl-marke')
    assert marke.inner_text() == 'Kurzfassung veraltet' and marke.is_visible()
    assert marke.evaluate('n => {const a=n.getBoundingClientRect(), b=n.parentElement.getBoundingClientRect(); return a.top>=b.top && a.bottom<=b.bottom && a.left>=b.left && a.right<=b.right;}')
    assert page.locator('#g1 .b1-zelle:not(.b1-voll-kurz)').evaluate_all('ns => ns.every(n => n.getBoundingClientRect().height <= 36.01)')
