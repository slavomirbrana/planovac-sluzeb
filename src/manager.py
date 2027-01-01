"""Řízení jednoho výpočtu: procesy, pauza, zastavení a sbírání výsledků."""
import multiprocessing
import queue
import threading
import time
import traceback

from advice import problemy_dni
from check import chyby_rozpisu
from output import Vystup
from solver import rozdel_praci
from worker import pracuj

UKOLU_NA_PROCES = 20  # víc malých úkolů, aby se práce rozdělila rovnoměrně
CEKANI_NA_UKONCENI = 3  # sekund, potom se proces ukončí natvrdo


class Vypocet:
    """Jeden běh výpočtu. Pro restart se vytvoří nový objekt s novými frontami."""

    def __init__(self, zadani, oznam=print, **vystup):
        self.zadani = zadani
        self.nastaveni = zadani["vypocet"]
        self.oznam = oznam
        self.vystup = Vystup(zadani, **vystup)
        self.stop = multiprocessing.Event()
        self.bezi = multiprocessing.Event()
        self.bezi.set()
        self.ukoly = multiprocessing.Queue()
        self.zpravy = multiprocessing.Queue()
        self.pocitadlo = multiprocessing.Value("q", 0)  # má v sobě i zámek
        self.procesy = []
        self.pracovnici = []
        self.rozpisy = []
        self.problemy = []
        self.nalezeno = self.kroky = self.hotovych = self.ukolu = self.vadnych = 0
        self.duvod = None  # proč se výpočet zastavil dřív, None = prohledal všechno
        self.chyba = False
        self.zacatek = time.monotonic()
        self.konec = self.pauza_od = None
        self.v_pauze = 0
        # Menu čeká na klávesnici, proto výsledky sbírá samostatné vlákno.
        self.vlakno = threading.Thread(target=self._rid, daemon=True)

    # ---- ovládání z menu ----

    def start(self):
        self.vystup.log("hlavní", f"START: {self.zadani['nazev']}, {self.nastaveni}")
        self.vlakno.start()

    def pozastav(self):
        if not self.aktivni() or self.pauza_od:
            return False
        self.pauza_od = time.monotonic()
        self.bezi.clear()
        self.vystup.log("hlavní", "pauza")
        return True

    def pokracuj(self):
        if not self.aktivni() or not self.pauza_od:
            return False
        self.v_pauze += time.monotonic() - self.pauza_od
        self.pauza_od = None
        self.bezi.set()
        self.vystup.log("hlavní", "pokračování")
        return True

    def zastav(self, duvod="zastaveno uživatelem"):
        if self.aktivni() and not self.stop.is_set():
            self.duvod = duvod
            self.stop.set()
        self.bezi.set()  # probudí pozastavené procesy, aby si všimly konce

    def aktivni(self):
        return self.konec is None

    def cas(self):
        """Čistý čas výpočtu v sekundách, pauzy se nepočítají."""
        ted = self.konec or self.pauza_od or time.monotonic()
        return ted - self.zacatek - self.v_pauze

    # ---- běží ve sledovacím vlákně ----

    def _ma_skoncit(self):
        if self.nastaveni["rezim"] == "TIMEOUT" and self.cas() >= self.nastaveni["timeout"]:
            self.zastav("vypršel časový limit")
        return self.stop.is_set()

    def _rid(self):
        try:
            self.problemy = problemy_dni(self.zadani)
            if not self.problemy:
                self._spust_procesy()
                self._sbirej()
        except Exception:
            self.chyba = True
            self.vystup.log("hlavní", "CHYBA " + traceback.format_exc())
        finally:
            self._uklid()

    def _spust_procesy(self):
        pocet = self.nastaveni["procesy"]
        zacatky = rozdel_praci(self.zadani, pocet * UKOLU_NA_PROCES, self._ma_skoncit)
        if self.stop.is_set():
            return
        self.ukolu = len(zacatky)
        self.vystup.log("hlavní", f"práce rozdělena na {self.ukolu} úkolů")
        for ukol in list(enumerate(zacatky, 1)) + [None] * pocet:
            self.ukoly.put(ukol)
        self.pracovnici = [{"stav": "startuje", "ukol": "-", "kroky": 0, "nalezl": 0}
                           for _ in range(pocet)]
        for cislo in range(pocet):
            proces = multiprocessing.Process(target=pracuj, daemon=True, args=(
                cislo, self.zadani, self.ukoly, self.zpravy, self.bezi, self.stop, self.pocitadlo))
            proces.start()
            self.procesy.append(proces)

    def _sbirej(self):
        zive = set(range(len(self.procesy)))
        nejpozdeji = None
        while zive:
            try:
                cislo, typ, data = self.zpravy.get(timeout=0.1)
                self._zprava(cislo, typ, data)
                if typ in ("konec", "chyba"):
                    zive.discard(cislo)
            except queue.Empty:
                for cislo in list(zive):
                    if self.procesy[cislo].exitcode not in (None, 0):
                        zive.discard(cislo)
                        self._zprava(cislo, "chyba", "proces nečekaně skončil")
            if self._ma_skoncit():
                nejpozdeji = nejpozdeji or time.monotonic() + CEKANI_NA_UKONCENI
                if time.monotonic() > nejpozdeji:
                    break

    def _zprava(self, cislo, typ, data):
        pracovnik = self.pracovnici[cislo]
        if typ == "vysledky":
            kroky, nalezl, rozpisy = data
            pracovnik["kroky"] += kroky
            pracovnik["nalezl"] += nalezl
            self.kroky += kroky
            self.nalezeno += nalezl
            self._uloz(rozpisy)
            return
        if typ == "start":
            pracovnik.update(stav="počítá", pid=data)
        elif typ == "ukol":
            pracovnik.update(stav="počítá", ukol=data)
        elif typ == "hotovo":
            self.hotovych += 1
        elif typ == "pauza":
            pracovnik["stav"] = "pauza"
        elif typ == "pokracuje":
            pracovnik["stav"] = "počítá"
        elif typ == "konec":
            pracovnik["stav"] = "skončil"
        elif typ == "chyba":
            # Jeho úkol zůstal nedodělaný, počet by nebyl úplný. Radši skončit.
            pracovnik["stav"] = "CHYBA"
            self.chyba = True
            self.zastav("chyba pracovníka")
        self.vystup.log(f"pracovník {cislo + 1}", typ if data is None else f"{typ} {data}")

    def _uloz(self, rozpisy):
        strop = self.nastaveni.get("limit", 0) if self.nastaveni["rezim"] == "LIMIT" \
            else self.nastaveni["max_ulozit"]
        nove = rozpisy[:strop - len(self.rozpisy)]
        for rozpis in nove:
            chyby = chyby_rozpisu(self.zadani, rozpis)
            if chyby:
                self.vadnych += 1
                self.vystup.log("kontrola", f"CHYBNÝ ROZPIS {rozpis}: {chyby}")
        self.rozpisy += nove
        self.vystup.uloz(nove)

    def _uklid(self):
        self.stop.set()
        self.bezi.set()
        for proces in self.procesy:
            proces.join(1)
            if proces.is_alive():
                proces.terminate()
                proces.join()
        # Nevybrané úkoly už nikdo nechce, program na ně při konci nemá čekat.
        self.ukoly.cancel_join_thread()
        self.konec = self.pauza_od or time.monotonic()
        self.pauza_od = None
        self.vystup.log("hlavní", "KONEC: " + self.zaver())
        self.vystup.zavri()
        self.oznam("\n>>> " + self.zaver())

    # ---- texty pro uživatele ----

    def zaver(self):
        if self.chyba:
            text = "Výpočet skončil CHYBOU, počet není úplný. Podrobnosti jsou v prubeh.log."
        elif self.problemy:
            text = "Rozpis neexistuje. " + " ".join(self.problemy)
        elif self.duvod and not (self.ukolu and self.hotovych == self.ukolu):
            text = f"Výpočet skončil dřív ({self.duvod}), rozpisů může být víc."
        elif self.nastaveni["rezim"] == "LIMIT" and self.nalezeno >= self.nastaveni["limit"]:
            text = "Nalezen požadovaný počet rozpisů."
        elif self.nalezeno:
            text = "Prohledány všechny možnosti, počet je úplný."
        else:
            text = "Prohledány všechny možnosti, žádný přípustný rozpis neexistuje."
        text += (f" Nalezeno: {self.nalezeno}, uloženo: {len(self.rozpisy)},"
                 f" čas: {self.cas():.1f} s.")
        if self.vadnych:
            text += f" POZOR: {self.vadnych} rozpisů neprošlo kontrolou!"
        return text

    def stav(self):
        if not self.aktivni():
            return self.zaver() + f"\nSložka: {self.vystup.slozka}"
        nadpis = "POZASTAVENO" if self.pauza_od else "POČÍTÁ SE"
        radky = [f"{nadpis} | {self.zadani['nazev']} | režim {self.nastaveni['rezim']}",
                 f"Čas: {self.cas():.1f} s | nalezeno: {self.nalezeno} | "
                 f"hotové úkoly: {self.hotovych}/{self.ukolu} | vyzkoušeno kroků: {self.kroky}"]
        for cislo, p in enumerate(self.pracovnici, 1):
            radky.append(f"  Pracovník {cislo:2} (PID {p.get('pid', '?')}): {p['stav']}, "
                         f"úkol {p['ukol']}, kroků {p['kroky']}, nalezl {p['nalezl']}")
        return "\n".join(radky)
