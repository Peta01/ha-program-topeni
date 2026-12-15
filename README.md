# Program topení

<img src="custom_components/program_topeni/brand/icon.png" alt="Ikona Program topení" width="96">

Vlastní integrace pro Home Assistant, která podle týdenního programu posílá termostatu požadovanou teplotu.
Funguje s libovolnou entitou `climate`. Součástí je karta pro úpravu programu, kterou integrace
načte sama, takže ji stačí přidat do dashboardu.

## Co umí

- **Týdenní program Po–Ne**: každý den týdne má vlastní program a topí se vždy podle něj.
  Český státní svátek (včetně Velkého pátku a Velikonočního pondělí) jede podle programu neděle.
- **Šablony** *pracovní den* a *volný den* slouží jen k rychlému vyplnění týdne, samy netopí.
  Úprava šablony se propíše do dnů Po–Pá (resp. So–Ne), které ji mají beze změny.
- **Program dne**: až 8 přechodů `čas → teplota`, první vždy v 00:00, teplota po 0,5 °C.
- **Dovolená** s termínem od–do (konec je volitelný):
  - **pryč**: celou dobu jedna útlumová teplota,
  - **doma**: každý den podle programu neděle.
  Po skončení se program sám vrátí k normálu, dovolenou jde kdykoli zrušit.
- Teplota se termostatu posílá jen ve chvíli, kdy se podle programu mění. Ruční změna na termostatu
  proto platí až do dalšího přechodu. Integrace ji nehlídá.
- Po startu HA, po zapnutí programu a po uložení programu nebo dovolené se jednou pošle teplota
  aktuálního úseku.
- Vypínač **Program řídí termostat**: když je vypnutý, integrace termostatu nic neposílá.

## Instalace

Vyžaduje Home Assistant 2026.11 nebo novější.

1. **Nastavení → Marketplace → Přidat z odkazu** a vložte `https://github.com/Peta01/ha-program-topeni`
   (typ **Integrace**). Marketplace k tomu potřebuje připojení ke GitHubu.
2. Otevřete **Program topení** a nainstalujte. Rovnou se otevře nastavení: vyberte termostat.
3. Do dashboardu přidejte kartu **Program topení** (nebo ručně `type: custom:program-topeni-card`).
   Kartu integrace načítá sama, do zdrojů dashboardu ji přidávat nemusíte. Při prvním načtení může být
   potřeba obnovit stránku prohlížeče.

Aktualizace nabídne Marketplace sám; po aktualizaci je potřeba restart HA.

Termostat jde později změnit v nastavení integrace (Konfigurovat).

## Entity

| Entita | Popis |
|---|---|
| `switch.…program_topeni` | Program řídí termostat (zapnuto/vypnuto, přežije restart) |
| `sensor.…program_topeni` | Teplota aktuálního úseku. Atributy `next_change`, `next_temperature`, `day_type`, `schedule` |

Přesné ID entit určí Home Assistant (např. podle místnosti zařízení: `sensor.obyvak_program_topeni`).

`day_type` je `week`, `holiday` (svátek, program neděle), `vacation_home` nebo `vacation_away`.

## Služby

| Služba | Popis |
|---|---|
| `program_topeni.set_schedule` | Uloží programy dnů (`week`) a šablony (`templates`). |
| `program_topeni.set_vacation` | `type` (`away`/`home`), `start` (výchozí teď), `end` (volitelné), `away_temp`. |
| `program_topeni.cancel_vacation` | Zruší dovolenou. |
| `program_topeni.apply_now` | Hned pošle teplotu aktuálního úseku. |

Příklad dovolené z automatizace:

```yaml
action: program_topeni.set_vacation
data:
  type: away
  start: "2026-12-22 08:00:00"
  end: "2027-01-02 15:00:00"
  away_temp: 16
```

## Karta

```yaml
type: custom:program-topeni-card
# volitelně, jinak si karta entity integrace najde sama:
# sensor: sensor.obyvak_program_topeni
# switch: switch.obyvak_program_topeni
```

Změny programu se termostatu posílají až tlačítkem **Uložit program**.

Týden jde naplnit ze šablon (Po–Pá pracovní den, So–Ne volný den) nebo do jednoho dne vložit
šablonu pracovní či volný den.

Starší verze měly režim *Pracovní a volné dny*, kdy se topilo podle šablon. Uložený program
v tomto režimu se při startu převede na týden (Po–Pá pracovní den, So–Ne volný den).

## Mimo rozsah

Ochrana proti mrazu, okna, přítomnost, předtápění ani ekvitermní regulace v integraci nejsou.
Na to slouží automatizace nebo samotný termostat.

## Vývoj

Logika programu je v `custom_components/program_topeni/scheduler.py` bez závislosti na Home Assistantu.
Testy:

```sh
python -m pytest tests
```
