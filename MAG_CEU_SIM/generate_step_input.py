from __future__ import annotations

from pathlib import Path
from typing import Sequence

import pandas as pd


# ==========================================================
# GENERATOR VHODNEGA FAJLA ZA STEP TEST PID REGULACIJE
# ==========================================================
# Izhodni format je enak kot pri tvojem input_zalogovnik fajlu:
# time,t_sim_s,dt_s,T_zunanja,P_skupaj_kW
#
# Ideja:
# - simulacija traja 5 dni,
# - dt = 1 min,
# - vrednosti se spreminjajo po 6-urnih blokih,
# - posebej nastaviš zaporedje za moč odjema P_skupaj_kW,
# - posebej nastaviš zaporedje za zunanjo temperaturo T_zunanja.
#
# Če podaš manj vrednosti kot je 6-urnih blokov, se zadnja vrednost ponavlja.
# Če podaš več vrednosti, se presežek ignorira.
#po novem rabi to za delovanje mode "False"- pri odjemu
# ==========================================================


def _value_for_block(block_idx: int, values: Sequence[float]) -> float:
    """Vrne vrednost za trenutni 6-urni blok.

    Če je seznam krajši od števila blokov, zadnjo vrednost drži do konca.
    """
    if not values:
        raise ValueError("Seznam vrednosti ne sme biti prazen.")

    if block_idx < len(values):
        return float(values[block_idx])
    return float(values[-1])


def generate_step_input(
    out_path: str | Path | None = None,
    start_time: str = "2026-01-01 00:00:00",
    days: float = 5.0,
    dt_s: float = 60.0,
    block_hours: float = 6.0,
    p_blocks_kW: Sequence[float] = (
        120, 120, 120, 120,   # dan 1: konstantno
        180, 180, 180, 180,   # dan 2: step moči gor
        240, 240, 240, 240,   # dan 3: še večji odjem
        160, 160, 160, 160,   # dan 4: step dol
        220, 220, 140, 140,   # dan 5: dva dodatna testa
    ),
    t_amb_blocks_C: Sequence[float] = (
        5, 5, 5, 5,           # dan 1: konstantna zunanja T
        5, 5, 5, 5,           # dan 2: samo moč se spremeni
        0, 0, 0, 0,           # dan 3: step zunanje T dol -> višji setpoint odjema
        10, 10, 10, 10,       # dan 4: step zunanje T gor -> nižji setpoint odjema
        2, 2, 8, 8,           # dan 5: dodatni temperaturni testi
    ),
) -> pd.DataFrame:
    """Ustvari vhodni DataFrame in ga zapiše v CSV/TXT formatu.

    Stolpci:
    - time         : timestamp kot string
    - t_sim_s      : simulacijski čas od začetka [s]
    - dt_s         : časovni korak [s]
    - T_zunanja    : zunanja temperatura [°C]
    - P_skupaj_kW  : moč odjema [kW]
    """
    if out_path is None:
        out_path = Path(__file__).with_name("input_step_test_2026_01_01_5d_1min.txt")
    else:
        out_path = Path(out_path)

    start = pd.Timestamp(start_time)
    n_steps = int(round(days * 24.0 * 3600.0 / dt_s))
    block_steps = int(round(block_hours * 3600.0 / dt_s))

    if n_steps <= 0:
        raise ValueError("days in dt_s morata dati pozitivno število korakov.")
    if block_steps <= 0:
        raise ValueError("block_hours in dt_s morata dati pozitiven blok.")

    rows = []
    for i in range(n_steps):
        block_idx = i // block_steps
        t = start + pd.Timedelta(seconds=i * dt_s)

        rows.append(
            {
                "time": t.strftime("%Y-%m-%d %H:%M:%S"),
                "t_sim_s": int(round(i * dt_s)),
                "dt_s": float(dt_s),
                "T_zunanja": _value_for_block(block_idx, t_amb_blocks_C),
                "P_skupaj_kW": _value_for_block(block_idx, p_blocks_kW),
                "T_zunanja": _value_for_block(block_idx, t_amb_blocks_C),
            }
        )

    df = pd.DataFrame(rows)

    # Enak separator kot v obstoječem input fajlu: vejica.
    # Končnica .txt je samo ime; vsebina je CSV-format.
    df.to_csv(out_path, index=False)
    return df


if __name__ == "__main__":
    df = generate_step_input()
    print("Ustvarjen vhodni file za step test.")
    print(f"Število vrstic: {len(df)}")
    print(f"Začetek: {df['time'].iloc[0]}")
    print(f"Konec:   {df['time'].iloc[-1]}")
    print("\nPrvih 8 vrstic:")
    print(df.head(8).to_string(index=False))
    print("\nZadnjih 8 vrstic:")
    print(df.tail(8).to_string(index=False))
