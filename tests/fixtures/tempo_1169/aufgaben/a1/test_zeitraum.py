import unittest
from datetime import date

from daten.zeitraum import (erster_des_monats, ist_wochenende,
                            tage_im_bereich, wochentage_im_bereich)


class ZeitraumTest(unittest.TestCase):
    def test_ein_tag(self):
        self.assertEqual(tage_im_bereich(date(2026, 3, 5), date(2026, 3, 5)), 1)

    def test_eine_woche(self):
        self.assertEqual(tage_im_bereich(date(2026, 3, 2), date(2026, 3, 8)), 7)

    def test_ueber_monatsgrenze(self):
        self.assertEqual(tage_im_bereich(date(2026, 1, 30), date(2026, 2, 2)), 4)

    def test_umgekehrter_bereich(self):
        self.assertEqual(tage_im_bereich(date(2026, 3, 5), date(2026, 3, 1)), 0)

    def test_wochentage(self):
        self.assertEqual(wochentage_im_bereich(date(2026, 3, 2), date(2026, 3, 8)), 5)

    def test_wochenende(self):
        self.assertTrue(ist_wochenende(date(2026, 3, 7)))
        self.assertFalse(ist_wochenende(date(2026, 3, 6)))

    def test_erster_des_monats(self):
        self.assertEqual(erster_des_monats(date(2026, 3, 17)), date(2026, 3, 1))


if __name__ == "__main__":
    unittest.main()
