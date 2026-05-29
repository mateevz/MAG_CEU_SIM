"""PREBEREMO VSAK KORAK Z TOLE FUNKCIJO DATOTEKO, IN POŠLJEMO SISTEMU NAZAJ ČAS,TEMPERATURO,ODJEMNO MOČ"""

import pandas as pd
import numpy as np


def load_simulation_input(file_path):
    """
    Preberemo pripravljen vhodni CSV za simulacijo.

    Pričakovana struktura:
    time,t_sim_s,dt_s,T_zunanja,P_skupaj_kW,T_predtok_objekti_izracunana

    Funkcija:
    - prebere file,
    - preveri obvezne stolpce,
    - preveri dolžine in NaN vrednosti,
    - izpiše osnovne informacije,
    - vrne podatke za simulacijo.
    """

    # =========================================
    # 1) BRANJE
    # =========================================
    df = pd.read_csv(file_path)

    required_cols = [
        "time",
        "t_sim_s",
        "dt_s",
        "T_zunanja",
        "P_skupaj_kW",
        "T_predtok_objekti_izracunana",
    ]

    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Vhodni file nima vseh potrebnih stolpcev. Manjkajo: {missing}")

    # =========================================
    # 2) PRETVORBA TIPOV
    # =========================================
    df["time"] = pd.to_datetime(df["time"], errors="coerce")
    df["t_sim_s"] = pd.to_numeric(df["t_sim_s"], errors="coerce")
    df["dt_s"] = pd.to_numeric(df["dt_s"], errors="coerce")
    df["T_zunanja"] = pd.to_numeric(df["T_zunanja"], errors="coerce")
    df["P_skupaj_kW"] = pd.to_numeric(df["P_skupaj_kW"], errors="coerce")
    df["T_predtok_objekti_izracunana"] = pd.to_numeric(
        df["T_predtok_objekti_izracunana"],
        errors="coerce"
    )

    # =========================================
    # 3) PREVERJANJE NaN
    # =========================================
    if df[required_cols].isna().any().any():
        print("\n[OPOZORILO] V file-u so NaN vrednosti.")
        print(df[required_cols].isna().sum())
        raise ValueError("Vhodni file vsebuje NaN vrednosti.")

    # =========================================
    # 4) UREDIMO PO ČASU
    # =========================================
    df = df.sort_values("time").reset_index(drop=True)

    # =========================================
    # 5) PRIPRAVA IZHODOV
    # =========================================
    n_steps = len(df)

    time_arr = df["time"].to_numpy()
    t_sim_s_arr = df["t_sim_s"].to_numpy(dtype=float)
    T_amb_arr = df["T_zunanja"].to_numpy(dtype=float)
    P_load_arr = df["P_skupaj_kW"].to_numpy(dtype=float)
    T_predtok_objekti_arr = df["T_predtok_objekti_izracunana"].to_numpy(dtype=float)

    t_start = df["time"].iloc[0]
    t_end = df["time"].iloc[-1]

    # če predpostavimo, da je dt konstanten, vzamemo prvo vrednost
    dt_s = float(df["dt_s"].iloc[0])

    # =========================================
    # 6) PREVERJANJE DOLŽIN
    # =========================================
    len_time = len(time_arr)
    len_tsim = len(t_sim_s_arr)
    len_temp = len(T_amb_arr)
    len_power = len(P_load_arr)
    len_t_predtok = len(T_predtok_objekti_arr)

    print("\n=== PREVERJANJE DOLŽIN ===")
    print(f"time                         : {len_time}")
    print(f"t_sim_s                      : {len_tsim}")
    print(f"T_zunanja                    : {len_temp}")
    print(f"P_skupaj_kW                  : {len_power}")
    print(f"T_predtok_objekti_izracunana : {len_t_predtok}")

    if len_time == len_tsim == len_temp == len_power == len_t_predtok:
        print("[OK] Vse dolžine se ujemajo.")
    else:
        raise ValueError("Dolžine vhodnih vektorjev se ne ujemajo.")

    # =========================================
    # 7) PREVERJANJE dt_s
    # =========================================
    unique_dt = np.unique(df["dt_s"].to_numpy(dtype=float))

    print("\n=== PREVERJANJE dt_s ===")
    print(f"Enolične vrednosti dt_s v file-u: {unique_dt}")

    if len(unique_dt) == 1:
        print(f"[OK] dt_s je konstanten: {dt_s} s")
    else:
        print("[OPOZORILO] dt_s ni povsod enak.")
        print("Za simulacijo vzamem prvo vrednost dt_s, ampak to preveri.")

    # =========================================
    # 8) IZPIS OSNOVNIH PODATKOV
    # =========================================
    print("\n=== OSNOVNE INFORMACIJE ===")
    print(f"Začetni čas : {t_start}")
    print(f"Končni čas  : {t_end}")
    print(f"Št. korakov : {n_steps}")
    print(f"dt_s        : {dt_s}")

    print("\n=== STATISTIKA VHODOV ===")
    print(df[[
        "T_zunanja",
        "P_skupaj_kW",
        "T_predtok_objekti_izracunana",
    ]].describe())

    # =========================================
    # 9) RETURN
    # =========================================
    return (
        n_steps,
        t_start,
        t_end,
        time_arr,
        t_sim_s_arr,
        P_load_arr,
        T_amb_arr,
        T_predtok_objekti_arr,
    )