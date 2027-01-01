# Plánovač služeb lékařů

Školní projekt. Program hledá rozpisy denních a nočních služeb podle pravidel, která si nemocnice zapíše do JSON souboru. Počítá ve více procesech najednou a za běhu jde ovládat z menu.

Autor, kontakt a všechno ostatní je v [dokumentaci](doc/dokumentace.md).

## Spuštění

Je potřeba Python 3.8 nebo novější. Žádné knihovny se neinstalují.

Ve Windows stačí dvakrát kliknout na `run.bat`. Jinak v konzoli ve složce projektu:

```
py src\main.py
```

## Použití

1. Vyber číslo zadání ze složky `config`.
2. Spusť výpočet volbou `1`. Sám od sebe se nespustí.
3. Ovládej ho z menu:

| Volba | Co udělá |
|---|---|
| 1 | spustí hledání |
| 2 | ukáže stav a co dělá každý pracovník |
| 3 / 4 | pauza / pokračování |
| 5 | restart, znovu načte i soubor se zadáním |
| 6 | ukáže nalezený rozpis |
| 7 | vysvětlí, proč rozpis neexistuje a které pravidlo by stačilo uvolnit |
| 8 | změní režim a počet procesů |
| 9 | vybere jiné zadání |
| h | historie výpočtů i těch, které přerušil pád |
| s | zastaví výpočet, program běží dál |
| p | lékař onemocněl: odsloužené dny nechá a přeplánuje zbytek |
| 0 | ukončí program a všechny procesy |

Výsledky jsou ve složce `vysledky`. Soubor `rozpisy.csv` jde otevřít v Excelu, `prubeh.log` je záznam činnosti.

## Nové zadání

Zkopíruj některý soubor ve složce `config`, přejmenuj ho a uprav. Všechna pravidla jsou popsaná v [dokumentaci](doc/dokumentace.md#4-konfigurace).

## Testy

```
py -m unittest discover -s test
```
