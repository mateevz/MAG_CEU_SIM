import numpy as np
import pandas as pd


class Odjem:
    """
    Model odjema toplote.

    Vhod:
    - P_load_kW         : zahtevana moč odjema [kW]
    - T_amb             : zunanja temperatura [°C]
    - T_supply          : trenutna temperatura razdelilnika / predtoka [°C]
    - T_predtok_podatki : izračunana temperatura predtoka iz podatkov [°C]
    - timestamp         : trenutni čas simulacije

    Če je mode_podatki_on = True:
    - T_supply_set se vzame iz T_predtok_podatki
    - ogrevalna krivulja se ne uporablja za določitev T_supply_set

    Če je mode_podatki_on = False:
    - T_supply_set se določi po stari logiki iz ogrevalne krivulje

    Opomba:
    - dT_set še vedno računamo iz obstoječe dT-logike, ker iz podatkov trenutno
      dobimo samo izračunano temperaturo predtoka, ne pa tudi povratka ali dT.
    """

    def __init__(
        self,
        cp=4200.0,
        T_return_min=20.0,
        T_break=10.0,
        T_supply_min=25.0,
        T_supply_max=90.0,
        dT_min=3.0,
        dT_max=30.0,
        mode_podatki_on=True,
    ):
        self.cp = float(cp)
        self.T_return_min = float(T_return_min)

        self.T_break = float(T_break)
        self.T_supply_min = float(T_supply_min)
        self.T_supply_max = float(T_supply_max)
        self.dT_min = float(dT_min)
        self.dT_max = float(dT_max)

        self.mode_podatki_on = bool(mode_podatki_on)

        # ==========================================================
        # PARAMETRI OGREVALNIH KRIVULJ
        #
        # Oblika:
        # T_supply_set = a_supply * T_amb + b_supply
        # dT_set       = a_dT     * T_amb + b_dT
        #
        # Za vsak režim imamo:
        # - "low"  : T_amb <= T_break
        # - "high" : T_amb >  T_break
        # ==========================================================
        self.curves = {
            "weekday_03_04": {
                "low": {
                    "a_supply": -0.54,
                    "b_supply": 47.05,
                    "a_dT": -0.10,
                    "b_dT": 11.0,
                },
                "high": {
                    "a_supply": -2.0,
                    "b_supply": 65.0,
                    "a_dT": -0.20,
                    "b_dT": 12.0,
                },
            },
            "weekday_04_16": {
                "low": {
                    "a_supply": -0.35,
                    "b_supply": 50.7,
                    "a_dT": -0.15,
                    "b_dT": 14.0,
                },
                "high": {
                    "a_supply": -2.6,
                    "b_supply": 73.2,
                    "a_dT": -0.25,
                    "b_dT": 15.0,
                },
            },
            "weekday_16_18": {
                "low": {
                    "a_supply": -0.35,
                    "b_supply": 47.50,
                    "a_dT": -0.12,
                    "b_dT": 12.5,
                },
                "high": {
                    "a_supply": -2.12,
                    "b_supply": 65.25,
                    "a_dT": -0.22,
                    "b_dT": 13.5,
                },
            },
            "weekday_18_03": {
                "low": {
                    "a_supply": -0.37,
                    "b_supply": 44.67,
                    "a_dT": -0.10,
                    "b_dT": 10.5,
                },
                "high": {
                    "a_supply": -2.0,
                    "b_supply": 61.0,
                    "a_dT": -0.18,
                    "b_dT": 11.5,
                },
            },
            "weekend": {
                "low": {
                    "a_supply": -0.36,
                    "b_supply": 44.73,
                    "a_dT": -0.12,
                    "b_dT": 11.0,
                },
                "high": {
                    "a_supply": -1.82,
                    "b_supply": 59.3,
                    "a_dT": -0.22,
                    "b_dT": 12.5,
                },
            },
        }

    def _clip(self, x, x_min, x_max):
        return float(np.clip(float(x), float(x_min), float(x_max)))

    def _get_mode(self, timestamp):
        """
        Določi aktivni režim glede na čas.

        Režimi:
        - med tednom:
            03-04
            04-16
            16-18
            18-03
        - vikend:
            weekend
        """

        if not isinstance(timestamp, pd.Timestamp):
            timestamp = pd.Timestamp(timestamp)

        is_weekend = timestamp.weekday() >= 5
        hour = timestamp.hour + timestamp.minute / 60.0 + timestamp.second / 3600.0

        if is_weekend:
            return "weekend"

        if 3.0 <= hour < 4.0:
            return "weekday_03_04"
        elif 4.0 <= hour < 16.0:
            return "weekday_04_16"
        elif 16.0 <= hour < 18.0:
            return "weekday_16_18"
        else:
            return "weekday_18_03"

    def heating_curve(self, timestamp, T_amb):
        """
        Na podlagi časa in zunanje temperature določimo:
        - aktivni režim,
        - želen predtok [°C],
        - želeno delta_T [°C]
        """

        mode = self._get_mode(timestamp)

        if T_amb <= self.T_break:
            branch = "low"
        else:
            branch = "high"

        pars = self.curves[mode][branch]

        T_supply_set = pars["a_supply"] * T_amb + pars["b_supply"]
        dT_set = pars["a_dT"] * T_amb + pars["b_dT"]

        T_supply_set = self._clip(T_supply_set, self.T_supply_min, self.T_supply_max)
        dT_set = self._clip(dT_set, self.dT_min, self.dT_max)

        return T_supply_set, dT_set, mode, branch

    def evaluate(self, P_load_kW, T_amb, T_supply, T_predtok_podatki, timestamp):
        """
        Izračun odjema.

        Če je self.mode_podatki_on == True:
        - T_supply_set uporabimo iz T_predtok_podatki
        - ogrevalna krivulja ne določa več predtoka

        Če je self.mode_podatki_on == False:
        - T_supply_set se računa po stari ogrevalni krivulji
        """

        P_load_kW = float(P_load_kW)
        T_amb = float(T_amb)
        T_supply = float(T_supply)

        # ==========================================================
        # 1) ŽELENA TEMPERATURA PREDTOKA IN dT_set
        # ==========================================================

        if self.mode_podatki_on:
            # Predtok vzamemo neposredno iz podatkov.
            T_supply_set = float(T_predtok_podatki)
            T_supply_set = self._clip(
                T_supply_set,
                self.T_supply_min,
                self.T_supply_max,
            )

            # dT_set še vedno potrebujemo za izračun povratka in masnega toka.
            # Ker iz podatkov trenutno nimamo dT/povratka, uporabimo samo dT-del
            # stare režimske logike.
            mode_curve = self._get_mode(timestamp)

            if T_amb <= self.T_break:
                branch = "low"
            else:
                branch = "high"

            pars = self.curves[mode_curve][branch]

            dT_set = pars["a_dT"] * T_amb + pars["b_dT"]
            dT_set = self._clip(dT_set, self.dT_min, self.dT_max)

            mode = "podatki_predtok"

        else:
            # Stara logika: predtok in dT iz ogrevalne krivulje.
            T_supply_set, dT_set, mode, branch = self.heating_curve(
                timestamp,
                T_amb,
            )

        # ==========================================================
        # 2) NI ODJEMA
        # ==========================================================

        if P_load_kW <= 0.0:
            return (
                0.0,
                0.0,
                T_supply,
                T_supply,
                T_supply_set,
                dT_set,
                mode,
                branch,
            )

        # ==========================================================
        # 3) DEJANSKI PREDTOK SISTEMA
        # ==========================================================

        # Dejanski predtok v objekte je trenutna temperatura razdelilnika.
        # T_supply_set je samo cilj regulacije.
        T_supply_used = T_supply

        # Ciljni povratek glede na dT_set.
        T_return_target = T_supply_used - dT_set

        # Povratek ne sme pasti pod minimalno dovoljeno vrednost.
        T_return_used = max(T_return_target, self.T_return_min)

        # Dejanski dT.
        dT_used = T_supply_used - T_return_used

        # Varnost pred premajhnim ali negativnim dT.
        if dT_used < self.dT_min:
            dT_used = self.dT_min
            T_return_used = T_supply_used - dT_used

        if dT_used <= 1e-9:
            return (
                0.0,
                0.0,
                T_supply_used,
                T_return_used,
                T_supply_set,
                dT_set,
                mode,
                branch,
            )

        # ==========================================================
        # 4) MASNI TOK IN DEJANSKO ODDANA MOČ
        # ==========================================================

        m_load = (P_load_kW * 1000.0) / (self.cp * dT_used)

        Q_delivered_kW = m_load * self.cp * dT_used / 1000.0

        return (
            m_load,
            Q_delivered_kW,
            T_supply_used,
            T_return_used,
            T_supply_set,
            dT_set,
            mode,
            branch,
        )