import json
import tempfile
import unittest
from pathlib import Path

from konfig.laden import laden


class LadenTest(unittest.TestCase):
    def _datei(self, inhalt):
        ordner = tempfile.mkdtemp()
        pfad = Path(ordner) / "konfig.json"
        pfad.write_text(json.dumps(inhalt), encoding="utf-8")
        return pfad

    def test_nutzerwert_gewinnt(self):
        konfig = laden(self._datei({"port": 9000, "log_stufe": "debug"}))
        self.assertEqual(konfig["port"], 9000)
        self.assertEqual(konfig["log_stufe"], "debug")

    def test_fehlender_schluessel_nimmt_standard(self):
        konfig = laden(self._datei({"port": 9000, "log_stufe": "debug"}))
        self.assertEqual(konfig["host"], "127.0.0.1")
        self.assertEqual(konfig["max_verbindungen"], 20)

    def test_unzulaessige_stufe(self):
        with self.assertRaises(ValueError):
            laden(self._datei({"port": 9000, "log_stufe": "laut"}))


if __name__ == "__main__":
    unittest.main()
