"""Ukládání výsledků a záznam průběhu. Každý výpočet má vlastní složku."""
import csv
import json
import os
import threading
from datetime import datetime

from rules import vytvor_smeny

KOREN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLOZKA_VYSLEDKU = os.path.join(KOREN, "vysledky")


class Vystup:
    def __init__(self, zadani, slozka=SLOZKA_VYSLEDKU):
        # Číslo procesu v názvu: dva spuštěné programy si nepřepíšou výsledky.
        cas = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")
        self.slozka = os.path.join(slozka, f"{cas}_{os.getpid()}")
        os.makedirs(self.slozka)
        self.zamek = threading.Lock()  # do logu píše menu i sledovací vlákno
        self.smeny = vytvor_smeny(zadani)
        self.nazvy = list(zadani["smeny"])
        self.ulozeno = 0
        with open(os.path.join(self.slozka, "zadani.json"), "w", encoding="utf-8") as soubor:
            json.dump(zadani, soubor, ensure_ascii=False, indent=2)
        self.soubor_logu = open(os.path.join(self.slozka, "prubeh.log"), "a", encoding="utf-8")
        # utf-8-sig a středník kvůli českému Excelu
        self.soubor_csv = open(os.path.join(self.slozka, "rozpisy.csv"), "w",
                               encoding="utf-8-sig", newline="")
        self.csv = csv.writer(self.soubor_csv, delimiter=";")
        self.csv.writerow(["Rozpis", "Datum", "Den"] + self.nazvy)

    def log(self, kdo, zprava):
        with self.zamek:
            if self.soubor_logu.closed:
                return
            self.soubor_logu.write(f"{datetime.now().isoformat(sep=' ')} | {kdo} | {zprava}\n")
            # Hned na disk, aby záznam přežil i výpadek počítače.
            self.soubor_logu.flush()
            os.fsync(self.soubor_logu.fileno())

    def uloz(self, rozpisy):
        for rozpis in rozpisy:
            self.ulozeno += 1
            self.csv.writerows([self.ulozeno] + r for r in radky(rozpis, self.smeny, self.nazvy))
        self.soubor_csv.flush()

    def zavri(self):
        with self.zamek:
            self.soubor_logu.close()
            self.soubor_csv.close()


def radky(rozpis, smeny, nazvy):
    """Převede rozpis na řádky po dnech: datum, den, lékaři na jednotlivých směnách."""
    na_den = len(nazvy)
    return [[smeny[i]["datum"], smeny[i]["slovy"]] +
            [", ".join(skupina) for skupina in rozpis[i:i + na_den]]
            for i in range(0, len(smeny), na_den)]


def tabulka(zadani, rozpis):
    """Rozpis jako text do konzole a pod ním počty služeb."""
    nazvy = list(zadani["smeny"])
    obsah = [["Datum", "Den"] + nazvy] + radky(rozpis, vytvor_smeny(zadani), nazvy)
    sirky = [max(map(len, sloupec)) for sloupec in zip(*obsah)]
    text = [" | ".join(b.ljust(s) for b, s in zip(radek, sirky)) for radek in obsah]
    pocty = (f"{l} {sum(l in s for s in rozpis)}" for l in zadani["lekari"])
    return "\n".join(text + ["Počet služeb: " + ", ".join(pocty)])


def historie(slozka=SLOZKA_VYSLEDKU, kolik=10):
    """Poslední výpočty a jak skončily. Poznají se tak i ty přerušené pádem."""
    if not os.path.isdir(slozka):
        return []
    vypis = []
    for nazev in sorted(os.listdir(slozka))[-kolik:]:
        try:
            with open(os.path.join(slozka, nazev, "prubeh.log"), encoding="utf-8",
                      errors="replace") as soubor:
                posledni = soubor.read().splitlines()[-1]
        except (OSError, IndexError):
            posledni = "(prázdný log)"
        if "| KONEC:" not in posledni:
            posledni = "NEDOKONČENO (pád, nebo ještě běží). Poslední záznam: " + posledni
        vypis.append(f"{nazev}\n    {posledni}")
    return vypis
