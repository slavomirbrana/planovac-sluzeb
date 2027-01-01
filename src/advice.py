"""Něco navíc: vysvětlí, proč rozpis neexistuje a co by pomohlo změnit."""
import time
from itertools import product

from rules import dostupni, kandidati, potreba, pravidla_typu, vytvor_smeny
from solver import Hledac


def problemy_dni(zadani):
    """Najde dny, které nejdou obsadit ani samostatně. Je to hned, nemusí se nic hledat."""
    smeny = vytvor_smeny(zadani)
    problemy = []
    for den in range(zadani["pocet_dni"]):
        dnesni = [s for s in smeny if s["den"] == den]
        kde = f"{dnesni[0]['slovy']} {dnesni[0]['datum']}"
        moznosti = [kandidati(zadani, s) for s in dnesni]
        prazdne = [s for s, m in zip(dnesni, moznosti) if not m]
        for s in prazdne:
            lide = dostupni(zadani, s)
            duvod = "" if len(lide) < potreba(zadani, s) else \
                " Lidí je dost, ale nevyhovuje kvalifikace nebo kdo smí s kým."
            problemy.append(f"{kde}, {s['nazev']}: potřeba {potreba(zadani, s)}, můžou "
                            f"{len(lide)} ({', '.join(lide) or 'nikdo'}).{duvod}")
        if prazdne:
            continue
        jednou = {l for p in pravidla_typu(zadani, "jedna_denne")
                  for l in p.get("lekari", zadani["lekari"])}
        lide = {l for s in dnesni for l in dostupni(zadani, s)}
        celkem = sum(potreba(zadani, s) for s in dnesni)
        malo_lidi = lide <= jednou and len(lide) < celkem  # jasné i bez zkoušení
        if malo_lidi or not any(nikdo_dvakrat(s, jednou) for s in product(*moznosti)):
            problemy.append(f"{kde}: za celý den je potřeba {celkem}"
                            f" lékařů, můžou {len(lide)} ({', '.join(sorted(lide))})"
                            " a nejde je rozdělit tak, aby nikdo nesloužil dvakrát.")
    return problemy


def zadani_po_nemoci(zadani, rozpis, lekar, den):
    """Nové zadání: směny před dnem 'den' zůstanou, lékař od toho dne chybí."""
    smeny = vytvor_smeny(zadani)
    pevne = [skupina for smena, skupina in zip(smeny, rozpis) if smena["den"] < den - 1]
    datumy = sorted({s["datum"] for s in smeny if s["den"] >= den - 1})
    nemoc = {"typ": "nedostupnost", "lekari": [lekar], "kdy": {"datumy": datumy},
             "popis": f"{lekar} je od {datumy[0]} nemocný"}
    return dict(zadani, pevne=pevne, pravidla=zadani["pravidla"] + [nemoc],
                vypocet=dict(zadani["vypocet"], rezim="LIMIT", limit=1))


def nikdo_dvakrat(skupiny, jednou):
    slouzi = [l for skupina in skupiny for l in skupina if l in jednou]
    return len(slouzi) == len(set(slouzi))


def existuje_rozpis(zadani, sekund):
    """True / False, nebo None, když to za daný čas nestihne zjistit."""
    if problemy_dni(zadani):
        return False
    nalezene = []
    konec = time.monotonic() + sekund
    hledac = Hledac(zadani, lambda: bool(nalezene) or time.monotonic() > konec)
    hledac.hledej(len(hledac.smeny), nalezene.append)
    if nalezene:
        return True
    return None if time.monotonic() > konec else False


def co_uvolnit(zadani, sekund=2):
    """Zkusí postupně vynechat každé pravidlo a vrátí ta, bez kterých rozpis existuje."""
    pomuze, nevim = [], []
    for i, p in enumerate(zadani["pravidla"]):
        if p["typ"] == "preference":
            continue  # preference nejsou závazné, nemůžou nic zablokovat
        bez = dict(zadani, pravidla=zadani["pravidla"][:i] + zadani["pravidla"][i + 1:])
        vysledek = existuje_rozpis(bez, sekund)
        if vysledek is not False:
            (pomuze if vysledek else nevim).append(p.get("popis", p["typ"]))
    return pomuze, nevim
