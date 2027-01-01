"""Kód, který běží v samostatných procesech."""
import multiprocessing
import os
import signal
import time
import traceback

from solver import Hledac

KROKU_MEZI_KONTROLAMI = 500  # dotaz na Event je pomalý, proto ne v každém kroku
SEKUND_MEZI_ZPRAVAMI = 0.5


class Pracovnik:
    def __init__(self, cislo, zadani, zpravy, bezi, stop, pocitadlo):
        self.cislo = cislo
        self.zpravy = zpravy
        self.bezi = bezi            # Event: nastavený = počítá se, shozený = pauza
        self.stop = stop            # Event: nastavený = všichni mají skončit
        self.pocitadlo = pocitadlo  # společný počet nalezených, jen pro režim LIMIT
        self.limit = zadani["vypocet"]["limit"] if zadani["vypocet"]["rezim"] == "LIMIT" else None
        self.smi_poslat = self.limit or zadani["vypocet"]["max_ulozit"]
        self.konec = False
        self.kroky = self.nalezl = 0  # od poslední zprávy
        self.rozpisy = []
        self.posledni_zprava = time.monotonic()
        self.hledac = Hledac(zadani, self.zastavit)

    def posli(self, typ, data=None):
        self.zpravy.put((self.cislo, typ, data))

    def posli_vysledky(self):
        """Pošle, co přibylo od minula. Po dávkách, aby fronta nebrzdila výpočet."""
        self.posli("vysledky", (self.kroky, self.nalezl, self.rozpisy))
        self.kroky = self.nalezl = 0
        self.rozpisy = []
        self.posledni_zprava = time.monotonic()

    def zastavit(self):
        """Volá ji Hledac v každém kroku. True znamená přestat hledat."""
        self.kroky += 1
        if self.kroky % KROKU_MEZI_KONTROLAMI == 0:
            self.zkontroluj_pokyny()
        return self.konec

    def zkontroluj_pokyny(self):
        if not self.bezi.is_set():
            self.posli_vysledky()
            self.posli("pauza")
            while not self.bezi.wait(0.5) and hlavni_zije():
                pass
            self.posli("pokracuje")
        if time.monotonic() - self.posledni_zprava > SEKUND_MEZI_ZPRAVAMI:
            self.posli_vysledky()
            if not hlavni_zije():
                self.konec = True  # někdo zabil hlavní program, není pro koho počítat
        if self.stop.is_set():
            self.konec = True

    def nalezeno(self, rozpis):
        if self.limit:
            # Zámek: kontrola a zvýšení musí proběhnout naráz, jinak by dva
            # procesy mohly uložit poslední rozpis oba a bylo by jich N + 1.
            with self.pocitadlo.get_lock():
                if self.pocitadlo.value >= self.limit:
                    self.konec = True
                    return
                self.pocitadlo.value += 1
                if self.pocitadlo.value == self.limit:
                    self.stop.set()
        self.nalezl += 1
        if self.smi_poslat > 0:
            self.smi_poslat -= 1
            self.rozpisy.append(rozpis)

    def zpracuj(self, cislo_ukolu, zacatek):
        """Prohledá všechny rozpisy, které začínají daným začátkem."""
        self.posli("ukol", cislo_ukolu)
        for skupina in zacatek:
            self.hledac.pridej(skupina)
        self.hledac.hledej(len(self.hledac.smeny), self.nalezeno)
        for _ in zacatek:
            self.hledac.odeber()
        self.zkontroluj_pokyny()
        if not self.konec:
            self.posli_vysledky()
            self.posli("hotovo", cislo_ukolu)


def hlavni_zije():
    return multiprocessing.parent_process().is_alive()


def pracuj(cislo, zadani, ukoly, zpravy, bezi, stop, pocitadlo):
    """Začátek procesu: bere úkoly z fronty, dokud nějaké jsou."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C řeší jen hlavní program
    try:
        pracovnik = Pracovnik(cislo, zadani, zpravy, bezi, stop, pocitadlo)
        pracovnik.posli("start", os.getpid())
        # Na konci fronty čeká pro každý proces jedno None.
        for cislo_ukolu, zacatek in iter(ukoly.get, None):
            pracovnik.zpracuj(cislo_ukolu, zacatek)
            if pracovnik.konec:
                break
        pracovnik.posli_vysledky()
        pracovnik.posli("konec")
    except Exception:
        zpravy.put((cislo, "chyba", traceback.format_exc()))
