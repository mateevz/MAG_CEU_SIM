# Simulacija mikro daljinskega ogrevalnega sistema z zalogovnikom in plinsko kaskado

Ta projekt izvaja časovno simulacijo ogrevalnega sistema, kjer stratificiran zalogovnik toplote, kotel na biomaso, soproizvodnja in plinska kaskada skupaj pokrivajo toplotni odjem objektov. Osrednji del programa je režimski avtomat, ki glede na urnik, stanje zalogovnika in temperaturo razdelilnika preklaplja med različnimi načini obratovanja.

Projekt je pisan modularno. Posamezni fizikalni podsistemi, regulatorji, branje vhodnih podatkov, zagon simulacije in izvoz rezultatov so ločeni v samostojne datoteke.

---

## 1. Osnovni potek programa

Glavni zagon poteka iz `main.py`.

Tipičen tok izvajanja je:

1. v `main.py` se nastavijo osnovni parametri simulacije, PID regulatorjev in posameznih komponent,
2. objekt `System` iz `system_tank_plus_like_urnik.py` naloži vhodne podatke z `read.py`,
3. v vsakem časovnem koraku se izračunajo odjem, stanje virov, stanje zalogovnika, režim regulacije, odprtost ventilov, temperatura razdelilnika in moči posameznih vej,
4. rezultati se shranijo v `results_df`,
5. po koncu simulacije se lahko izrišejo grafi ali izvozijo podatki za nadaljnjo obdelavo.

Minimalni zagon:

```bash
python main.py
```

Pred zagonom morajo biti vse `.py` datoteke in vhodni podatkovni file v isti mapi oziroma mora biti pot do vhodnega file-a pravilno nastavljena v `main.py`.

---

## 2. Zahtevani moduli

Projekt uporablja naslednje zunanje Python knjižnice:

```bash
pip install numpy pandas matplotlib
```

Uporabljeni standardni moduli:

- `pathlib`,
- `typing`,
- `__future__ annotations`.

Priporočena verzija Pythona je **Python 3.10 ali novejša**, ker se v kodi uporablja zapis tipov oblike `str | Path | None`.

---

## 3. Vsebina datotek

| Datoteka | Namen | Kaj se običajno spreminja |
|---|---|---|
| `main.py` | Glavna zagonska datoteka. Tu se nastavijo parametri sistema, izbere vhodni file, zažene simulacija in kličejo grafi. | `t_s`, `cp`, PID parametri, parametri zalogovnika, kotla, kogeneracije, kaskade, odjema, ime vhodnega file-a, klici grafov in izvoza. |
| `system_tank_plus_like_urnik.py` | Osrednji model sistema. Vsebuje razred `System`, režimski avtomat, povezavo podsistemov, shranjevanje rezultatov, energijsko bilanco in glavne grafe. | Logika preklopov režimov, zaščite pred temperaturnimi piki, omejitve ventilov, kriteriji za vklop tanka in kaskade. |
| `tank_clanek.py` | Model stratificiranega zalogovnika toplote. Zalogovnik je razdeljen na več temperaturnih plasti. | Število plasti, geometrija, toplotne izgube, prevodnost med plastmi, začetna temperatura. |
| `boiler.py` | Poenostavljen dinamični model kotla na biomaso. Moč se proti ciljni vrednosti približuje z dinamiko prvega reda. | Nazivna moč, časovna konstanta, izhodna temperatura kotla. |
| `soproizvodnja.py` | Poenostavljen dinamični model soproizvodnje. Strukturno je podoben modelu kotla. | Nazivna moč, časovna konstanta, izhodna temperatura soproizvodnje. |
| `kaskade.py` | Model plinske kaskade. Vsebuje PID logiko, omejitev izhoda in dinamiko izhodne temperature prvega reda. | PID parametri, časovna konstanta, maksimalna temperatura, začetna temperatura, maksimalna moč. |
| `kontroler_ventilov.py` | PID regulator za odprtost ventila zalogovnika pri regulaciji razdelilnika. | `kp`, `ki`, `kd`, `u_min`, `u_max`, `dy_max`. |
| `kontroler_tanka.py` | PID regulator za polnjenje oziroma temperaturno stanje zalogovnika. | `kp`, `ki`, `kd`, `u_min`, `u_max`, `dy_max`. |
| `load_copy.py` | Model odjema toplote. Iz moči odjema, zunanje temperature, trenutne temperature razdelilnika in ciljnega predtoka določi masni tok, povratek in setpoint. | Ogrevalne krivulje, minimalni in maksimalni predtok, minimalni in maksimalni `dT`, način `mode_podatki_on`. |
| `razdelilnik.py` | Model mešanja razdelilnika. Meša tok iz zalogovnika in tok iz kaskadnega kraka. | Volumen, začetna temperatura, gostota oziroma efektivna masa razdelilnika. |
| `urnik.py` | Urnik ciljnega polnjenja zalogovnika. Določi, ali je urnik aktiven in katera plast je ciljna. | `weekday_profile`, `weekend_profile`, `default_fill`, število plasti. |
| `read.py` | Branje vhodnega CSV/TXT file-a. Preveri obvezne stolpce, tipe podatkov, NaN vrednosti, dolžine in konstantnost `dt_s`. | Seznam zahtevanih stolpcev, način validacije vhodnih podatkov. |
| `writer.py` | Izvoz rezultatov simulacije v `.txt` datoteke, primerne za Excel ali nadaljnjo obdelavo. | Izbor stolpcev, pripravljeni preseti, preimenovanje stolpcev, decimalna mesta, časovni filtri. |
| `generate_step_input.py` | Generator 5-dnevnega vhodnega file-a za step-test moči in zunanje temperature. | Trajanje, časovni korak, dolžina blokov, zaporedje moči, zaporedje zunanjih temperatur. |
| `generate_one_day_temperature_step_input.py` | Generator 1-dnevnega vhodnega file-a za test sprememb zunanje temperature ob konstantni moči odjema. | Trajanje, časovni korak, konstantna moč, dolžina blokov, zaporedje zunanjih temperatur. |
| `input_zalogovnik_2026_01_04_06_to_2026_01_17_2359_s_predtokom.csv` | Glavni vhodni file z realnimi oziroma pripravljenimi podatki za simulacijo. | Običajno se ne ureja ročno, razen če popravljamo vhodne podatke. |
| `input_step_test_2026_01_01_5d_1min.txt` | Vhodni file za step-test. Trenutna verzija ni popolnoma skladna z `read.py`, glej poglavje o vhodnih podatkih. | Po potrebi regeneracija z `generate_step_input.py`. |

---

## 4. Vhodni podatki

Trenutni `read.py` pričakuje vhodni file s stolpci:

```text
time,t_sim_s,dt_s,T_zunanja,P_skupaj_kW,T_predtok_objekti_izracunana
```

Pomen stolpcev:

| Stolpec | Pomen |
|---|---|
| `time` | Absolutni čas simulacije. |
| `t_sim_s` | Simulacijski čas od začetka v sekundah. |
| `dt_s` | Časovni korak v sekundah. Trenutno je tipično `60.0`. |
| `T_zunanja` | Zunanja temperatura v °C. |
| `P_skupaj_kW` | Zahtevana moč odjema v kW. |
| `T_predtok_objekti_izracunana` | Izračunana oziroma podatkovna ciljna temperatura predtoka v objekte. |

V `main.py` je trenutno uporabljen file:

```python
file_name="input_zalogovnik_2026_01_04_06_to_2026_01_17_2359_s_predtokom.csv"
```

Ta file je skladen s trenutnim `read.py`, ker vsebuje tudi stolpec `T_predtok_objekti_izracunana`.

### Pomembno glede step-test file-ov

`generate_step_input.py` in `generate_one_day_temperature_step_input.py` ustvarjata testne vhodne file-e za odjem in zunanjo temperaturo. V trenutni obliki generator `generate_step_input.py` ustvari stolpce:

```text
time,t_sim_s,dt_s,T_zunanja,P_skupaj_kW
```


Če želimo da odjem sam izračuna ogrevalno krivuljo moramo dati:

```python
"mode_podatki_on": False
```

Vendar trenunti bralec vhodnih podatkov vedno zahteva zraven še stolpec z ogrevalno krivuljo...TODO

---a

## 5. Glavne nastavitve v `main.py`

### Osnovne nastavitve

```python
t_s = 60.0
cp = 4200.0
```

| Parameter | Pomen |
|---|---|
| `t_s` | Časovni korak simulacije v sekundah. Trenutno 60 s. |
| `cp` | Specifična toplota vode v J/kgK. Trenutno 4200 J/kgK. |

### PID regulator ventila zalogovnika za razdelilnik

V `main.py` je nastavljen slovar `tank_pid_params`. Uporablja se pri razredu `Ventili_PID`.

| Parameter | Pomen |
|---|---|
| `kp` | Proporcionalni člen PID regulatorja. |
| `ki` | Integralni člen PID regulatorja. |
| `kd` | Diferencialni člen PID regulatorja. |
| `u_min` | Minimalna odprtost ventila. |
| `u_max` | Maksimalna odprtost ventila. |
| `dy_max` | Največja dovoljena sprememba odprtosti ventila na časovni korak. |

Trenutne vrednosti:

```python
tank_pid_params = {
    "dt": t_s,
    "kp": 0.0015,
    "ki": 0.0001,
    "kd": 0.0,
    "u_min": 0.1,
    "u_max": 0.9,
    "dy_max": 0.05,
}
```

### PID regulator za polnjenje zalogovnika

V `main.py` je nastavljen slovar `tank_pid_params_1`. Uporablja se pri razredu `TankPID`.

```python
tank_pid_params_1 = {
    "dt": t_s,
    "kp": 0.0015,
    "ki": 0.0001,
    "kd": 0.0,
    "u_min": 0.1,
    "u_max": 0.6,
    "dy_max": 0.05,
}
```

Ta regulator je omejen na `u_max = 0.6`, ker je namenjen bolj kontroliranemu polnjenju oziroma uporabi zalogovnika.

### Parametri zalogovnika

```python
tank_params = {
    "N": 100,
    "r": 1.6,
    "H": 5.5,
    "T_init": 35.0,
    "T_amb": 16.0,
    "rho": 1000.0,
    "cp": cp,
    "k_cond": 0.7,
    "U_loss": 0.0001,
    "T_max": 95.0,
    "dt": t_s,
}
```

| Parameter | Pomen |
|---|---|
| `N` | Število temperaturnih plasti zalogovnika. |
| `r` | Polmer zalogovnika v m. |
| `H` | Višina zalogovnika v m. |
| `T_init` | Začetna temperatura vseh plasti v °C. |
| `T_amb` | Temperatura okolice zalogovnika v °C. |
| `rho` | Gostota vode v kg/m³. |
| `cp` | Specifična toplota vode. |
| `k_cond` | Efektivna prevodnost med plastmi. |
| `U_loss` | Koeficient toplotnih izgub v okolico. |
| `T_max` | Maksimalna dovoljena temperatura plasti. |
| `dt` | Časovni korak. |

### Parametri kotla in soproizvodnje

Kotel in soproizvodnja uporabljata podobno strukturo parametrov:

```python
boiler_params = {
    "P_bm": 87.81,
    "tau_bm": 10 * 60.0,
    "cp": cp,
    "T_out": 80.0,
    "t_s": t_s,
}

cogen_params = {
    "P_bm": 87.62,
    "tau_bm": 20 * 60.0,
    "cp": cp,
    "T_out": 77.0,
    "t_s": t_s,
}
```

| Parameter | Pomen |
|---|---|
| `P_bm` | Nazivna razpoložljiva moč v kW. |
| `tau_bm` | Časovna konstanta odziva vira v sekundah. |
| `T_out` | Temperatura vode iz vira v °C. |
| `t_s` | Časovni korak. |

### Parametri plinske kaskade

```python
kaskade_params = {
    "dt": t_s,
    "tau": 20 * 60.0,
    "T_max": 65.0,
    "T_out_init": 30.0,
    "P_max_kW": 420.0,
    "cp": cp,
    "kp": 0.4,
    "ki": 0.00003,
    "kd": 0.0,
    "d_u": 0.05,
}
```

| Parameter | Pomen |
|---|---|
| `kp`, `ki`, `kd` | PID parametri kaskade. |
| `d_u` | Največja sprememba izhodnega signala na časovni korak. |
| `tau` | Časovna konstanta spremembe izhodne temperature kaskade. |
| `T_max` | Maksimalna temperatura kaskade. |
| `T_out_init` | Začetna izhodna temperatura kaskade. |
| `P_max_kW` | Maksimalna moč kaskade. |
| `cp` | Specifična toplota vode. |

Pomembna opomba: v trenutnem `System.__init__` je seznam dovoljenih ključev `allowed_kaskade`, vendar v njem manjka `d_u`. Zato se `d_u` iz `main.py` trenutno ne prenese v `GasCascade`, ampak ostane privzeta vrednost iz `kaskade.py`. Če želimo uporabljati `d_u` iz `main.py`, je treba v `system_tank_plus_like_urnik.py` v `allowed_kaskade` dodati:

```python
"d_u"
```

### Parametri odjema

```python
load_params_copy = {
    "cp": cp,
    "T_return_min": 20.0,
    "T_break": 10.0,
    "T_supply_min": 25.0,
    "T_supply_max": 90.0,
    "dT_min": 3.0,
    "dT_max": 25.0,
    "mode_podatki_on": True,
}
```

| Parameter | Pomen |
|---|---|
| `mode_podatki_on=True` | Ciljni predtok se bere iz stolpca `T_predtok_objekti_izracunana`. |
| `mode_podatki_on=False` | Ciljni predtok se računa iz ogrevalne krivulje v `load_copy.py`. |
| `T_return_min` | Minimalna povratna temperatura. |
| `T_supply_min`, `T_supply_max` | Spodnja in zgornja meja ciljnega predtoka. |
| `dT_min`, `dT_max` | Spodnja in zgornja meja temperaturne razlike med predtokom in povratkom. |
| `T_break` | Prelomna zunanja temperatura za izbiro veje ogrevalne krivulje. |

---

## 6. Režimi regulacije

Osrednji režimski avtomat je v `System._select_control_mode()`.

Trenutno obstajajo trije glavni režimi:

| Režim | Pomen |
|---|---|
| `URNIK_FILL` | Urnik je aktiven. Sistem poskuša napolniti zalogovnik do ciljne plasti. Kaskada je vključena, zalogovnik pa se ne sme neto prazniti hitreje, kot ga polnijo viri. |
| `TANK_ONLY_DELIVERY` | Urnik ni aktiven in zalogovnik ima dovolj energije. Odjem se pokriva samo iz zalogovnika. Kaskada ima po preklopu še zakasnitev izklopa, da prehod ni sunkovit. |
| `TANK_PLUS_CASCADE_DELIVERY` | Urnik ni aktiven, zalogovnik sam ni dovolj topel. Del odjema pokrije zalogovnik, preostanek dogreva plinska kaskada. |

Izbira režima:

```text
če je urnik aktiven:
    URNIK_FILL
sicer, če ima tank dovolj energije:
    TANK_ONLY_DELIVERY
sicer:
    TANK_PLUS_CASCADE_DELIVERY
```

Kriterij, ali ima tank dovolj energije, je trenutno v `kontroler_tank()`:

```python
if T_BH12 > T_supply_set:
    tank_energy_control = True
else:
    tank_energy_control = False
```

To pomeni, da sistem trenutno gleda temperaturo plasti `T_BH12` in jo primerja s trenutnim setpointom predtoka.

---

## 7. Urnik polnjenja zalogovnika

Urnik je definiran v `urnik.py`, razred `TankSchedule`.

Privzeti delovni profil je trenutno:

```python
weekday_profile = [
    (0.0, 6.0, 0.5),
]
```

To pomeni:

- od 00:00 do 06:00 je urnik aktiven,
- ciljna napolnjenost je `0.5`, kar pomeni približno zgornjih 50 % zalogovnika,
- izven tega intervala se uporabi `default_fill`, urnik pa ni aktiven.

Vikend profil je trenutno prazen:

```python
weekend_profile = []
```

Za spremembo urnika se spremeni `weekday_profile` ali `weekend_profile`, na primer:

```python
weekday_profile = [
    (0.0, 6.0, 0.5),
    (13.0, 16.0, 0.8),
]
```

Vsak interval ima obliko:

```python
(start_h, end_h, target_fill)
```

kjer je `target_fill` med 0 in 1.

---

## 8. Rezultati simulacije

Po klicu:

```python
df_sim = sim.run()
```

se rezultati shranijo v `sim.results_df` in vrnejo kot `df_sim`.

Glavni stolpci rezultatov:

| Stolpec | Pomen |
|---|---|
| `time` | Časovni žig simulacije. |
| `P_load_kW` | Zahtevana moč odjema. |
| `Q_delivered_kW` | Dejanska oddana moč po modelu odjema. |
| `Q_boiler_kW` | Razpoložljiva moč kotla. |
| `Q_cogen_kW` | Razpoložljiva moč soproizvodnje. |
| `T_amb` | Zunanja temperatura. |
| `T_supply_set` | Ciljna temperatura predtoka. |
| `T_supply_mix` | Temperatura razdelilnika po mešanju. |
| `T_supply_tank_top` | Temperatura vrha zalogovnika. |
| `T_return` | Povratna temperatura odjema. |
| `T_bottom` | Temperatura dna zalogovnika. |
| `m_load` | Masni tok odjema. |
| `m_tank` | Masni tok iz zalogovnika proti razdelilniku. |
| `m_kaskade` | Masni tok skozi kaskadni krak. |
| `m_source_total` | Skupni masni tok virov v zalogovnik. |
| `y_tank` | Odprtost ventila zalogovnika. |
| `y2_cascade` | Delež kaskadnega kraka. |
| `control_mode` | Trenutni režim regulacije. |
| `T_kaskade_out` | Izhodna temperatura kaskade. |
| `Q_tank_kW` | Toplotna moč iz zalogovnika. |
| `Q_cascade_kW` | Toplotna moč kaskade. |
| `Q_total_kW` | Skupna moč zalogovnika in kaskade. |
| `T_urnik` | Temperatura ciljne plasti po urniku. |
| `target_fill` | Ciljna relativna napolnjenost zalogovnika. |
| `layer_idx` | Indeks ciljne plasti. |
| `urnik_target_reached` | Diagnostični indikator, ali je cilj urnika dosežen. |
| `transfer_active` | Ali je aktiven mehki prehod med PID regulatorji. |

Temperaturni profil zalogovnika skozi čas je shranjen v:

```python
sim.T_layers_arr
```

---

## 9. Grafi

V `System` so že pripravljene funkcije za prikaz rezultatov.

| Funkcija | Namen |
|---|---|
| `sim.plot()` | Glavni kombinirani prikaz temperatur, pretokov, ventilov, moči in režimov. |
| `sim.plot_heatmap()` | Toplotna karta temperaturnega profila zalogovnika po plasteh. |
| `sim.plot_powers()` | Ločen prikaz moči odjema, zalogovnika, kaskade, kotla in soproizvodnje. |
| `sim.plot_controllers()` | Diagnostični prikaz ventilov, kaskade, razdelilnika, moči in režimov. |
| `sim.plot_all_separate()` | Ločeni grafi pretokov, temperatur in moči. |
| `sim.plot_valves_and_control_mode()` | Word-prijazen graf ventilov in režima regulacije. |

Primer shranjevanja Word-prijazne slike:

```python
sim.plot_valves_and_control_mode(
    start="2026-01-05 00:00:00",
    end="2026-01-06 00:00:00",
    save_path="slika_ventili_rezim_regulacije.png",
    dpi=300,
)
```

---

## 10. Energijska bilanca

Za izpis energijske bilance se uporabi:

```python
energy_df = sim.print_energy_simple(
    accounting_start="2026-01-05 08:00:00"
)
```

Funkcija sešteje energijo od podanega začetnega časa dalje. To je koristno, ker začetni del simulacije pogosto vsebuje prehodno stanje zaradi začetnih temperatur.

V izpis so vključeni:

- kotel na sekance,
- soproizvodnja,
- zalogovnik,
- plinska kaskada,
- skupna energija.

---

## 11. Izvoz podatkov

Za izvoz se uporablja `writer.py`, razred `SystemPlotDataWriter`.

Primer:

```python
from writer import SystemPlotDataWriter

writer = SystemPlotDataWriter(df_sim)
writer.export_preset(
    preset_name="razdelilnik",
    out_path="sim_razdelilnik.txt",
)
```

Pripravljeni preseti:

| Preset | Vsebina |
|---|---|
| `razdelilnik` | Setpoint, temperatura razdelilnika, kaskada, povratek, režim. |
| `temperature` | Glavne temperature sistema. |
| `pretoki` | Masni tokovi in odprtosti ventilov. |
| `moci` | Moči posameznih elementov. |
| `regulacija` | Regulacijski signali, temperature in režimi. |
| `vse_za_plote` | Širši izvoz večine stolpcev za kasnejše grafe. |

Izvoz vseh presetov:

```python
writer.export_all_presets(out_dir="sim_export")
```

---

## 12. Kako spremenimo tip simulacije

### Uporaba realnega vhodnega file-a s podatkovnim predtokom

V `main.py`:

```python
load_params_copy = {
    ...
    "mode_podatki_on": True,
}

file_name="input_zalogovnik_2026_01_04_06_to_2026_01_17_2359_s_predtokom.csv"
```

To je trenutno glavni in najbolj skladen način uporabe.

### Uporaba ogrevalne krivulje namesto podatkovnega predtoka

V `main.py`:

```python
load_params_copy = {
    ...
    "mode_podatki_on": False,
}
```

Takrat se `T_supply_set` računa iz ogrevalnih krivulj v `load_copy.py`.

Trenutna tehnična omejitev: `read.py` še vedno zahteva stolpec `T_predtok_objekti_izracunana`, tudi če je `mode_podatki_on=False`. Zato mora vhodni file trenutno vseeno vsebovati ta stolpec ali pa je treba prilagoditi `read.py`.

### Sprememba trajanja simulacije

Trajanje simulacije trenutno določa število vrstic v vhodnem file-u. Parameter `sim_hours` je podan v konstruktorju `System`, vendar `run()` trenutno izvede vse vrstice iz vhodnih podatkov.

Če želimo simulirati krajše obdobje, sta praktični možnosti:

1. pripravimo krajši vhodni file,
2. v `run()` dodamo omejitev na število korakov.

---

## 13. Trenutne posebnosti in stvari za preverjanje

To niso nujno napake v fizikalnem smislu, so pa pomembne za razumevanje trenutne verzije kode.

### 13.1 `d_u` kaskade se trenutno ne prenese iz `main.py`

V `main.py` je nastavljen:

```python
"d_u": 0.05
```

V `System.__init__` pa se `kaskade_params` filtrira skozi `allowed_kaskade`, kjer `d_u` trenutno manjka. Posledica je, da `GasCascade` uporabi privzeti `d_u=0.01` iz `kaskade.py`.

Popravek:

```python
allowed_kaskade = {
    "dt",
    "kp",
    "ki",
    "kd",
    "d_u",
    "tau",
    "T_max",
    "T_out_init",
    "P_max_kW",
    "cp",
}
```

### 13.2 Step-test vhodni file ni popolnoma skladen z `read.py`

`input_step_test_2026_01_01_5d_1min.txt` ima trenutno drugačno strukturo od glavnega vhodnega CSV. Če se uporablja za zagon, je treba najprej urediti stolpce.

### 13.3 `sim_hours` trenutno ne omejuje simulacije

Čeprav se `sim_hours` poda v `System`, simulacija trenutno teče čez vse vrstice vhodnega file-a.

### 13.4 Razdelilnik ima trenutno efektivno maso iz `volumen=250.0` in `rho=1.0`

V `System.__init__` je razdelilnik inicializiran kot:

```python
self.razdelilnik = Razdelilnik(volumen=250.0, T_init=20.0, rho=1.0)
```

Ker `Razdelilnik` računa maso kot `volumen * rho`, to pomeni efektivno maso 250 kg, kar je skladno, če volumen interpretiramo kot litre in `rho=1 kg/L`. V drugih delih kode je gostota vode pogosto zapisana kot `1000 kg/m³`, zato je treba biti pri enotah razdelilnika dosleden.

### 13.5 Model virov je poenostavljen

Kotel in soproizvodnja trenutno uporabljata dinamiko prvega reda za razpoložljivo moč. Ne modelirata podrobne regulacije izgorevanja, minimalnih časov delovanja, izkoristkov ali omejitev povratne temperature.

### 13.6 Model kaskade je poenostavljen

Kaskada trenutno računa izhodno temperaturo preko PID signala in dinamike prvega reda. V kodi je pripravljen parameter `P_max_kW`, vendar je dejanska omejitev moči v trenutni funkciji `step()` še poenostavljena in ni polno uporabljena kot energijska omejitev preko `m_kaskade * cp * dT`.

---

## 14. Priporočena struktura dela

Za normalno uporabo:

1. nastavimo vhodni file v `main.py`,
2. nastavimo `mode_podatki_on`,
3. preverimo parametre zalogovnika, virov, kaskade in PID regulatorjev,
4. zaženemo `python main.py`,
5. pregledamo `sim.plot()`, `sim.plot_controllers()` in `sim.plot_heatmap()`,
6. za poročilo uporabimo `plot_valves_and_control_mode()`,
7. za numerično analizo uporabimo `SystemPlotDataWriter`.

Za razvoj modela:

1. najprej spreminjamo parametre v `main.py`,
2. šele nato spreminjamo fizikalno ali regulacijsko logiko v `system_tank_plus_like_urnik.py`,
3. po spremembi regulacije vedno preverimo prehode med režimi, temperaturo razdelilnika, negativne moči in temperaturne pike,
4. pri spremembah vhodnih podatkov vedno preverimo, ali `read.py` še ustreza strukturi file-a.

---

## 15. Najkrajši primer uporabe v kodi

```python
from system_tank_plus_like_urnik import System

sim = System(
    t_s=t_s,
    tank_params=tank_params,
    boiler_params=boiler_params,
    cogen_params=cogen_params,
    load_params=load_params_copy,
    kaskade_params=kaskade_params,
    tank_pid_params=tank_pid_params,
    tank_pid_params_1=tank_pid_params_1,
    cp=cp,
    file_name="input_zalogovnik_2026_01_04_06_to_2026_01_17_2359_s_predtokom.csv",
)

df_sim = sim.run()
sim.plot()
sim.plot_heatmap()
sim.plot_powers()
sim.plot_controllers()
```

Za izvoz:

```python
from writer import SystemPlotDataWriter

writer = SystemPlotDataWriter(df_sim)
writer.export_preset("moci", "sim_moci.txt")
writer.export_preset("regulacija", "sim_regulacija.txt")
```

---

## 16. Kratek opis modelne ideje

Sistem obravnava zalogovnik kot večplastni toplotni hranilnik. Viri toplote polnijo zalogovnik, odjem pa iz njega jemlje toploto preko razdelilnika. Če zalogovnik ni dovolj topel, se del odjema vodi preko plinske kaskade. Delež pretoka skozi zalogovnik in kaskado določata regulacijska signala `y_tank` in `y2_cascade`, pri čemer velja

```text
y2_cascade = 1 - y_tank
```

Režimski avtomat loči med načrtovanim polnjenjem zalogovnika, obratovanjem samo iz zalogovnika in kombiniranim obratovanjem zalogovnika s kaskado. Namen take strukture je, da se lahko ločeno preverja:

- ali urnik polnjenja doseže želeno stanje zalogovnika,
- ali zalogovnik sam zadošča za pokrivanje odjema,
- kdaj in koliko mora pomagati plinska kaskada,
- ali so prehodi med režimi regulacijsko mirni,
- kakšen je energijski delež posameznih virov.
