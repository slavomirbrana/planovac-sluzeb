"""Hledání rozpisů zkoušením směny po směně (backtracking)."""
from rules import kandidati, limity, pravidla_typu, vytvor_smeny


class Hledac:
    """Drží rozdělaný rozpis a umí k němu přidat nebo z něj odebrat směnu."""

    def __init__(self, zadani, zastavit=lambda: False):
        self.zastavit = zastavit  # funkce, která řekne, jestli má hledání skončit
        self.vyrovnane = zadani["vypocet"]["rezim"] == "LIMIT"
        self.smeny = vytvor_smeny(zadani)
        self.kandidati = [kandidati(zadani, s) for s in self.smeny]
        self.rozpis = []  # rozpis[i] = skupina lékařů na směně číslo i
        self.odpracoval = {l: 0 for l in zadani["lekari"]}
        self.kolize = self._kolize(zadani)
        self.max_v_rade = {}
        for p in pravidla_typu(zadani, "max_dni_v_rade"):
            for l in p.get("lekari", zadani["lekari"]):
                self.max_v_rade[l] = min(p["max"], self.max_v_rade.get(l, p["max"]))

        self.limity = limity(zadani, self.smeny)
        self.pocty = [0] * len(self.limity)  # kolik služeb se už počítá do limitu
        # do_limitu[i][lékař] = které limity se zvednou, když slouží směnu i
        self.do_limitu = [{l: [] for l in zadani["lekari"]} for _ in self.smeny]
        # minima = (číslo limitu, minimum, kolik služeb ještě může přibýt po směně i)
        self.minima = []
        for k, (lekar, cisla, minimum, _) in enumerate(self.limity):
            for i in cisla:
                self.do_limitu[i][lekar].append(k)
            if minimum:
                mozne = [i for i in cisla if any(lekar in s for s in self.kandidati[i])]
                zbyva = [sum(j > i for j in mozne) for i in range(len(self.smeny))]
                self.minima.append((k, minimum, zbyva))

    def _kolize(self, zadani):
        """kolize[i][lékař] = dřívější směny, po kterých nesmí sloužit směnu i."""
        kolize = [{l: [] for l in zadani["lekari"]} for _ in self.smeny]
        for i, smena in enumerate(self.smeny):
            for j, driv in enumerate(self.smeny[:i]):
                if driv["den"] == smena["den"]:
                    pravidla = pravidla_typu(zadani, "jedna_denne")
                elif driv["den"] == smena["den"] - 1:
                    pravidla = [p for p in pravidla_typu(zadani, "po_sobe")
                                if p["po"] == driv["nazev"] and p["zakaz"] == smena["nazev"]]
                else:
                    continue
                for p in pravidla:
                    for l in p.get("lekari", zadani["lekari"]):
                        kolize[i][l].append(j)
        return kolize

    def _moc_dni_v_rade(self, i, lekar):
        maximum = self.max_v_rade.get(lekar)
        den = self.smeny[i]["den"]
        if maximum is None or den < maximum:
            return False
        na_den = len(self.smeny) // (self.smeny[-1]["den"] + 1)
        return all(any(lekar in s for s in self.rozpis[d * na_den:(d + 1) * na_den])
                   for d in range(den - maximum, den))

    def pridej(self, skupina):
        """Obsadí další směnu. Když to porušuje pravidla, nic nezmění a vrátí False."""
        i = len(self.rozpis)
        for l in skupina:
            if (any(l in self.rozpis[j] for j in self.kolize[i][l])
                    or any(self.pocty[k] >= self.limity[k][3] for k in self.do_limitu[i][l])
                    or self._moc_dni_v_rade(i, l)):
                return False
        self.rozpis.append(skupina)
        self._zapocti(i, skupina, 1)
        # Když už minimum nejde dohnat, nemá smysl pokračovat.
        if any(self.pocty[k] + zbyva[i] < minimum for k, minimum, zbyva in self.minima):
            self.odeber()
            return False
        return True

    def odeber(self):
        skupina = self.rozpis.pop()
        self._zapocti(len(self.rozpis), skupina, -1)

    def _zapocti(self, i, skupina, zmena):
        for l in skupina:
            self.odpracoval[l] += zmena
            for k in self.do_limitu[i][l]:
                self.pocty[k] += zmena

    def hledej(self, konec, nalezeno):
        """Doplní rozpis až po směnu 'konec' a pro každou možnost zavolá nalezeno(rozpis)."""
        i = len(self.rozpis)
        if i == konec:
            nalezeno(tuple(self.rozpis))
            return
        moznosti = self.kandidati[i]
        if self.vyrovnane:
            # Napřed ti, kdo zatím sloužili nejmíň. Mění se jen pořadí, ne výsledky.
            moznosti = sorted(moznosti, key=lambda s: sum(self.odpracoval[l] for l in s))
        for skupina in moznosti:
            if self.zastavit():
                return
            if self.pridej(skupina):
                self.hledej(konec, nalezeno)
                self.odeber()


def rozdel_praci(zadani, kolik, zastavit=lambda: False):
    """Vrátí aspoň 'kolik' různých začátků rozpisu (když jich tolik existuje).

    Každý rozpis má právě jeden začátek, takže dva pracovníci nikdy
    nepočítají totéž a zároveň se žádný rozpis nevynechá.
    """
    # Při přeplánování jsou už odsloužené směny pevné a hledá se jen zbytek.
    pevne = tuple(zadani.get("pevne", ()))
    if not all(map(Hledac(zadani).pridej, pevne)):
        return []
    zacatky = [pevne]
    for delka in range(len(pevne) + 1, len(vytvor_smeny(zadani)) + 1):
        if len(zacatky) >= kolik:
            break
        dalsi = []
        hledac = Hledac(zadani, zastavit)
        for zacatek in zacatky:
            for skupina in zacatek:
                hledac.pridej(skupina)
            hledac.hledej(delka, dalsi.append)
            for _ in zacatek:
                hledac.odeber()
        zacatky = dalsi
    return zacatky
