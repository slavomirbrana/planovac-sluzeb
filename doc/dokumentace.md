# Plánovač služeb lékařů – dokumentace

| | |
|---|---|
| Autor | Slavomír Brana |
| Třída | C4b |
| Kontakt | brana@spsejecna.cz |
| Škola | SPŠE Ječná |
| Datum | 1. 1. 2027 |
| Typ práce | Školní projekt |


## 1. Požadavky

Uživatel potřebuje z vět typu „Adam nemůže v pondělí“ dostat přípustný rozpis, nebo zjistit, že neexistuje.

| Požadavek | Kde je splněný |
|---|---|
| Různé nemocnice, lékaři, kvalifikace a pravidla | JSON soubory, `config.py`, `rules.py` |
| Režimy bez omezení, limit N, timeout X | `VSE`, `LIMIT`, `TIMEOUT` |
| Skutečně paralelní výpočet | samostatné procesy, `manager.py`, `worker.py` |
| Výpočet začne až na pokyn a jde ovládat | menu v `main.py` |
| Stav, pauza, pokračování, restart, konec | volby 2, 3, 4, 5, 0 |
| Záznam činnosti i po pádu počítače | `prubeh.log`, volba h |
| Něco navíc | přeplánování po nemoci lékaře (volba p), vysvětlení neřešitelného zadání (volba 7) |

## 2. Architektura

| Soubor | Účel |
|---|---|
| `main.py` | menu a vstup od uživatele |
| `config.py` | načtení JSON a kontrola chyb |
| `rules.py` | převod pravidel na jednotlivé směny |
| `solver.py` | samotné hledání a rozdělení práce |
| `worker.py` | kód jednoho procesu |
| `manager.py` | řídí procesy a sbírá výsledky |
| `output.py` | CSV, log, tabulka, historie |
| `check.py` | nezávislá kontrola hotového rozpisu |
| `advice.py` | proč rozpis neexistuje |

```mermaid
classDiagram
    Program --> Vypocet : vytvoří pro každý start
    Vypocet --> Vystup : ukládá
    Vypocet --> Pracovnik : spouští procesy
    Pracovnik --> Hledac : hledá pomocí
    class Program { start() restart() pauza() porad() }
    class Vypocet { start() pozastav() pokracuj() zastav() stav() }
    class Pracovnik { zastavit() nalezeno() zpracuj() }
    class Hledac { pridej() odeber() hledej() }
    class Vystup { log() uloz() zavri() }
```

Použitý je vzor **Producent a konzument**: hlavní program dává úkoly do fronty a pracovníci si je berou.

### Jak se hledá

Směny jdou za sebou podle času. Pro každou směnu se dopředu připraví skupiny lékařů, které na ni můžou (dostupnost, kvalifikace, kdo s kým). `Hledac` zkouší skupiny jednu po druhé, při porušení pravidla se vrátí o krok zpátky (backtracking). Když už nejde dohnat požadované minimum služeb, větev se rovnou opustí.

V režimu `LIMIT` se napřed zkouší lékaři, kteří zatím sloužili nejmíň, aby byl rozpis spravedlivější. Na to, které rozpisy jsou přípustné, to nemá vliv.

### Jak se dělí práce

Hlavní program vytvoří krátké začátky rozpisů, například všechna obsazení prvního dne. Každý začátek je jeden úkol. Každý rozpis má jen jeden začátek, takže se nic nepočítá dvakrát a nic se nevynechá. Úkolů je zhruba 20krát víc než procesů. Kdo skončí dřív, vezme si další.

### Přeplánování po nemoci

Volba `p` se zeptá, který rozpis platí, kdo onemocněl a od kolikátého dne. Směny před tímto dnem zůstanou, jak jsou. Ke kopii zadání se přidá pravidlo, že lékař od daného dne do konce období nemůže, a hledání pokračuje od rozdělaného rozpisu. Najde se jeden nový rozpis, který splňuje všechna pravidla za celé období.

Soubor se zadáním se nemění. Volby 1 a 5 proto znovu počítají původní zadání bez nemoci.

### Komunikace a synchronizace

| Prostředek | K čemu |
|---|---|
| `Queue` ukoly | úkoly pro pracovníky, na konci `None` pro každého z nich |
| `Queue` zpravy | výsledky a stav zpátky do hlavního programu, po dávkách |
| `Event` bezi | shozený znamená pauzu |
| `Event` stop | nastavený znamená konec |
| `Value` se zámkem | počítadlo pro `LIMIT`, aby jich nebylo víc než N |
| `Lock` ve `Vystup` | do logu píše menu i sledovací vlákno |

Procesy jsou použité místo vláken proto, že v běžném Pythonu počítá kvůli GIL vždy jen jedno vlákno. Hlavní program má jedno vlákno navíc. To sbírá výsledky, zatímco menu čeká na klávesnici.

## 3. Průběh výpočtu

```mermaid
sequenceDiagram
    actor U as Uživatel
    participant M as Menu
    participant V as Sledovací vlákno
    participant P as Pracovníci
    U->>M: 1 Start
    M->>V: start
    V->>V: kontrola jednotlivých dnů
    V->>P: úkoly do fronty
    loop dokud jsou úkoly
        P->>P: hledání
        P->>V: výsledky a stav
        V->>V: kontrola a uložení
    end
    P->>V: konec
    V->>U: závěrečná zpráva
```

```mermaid
stateDiagram-v2
    [*] --> Připraveno
    Připraveno --> Počítá : start
    Počítá --> Pozastaveno : pauza
    Pozastaveno --> Počítá : pokračovat
    Počítá --> Skončeno : vše hotovo, limit, timeout nebo zastavení
    Pozastaveno --> Skončeno : zastavení
    Skončeno --> Počítá : nový start
    Počítá --> Počítá : restart
```

## 4. Konfigurace

Jeden soubor ve složce `config` je jedno zadání v kódování UTF-8.

| Položka | Význam |
|---|---|
| `nazev` | libovolný text |
| `zacatek` | první den, `RRRR-MM-DD` |
| `pocet_dni` | délka období, nejméně 1, celkem nejvýš 800 směn |
| `smeny` | směny v pořadí během dne a běžný počet lékařů, např. `{"den": 2, "noc": 1}` |
| `lekari` | jméno a seznam kvalifikací, může být prázdný |
| `pravidla` | seznam pravidel |
| `vypocet` | nastavení výpočtu |

**Výpočet**

| Položka | Hodnoty |
|---|---|
| `rezim` | `VSE`, `LIMIT` nebo `TIMEOUT` |
| `limit` | počet rozpisů, povinný pro `LIMIT` |
| `timeout` | sekundy, povinný pro `TIMEOUT`, pauza se nepočítá |
| `procesy` | 1 až 60, bez uvedení podle počtu jader |
| `max_ulozit` | kolik rozpisů se uloží, výchozí 1000. Spočítají se vždy všechny. V režimu `LIMIT` se uloží všech N. |

**Pravidla**

Když chybí `lekari`, platí pravidlo pro všechny. `smena` a `kdy` jsou nepovinné, pokud není uvedeno jinak. Text v `popis` se ukazuje uživateli.

| Typ | Povinné | Příklad |
|---|---|---|
| `obsazeni` | `smena`, `pocet` | `{"typ":"obsazeni","smena":"den","pocet":2,"kdy":{"dny":["so","ne"]}}` |
| `nedostupnost` | `lekari` | `{"typ":"nedostupnost","lekari":["Adam"],"kdy":{"dny":["po"]}}` |
| `kvalifikace` | `kvalifikace`, `min` | `{"typ":"kvalifikace","kvalifikace":"chirurgie","min":1}` |
| `nesmi_spolu` | `lekari` | `{"typ":"nesmi_spolu","lekari":["Barbora","Cyril"]}` |
| `jen_s` | `lekari`, `s` | `{"typ":"jen_s","lekari":["David"],"s":["Adam","Gabriela"]}` |
| `jedna_denne` | | `{"typ":"jedna_denne"}` |
| `po_sobe` | `po`, `zakaz` | `{"typ":"po_sobe","po":"noc","zakaz":"den"}` (druhý den po noční ne denní) |
| `max_dni_v_rade` | `max` | `{"typ":"max_dni_v_rade","lekari":["Gabriela"],"max":3}` |
| `pocet` | `obdobi`, `min` nebo `max` | `{"typ":"pocet","lekari":["Eva"],"obdobi":"tyden","max":3}` |
| `preference` | `lekari`, `smena` | `{"typ":"preference","lekari":["Ivan"],"smena":"noc"}` |

`obdobi` je `tyden` nebo `celkem`. Preference není závazná, ovlivní jen pořadí zkoušení. Když se na směnu hodí víc pravidel `obsazeni`, platí poslední.

**Kdy**

| Položka | Význam |
|---|---|
| `dny` | `po`, `ut`, `st`, `ct`, `pa`, `so`, `ne` |
| `tydny` | čísla týdnů od 1, týden je vždy 7 dní od začátku období |
| `datumy` | konkrétní data |
| `krome` | data, kdy pravidlo neplatí |

Víc položek platí zároveň. „Žádné pondělí kromě 25. ledna“ je `{"dny":["po"],"krome":["2027-01-25"]}`.

Program upozorní na kombinace, které jsou pro lékaře nerozumné, tedy na chybějící zákaz víc směn denně a denní po noční. Nezakáže je, protože zadání je může chtít.

## 5. Instalace, spuštění a použití

Viz [README](../README.md).

## 6. Výstupy

Každý výpočet má ve složce `vysledky` vlastní podsložku s časem a číslem procesu. Proto jdou spustit dva programy najednou.

- `zadani.json`: přesné zadání včetně změn z menu
- `rozpisy.csv`: UTF-8, oddělovač středník. Sloupce jsou číslo rozpisu, datum, den a jeden sloupec pro každou směnu. Jeden řádek je jeden den.
- `prubeh.log`: řádky `čas | kdo | co`. Každý se hned zapíše na disk. Správně ukončený výpočet má na konci `KONEC`.

Databáze, síť ani externí služby se nepoužívají.

## 7. Chybové stavy

| Hlášení | Co s tím |
|---|---|
| Soubor není platný JSON | opravit uvedený řádek, většinou chybí čárka nebo uvozovka |
| Pravidlo č. X … | opravit uvedené pravidlo, program napíše, co čeká |
| Rozpis neexistuje | volba 7 poradí, co uvolnit |
| Výpočet skončil CHYBOU | spadl některý proces, počet není úplný, podrobnosti jsou v logu |
| NEDOKONČENO v historii | program nebo počítač spadl, nebo výpočet ještě běží |
| Python nebyl nalezen | nainstalovat Python 3.8 nebo novější |

## 8. Testování

Testy jsou ve složce `test`. Spuštěno 1. 1. 2027 na Windows 11 s Pythonem 3.13, 24 testů, všechny prošly.

| Situace | Výsledek |
|---|---|
| VO1 | přesně 4 rozpisy, prohledáno všechno |
| VT2 | 4 066 278 rozpisů, prohledáno všechno |
| VU3 | 10 různých rozpisů, všechny prošly kontrolou |
| O4V | nalezen přípustný rozpis |
| R5X | neexistuje, v pátek jsou potřeba 4 lékaři a můžou 2 |

Jak je ověřená správnost a úplnost:

- Každý uložený rozpis zkontroluje ještě `check.py`, který nepoužívá kód z `solver.py`. S hledáním sdílí jen vyhodnocení jednotlivé směny z `rules.py`.
- Na zkrácených zadáních se výsledek porovnává s hrubou silou, tedy s vyzkoušením úplně všech obsazení.
- Více procesů dává stejné rozpisy jako jeden.
- Po přeplánování musí odsloužené směny zůstat stejné a nemocný lékař ve zbytku chybět.
- Testuje se pauza, pokračování, timeout, limit, pád pracovníka a to, že po konci nezůstanou běžet procesy.

VT2 trvalo na 12 procesech 3,7 s, samotné hledání v jednom procesu 11 s.

## 9. Závislosti a licence

Program používá jen standardní knihovnu Pythonu (licence PSF), nic dalšího. Jde o školní práci, škola ji může používat pro výuku a hodnocení. Jiné použití je možné jen se souhlasem autora. Pravidla jsou modelová, program není určený pro skutečný provoz nemocnice.

## 10. Verze a známá omezení

| Verze | Datum | Změny |
|---|---|---|
| 1.0 | 1. 1. 2027 | první verze |
| 1.1 | 1. 1. 2027 | přeplánování po nemoci lékaře |

- Kód je psaný pro Python 3.8 a novější, ale vyzkoušený byl jen na 3.13.
- Po pádu se výpočet nedá dokončit od místa, kde skončil. Musí se spustit znovu.
- Volba 7 zkouší vynechat vždy jen jedno pravidlo a na každé má 2 sekundy. Během toho menu čeká.
- Když se vstup posílá rourou místo klávesnice, procesy ve Windows čekají se startem na další vstup. Při běžném ovládání se to neděje.
