# Paper bot nad investor-skills

Bot denně vyhodnotí watchlist amerických akcií pomocí
[wallstreetgpt/investor-skills](https://github.com/wallstreetgpt/investor-skills)
a podle pevných pravidel nakupuje a prodává za **papírové peníze**. Rozhoduje kód s pravidly, ne AI.
Každý den zapíše report v Kč a porovná se se SPY (index S&P 500) se stejným vkladem.

> Jen papírové peníze. Vzdělávací nástroj, ne investiční doporučení. Ostrý účet bot záměrně neumí.

## Jak rozhoduje

Nákup jen když platí **všechno**:

| Skill | Pravidlo (výchozí hodnoty v `config.example.json`) |
|---|---|
| The Judge | skóre ≥ 65 a jistota není „Low“ |
| The Mind Reader | růst, který cena předpokládá ≤ max(vlastní 5letý růst, medián firem stejné velikosti) + 2 p.b. |
| The Sniper | cena v nákupní zóně se skóre ≥ 50, **nebo** max 3 % nad 200denním průměrem, **nebo** pod cenovou podlahou |

Prodej při první splněné podmínce:
stop-loss −12 % · trailing stop −20 % od vrcholu · skóre < 50 · cena předpokládá růst jako top 10 % firem.
Pravidla podle skóre a ocenění čekají min. 5 dní držení (proti zbytečnému obchodování), stop-lossy platí hned.

Limity: max 8 pozic, max 12 % účtu na pozici, 5 % hotovosti v rezervě, max 6 příkazů denně,
při denní ztrátě −3 % žádné nákupy, při poklesu −20 % od vrcholu se bot **zastaví** (`resume` ručně).

Chybějící data nikdy nevedou k nákupu. Bez nové obchodní seance (víkend, svátek) bot nic nedělá.

**Co bot není:** intraday trading. investor-skills pracují s výkazy a denními cenami, takže
bot drží pozice týdny až měsíce. V drahém trhu klidně dlouho nekoupí nic – i to je výsledek.

## Spuštění u sebe

Potřebuješ Python 3.10+ a git. Žádné balíčky.

```bash
scripts/install_investor_skills.sh          # stáhne investor-skills (připnutá verze) do .investor-skills/
export SEC_USER_AGENT="Jméno Příjmení tvuj@email.cz"   # SEC vyžaduje kontakt
cp config.example.json config.json          # uprav watchlist a limity (stačí měnit jen to, co chceš)
python -m paperbot run --dry-run            # rozhodne a napíše report, nic nenakoupí
python -m paperbot run                      # jeden denní cyklus
python -m paperbot status                   # stav účtu a limitů
python -m paperbot stop "důvod"             # nouzové zastavení (soubor STOP)
python -m paperbot resume                   # obnovení po STOP nebo po zastavení na −20 %
python -m unittest discover -s tests -t .   # testy
```

První běh trvá déle (SEC data pro srovnání firem, cca 2–3 min na 4 tickery). Další běhy berou data z cache.

## Automaticky každý pracovní den (GitHub Actions)

`.github/workflows/daily.yml` běží Po–Pá ve 21:40 UTC (po zavření burzy v USA), commitne `state/` a `reports/`.

1. V repu: **Settings → Secrets and variables → Actions → New repository secret**
   `SEC_USER_AGENT` = `Jméno Příjmení tvuj@email.cz`
2. Volitelně proměnná `PAPERBOT_CONFIG` (záložka Variables) s obsahem `config.json`, např.
   `{"watchlist":["KO","MSFT","COST"]}`
3. **Actions → daily paper run → Run workflow** pro první ruční běh (lze zaškrtnout dry run).

Report dne je pak v `reports/latest.md` a ve shrnutí běhu v záložce Actions.

## Broker

- `sim` (výchozí): vlastní účetnictví v `state/sim_account.json`, nákup za závěrečnou cenu
  + 5 bps skluz, poplatek dle configu. Celé akcie.
- `alpaca`: [Alpaca paper účet](https://alpaca.markets) (zdarma). Do configu `"broker": "alpaca"`,
  do secrets `ALPACA_API_KEY_ID` a `ALPACA_API_SECRET_KEY` z **paper** účtu. Kód odmítne jakoukoli
  jinou adresu než `paper-api.alpaca.markets`. Příkazy zadané po zavření se vyplní při dalším otevření burzy.

## Soubory

| Cesta | Co obsahuje |
|---|---|
| `state/equity.csv` | denní hodnota účtu v USD a Kč, SPY benchmark, pokles od vrcholu |
| `state/journal.jsonl` | každý obchod a každé zamítnutí se všemi pravidly a důvody |
| `state/bot_state.json` | vrchol účtu, zastavení, datum posledního běhu, data pozic |
| `reports/YYYY-MM-DD.md` | denní report v češtině |

## Než pustíš skutečné peníze

Tenhle bot to neumí a nemá. Až po ≥ 3 měsících papírových výsledků:
porovnej `equity_usd` s `benchmark_usd`. Když bot neporáží obyčejné ETF na S&P 500,
nejlepší „strategie“ je pravidelná investice do ETF. Daně: zisk z akcií je v ČR osvobozen po
3 letech držení nebo při ročních příjmech z prodeje ≤ 100 000 Kč; ověř s daňovým poradcem.

## Licence a investor-skills

Kód tohoto repa je tvůj. investor-skills © WallStreetGPT, „all rights reserved“ – jen pro vlastní použití,
proto nejsou v repu, ale stahují se skriptem. Před změnou připnuté verze (`INVESTOR_SKILLS_REF`) si nový kód projdi.
