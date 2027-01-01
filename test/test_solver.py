"""Testy hledání v jednom procesu."""
import multiprocessing
import unittest
from functools import partial
from itertools import combinations, product

from test_config import ukazka

from advice import co_uvolnit, problemy_dni, zadani_po_nemoci
from check import chyby_rozpisu
from rules import potreba, vytvor_smeny
from solver import Hledac, rozdel_praci


def najdi_vse(zadani):
    nalezene = []
    hledac = Hledac(zadani)
    hledac.hledej(len(hledac.smeny), nalezene.append)
    return nalezene


def hruba_sila(zadani):
    """Zkusí úplně všechna obsazení bez ohledu na pravidla a nechá jen správná."""
    vsechna = product(*(combinations(zadani["lekari"], potreba(zadani, s))
                        for s in vytvor_smeny(zadani)))
    with multiprocessing.Pool() as pool:  # jen kvůli rychlosti testu
        vysledky = pool.imap(partial(spravny, zadani), vsechna, chunksize=2000)
        return [r for r in vysledky if r]


def spravny(zadani, rozpis):
    return None if chyby_rozpisu(zadani, rozpis) else rozpis


class TestHledani(unittest.TestCase):
    def test_vo1_ma_presne_4_rozpisy(self):
        rozpisy = najdi_vse(ukazka("VO1"))
        self.assertEqual(len(rozpisy), 4)
        self.assertEqual(len(set(rozpisy)), 4)

    def test_stejne_jako_hruba_sila(self):
        pravidla_navic = [
            {"typ": "max_dni_v_rade", "max": 1},
            {"typ": "pocet", "obdobi": "celkem", "min": 1, "max": 2, "smena": "noc"},
            {"typ": "nesmi_spolu", "lekari": ["Adam", "Barbora"]},
        ]
        for nazev, dni, navic in (("VT2", 3, []), ("VT2", 4, []), ("VU3", 2, []),
                                  ("R5X", 2, []), ("R5X", 2, pravidla_navic[:1]),
                                  ("VT2", 4, pravidla_navic[1:2]),
                                  ("R5X", 2, pravidla_navic[2:])):
            zadani = ukazka(nazev)
            zadani["pocet_dni"] = dni
            zadani["pravidla"] += navic
            with self.subTest(nazev=nazev, dni=dni, navic=navic):
                rozpisy = najdi_vse(zadani)
                self.assertEqual(len(rozpisy), len(set(rozpisy)))
                self.assertEqual(set(rozpisy), set(hruba_sila(zadani)))

    def test_rozdeleni_prace_nic_neztrati_ani_nezdvoji(self):
        zadani = ukazka("VT2")
        zadani["pocet_dni"] = 4
        zacatky = rozdel_praci(zadani, 30)
        self.assertGreaterEqual(len(zacatky), 30)
        slozene = []
        for zacatek in zacatky:
            hledac = Hledac(zadani)
            for skupina in zacatek:
                hledac.pridej(skupina)
            hledac.hledej(len(hledac.smeny), slozene.append)
        self.assertEqual(sorted(slozene), sorted(najdi_vse(zadani)))


class TestPreplanovani(unittest.TestCase):
    def test_vo1_s_pevnym_pondelim_ma_2_rozpisy(self):
        zadani = ukazka("VO1")
        zadani["pevne"] = [("Adam",), ("Barbora",)]
        zacatky = rozdel_praci(zadani, 100)
        self.assertEqual(len(zacatky), 2)
        self.assertTrue(all(z[:2] == (("Adam",), ("Barbora",)) for z in zacatky))

    def test_odslouzene_zustane_a_nemocny_chybi(self):
        puvodni = ukazka("VT2")
        nalezene = []
        hledac = Hledac(puvodni, lambda: bool(nalezene))
        hledac.hledej(len(hledac.smeny), nalezene.append)
        rozpis = nalezene[0]
        nove = zadani_po_nemoci(puvodni, rozpis, "Adam", 4)
        nove_rozpisy = rozdel_praci(nove, 10 ** 6)
        self.assertTrue(nove_rozpisy)
        for novy in nove_rozpisy:
            self.assertEqual(chyby_rozpisu(nove, novy), [])
            self.assertEqual(novy[:6], rozpis[:6])
            self.assertFalse(any("Adam" in s for s in novy[6:]))

    def test_nesplnitelne_minimum(self):
        # David má mít aspoň 2 služby, ale zatím má 0 a je nemocný.
        zadani = ukazka("VT2")
        rozpis = [("Adam",), ("Barbora",)] * 7
        rozpis[0:2] = [("Barbora",), ("Cyril",)]
        self.assertEqual(rozdel_praci(zadani_po_nemoci(zadani, rozpis, "David", 2), 10), [])


class TestRada(unittest.TestCase):
    def test_r5x_ukaze_na_patek(self):
        problemy = problemy_dni(ukazka("R5X"))
        self.assertEqual(len(problemy), 1)
        self.assertIn("pátek 2027-01-08", problemy[0])

    def test_r5x_pomuze_zrusit_konferenci(self):
        pomuze, nevim = co_uvolnit(ukazka("R5X"))
        self.assertIn("Páteční konference", pomuze)
        self.assertNotIn("David má v pátek dovolenou", pomuze)
        self.assertEqual(nevim, [])

    def test_resitelne_zadani_nema_problem(self):
        for nazev in ("VO1", "VT2", "VU3", "O4V"):
            self.assertEqual(problemy_dni(ukazka(nazev)), [])


if __name__ == "__main__":
    unittest.main()
