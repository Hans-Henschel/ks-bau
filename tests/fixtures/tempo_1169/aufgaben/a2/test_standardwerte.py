import tempfile
import unittest
from pathlib import Path

from konfig.laden import laden
from konfig.standard import STANDARD


class StandardwerteTest(unittest.TestCase):
    def test_fehlende_datei_liefert_alle_standardwerte(self):
        ordner = tempfile.mkdtemp()
        konfig = laden(Path(ordner) / "gibt_es_nicht.json")
        self.assertEqual(konfig, STANDARD)

    def test_standard_bleibt_unveraendert(self):
        ordner = tempfile.mkdtemp()
        konfig = laden(Path(ordner) / "gibt_es_nicht.json")
        konfig["port"] = 1
        self.assertEqual(STANDARD["port"], 8080)


if __name__ == "__main__":
    unittest.main()
