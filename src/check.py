"""Nezávislá kontrola hotového rozpisu. Schválně nepoužívá nic ze solver.py."""
from rules import plati, potreba, skupina_vyhovuje, vytvor_smeny


def chyby_rozpisu(zadani, rozpis):
    """Vrátí seznam porušených pravidel. Prázdný seznam = rozpis je v pořádku."""
    smeny = vytvor_smeny(zadani)
    chyby = []
    if len(rozpis) != len(smeny):
        return ["Rozpis nemá správný počet směn."]
    for smena, skupina in zip(smeny, rozpis):
        if len(set(skupina)) != potreba(zadani, smena) or len(set(skupina)) != len(skupina):
            chyby.append(f"{smena['datum']} {smena['nazev']}: špatný počet lékařů")
        if not skupina_vyhovuje(zadani, smena, skupina):
            chyby.append(f"{smena['datum']} {smena['nazev']}: nevyhovující složení")
    for p in zadani["pravidla"]:
        for l in p.get("lekari", zadani["lekari"]):
            sluzby = [s for s, skupina in zip(smeny, rozpis) if l in skupina]
            if porusuje(p, sluzby, smeny):
                chyby.append(f"{l}: {p.get('popis', p['typ'])}")
    return chyby


def porusuje(p, sluzby, smeny):
    """Porušuje lékař se seznamem svých služeb pravidlo p?"""
    dny = {s["den"] for s in sluzby}
    if p["typ"] == "nedostupnost":
        return any(plati(p, s) for s in sluzby)
    if p["typ"] == "jedna_denne":
        return len(dny) < len(sluzby)
    if p["typ"] == "po_sobe":
        return any(a["nazev"] == p["po"] and b["nazev"] == p["zakaz"] and b["den"] - a["den"] == 1
                   for a in sluzby for b in sluzby)
    if p["typ"] == "max_dni_v_rade":
        return any(all(d + n in dny for n in range(p["max"] + 1)) for d in dny)
    if p["typ"] == "pocet":
        tydny = {s["tyden"] for s in smeny}
        if p["obdobi"] == "tyden":
            tydny &= set(p.get("kdy", {}).get("tydny", tydny))
            pocty = [sum(plati(p, s) for s in sluzby if s["tyden"] == t) for t in tydny]
        else:
            pocty = [sum(plati(p, s) for s in sluzby)]
        return any(not p.get("min", 0) <= n <= p.get("max", len(smeny)) for n in pocty)
    return False
