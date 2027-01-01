"""Hlavní program: menu v konzoli."""
import glob
import multiprocessing
import os
import sys

from advice import co_uvolnit, existuje_rozpis, problemy_dni, zadani_po_nemoci
from config import REZIMY, ChybaZadani, nacti, varovani, zkontroluj_zadani
from manager import Vypocet
from output import KOREN, historie, tabulka

MENU = """
 1 Start          4 Pokračovat (RESUME)   7 Proč to nejde / co uvolnit
 2 Stav           5 Restart               8 Změnit režim a počet procesů
 3 Pauza          6 Ukázat rozpis         9 Vybrat jiné zadání
 h Historie       s Zastavit výpočet      p Přeplánovat po nemoci
 0 Konec programu"""


class Program:
    def __init__(self):
        self.cesta = None
        self.zmeny = {}  # co uživatel změnil v menu, má přednost před souborem
        self.vypocet = None

    def zadani(self):
        """Načte soubor vždy znovu, takže se projeví i úpravy během výpočtu."""
        zadani = nacti(self.cesta)
        zadani["vypocet"].update(self.zmeny)
        return zkontroluj_zadani(zadani)

    def bezi(self):
        return self.vypocet is not None and self.vypocet.aktivni()

    def start(self):
        if self.bezi():
            print("Výpočet už běží. Použij 5 Restart.")
            return
        zadani = self.zadani()
        for zprava in varovani(zadani):
            print("UPOZORNĚNÍ:", zprava)
        self.spust(zadani)

    def spust(self, zadani):
        self.vypocet = Vypocet(zadani)
        self.vypocet.start()
        print("Výpočet běží. Stav ukáže 2.")

    def zastav(self):
        if self.vypocet:
            self.vypocet.zastav()
            self.vypocet.vlakno.join()  # počká, až se dopíše log

    def restart(self):
        self.zadani()  # s chybným souborem starý výpočet neukončuj
        self.zastav()
        self.start()

    def stav(self):
        print(self.vypocet.stav() if self.vypocet else "Výpočet ještě nezačal.")

    def pauza(self):
        ok = self.vypocet and self.vypocet.pozastav()
        print("Pozastaveno." if ok else "Není co pozastavit.")

    def pokracuj(self):
        ok = self.vypocet and self.vypocet.pokracuj()
        print("Pokračuje se." if ok else "Nic není pozastavené.")

    def ukaz_rozpis(self):
        pocet = len(self.vypocet.rozpisy) if self.vypocet else 0
        if not pocet:
            print("Zatím není žádný rozpis.")
            return
        cislo = cislo_od_uzivatele(f"Číslo rozpisu (1-{pocet}): ", pocet)
        print(tabulka(self.vypocet.zadani, self.vypocet.rozpisy[cislo - 1]))

    def preplanuj(self):
        """Lékař onemocněl: odsloužené dny nechá a dopočítá jen zbytek."""
        if self.bezi() or not self.vypocet or not self.vypocet.rozpisy:
            print("Nejdřív najdi rozpis (1) a počkej, až výpočet skončí.")
            return
        zadani, rozpisy = self.vypocet.zadani, self.vypocet.rozpisy
        rozpis = rozpisy[cislo_od_uzivatele(f"Který rozpis platí (1-{len(rozpisy)}): ",
                                            len(rozpisy)) - 1]
        lekar = input(f"Kdo onemocněl ({', '.join(zadani['lekari'])}): ").strip()
        if lekar not in zadani["lekari"]:
            raise ChybaZadani(f"Lékař '{lekar}' v zadání není.")
        dni = zadani["pocet_dni"]
        den = cislo_od_uzivatele(f"Od kolikátého dne chybí (1-{dni}): ", dni)
        self.spust(zadani_po_nemoci(zadani, rozpis, lekar, den))
        print("Nový rozpis ukáže 6.")

    def porad(self):
        if self.bezi():
            print("Nejdřív nech výpočet doběhnout nebo ho zastav (s).")
            return
        zadani = self.zadani()
        # Výsledek posledního výpočtu platí, jen když se od té doby zadání nezměnilo.
        nalezeno = self.vypocet and self.vypocet.nalezeno and self.vypocet.zadani == zadani
        existuje = True if nalezeno else existuje_rozpis(zadani, 2)
        if existuje:
            print("Rozpis existuje, není co uvolňovat.")
            return
        if existuje is None:
            print("Za 2 sekundy se nepodařilo zjistit, jestli rozpis existuje.")
            print("Nejdřív nech doběhnout celý výpočet (1). Rady níž ber jen jako možnosti.")
        for problem in problemy_dni(zadani):
            print("PROBLÉM:", problem)
        print("Zkouším postupně vynechat každé pravidlo...")
        pomuze, nevim = co_uvolnit(zadani)
        print("Rozpis určitě existuje, když se vynechá jedno z pravidel:" if pomuze
              else "Vynechání jednoho pravidla prokazatelně nepomůže u žádného.")
        for popis in pomuze:
            print("  -", popis)
        if nevim:
            print("U těchto se to nestihlo zjistit:", ", ".join(nevim))

    def zmen_rezim(self):
        rezim = input(f"Režim ({', '.join(REZIMY)}): ").strip().upper()
        zmeny = {"rezim": rezim}
        if rezim == "LIMIT":
            zmeny["limit"] = cislo_od_uzivatele("Kolik rozpisů: ")
        elif rezim == "TIMEOUT":
            zmeny["timeout"] = cislo_od_uzivatele("Kolik sekund: ")
        zmeny["procesy"] = cislo_od_uzivatele("Počet procesů: ", 60)
        stare, self.zmeny = self.zmeny, zmeny
        try:
            self.zadani()
        except ChybaZadani:
            self.zmeny = stare
            raise
        print("Uloženo. Platí od dalšího startu nebo restartu.")

    def vyber_zadani(self):
        soubory = sorted(glob.glob(os.path.join(KOREN, "config", "*.json")))
        if not soubory:
            raise ChybaZadani("Ve složce config není žádný soubor .json.")
        for cislo, soubor in enumerate(soubory, 1):
            print(f" {cislo} {os.path.basename(soubor)}")
        self.cesta = soubory[cislo_od_uzivatele("Číslo zadání: ", len(soubory)) - 1]
        self.zmeny = {}
        zadani = self.zadani()
        print(f"Vybráno: {zadani['nazev']}, {zadani['pocet_dni']} dní, {zadani['vypocet']}")
        if self.bezi():
            print("Běžící výpočet pokračuje se starým zadáním. Nové spustí 5 Restart.")

    def historie(self):
        print("\n".join(historie()) or "Zatím nic.")


def cislo_od_uzivatele(vyzva, nejvic=None):
    text = input(vyzva).strip()
    if not text.isdecimal() or int(text) < 1 or (nejvic and int(text) > nejvic):
        raise ChybaZadani("Čekám celé číslo od 1" + (f" do {nejvic}." if nejvic else "."))
    return int(text)


def main():
    for proud in (sys.stdout, sys.stderr):
        proud.reconfigure(encoding="utf-8", errors="replace")
    program = Program()
    akce = {"1": program.start, "2": program.stav, "3": program.pauza, "4": program.pokracuj,
            "5": program.restart, "6": program.ukaz_rozpis, "7": program.porad,
            "8": program.zmen_rezim, "9": program.vyber_zadani,
            "h": program.historie, "s": program.zastav, "p": program.preplanuj}
    print("PLÁNOVAČ SLUŽEB LÉKAŘŮ\nVyber zadání:")
    try:
        volba = "9"
        while volba != "0":
            try:
                if volba != "9" and volba in akce and program.cesta is None:
                    print("Nejdřív vyber zadání (9).")
                elif volba in akce:
                    akce[volba]()
                elif volba:
                    print("Neznámá volba.")
            except (ChybaZadani, OSError) as chyba:
                print("CHYBA:", chyba)
            print(MENU)
            volba = input("> ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print("\nUkončuji.")
    finally:
        program.zastav()


if __name__ == "__main__":
    # Na Windows si každý proces tenhle soubor načte znovu, proto ta podmínka.
    multiprocessing.freeze_support()
    main()
