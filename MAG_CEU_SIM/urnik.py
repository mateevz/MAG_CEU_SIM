import pandas as pd
import numpy as np


class TankSchedule:
    """
    Urnik ciljnega polnjenja / praznjenja tanka.

    Ideja:
    - glede na timestamp določimo, ali je delovnik ali vikend
    - iz ustreznega profila odčitamo ciljno napolnjenost tanka
    - ciljna napolnjenost je podana kot relativna višina 0..1

    Konvencija:
    - 0.0 = tank je "prazen"
    - 1.0 = tank mora biti poln do vrha

    Po želji lahko iz relativne višine vrnemo tudi:
    - indeks plasti
    - višino napolnjenosti v metrih
    """

    def __init__(
        self,
        weekday_profile=None,
        weekend_profile=None,
        N_layers=100,
        default_fill=0.1,
    ):
        self.N_layers = int(N_layers)
        self.default_fill = float(default_fill)
        self.urnik_active = False  # Flag to indicate if urnik is currently active

        if self.N_layers < 2:
            raise ValueError("N_layers mora biti vsaj 2.")

        if not (0.0 <= self.default_fill <= 1.0):
            raise ValueError("default_fill mora biti med 0 in 1.")

        # ==========================================================
        # DEFAULT PROFILI
        # Vsak interval je:
        # (zacetna_ura, koncna_ura, target_fill)
        # ==========================================================
        #TODO: prestavit v main.py---za daljša obdobja mogoče celo da bere iz txt/csv
        if weekday_profile is None:
            weekday_profile = [
                
                (0.0, 6.0, 0.5)
                ,
            ]

        if weekend_profile is None:
            weekend_profile = []

        self.weekday_profile = self._validate_profile(weekday_profile, "weekday_profile")
        self.weekend_profile = self._validate_profile(weekend_profile, "weekend_profile")

    def _validate_profile(self, profile, name):
        """
        Preverimo:
        - da je vsak interval oblike (start_h, end_h, target_fill)
        - da so ure med 0 in 24
        - da je end_h > start_h
        - da je target_fill med 0 in 1
        """
        cleaned = []

        for item in profile:
            if len(item) != 3:
                raise ValueError(
                    f"{name}: vsak element mora biti oblike (start_h, end_h, target_fill)."
                )

            start_h, end_h, target_fill = item

            start_h = float(start_h)
            end_h = float(end_h)
            target_fill = float(target_fill)

            if not (0.0 <= start_h <= 24.0):
                raise ValueError(f"{name}: start_h mora biti med 0 in 24.")
            if not (0.0 <= end_h <= 24.0):
                raise ValueError(f"{name}: end_h mora biti med 0 in 24.")
            if end_h <= start_h:
                raise ValueError(f"{name}: end_h mora biti večji od start_h.")
            if not (0.0 <= target_fill <= 1.0):
                raise ValueError(f"{name}: target_fill mora biti med 0 in 1.")

            cleaned.append((start_h, end_h, target_fill))

        return cleaned

    def _to_timestamp(self, timestamp):
        if isinstance(timestamp, pd.Timestamp):
            return timestamp
        return pd.Timestamp(timestamp)

    def _get_hour(self, timestamp):
        timestamp = self._to_timestamp(timestamp)
        return (
            timestamp.hour
            + timestamp.minute / 60.0
            + timestamp.second / 3600.0
        )

    def _is_weekend(self, timestamp):
        timestamp = self._to_timestamp(timestamp)
        return timestamp.weekday() >= 5

    def _select_profile(self, timestamp):
        if self._is_weekend(timestamp):
            return self.weekend_profile, "weekend"
        return self.weekday_profile, "weekday"

    def get_target_fill(self, timestamp):
        """
        Vrne:
        - target_fill ... relativna ciljna napolnjenost 0..1
        - profile_name ... weekday / weekend

        Če trenutna ura ne pade v noben interval, vrne default_fill.
        """
        hour = self._get_hour(timestamp)
        profile, profile_name = self._select_profile(timestamp)

        for start_h, end_h, target_fill in profile:
            if start_h <= hour < end_h:
                self.urnik_active = True
                return float(target_fill), profile_name
            
        self.urnik_active = False

        return self.default_fill, profile_name

    def get_target_layer_index(self, timestamp):
        """
        Vrne indeks plasti do kam mora biti tank napolnjen.

        Konvencija:
        - 0 = vrh
        - N_layers - 1 = dno

        Interpretacija:
        - target_fill = 1.0 -> napolnjen do dna
        - target_fill = 0.5 -> napolnjena približno zgornja polovica
        """
        target_fill, profile_name = self.get_target_fill(timestamp)

        n_filled = int(np.round(target_fill * self.N_layers))
        n_filled = max(0, min(self.N_layers, n_filled))

        if n_filled == 0:
            layer_idx = -1
        else:
            layer_idx = n_filled - 1

        return layer_idx, target_fill, profile_name

    def get_target_height_m(self, timestamp, H_total):
        """
        Vrne ciljno višino napolnjenosti v metrih.
        """
        H_total = float(H_total)
        if H_total <= 0.0:
            raise ValueError("H_total mora biti > 0.")

        target_fill, profile_name = self.get_target_fill(timestamp)
        h_target = target_fill * H_total

        return float(h_target), target_fill, profile_name

    def print_profile(self):
        print("\n=== WEEKDAY PROFILE ===")
        if len(self.weekday_profile) == 0:
            print(f"ni definiranih intervalov -> default_fill = {self.default_fill:.2f}")
        else:
            for start_h, end_h, target_fill in self.weekday_profile:
                print(f"{start_h:>5.1f} - {end_h:>5.1f}  -->  {target_fill:.2f}")

        print("\n=== WEEKEND PROFILE ===")
        if len(self.weekend_profile) == 0:
            print(f"ni definiranih intervalov -> default_fill = {self.default_fill:.2f}")
        else:
            for start_h, end_h, target_fill in self.weekend_profile:
                print(f"{start_h:>5.1f} - {end_h:>5.1f}  -->  {target_fill:.2f}")