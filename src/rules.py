"""Převod pravidel ze zadání na jednotlivé směny."""
from datetime import date, timedelta
from itertools import combinations

from config import DNY_SLOVY, ZKRATKY_DNU


def vytvor_smeny(zadani):
    """Seznam všech směn v pořadí, v jakém jdou za sebou."""
    zacatek = date.fromisoformat(zadani["zacatek"])
    smeny = []
    for den in range(zadani["pocet_dni"]):
        datum = zacatek + timedelta(days=den)
        for nazev in zadani["smeny"]:
            smeny.append({"den": den, "datum": datum.isoformat(), "nazev": nazev,
                          "zkratka": ZKRATKY_DNU[datum.weekday()],
                          "slovy": DNY_SLOVY[datum.weekday()], "tyden": den // 7 + 1})
    return smeny


def plati(pravidlo, smena):
    """Týká se pravidlo téhle směny? Co v pravidle není, to neomezuje."""
    kdy = pravidlo.get("kdy", {})
    return (pravidlo.get("smena", smena["nazev"]) == smena["nazev"]
            and ("dny" not in kdy or smena["zkratka"] in kdy["dny"])
            and ("tydny" not in kdy or smena["tyden"] in kdy["tydny"])
            and ("datumy" not in kdy or smena["datum"] in kdy["datumy"])
            and smena["datum"] not in kdy.get("krome", []))


def pravidla_typu(zadani, typ, smena=None):
    return [p for p in zadani["pravidla"]
            if p["typ"] == typ and (smena is None or plati(p, smena))]


def potreba(zadani, smena):
    """Kolik lékařů má na směně být. Při více pravidlech platí poslední."""
    pocet = zadani["smeny"][smena["nazev"]]
    for pravidlo in pravidla_typu(zadani, "obsazeni", smena):
        pocet = pravidlo["pocet"]
    return pocet


def dostupni(zadani, smena):
    """Lékaři, kteří na směnu můžou."""
    nemuzou = {l for p in pravidla_typu(zadani, "nedostupnost", smena) for l in p["lekari"]}
    return [l for l in zadani["lekari"] if l not in nemuzou]


def skupina_vyhovuje(zadani, smena, skupina):
    """Pravidla, která jdou posoudit z jedné směny bez znalosti zbytku rozpisu."""
    for p in pravidla_typu(zadani, "kvalifikace", smena):
        if sum(p["kvalifikace"] in zadani["lekari"][l] for l in skupina) < p["min"]:
            return False
    for p in pravidla_typu(zadani, "nesmi_spolu", smena):
        if len(set(p["lekari"]) & set(skupina)) > 1:
            return False
    for p in pravidla_typu(zadani, "jen_s", smena):
        for lekar in set(p["lekari"]) & set(skupina):
            if not (set(p["s"]) - {lekar}) & set(skupina):
                return False
    return True


def kandidati(zadani, smena):
    """Všechny skupiny lékařů, které můžou směnu obsadit, oblíbené napřed."""
    def nevhodnost(skupina):
        # Preference na jinou směnu, než je tahle, posune lékaře dozadu.
        return sum(l in p["lekari"] and p["smena"] != smena["nazev"]
                   for p in zadani["pravidla"] if p["typ"] == "preference"
                   and plati({"kdy": p.get("kdy", {})}, smena) for l in skupina)

    # combinations vrací každou skupinu jednou, takže nevzniknou stejné rozpisy.
    skupiny = combinations(dostupni(zadani, smena), potreba(zadani, smena))
    return sorted((s for s in skupiny if skupina_vyhovuje(zadani, smena, s)), key=nevhodnost)


def limity(zadani, smeny):
    """Rozepíše pravidla 'pocet' na (lékař, čísla směn, min, max)."""
    seznam = []
    for p in pravidla_typu(zadani, "pocet"):
        obdobi = {}
        for i, smena in enumerate(smeny):
            # Týden se založí, i když v něm pravidlu žádná směna neodpovídá.
            if p["obdobi"] == "tyden":
                if "tydny" in p.get("kdy", {}) and smena["tyden"] not in p["kdy"]["tydny"]:
                    continue
                cisla = obdobi.setdefault(smena["tyden"], [])
            else:
                cisla = obdobi.setdefault("celkem", [])
            if plati(p, smena):
                cisla.append(i)
        for cisla in obdobi.values():
            for lekar in p.get("lekari", zadani["lekari"]):
                seznam.append((lekar, set(cisla), p.get("min", 0), p.get("max", len(smeny))))
    return seznam
