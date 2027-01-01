"""Testy výpočtu ve více procesech. Běží opravdové procesy, proto jsou pomalejší."""
import multiprocessing
import tempfile
import time
import unittest

from test_config import ukazka
from test_solver import najdi_vse

from check import chyby_rozpisu
from manager import Vypocet
from output import historie


class TestVypocet(unittest.TestCase):
    def setUp(self):
        self.docasna = tempfile.TemporaryDirectory()
        self.addCleanup(self.docasna.cleanup)

    def spust(self, nazev, dni=None, **nastaveni):
        zadani = ukazka(nazev)
        zadani["pocet_dni"] = dni or zadani["pocet_dni"]
        zadani["vypocet"] = {"rezim": "VSE", "procesy": 3, "max_ulozit": 100000, **nastaveni}
        vypocet = Vypocet(zadani, oznam=lambda text: None, slozka=self.docasna.name)
        self.addCleanup(self.ukonci, vypocet)
        vypocet.start()
        return vypocet

    def ukonci(self, vypocet):
        vypocet.zastav()
        vypocet.vlakno.join(15)
        self.assertFalse(vypocet.vlakno.is_alive())
        self.assertFalse(vypocet.chyba)
        self.assertEqual(multiprocessing.active_children(), [])

    def cekej(self, podminka, sekund=20):
        konec = time.monotonic() + sekund
        while not podminka():
            self.assertLess(time.monotonic(), konec, "čekání trvalo moc dlouho")
            time.sleep(0.05)

    def test_vice_procesu_najde_totez_co_jeden(self):
        for nazev, dni in (("VO1", 2), ("VO1", 1), ("VT2", 4)):
            vypocet = self.spust(nazev, dni)
            vypocet.vlakno.join(30)
            self.assertIsNone(vypocet.duvod)
            self.assertEqual(vypocet.hotovych, vypocet.ukolu)
            self.assertEqual(vypocet.nalezeno, len(vypocet.rozpisy))
            self.assertEqual(sorted(vypocet.rozpisy), sorted(najdi_vse(vypocet.zadani)))

    def test_limit_vrati_presne_n_ruznych(self):
        vypocet = self.spust("VU3", rezim="LIMIT", limit=10)
        vypocet.vlakno.join(30)
        self.assertEqual(vypocet.nalezeno, 10)
        self.assertEqual(len(set(vypocet.rozpisy)), 10)
        for rozpis in vypocet.rozpisy:
            self.assertEqual(chyby_rozpisu(vypocet.zadani, rozpis), [])

    def test_limit_vetsi_nez_pocet_reseni(self):
        vypocet = self.spust("VO1", rezim="LIMIT", limit=10)
        vypocet.vlakno.join(30)
        self.assertEqual(vypocet.nalezeno, 4)
        self.assertIn("úplný", vypocet.zaver())

    def test_o4v_najde_spravny_rozpis(self):
        vypocet = self.spust("O4V", rezim="LIMIT", limit=1)
        vypocet.vlakno.join(30)
        self.assertEqual(len(vypocet.rozpisy), 1)
        self.assertEqual(chyby_rozpisu(vypocet.zadani, vypocet.rozpisy[0]), [])

    def test_r5x_neexistuje(self):
        vypocet = self.spust("R5X")
        vypocet.vlakno.join(10)
        self.assertEqual(vypocet.nalezeno, 0)
        self.assertIn("neexistuje", vypocet.zaver())

    def test_timeout(self):
        vypocet = self.spust("VU3", rezim="TIMEOUT", timeout=2, max_ulozit=5)
        vypocet.vlakno.join(15)
        self.assertFalse(vypocet.aktivni())
        self.assertLess(vypocet.cas(), 5)
        self.assertEqual(vypocet.duvod, "vypršel časový limit")
        self.assertEqual(len(vypocet.rozpisy), 5)

    def test_pauza_pokracovani_a_konec(self):
        vypocet = self.spust("VU3", max_ulozit=5)
        self.cekej(lambda: vypocet.nalezeno > 0)
        self.assertTrue(vypocet.pozastav())
        self.assertFalse(vypocet.pozastav())
        self.cekej(lambda: all(p["stav"] == "pauza" for p in vypocet.pracovnici))
        pri_pauze = vypocet.kroky
        time.sleep(1)
        self.assertEqual(vypocet.kroky, pri_pauze)
        self.assertTrue(vypocet.pokracuj())
        self.cekej(lambda: vypocet.kroky > pri_pauze)
        vypocet.pozastav()
        zacatek = time.monotonic()
        vypocet.zastav()
        vypocet.vlakno.join(15)
        self.assertLess(time.monotonic() - zacatek, 5)
        self.assertEqual(multiprocessing.active_children(), [])

    def test_pad_pracovnika_se_prizna(self):
        vypocet = self.spust("VU3", max_ulozit=5)
        self.cekej(lambda: vypocet.nalezeno > 0)
        vypocet.procesy[0].terminate()
        vypocet.vlakno.join(15)
        self.assertTrue(vypocet.chyba)
        self.assertIn("CHYBOU", vypocet.zaver())
        vypocet.chyba = False  # tady byla chyba schválně

    def test_dva_vypocty_najednou(self):
        prvni, druhy = self.spust("VO1"), self.spust("VO1")
        self.assertNotEqual(prvni.vystup.slozka, druhy.vystup.slozka)
        for vypocet in (prvni, druhy):
            vypocet.vlakno.join(30)
            self.assertEqual(vypocet.nalezeno, 4)
        self.assertEqual(sum("KONEC" in radek for radek in historie(self.docasna.name)), 2)


if __name__ == "__main__":
    unittest.main()
