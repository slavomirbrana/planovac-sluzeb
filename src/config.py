"""Načtení zadání z JSON souboru a kontrola, že dává smysl."""
import json
import os
from datetime import date

ZKRATKY_DNU = ["po", "ut", "st", "ct", "pa", "so", "ne"]
DNY_SLOVY = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"]
REZIMY = ["VSE", "LIMIT", "TIMEOUT"]

# Typ pravidla -> (povinné položky, nepovinné položky)
PRAVIDLA = {
    "obsazeni": ({"smena", "pocet"}, {"kdy"}),
    "nedostupnost": ({"lekari"}, {"smena", "kdy"}),
    "kvalifikace": ({"kvalifikace", "min"}, {"smena", "kdy"}),
    "nesmi_spolu": ({"lekari"}, {"smena", "kdy"}),
    "jen_s": ({"lekari", "s"}, {"smena", "kdy"}),
    "jedna_denne": (set(), {"lekari"}),
    "po_sobe": ({"po", "zakaz"}, {"lekari"}),
    "max_dni_v_rade": ({"max"}, {"lekari"}),
    "pocet": ({"obdobi"}, {"lekari", "min", "max", "smena", "kdy"}),
    "preference": ({"lekari", "smena"}, {"kdy"}),
}


class ChybaZadani(Exception):
    """Chyba v konfiguraci, kterou má opravit uživatel."""


def over(podminka, zprava):
    if not podminka:
        raise ChybaZadani(zprava)


def cele_cislo(hodnota, nejmene):
    # True a False jsou v Pythonu taky int, proto se porovnává přímo typ.
    return type(hodnota) is int and hodnota >= nejmene


def seznam_z(hodnota, povolene):
    # list(): hledání seznamu ve slovníku by skončilo výjimkou místo False.
    return isinstance(hodnota, list) and hodnota and all(x in list(povolene) for x in hodnota)


def je_datum(text):
    try:
        # Novější Python bere i jiné tvary, třeba 20270104. Ty by pak nikde neseděly.
        return date.fromisoformat(text).isoformat() == text
    except (TypeError, ValueError):
        return False


def zkontroluj_kdy(kdy, kde):
    over(isinstance(kdy, dict) and set(kdy) <= {"dny", "tydny", "datumy", "krome"},
         f"{kde}: 'kdy' smí obsahovat jen dny, tydny, datumy a krome.")
    over("dny" not in kdy or seznam_z(kdy["dny"], ZKRATKY_DNU),
         f"{kde}: 'dny' musí být seznam ze zkratek {', '.join(ZKRATKY_DNU)}.")
    over("tydny" not in kdy or (isinstance(kdy["tydny"], list)
                                and all(cele_cislo(t, 1) for t in kdy["tydny"])),
         f"{kde}: 'tydny' musí být seznam čísel od 1.")
    for klic in ("datumy", "krome"):
        over(klic not in kdy or (isinstance(kdy[klic], list) and all(map(je_datum, kdy[klic]))),
             f"{kde}: '{klic}' musí být seznam dat ve tvaru RRRR-MM-DD.")


def zkontroluj_pravidlo(pravidlo, cislo, zadani):
    kde = f"Pravidlo č. {cislo}"
    over(isinstance(pravidlo, dict) and pravidlo.get("typ") in list(PRAVIDLA),
         f"{kde}: neznámý typ. Povolené typy: {', '.join(PRAVIDLA)}.")
    povinne, nepovinne = PRAVIDLA[pravidlo["typ"]]
    polozky = set(pravidlo) - {"typ", "popis"}
    kde += f" ({pravidlo['typ']})"
    over(povinne <= polozky, f"{kde}: chybí {', '.join(sorted(povinne - polozky))}.")
    # Překlep v názvu položky by se jinak tiše ignoroval a výsledek by byl špatně.
    navic = polozky - povinne - nepovinne
    over(not navic, f"{kde}: neznámá položka {', '.join(sorted(navic))}.")

    for klic in ("lekari", "s"):
        over(klic not in pravidlo or seznam_z(pravidlo[klic], zadani["lekari"]),
             f"{kde}: '{klic}' musí být seznam lékařů ze zadání.")
    for klic in ("smena", "po", "zakaz"):
        over(klic not in pravidlo or pravidlo[klic] in list(zadani["smeny"]),
             f"{kde}: '{klic}' musí být jedna ze směn {', '.join(zadani['smeny'])}.")
    for klic, nejmene in (("min", 0), ("pocet", 0),
                          ("max", 1 if pravidlo["typ"] == "max_dni_v_rade" else 0)):
        over(klic not in pravidlo or cele_cislo(pravidlo[klic], nejmene),
             f"{kde}: '{klic}' musí být celé číslo, nejméně {nejmene}.")
    if pravidlo["typ"] == "pocet":
        over(pravidlo["obdobi"] in ("tyden", "celkem"), f"{kde}: obdobi je 'tyden' nebo 'celkem'.")
        over("min" in pravidlo or "max" in pravidlo, f"{kde}: chybí min nebo max.")
        over(pravidlo.get("min", 0) <= pravidlo.get("max", float("inf")),
             f"{kde}: min je větší než max.")
    if pravidlo["typ"] == "nesmi_spolu":
        over(len(set(pravidlo["lekari"])) >= 2, f"{kde}: potřebuje aspoň dva různé lékaře.")
    if pravidlo["typ"] == "kvalifikace":
        over(any(pravidlo["kvalifikace"] in k for k in zadani["lekari"].values()),
             f"{kde}: kvalifikaci '{pravidlo['kvalifikace']}' nemá žádný lékař.")
    zkontroluj_kdy(pravidlo.get("kdy", {}), kde)


def zkontroluj_zadani(zadani):
    over(isinstance(zadani, dict), "Zadání musí být JSON objekt { ... }.")
    chybi = {"nazev", "zacatek", "pocet_dni", "smeny", "lekari", "pravidla", "vypocet"} - set(zadani)
    over(not chybi, f"V zadání chybí: {', '.join(sorted(chybi))}.")
    over(je_datum(zadani["zacatek"]), "'zacatek' musí být datum ve tvaru RRRR-MM-DD.")
    over(cele_cislo(zadani["pocet_dni"], 1), "'pocet_dni' musí být celé číslo, nejméně 1.")
    over(isinstance(zadani["smeny"], dict) and zadani["smeny"]
         and all(cele_cislo(p, 0) for p in zadani["smeny"].values()),
         "'smeny' musí být objekt směna: počet lékařů, např. {\"den\": 1, \"noc\": 1}.")
    over(zadani["pocet_dni"] * len(zadani["smeny"]) <= 800,
         "Období je moc dlouhé, program zvládne nejvýš 800 směn.")
    over(isinstance(zadani["lekari"], dict) and zadani["lekari"]
         and all(isinstance(k, list) for k in zadani["lekari"].values()),
         "'lekari' musí být objekt jméno: [kvalifikace].")
    over(isinstance(zadani["pravidla"], list), "'pravidla' musí být seznam.")
    for cislo, pravidlo in enumerate(zadani["pravidla"], 1):
        zkontroluj_pravidlo(pravidlo, cislo, zadani)

    vypocet = zadani["vypocet"]
    over(isinstance(vypocet, dict) and vypocet.get("rezim") in REZIMY,
         f"'rezim' musí být jeden z: {', '.join(REZIMY)}.")
    over(set(vypocet) <= {"rezim", "limit", "timeout", "procesy", "max_ulozit"},
         "'vypocet' smí obsahovat jen rezim, limit, timeout, procesy a max_ulozit.")
    vypocet.setdefault("procesy", os.cpu_count() or 1)
    vypocet.setdefault("max_ulozit", 1000)
    over(cele_cislo(vypocet["procesy"], 1) and vypocet["procesy"] <= 60,
         "'procesy' musí být celé číslo od 1 do 60.")
    over(cele_cislo(vypocet["max_ulozit"], 1), "'max_ulozit' musí být celé číslo, nejméně 1.")
    over(vypocet["rezim"] != "LIMIT" or cele_cislo(vypocet.get("limit"), 1),
         "Režim LIMIT potřebuje 'limit', celé číslo nejméně 1.")
    over(vypocet["rezim"] != "TIMEOUT" or cele_cislo(vypocet.get("timeout"), 1),
         "Režim TIMEOUT potřebuje 'timeout' v celých sekundách, nejméně 1.")
    return zadani


def nacti(cesta):
    """Vrátí zkontrolované zadání, nebo vyhodí ChybaZadani se srozumitelným textem."""
    try:
        with open(cesta, encoding="utf-8-sig") as soubor:
            return zkontroluj_zadani(json.load(soubor))
    except json.JSONDecodeError as chyba:
        raise ChybaZadani(f"Soubor není platný JSON: řádek {chyba.lineno}, "
                          f"sloupec {chyba.colno}.") from chyba
    except (OSError, UnicodeDecodeError) as chyba:
        raise ChybaZadani(f"Soubor nejde přečíst: {chyba}") from chyba


def varovani(zadani):
    """Kombinace, které program dovolí, ale pro lékaře jsou nerozumné."""
    typy = [p["typ"] for p in zadani["pravidla"]]
    zpravy = []
    if "jedna_denne" not in typy:
        zpravy.append("Lékař může mít víc směn v jednom dni (chybí pravidlo jedna_denne).")
    if {"den", "noc"} <= set(zadani["smeny"]) and not any(
            p["typ"] == "po_sobe" and p["po"] == "noc" and p["zakaz"] == "den"
            for p in zadani["pravidla"]):
        zpravy.append("Lékař může jít po noční rovnou na denní (chybí pravidlo po_sobe).")
    return zpravy
