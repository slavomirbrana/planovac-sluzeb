"""Testy načítání zadání a převodu pravidel."""
import copy
import glob
import os
import sys
import unittest

KOREN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOREN, "src"))

from config import ChybaZadani, nacti, varovani, zkontroluj_zadani  # noqa: E402
from rules import kandidati, limity, vytvor_smeny  # noqa: E402


def ukazka(nazev):
    return nacti(os.path.join(KOREN, "config", nazev + ".json"))


class TestZadani(unittest.TestCase):
    def test_vsechny_ukazky_jdou_nacist(self):
        for cesta in glob.glob(os.path.join(KOREN, "config", "*.json")):
            nacti(cesta)

    def test_chyby_v_zadani(self):
        spatne = [
            lambda z: z.pop("lekari"),
            lambda z: z.update(pocet_dni=0),
            lambda z: z.update(zacatek="4. 1. 2027"),
            lambda z: z["vypocet"].update(rezim="NECO"),
            lambda z: z["vypocet"].update(rezim="LIMIT"),
            lambda z: z["vypocet"].update(procesy=0),
            lambda z: z["pravidla"].append({"typ": "neznamy"}),
            lambda z: z["pravidla"].append({"typ": "nedostupnost", "lekari": ["Nikdo"]}),
            lambda z: z["pravidla"].append({"typ": "jedna_denne", "lekar": ["Adam"]}),
            lambda z: z["pravidla"].append({"typ": ["jedna_denne"]}),
            lambda z: z["pravidla"].append({"typ": "nedostupnost", "lekari": [["Adam"]]}),
            lambda z: z["pravidla"].append(
                {"typ": "nedostupnost", "lekari": ["Adam"], "smena": ["den"]}),
            lambda z: z.update(zacatek="20270104"),
            lambda z: z.update(pocet_dni=5000),
            lambda z: z["pravidla"].append({"typ": "pocet", "obdobi": "tyden", "min": 3, "max": 1}),
            lambda z: z["pravidla"].append(
                {"typ": "nedostupnost", "lekari": ["Adam"], "kdy": {"dny": ["pondeli"]}}),
        ]
        for pokaz in spatne:
            zadani = copy.deepcopy(ukazka("VO1"))
            pokaz(zadani)
            with self.assertRaises(ChybaZadani):
                zkontroluj_zadani(zadani)

    def test_varovani_na_denni_po_nocni(self):
        self.assertEqual(len(varovani(ukazka("VO1"))), 1)
        self.assertEqual(varovani(ukazka("VT2")), [])


class TestPravidla(unittest.TestCase):
    def test_vu3_pondelni_nocni(self):
        zadani = ukazka("VU3")
        nocni = kandidati(zadani, vytvor_smeny(zadani)[1])
        self.assertNotIn(("Barbora", "Cyril"), nocni)
        self.assertNotIn(("Barbora", "David"), nocni)
        self.assertNotIn(("David", "Eva"), nocni)
        self.assertIn(("Adam", "David"), nocni)
        self.assertFalse(any("Hana" in s for s in nocni))

    def test_o4v_vyjimka_posledni_pondeli(self):
        zadani = ukazka("O4V")
        smeny = vytvor_smeny(zadani)
        muze = [any("Barbora" in s for s in kandidati(zadani, smeny[den * 2]))
                for den in (0, 7, 14, 21)]
        self.assertEqual(muze, [False, False, False, True])

    def test_hana_ma_limit_na_kazdy_tyden(self):
        zadani = ukazka("O4V")
        hana = [l for l in limity(zadani, vytvor_smeny(zadani)) if l[0] == "Hana"]
        self.assertEqual([len(l[1]) for l in hana], [7, 7, 7, 7])


if __name__ == "__main__":
    unittest.main()
