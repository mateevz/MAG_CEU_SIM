from pathlib import Path

import pandas as pd


def generate_one_day_temperature_step_input(
    out_path: str | Path = "input_temp_step_2026_01_01_1d_1min.txt",
    start: str = "2026-01-01 00:00:00",
    days: int = 1,
    dt_s: float = 60.0,
    p_const_kW: float = 180.0,
    block_hours: int = 6,
    t_amb_blocks_C: tuple[float, ...] = (
        5.0,   # 00:00–06:00
        0.0,   # 06:00–12:00
        10.0,  # 12:00–18:00
        3.0,   # 18:00–24:00
    ),
):
    """
    Generator vhodnega fajla za step-test zunanje temperature.

    Namen:
    - simulacija 1 dan,
    - konstantna moč odjema P_skupaj_kW,
    - zunanja temperatura T_zunanja se spreminja po 6-urnih blokih,
    - časovni korak je 1 min,
    - format je enak kot pri obstoječem vhodnem fajlu:

        time,t_sim_s,dt_s,T_zunanja,P_skupaj_kW

    Primer 6-urnih blokov za 1 dan:
    - 00:00–06:00 -> t_amb_blocks_C[0]
    - 06:00–12:00 -> t_amb_blocks_C[1]
    - 12:00–18:00 -> t_amb_blocks_C[2]
    - 18:00–24:00 -> t_amb_blocks_C[3]
    """

    out_path = Path(out_path)
    start_ts = pd.Timestamp(start)

    n_steps = int(days * 24 * 3600 / dt_s)
    times = pd.date_range(start=start_ts, periods=n_steps, freq=f"{int(dt_s)}s")

    block_steps = int(block_hours * 3600 / dt_s)
    n_blocks_needed = int((n_steps + block_steps - 1) // block_steps)

    if len(t_amb_blocks_C) < n_blocks_needed:
        raise ValueError(
            f"Premalo vrednosti v t_amb_blocks_C. "
            f"Za {days} dan/dni in {block_hours}-urne bloke rabiš "
            f"{n_blocks_needed} vrednosti, podal si jih {len(t_amb_blocks_C)}."
        )

    T_zunanja = []
    for block_value in t_amb_blocks_C[:n_blocks_needed]:
        T_zunanja.extend([float(block_value)] * block_steps)
    T_zunanja = T_zunanja[:n_steps]

    df = pd.DataFrame(
        {
            "time": times.strftime("%Y-%m-%d %H:%M:%S"),
            "t_sim_s": [int(i * dt_s) for i in range(n_steps)],
            "dt_s": float(dt_s),
            "T_zunanja": T_zunanja,
            "P_skupaj_kW": float(p_const_kW),
            "T_zunanja_C": T_zunanja,  # Dodano za mode True...TODO: porpavi da ko je podatki_mode - false ni treba dodtanega stolpca
        }
    )

    df.to_csv(out_path, index=False)
    print(f"Saved: {out_path.resolve()}")
    print(df.head())
    print(df.tail())

    return df


if __name__ == "__main__":
    generate_one_day_temperature_step_input(
        out_path="input_temp_step_2026_01_01_1d_1min.txt",
        start="2026-01-01 00:00:00",
        days=1,
        dt_s=60.0,
        p_const_kW=180.0,
        block_hours=6,
        t_amb_blocks_C=(
            5.0,   # 00:00–06:00
            0.0,   # 06:00–12:00
            10.0,  # 12:00–18:00
            3.0,   # 18:00–24:00
        ),
    )
