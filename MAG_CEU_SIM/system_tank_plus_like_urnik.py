from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt  # type: ignore
import numpy as np
import pandas as pd

from boiler import KotelBiomasa
from kaskade import GasCascade
from kontroler_ventilov import Ventili_PID
from kontroler_tanka import TankPID
from load_copy import Odjem
from razdelilnik import Razdelilnik
from read import load_simulation_input
from soproizvodnja import Soproizvodnja
from tank_clanek import StratifiedTankClank
from urnik import TankSchedule


class System:
    """
    Sistem z režimskim avtomatom.

    URNIK_FILL:
        Urnik je aktiven.
        PID tanka lovi temperaturo ciljne plasti.
        Zalogovnik se ne sme neto prazniti bolj, kot ga polnijo viri.
        Odprtost tanka je omejena tudi zato, da ne pregreje razdelilnika.

    TANK_ONLY_DELIVERY:
        Urnik ni aktiven, tank ima dovolj energije.
        Kaskadni PID ostane živ, ampak fizični izhod kaskade se ne uporabi.
        Razdelilnik vidi povratno oziroma ohlajeno temperaturo kaskadnega kraka.

    TANK_PLUS_CASCADE_DELIVERY:
        Urnik ni aktiven, tank nima dovolj energije.
        Deluje podobno kot URNIK_FILL, le da PID tanka lovi plast 0.1
        proti trenutnemu setpointu razdelilnika, kaskada pa dogreva drugi krak.
    """

    def __init__(
        self,
        t_s,
        tank_params,
        boiler_params,
        cogen_params,
        load_params,
        kaskade_params=None,
        tank_pid_params=None,
        tank_pid_params_1=None,
        cp=4200.0,
        sim_hours=24.0,
        y1_max_active=0.9,
        file_name="input_zalogovnik_2026_01_04_06_to_2026_01_17_2359.csv",
    ):
        self.t_s = float(t_s)
        self.cp = float(cp)
        self.sim_hours = float(sim_hours)
        self.y1_max_active = float(y1_max_active)


        # =========================
        # NASTAVITVE REGULACIJE
        # =========================

        self.control_mode = "TANK_PLUS_CASCADE_DELIVERY"
        self.prev_control_mode = self.control_mode

        
        self.last_y_tank = 0.0
        self.urnik_target_reached = False
        self.tank_energy_control = False

        #čas preklopa med PID-i, da se izognemo sunkom pri preklopu zaradi različnih integralov in izhodov PID-jev.
        self.transfer_time_s = 600.0
        self.transfer_active = False
        self.transfer_timer_s = 0.0
        self.transfer_start_y = 0.0

        # Zakasnitev izklopa kaskade po preklopu v TANK_ONLY_DELIVERY.
        # Režim se takoj preklopi v TANK_ONLY_DELIVERY, vendar kaskada
        # še nekaj časa fizično pomaga drugemu kraku. Po preteku timerja
        # se kaskada izklopi.
        self.tank_only_delay_s = 30.0 * 60.0
        self.tank_only_delay_timer_s = 0.0

        # Omejitev odpiranja ventila zalogovnika v začetku TANK_ONLY_DELIVERY.
        # Namen: prepreči temperaturni pik zaradi skoka y_tank ob preklopu
        # iz TANK_PLUS_CASCADE_DELIVERY v TANK_ONLY_DELIVERY.
        self.tank_only_open_max_step = 0.05
        self.tank_only_open_fast_step = 0.015
        self.tank_only_fast_error_K = 0.50

        #Histereza za doseganje cilja urnika. Ko vstopimo v URNIK_FILL, cilj je dosežen, ko temperatura ciljne plasti preseže target_temp_fill. Ko je cilj dosežen, ostane dosežen, dokler temperatura ne pade pod (target_temp_fill - target_hysteresis_K).
        self.target_hysteresis_K = 2.0

        #spomin sistema koliko ima kaskada izhodno temperaturo v prejšnem koraku
        self.T_kaskade_before = 20.0


        # =========================
        # URNIK_FILL PREVZEM KASKADE
        # =========================
        # Ko vstopimo v URNIK_FILL, tank ne sme zapreti hitreje,
        # kot lahko kaskada termično prevzame razdelilnik.
        self.urnik_fill_close_max_step = 0.001  #spremenjeno iz 0.002
        self.urnik_fill_cascade_ready_margin_K = 0.5

        tank_params = dict(tank_params or {})
        boiler_params = dict(boiler_params or {})
        cogen_params = dict(cogen_params or {})
        load_params = dict(load_params or {})
        kaskade_params = dict(kaskade_params or {})
        tank_pid_params = dict(tank_pid_params or {})
        tank_pid_params_1 = dict(tank_pid_params_1 or {})

        if "dt" not in tank_params:
            tank_params["dt"] = self.t_s
        if "t_s" not in boiler_params:
            boiler_params["t_s"] = self.t_s
        if "t_s" not in cogen_params:
            cogen_params["t_s"] = self.t_s

        allowed_kaskade = {
            "dt",
            "kp",
            "ki",
            "kd",
            "tau",
            "T_max",
            "T_out_init",
            "P_max_kW",
            "cp",
        }
        kaskade_clean = {k: v for k, v in kaskade_params.items() if k in allowed_kaskade}
        if "dt" not in kaskade_clean:
            kaskade_clean["dt"] = self.t_s

        self.tank = StratifiedTankClank(**tank_params)
        self.kotel = KotelBiomasa(**boiler_params)
        self.cogen = Soproizvodnja(**cogen_params)
        self.odjem = Odjem(**load_params)
        self.urnik = TankSchedule()

        self.pid = Ventili_PID(**tank_pid_params)
        self.pid_tank = TankPID(**tank_pid_params_1)
        self.kaskade = GasCascade(**kaskade_clean)

        self.razdelilnik = Razdelilnik(volumen=250.0, T_init=20.0, rho=1.0)
        
        #Branje vhodnih podatkov
        file_path = Path(file_name)
        if not file_path.exists():
            alt = Path("/mnt/data") / file_name
            if alt.exists():
                file_path = alt

        (
            self.N_steps,
            self.t_start,
            self.t_end,
            self.time_arr,
            self.t_sim_s_arr,
            self.P_load_arr,
            self.T_amb_arr,
            self.T_predtok_objekti_arr,
        ) = load_simulation_input(str(file_path))

        #spomin stanja zalogovnika
        self.T_layers_current = np.asarray(self.tank.T_old, dtype=float).copy()
        self.tank.T_old = self.T_layers_current.copy()
        self.tank.T = self.T_layers_current.copy()
        #spomin stanja razdelilnika
        self.T_razdelilnik_before = float(self.razdelilnik.T)

        self._init_storage()

    # ============================================================
    # STORAGE
    # ============================================================
    #podakti ki se shranjujejo skozi simulacijo za kasnejšo analizo in plotanje
    def _init_storage(self):
        self.results = {
            "time": [],
            "P_load_kW": [],
            "Q_delivered_kW": [],
            "Q_boiler_kW": [],
            "Q_cogen_kW": [],
            "T_amb": [],
            "T_supply_set": [],
            "T_supply_mix": [],
            "T_supply_tank_top": [],
            "T_return": [],
            "T_bottom": [],
            "dT_set": [],
            "m_load": [],
            "m_tank": [],
            "m_kaskade": [],
            "m_source_total": [],
            "y_tank": [],
            "y2_cascade": [],
            "tank_enabled": [],
            "mode": [],
            "branch": [],
            "control_mode": [],
            "T_kaskade_out": [],
            "T_source_out": [],
            "Q_tank_kW": [],
            "Q_cascade_kW": [],
            "Q_total_kW": [],
            "N_bt_in": [],
            "N_ts_in": [],
            "T_urnik": [],
            "target_fill": [],
            "layer_idx": [],
            "urnik_target_reached": [],
            "transfer_active": [],
        }
        self.T_layers_arr = []

    def _store(self, **kwargs):
        for key, value in kwargs.items():
            if key in self.results:
                self.results[key].append(value)

    # ============================================================
    # BASIC HELPERS
    # ============================================================

    def _clip01(self, x):
        return float(np.clip(float(x), 0.0, 1.0))


    def _track_pid_to_output(self, pid, y_target, T_set=None, T_pv=None):
        """
        Prenos trenutne odprtosti ventila v PID.

        Namen:
        Ko preklopimo med PID-om tanka in PID-om razdelilnika, novi PID ne sme
        začeti iz starega integrala ali izhoda 0. Poskusimo ga nastaviti na
        trenutno dejansko odprtost ventila.
        """
        if pid is None:
            return

        y_target = self._clip01(y_target)

        for method_name in ("track", "set_output", "reset_to_output"):
            if hasattr(pid, method_name):
                try:
                    getattr(pid, method_name)(y_target)
                    break
                except Exception:
                    pass

        for name in ("u", "output", "y", "y_prev", "last_output"):
            if hasattr(pid, name):
                try:
                    setattr(pid, name, y_target)
                except Exception:
                    pass

        if T_set is not None and T_pv is not None:
            error = float(T_set) - float(T_pv)

            reverse = bool(
                getattr(pid, "reverse", False)
                or getattr(pid, "reverse_acting", False)
                or getattr(pid, "reverse_action", False)
            )
            if reverse:
                error = -error

            kp = float(getattr(pid, "kp", 0.0))
            ki = float(getattr(pid, "ki", 0.0))

            if abs(ki) > 1e-12:
                integral_target = (y_target - kp * error) / ki
                for name in ("integral", "I", "i_term"):
                    if hasattr(pid, name):
                        try:
                            setattr(pid, name, integral_target)
                        except Exception:
                            pass

            for name in ("prev_error", "previous_error", "last_error", "e_prev"):
                if hasattr(pid, name):
                    try:
                        setattr(pid, name, error)
                    except Exception:
                        pass

    def _reset_pid_to_output(self, pid, y_current):
        self._track_pid_to_output(pid, y_current)

    # ============================================================
    # SOURCE CONTROLLERS
    # ============================================================

    def controller_boiler(self, T_BH3, T_bottom):
        if T_BH3 < 40.0:
            self.kotel.set_state(True)
        elif T_bottom > 70.0:
            self.kotel.set_state(False)

    def controller_cogen(self, T_BH3, T_bottom):
        if T_BH3 < 70.0:
            self.cogen.set_state(True)
        elif T_bottom > 55.0:
            self.cogen.set_state(False)

    def _safe_source_output(self, unit, Q_available_kW, T_bottom):
        if Q_available_kW <= 1e-9:
            return 0.0, float(T_bottom)

        dT = max(float(unit.T_out_bm) - float(T_bottom), 1.0)
        m_source = Q_available_kW * 1000.0 / (self.cp * dT)

        return float(max(m_source, 0.0)), float(unit.T_out_bm)

    def _mix_sources(self, m1, T1, m2, T2):
        m_total = float(m1 + m2)

        if m_total <= 1e-12:
            return 0.0, float(max(T1, T2))

        T_mix = (m1 * T1 + m2 * T2) / m_total
        return m_total, float(T_mix)

    def limit_net_energy_tank(self, m_source, m_load,y_raw):
        """Ma tle je dost simpl logika, da ne mormo praznt več tanka kot ga polnima(stanje urnika)"""
        if m_load <= 1e-9:
            return 0.0

        y1= float(m_source) / float(m_load)
        return max(0.1, min(y1, y_raw,0.9))
    
    def limit_razdelilnik_overheat(self, T_top, T_supply_set, T_kaskade_out, y_raw):
        """Ma tle je dost simpl logika, da ne mormo pregrevat razdelilnika"""
        T_limit = float(T_supply_set + 0.5)

        y1 = (T_limit-T_kaskade_out) / (T_top - T_kaskade_out)
        #MAL ZMEDENO MOGOČ, AMPAK UBISTVU ZBEREMO NAJMANJŠE ZRAVEN PA ŠE UPOŠTEVAMO NAJMANJŠO/NAJVEČJO ODPRTOST VENTILA
        return max(min(y1, y_raw,0.9), 0.1)

    # ============================================================
    # TANK AND DISTRIBUTOR LOGIC
    # ============================================================

    def kontroler_tank(self, T_BH12, T_BH13, T_razdelilnik, T_supply_set):
        """
        Histereza za odločitev, ali ima tank dovolj energije.

        Logika:
        - če je T_BH12 prenizka, tank izklopimo
        - če je T_BH13 dovolj visoka, tank vklopimo
        - če smo vmes, ohranimo prejšnje stanje
        """

        if T_BH12 > T_supply_set:
            self.tank_energy_control = True
        else:
            self.tank_energy_control = False

        return self.tank_energy_control

    def razdelilnik_preverba(self, T_supply_set, T_razdelilnik_before):
        if T_razdelilnik_before < T_supply_set - 2.0:
            return False
        if T_razdelilnik_before > T_supply_set + 2.0:
            return False
        return True

    def _update_urnik_target_state(self, urnik_active, T_urnik):
        """
        Histereza za dosežen cilj urnika.
        To stanje shranjujemo za diagnostiko, ne izbira več posebnih režimov.
        """
        if not urnik_active:
            self.urnik_target_reached = False
            return False

        if not self.urnik_target_reached:
            if float(T_urnik) >= self.target_temp_fill:
                self.urnik_target_reached = True
        else:
            if float(T_urnik) <= self.target_temp_fill - self.target_hysteresis_K:
                self.urnik_target_reached = False

        return self.urnik_target_reached


    def _finalize_y_tank(
        self,
        y_raw,
        active_pid,
        T_pid_set,
        T_pid_pv,
        control_mode,
        T_top,
        T_razdelilnik_before,
        T_supply_set,
        T_kaskade_for_limit,
        m_source_total,
        m_load,
    ):
        """
        Enotna obdelava izhoda ventila:
        1. clip 0..1
        2. omejitve v URNIK_FILL in TANK_PLUS_CASCADE_DELIVERY
        3. omejitev hitrosti zapiranja, če kaskada še ni pripravljena
        4. mehki prehod med PID-i
        5. rate limit
        6. tracking PID-a na dejanski izhod
        """
        y_target = self._clip01(y_raw)

        if control_mode in ("URNIK_FILL", "TANK_PLUS_CASCADE_DELIVERY"):

            Y1_q= self.limit_net_energy_tank(
                m_source=m_source_total,
                m_load=m_load,
                y_raw=y_target,
            )

            y_target = self.limit_razdelilnik_overheat(
                T_top=T_top,
                T_supply_set=T_supply_set,
                T_kaskade_out=T_kaskade_for_limit,
                y_raw=Y1_q,
            )
            

            cascade_not_ready = (
                T_kaskade_for_limit
                < T_supply_set - self.urnik_fill_cascade_ready_margin_K
            )

            if cascade_not_ready:
                y_min_due_to_close_rate = (
                    self.last_y_tank - self.urnik_fill_close_max_step
                )
                y_target = max(y_target, self._clip01(y_min_due_to_close_rate))
        
        if self.transfer_active:
            self.transfer_timer_s += self.t_s
            alpha = self._clip01(self.transfer_timer_s / self.transfer_time_s)
            y_target = (1.0 - alpha) * self.transfer_start_y + alpha * y_target

            if alpha >= 1.0:
                self.transfer_active = False
        

        # TANK_ONLY_DELIVERY uporablja PID razdelilnika. Ob preklopu iz
        # TANK_PLUS_CASCADE_DELIVERY lahko ta PID zahteva precej večji y_tank,
        # ker kaskadni oziroma povratni krak ne prispeva več enako toplote.
        # Če ventil zalogovnika skoči prehitro navzgor, vroč vrh tanka naredi
        # temperaturni pik na razdelilniku. Zato v času zakasnitve kaskade
        # omejimo samo hitrost ODPIRANJA y_tank. Zapiranja ne omejujemo.
        if control_mode == "TANK_ONLY_DELIVERY":
            tank_only_transition_active = (
                self.tank_only_delay_timer_s <= self.tank_only_delay_s
            )

            if tank_only_transition_active:
                error_dist = float(T_supply_set) - float(T_razdelilnik_before)

                if error_dist > self.tank_only_fast_error_K:
                    max_open_step = self.tank_only_open_fast_step
                else:
                    max_open_step = self.tank_only_open_max_step

                y_open_limited = self.last_y_tank + max_open_step
                y_target = min(y_target, self._clip01(y_open_limited))



        self._track_pid_to_output(
            active_pid,
            y_target,
            T_set=T_pid_set,
            T_pv=T_pid_pv,
        )

        self.last_y_tank = y_target
        return y_target

    # ============================================================
    # MODE SELECTION
    # ============================================================

    def _select_control_mode(self, urnik_active, tank_enabled):
        old_mode = self.control_mode

        if urnik_active:
            new_mode = "URNIK_FILL"
        else:
            if tank_enabled:
                new_mode = "TANK_ONLY_DELIVERY"
            else:
                new_mode = "TANK_PLUS_CASCADE_DELIVERY"

        if new_mode != old_mode:
            self._on_mode_change(old_mode, new_mode)

        self.prev_control_mode = old_mode
        self.control_mode = new_mode

        return new_mode

    def _on_mode_change(self, old_mode, new_mode):
        """
        Preklop med tremi režimi.

        URNIK_FILL uporablja PID tanka.
        TANK_PLUS_CASCADE_DELIVERY uporablja isti PID tanka, vendar lovi plast 0.1
        proti trenutnemu T_supply_set.
        TANK_ONLY_DELIVERY uporablja PID razdelilnika.

        Pri preklopu novi PID prevzame zadnjo dejansko vrednost y_tank.
        """

        y_now = self._clip01(self.last_y_tank)

        if new_mode == "TANK_ONLY_DELIVERY":
            self.tank_only_delay_timer_s = 0.0
        elif old_mode == "TANK_ONLY_DELIVERY":
            self.tank_only_delay_timer_s = 0.0

        if new_mode in ("URNIK_FILL", "TANK_PLUS_CASCADE_DELIVERY"):
            self._reset_pid_to_output(self.pid_tank, y_now)

            if old_mode == "URNIK_FILL" and new_mode == "TANK_PLUS_CASCADE_DELIVERY":
                self.transfer_active = True
                self.transfer_timer_s = 0.0
                self.transfer_start_y = y_now
            else:
                self.transfer_active = False
                self.transfer_timer_s = 0.0
                self.transfer_start_y = y_now
        else:
            self._reset_pid_to_output(self.pid, y_now)

            if old_mode == "URNIK_FILL":
                self.transfer_active = True
                self.transfer_timer_s = 0.0
                self.transfer_start_y = y_now
            else:
                self.transfer_active = False
                self.transfer_timer_s = 0.0
                self.transfer_start_y = y_now

        if new_mode == "TANK_ONLY_DELIVERY":
            self.kaskade.set_state(False)

    # ============================================================
    # STEP
    # ============================================================

    def step(self, step_idx, t_now, P_load, T_amb, T_predtok_podatki):
        T_old = np.asarray(self.T_layers_current, dtype=float).copy()

        T_top_before = float(T_old[0])
        T_bottom_before = float(T_old[-1])

        #kličemo urnik, da vidmo kje smo v urniku in kakšna je ciljna plast, ki jo moramo loviti. T_urnik je temperatura ciljne plasti, ki jo moramo loviti, da dosežemo cilj urnika.
        layer_idx, target_fill, profile_name = self.urnik.get_target_layer_index(t_now)
        T_urnik = float(T_old[layer_idx]) if layer_idx >= 0 else float(T_old[-1])

        # Plast 0.1 od vrha. T_old[0] je vrh, zato je to zgornjih približno 10 %.
        layer_01_idx = int(np.clip(np.round(0.10 * self.tank.N), 0, self.tank.N - 1))
        T_layer_01 = float(T_old[layer_01_idx])

        #Temperaturne plasti za regulacijo
        T_BH12 = float(T_old[int(np.round(0.15 * self.tank.N))])
        T_BH13 = float(T_old[int(np.round(0.25 * self.tank.N))])
        T_BH3 = float(T_old[int(0.6 * self.tank.N - 1)]) #temepraturna plast za vklop kogeneracije in kotla - nekje okoli 60 % od vrha

        #preverimo a so viri odprti
        self.controller_boiler(T_BH3, T_bottom_before)
        self.controller_cogen(T_BH3, T_bottom_before)

        #preverimo koliko toplote lahko dobimo iz virov glede na njihovo stanje in temperaturo tanka
        Q_available_boiler = float(self.kotel.step())
        Q_available_cogen = float(self.cogen.step())

        #izračunamo masne pretoke in temperature iz virov, ki gredo proti zalogovniku
        m_source_boiler, T_boiler_out = self._safe_source_output(
            self.kotel,
            Q_available_boiler,
            T_bottom_before,
        )

        m_source_cogen, T_cogen_out = self._safe_source_output(
            self.cogen,
            Q_available_cogen,
            T_bottom_before,
        )
        #zmešamo izstope iz virov v en skupni masni pretok in temperaturo, ki gre proti zalogovniku
        m_source_total, T_source_out = self._mix_sources(
            m_source_boiler,
            T_boiler_out,
            m_source_cogen,
            T_cogen_out,
        )
        #izračun odjema in ostalih parametrov glede na model odjema
        (
            m_load,
            Q_delivered_kW,
            T_supply_used_prev,
            T_return,
            T_supply_set,
            dT_set,
            mode,
            branch,
        ) = self.odjem.evaluate(
            P_load,
            T_amb,
            self.T_razdelilnik_before,
            T_predtok_podatki,
            t_now,
        )
        #nastavimo ciljno temperaturo za urnik, ki jo bomo lovili v regulaciji tanka. Če urnik ni aktiven, to nima vpliva na regulacijo, ker se cilj urnika ne uporablja.
        self.target_temp_fill = T_supply_set
        
        m_load = float(max(m_load, 0.0))#clip
        T_return = float(T_return)
        T_supply_set = float(T_supply_set)

        #a laufa tank ali ne///čudne histereze
        tank_enabled = self.kontroler_tank(
            T_BH12,
            T_BH13,
            self.T_razdelilnik_before,
            T_supply_set,
        )
        #
        razdelilnik_ok = self.razdelilnik_preverba(
            T_supply_set,
            self.T_razdelilnik_before,
        )

        #Diagnostika, urnika
        target_reached = self._update_urnik_target_state(
            urnik_active=bool(self.urnik.urnik_active),
            T_urnik=T_urnik,
        )

        #Preklopuje med režimi glede na stanje urnika in tanka
        control_mode = self._select_control_mode(
            urnik_active=bool(self.urnik.urnik_active),
            tank_enabled=tank_enabled,
        )

        #Inicializacija izhodov in drugih spremenljivk, ki jih bomo izračunali v nadaljevanju. 
        y_tank = 0.0
        y_kaskade = 0.0
        m_tank = 0.0
        m_kaskade = 0.0
        T_kaskade_out = float(self.T_kaskade_before)
        T_supply_mix = float(self.T_razdelilnik_before)
        cascade_on = False
        
        #Če ni odjema, potem ni odprtosti ventila, ni masnega pretoka skozi tank ali kaskado, in temperatura razdelilnika ostane enaka prejšnjemu koraku.
        
        if m_load <= 1e-9:
            self.kaskade.set_state(False)
            self.last_y_tank = 0.0
            self._track_pid_to_output(self.pid, 0.0)
            self._track_pid_to_output(self.pid_tank, 0.0)

            T_kaskade_out = float(self.T_kaskade_before)
            T_supply_mix = float(self.T_razdelilnik_before)

        else:
            if control_mode == "TANK_ONLY_DELIVERY":
                """
                Urnik ni aktiven, tank ima dovolj energije.

                V ta režim preklopimo takoj. Kaskado pa po preklopu
                še tank_only_delay_s sekund pustimo fizično vključeno,
                da pomaga drugemu kraku in da prehod ni sunkovit.

                Ko timer poteče, se kaskada izklopi in njen izhod se
                začne ohlajati proti T_return v modelu GasCascade.
                """

                cascade_hold_active = (
                    self.tank_only_delay_timer_s < self.tank_only_delay_s
                )

                if cascade_hold_active:
                    self.kaskade.set_state(True)
                    cascade_on = True
                    self.tank_only_delay_timer_s += self.t_s
                else:
                    self.kaskade.set_state(False)
                    cascade_on = False

                active_pid = self.pid
                T_pid_set = T_supply_set
                T_pid_pv = self.T_razdelilnik_before

                y_raw = self.pid.step_tank(
                    T_set=T_supply_set,
                    T_supply=self.T_razdelilnik_before,
                )

                T_kaskade_for_limit = self.T_kaskade_before

            elif control_mode == "TANK_PLUS_CASCADE_DELIVERY":
                """
                Urnik ni aktiven, tank nima dovolj energije.

                Deluje enako kot URNIK_FILL po strukturi regulacije:
                PID tanka določi delež tanka, kaskada dogreva drugi krak.
                Razlika je samo v merjeni plasti in setpointu:
                - URNIK_FILL lovi T_urnik proti target_temp_fill
                - TANK_PLUS_CASCADE lovi plast 0.1 proti T_supply_set
                """

                self.kaskade.set_state(True)
                cascade_on = True

                active_pid = self.pid_tank
                T_pid_set = T_supply_set
                T_pid_pv = T_layer_01

                y_raw = self.pid_tank.step_tank(
                    T_supply=T_supply_set,
                    T_set=T_layer_01,
                )

                T_kaskade_for_limit = self.T_kaskade_before

            elif control_mode == "URNIK_FILL":
                """
                Urnik je aktiven.

                Te logike ne spreminjamo.
                PID tanka lovi T_urnik proti target_temp_fill.
                Kaskada je vklopljena in fizično pokriva drugi krak.
                """

                self.kaskade.set_state(True)
                cascade_on = True

                active_pid = self.pid_tank
                T_pid_set = self.target_temp_fill
                T_pid_pv = T_urnik

                y_raw = self.pid_tank.step_tank(
                    T_supply=self.target_temp_fill,
                    T_set=T_urnik,
                )

                T_kaskade_for_limit = self.T_kaskade_before

            else:
                raise RuntimeError(f"Neznan control_mode: {control_mode}")

            y_tank = self._finalize_y_tank(
                y_raw=y_raw,
                active_pid=active_pid,
                T_pid_set=T_pid_set,
                T_pid_pv=T_pid_pv,
                control_mode=control_mode,
                T_top=T_top_before,
                T_razdelilnik_before=self.T_razdelilnik_before,
                T_supply_set=T_supply_set,
                T_kaskade_for_limit=T_kaskade_for_limit,
                m_source_total=m_source_total,
                m_load=m_load,
            )

            y_kaskade = self._clip01(1.0 - y_tank)

            m_tank = float(y_tank * m_load)
            m_kaskade = float(y_kaskade * m_load)

            # ------------------------------------------------------------
            # Kaskadni PID se kliče v vseh režimih z odjemom.
            # V TANK_ONLY_DELIVERY je fizično aktiven samo med
            # tank_only_delay_s zakasnitvijo po preklopu; po tem ga
            # GasCascade zaradi set_state(False) ohlaja proti T_return.
            # ------------------------------------------------------------

            T_kaskade_pid_out = self.kaskade.step(
                T_set=T_supply_set,
                y2_set=y_kaskade,
                T_supply=self.T_razdelilnik_before,
                T_return=T_return,
                T_max=T_supply_set,
                m_kaskade=m_kaskade,
            )

            T_kaskade_pid_out = float(T_kaskade_pid_out)


            T_kaskade_out = T_kaskade_pid_out
            if T_kaskade_out < T_return: #tukaj je to pomembno, ker se zgodi lahko negativna moč kaskade
                #TODO: neki je tle narobe z prejšnim in trenutnim korakom za kaskado---posledica so bile negativne moči---diagnostika
                T_kaskade_out = float(T_return)
            
            #mešanje razdelilnika
            T_supply_mix = self.razdelilnik.mix(
                T_top_before,
                m_tank,
                m_kaskade,
                T_kaskade_out,
                self.t_s,
            )
            #shanjevanje prejšnjega stanja razdelilnika za naslednji korak 
            T_supply_mix = float(T_supply_mix)
            self.T_razdelilnik_before = T_supply_mix
        #pošljemo vse skupaj iz tanka v tank--zadnja stvar v koraku- tank se računa na koncu koraka
        tank_out = self.tank.step(
            T_old=T_old,
            T_bo_in=T_source_out,
            T_rt_in=T_return,
            m_bt=m_source_total,
            m_ts=m_tank,
            T_amb=self.tank.T_amb,
            dt=self.t_s,
        )

        #tukaj so shranjevanja, in računanje moči v tem koraku
        self.T_layers_current = np.asarray(tank_out["T_new"], dtype=float).copy()
        self.T_layers_arr.append(self.T_layers_current.copy())

        Q_tank_kW = (
            m_tank * self.cp * (T_top_before - T_return) / 1000.0
            if m_tank > 0.0
            else 0.0
        )

        Q_cascade_kW = (
            m_kaskade * self.cp * (float(T_kaskade_out) - T_return) / 1000.0
            if m_kaskade > 0.0
            else 0.0
        )
        #print (f"y1: {m_tank/m_load:.2f}, y_2: {m_kaskade/m_load:.2f}, ali je ena sploh: {(m_tank+m_kaskade)/m_load:.2f}")
        Q_total_kW = Q_tank_kW + Q_cascade_kW

        #prejšno stanje kaskade za naslednji korak- pomembno za omejitev hitrosti zapiranja v URNIK_FILL
        self.T_kaskade_before = float(T_kaskade_out)

        self._store(
            time=pd.Timestamp(t_now),
            P_load_kW=float(P_load),
            Q_delivered_kW=float(Q_delivered_kW),
            Q_boiler_kW=float(Q_available_boiler),
            Q_cogen_kW=float(Q_available_cogen),
            T_amb=float(T_amb),
            T_supply_set=float(T_supply_set),
            T_supply_mix=float(T_supply_mix),
            T_supply_tank_top=float(T_top_before),
            T_return=float(T_return),
            T_bottom=float(T_bottom_before),
            dT_set=float(dT_set),
            m_load=float(m_load),
            m_tank=float(m_tank),
            m_kaskade=float(m_kaskade),
            m_source_total=float(m_source_total),
            y_tank=float(y_tank),
            y2_cascade=float(y_kaskade),
            tank_enabled=bool(tank_enabled),
            mode=mode,
            branch=branch,
            control_mode=str(control_mode),
            T_kaskade_out=float(T_kaskade_out),
            T_source_out=float(T_source_out),
            Q_tank_kW=float(Q_tank_kW),
            Q_cascade_kW=float(Q_cascade_kW),
            Q_total_kW=float(Q_total_kW),
            N_bt_in=int(tank_out["N_bt_in"]),
            N_ts_in=int(tank_out["N_ts_in"]),
            T_urnik=float(T_urnik),
            target_fill=float(target_fill),
            layer_idx=int(layer_idx),
            urnik_target_reached=bool(target_reached),
            transfer_active=bool(self.transfer_active),
        )

    # ============================================================
    # RUN
    # ============================================================

    def run(self):
        self._init_storage()
        self.T_layers_arr = []

        self.T_layers_current = np.asarray(self.tank.T_old, dtype=float).copy()
        self.tank.T = self.T_layers_current.copy()

        self.T_razdelilnik_before = float(self.razdelilnik.T)
        self.T_kaskade_before = 20.0

        if hasattr(self.kaskade, "T_out"):
            self.kaskade.T_out = float(self.T_kaskade_before)

        self.control_mode = "TANK_PLUS_CASCADE_DELIVERY"
        self.prev_control_mode = self.control_mode
        self.last_y_tank = 0.0

        self.transfer_timer_s = 0.0
        self.transfer_active = False
        self.transfer_start_y = 0.0
        self.tank_only_delay_timer_s = 0.0

        self.urnik_target_reached = False
        self.tank_energy_control = False

        self._track_pid_to_output(self.pid, 0.0)
        self._track_pid_to_output(self.pid_tank, 0.0)

        for k in range(self.N_steps):
            self.step(
                step_idx=k,
                t_now=self.time_arr[k],
                P_load=self.P_load_arr[k],
                T_amb=self.T_amb_arr[k],
                T_predtok_podatki=self.T_predtok_objekti_arr[k],

            )

        self.T_layers_arr = np.asarray(self.T_layers_arr, dtype=float)
        self.results_df = pd.DataFrame(self.results)

        return self.results_df
    
        # ============================================================
    # ENERGY SUMMARY
    # ============================================================

    def print_energy_simple(self, accounting_start="2026-01-05 08:00:00"):
        """
        Izpiše samo energijo po elementih in delež.
        Simulacija se izvede normalno od začetka, seštevanje pa šele od accounting_start.
        """

        if not hasattr(self, "results_df"):
            raise RuntimeError("Najprej pokliči sim.run().")

        df = self.results_df.copy()
        df["time"] = pd.to_datetime(df["time"])

        df = df[df["time"] >= pd.Timestamp(accounting_start)].copy()

        if df.empty:
            raise RuntimeError("Po accounting_start ni podatkov.")

        dt_h = self.t_s / 3600.0

        elements = {
            "Kotel na sekance": "Q_boiler_kW",
            "Soproizvodnja": "Q_cogen_kW",
            "Zalogovnik": "Q_tank_kW",
            "Plinska kaskada": "Q_cascade_kW",
        }

        rows = []

        for name, col in elements.items():
            if col not in df.columns:
                continue

            power = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
            power = power.clip(lower=0.0)

            energy_kwh = power.sum() * dt_h

            rows.append({
                "Element": name,
                "Energija [kWh]": energy_kwh,
            })

        energy_df = pd.DataFrame(rows)

        total_kwh = energy_df["Energija [kWh]"].sum()

        if total_kwh > 0:
            energy_df["Delež [%]"] = energy_df["Energija [kWh]"] / total_kwh * 100.0
        else:
            energy_df["Delež [%]"] = 0.0

        energy_df.loc[len(energy_df)] = {
            "Element": "SKUPAJ",
            "Energija [kWh]": total_kwh,
            "Delež [%]": 100.0,
        }

        print("\n=== ENERGIJA PO ELEMENTIH ===")
        print(f"Seštevanje od: {accounting_start}")
        print(energy_df.round(2).to_string(index=False))

        return energy_df
    # ============================================================
    # PLOTS
    # ============================================================
    #TODO fajn bi blo to vse skp prestavit v ločen klas, manj bi smetil
    def plot(self):
        if not hasattr(self, "results_df"):
            raise RuntimeError("Najprej pokliči sim.run().")

        df = self.results_df

        fig, axes = plt.subplots(5, 1, figsize=(15, 16), sharex=True)

        axes[0].plot(df["time"], df["T_supply_set"], label="Želena temperatura")
        axes[0].plot(df["time"], df["T_supply_mix"], label="Temperatura razdelilnika")
        axes[0].plot(df["time"], df["T_supply_tank_top"], label="Temperatura vrha zalogovnika")
        axes[0].plot(df["time"], df["T_kaskade_out"], label="Temperatura kaskade")
        axes[0].plot(df["time"], df["T_return"], label="Povratna temperatura")
        axes[0].set_ylabel("T [°C]")
        axes[0].grid(True, alpha=0.3)
        axes[0].legend()
        axes[0].set_title("Temperature")

        axes[1].plot(df["time"], df["m_load"], label="Pretok odjema")
        axes[1].plot(df["time"], df["m_tank"], label="Pretok zalogovnika")
        axes[1].plot(df["time"], df["m_kaskade"], label="Pretok kaskade")
        axes[1].plot(df["time"], df["m_source_total"], label="Pretok polnjenja")
        axes[1].set_ylabel("m [kg/s]")
        axes[1].grid(True, alpha=0.3)
        axes[1].legend()
        axes[1].set_title("Masni tokovi")

        axes[2].plot(df["time"], df["y_tank"], label="y1_zalogovnik", linewidth=2)
        axes[2].plot(df["time"], df["y2_cascade"], label="y2_kaskada", linewidth=2)
        axes[2].set_ylabel("Odprtost ventila")
        axes[2].set_ylim(-0.1, 1.1)
        axes[2].grid(True, alpha=0.3)
        axes[2].legend()
        axes[2].set_title("Ventili")

        axes[3].plot(df["time"], df["P_load_kW"], label="Zahtevana moč")
        axes[3].plot(df["time"], df["Q_delivered_kW"], label="Dostavljena moč")
        axes[3].plot(df["time"], df["Q_boiler_kW"], label="Moč kotla")
        axes[3].plot(df["time"], df["Q_cogen_kW"], label="Moč kogeneracije")
        axes[3].plot(df["time"], df["Q_tank_kW"], label="Q tank")
        axes[3].plot(df["time"], df["Q_cascade_kW"], label="Q kaskada")
        axes[3].plot(df["time"], df["Q_total_kW"], label="Q skupaj", linewidth=2)
        axes[3].set_ylabel("P [kW]")
        axes[3].grid(True, alpha=0.3)
        axes[3].legend()
        axes[3].set_title("Moči sistema")

        mode_map = {
            "URNIK_FILL": 0,
            "TANK_ONLY_DELIVERY": 1,
            "TANK_PLUS_CASCADE_DELIVERY": 2,
        }

        mode_num = df["control_mode"].map(mode_map)

        axes[4].step(df["time"], mode_num, where="post", linewidth=2)
        axes[4].set_yticks([0, 1, 2])
        axes[4].set_yticklabels(
            [
                "URNIK_FILL",
                "TANK_ONLY",
                "TANK+CASCADE",
            ]
        )
        axes[4].grid(True, alpha=0.3)
        axes[4].set_title("Režim regulacije")

        fig.suptitle("Glavni poteki sistema")
        fig.tight_layout()

        return fig, axes
    
    def plot_valves_and_control_mode(
        self,
        start=None,
        end=None,
        save_path=None,
        dpi=300,
    ):
        """
        Word-friendly prikaz regulacije:
        - zgoraj odprtost ventilov,
        - spodaj izbran režim regulacije.

        Parametri:
        start : str ali None
            Začetek prikaza, npr. "2026-01-06 00:00:00".
        end : str ali None
            Konec prikaza, npr. "2026-01-07 00:00:00".
        save_path : str ali None
            Če je podan, sliko shrani kot PNG/PDF/SVG.
            Primer: "regulacija_ventili_rezim.png"
        dpi : int
            Ločljivost shranjene slike. Za Word je 300 smiselna vrednost.
        """

        if not hasattr(self, "results_df"):
            raise RuntimeError("Najprej pokliči sim.run().")

        df = self.results_df.copy()
        df["time"] = pd.to_datetime(df["time"])

        if start is not None:
            df = df[df["time"] >= pd.Timestamp(start)].copy()

        if end is not None:
            df = df[df["time"] <= pd.Timestamp(end)].copy()

        if df.empty:
            raise RuntimeError("Za izbrano časovno območje ni podatkov.")

        required_cols = ["time", "y_tank", "y2_cascade", "control_mode"]
        missing = [col for col in required_cols if col not in df.columns]
        if missing:
            raise RuntimeError(f"V results_df manjkajo stolpci: {missing}")

        mode_map = {
            "URNIK_FILL": 0,
            "TANK_ONLY_DELIVERY": 1,
            "TANK_PLUS_CASCADE_DELIVERY": 2,
        }

        mode_labels = {
            0: "Urnik polnjenja",
            1: "Samo zalogovnik",
            2: "Zalogovnik + kaskada",
        }

        df["control_mode_num"] = df["control_mode"].map(mode_map)

        fig, axes = plt.subplots(
            2,
            1,
            figsize=(15, 7),
            sharex=True,
            gridspec_kw={"height_ratios": [2.2, 1.0]},
        )

        ax1 = axes[0]
        ax2 = axes[1]

        # ------------------------------------------------------------
        # 1) Ventili
        # ------------------------------------------------------------
        ax1.plot(
            df["time"],
            df["y_tank"],
            label="Ventil zalogovnika",
            linewidth=2.2,
        )

        ax1.plot(
            df["time"],
            df["y2_cascade"],
            label="Ventil kaskadnega kraka",
            linewidth=2.2,
            linestyle="-",
        )

        ax1.set_ylabel("Odprtost ventila [-]")
        ax1.set_ylim(-0.05, 1.05)
        ax1.set_title("Odprtost ventilov in režim regulacije")
        ax1.grid(True, alpha=0.30)
        ax1.legend(loc="upper right", frameon=True)

        # ------------------------------------------------------------
        # 2) Režim regulacije
        # ------------------------------------------------------------
        ax2.step(
            df["time"],
            df["control_mode_num"],
            where="post",
            linewidth=2.2,
        )

        ax2.set_yticks(list(mode_labels.keys()))
        ax2.set_yticklabels([mode_labels[i] for i in mode_labels.keys()])
        ax2.set_ylabel("Režim")
        ax2.set_xlabel("Čas")
        ax2.grid(True, alpha=0.30)

        # Lepši prikaz datuma za Word
        fig.autofmt_xdate(rotation=25)

        for ax in axes:
            ax.tick_params(axis="both", labelsize=10)

        fig.tight_layout()

        if save_path is not None:
            fig.savefig(
                save_path,
                dpi=dpi,
                bbox_inches="tight",
                facecolor="white",
            )

        return fig, axes    

    def plot_controllers(self):
        if not hasattr(self, "results_df"):
            raise RuntimeError("Najprej pokliči sim.run().")

        df = self.results_df

        fig, axes = plt.subplots(5, 1, figsize=(15, 14), sharex=True)

        axes[0].plot(df["time"], df["y_tank"], label="y1_zalogovnik", linewidth=2, color="blue")
        axes[0].plot(df["time"], df["y2_cascade"], label="y2_kaskada", linewidth=2, color="red")
        axes[0].set_ylabel("Odprtost")
        axes[0].set_ylim(-0.05, 1.05)
        axes[0].grid(True, alpha=0.3)
        axes[0].legend(loc="upper right")
        axes[0].set_title("Ventili")

        axes[1].plot(df["time"], df["T_supply_set"], label="Želena temperatura", linewidth=2)
        axes[1].plot(df["time"], df["T_kaskade_out"], label="Temperatura kaskade", linewidth=2)
        axes[1].plot(df["time"], df["T_return"], label="Povratna temperatura", linewidth=1, linestyle="--")
        axes[1].set_ylabel("T [°C]")
        axes[1].grid(True, alpha=0.3)
        axes[1].legend(loc="upper right")
        axes[1].set_title("Temperatura kaskade")

        axes[2].plot(df["time"], df["T_supply_set"], label="Želena temperatura", linewidth=2, color="green")
        axes[2].plot(df["time"], df["T_supply_mix"], label="Temperatura razdelilnika", linewidth=2, color="purple")
        axes[2].fill_between(
            df["time"],
            df["T_supply_set"] - 2.0,
            df["T_supply_set"] + 2.0,
            alpha=0.2,
            color="green",
            label="Pas ±2 °C",
        )
        axes[2].set_ylabel("T [°C]")
        axes[2].grid(True, alpha=0.3)
        axes[2].legend(loc="upper right")
        axes[2].set_title("Razdelilnik")

        axes[3].plot(df["time"], df["Q_tank_kW"], label="Q_zalogovnik", linewidth=2, color="blue")
        axes[3].plot(df["time"], df["Q_cascade_kW"], label="Q_kaskada", linewidth=2, color="red")
        axes[3].plot(df["time"], df["Q_total_kW"], label="Q_skupna", linewidth=2.5, color="purple")
        axes[3].set_ylabel("Q [kW]")
        axes[3].grid(True, alpha=0.3)
        axes[3].legend(loc="upper right")
        axes[3].set_title("Toplotna moč")

        mode_map = {
            "URNIK_FILL": 0,
            "TANK_ONLY_DELIVERY": 1,
            "TANK_PLUS_CASCADE_DELIVERY": 2,
        }

        mode_num = df["control_mode"].map(mode_map)

        axes[4].step(df["time"], mode_num, where="post", linewidth=2)
        axes[4].set_yticks([0, 1, 2])
        axes[4].set_yticklabels(
            [
                "URNIK_FILL",
                "TANK_ONLY",
                "TANK+CASCADE",
            ]
        )
        axes[4].grid(True, alpha=0.3)
        axes[4].set_title("Režim regulacije")

        fig.tight_layout()

        return fig, axes

    def plot_powers(self):
        if not hasattr(self, "results_df"):
            raise RuntimeError("Najprej pokliči sim.run().")

        df = self.results_df

        fig, ax = plt.subplots(figsize=(15, 5))

        ax.plot(df["time"], df["P_load_kW"], label="Zahtevana moč", linewidth=2.5, color="black")
        ax.plot(df["time"], df["Q_tank_kW"], label="Q_zalogovnik", linewidth=2, color="blue")
        ax.plot(df["time"], df["Q_cascade_kW"], label="Q_kaskada", linewidth=2, color="red")
        ax.plot(df["time"], df["Q_boiler_kW"], label="Moč kotla")
        ax.plot(df["time"], df["Q_cogen_kW"], label="Moč kogeneracije")
        ax.plot(
            df["time"],
            df["Q_total_kW"],
            label="Q_skupna",
            linewidth=2.5,
            color="purple",
            linestyle="--",
        )

        ax.set_ylabel("P [kW]")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper right")
        ax.set_title("Moč: zahtevana, zalogovnik, kaskada, skupna ")

        fig.tight_layout()

        return fig, ax

    def plot_all_separate(self, show_combined=True):
        if not hasattr(self, "results_df"):
            raise RuntimeError("Najprej pokliči sim.run().")

        df = self.results_df

        fig1, ax1 = plt.subplots(figsize=(15, 5))
        ax1.plot(df["time"], df["m_load"], label="Pretok odjema")
        ax1.plot(df["time"], df["m_tank"], label="Pretok zalogovnika")
        ax1.plot(df["time"], df["m_kaskade"], label="Pretok kaskade")
        ax1.plot(df["time"], df["m_source_total"], label="Pretok polnjenja")
        ax1.set_ylabel("m [kg/s]")
        ax1.grid(True, alpha=0.3)
        ax1.legend()
        fig1.tight_layout()

        fig2, ax2 = plt.subplots(figsize=(15, 5))
        ax2.plot(df["time"], df["T_supply_set"], label="Želena temperatura")
        ax2.plot(df["time"], df["T_supply_mix"], label="Temperatura razdelilnika")
        ax2.plot(df["time"], df["T_supply_tank_top"], label="Temperatura vrha zalogovnika")
        ax2.plot(df["time"], df["T_bottom"], label="Temperatura dna zalogovnika")
        ax2.plot(df["time"], df["T_return"], label="Povratna temperatura")
        ax2.plot(df["time"], df["T_amb"], label="Zunanja temperatura")
        ax2.set_ylabel("T [°C]")
        ax2.grid(True, alpha=0.3)
        ax2.legend(ncol=3)
        fig2.tight_layout()

        fig3, ax3 = plt.subplots(figsize=(15, 5))
        ax3.plot(df["time"], df["P_load_kW"], label="Zahtevana moč")
        ax3.plot(df["time"], df["Q_delivered_kW"], label="Dostavljena moč")
        ax3.plot(df["time"], df["Q_boiler_kW"], label="Moč kotla")
        ax3.plot(df["time"], df["Q_cogen_kW"], label="Moč kogeneracije")
        ax3.plot(df["time"], df["Q_tank_kW"], label="Q zalogovnik")
        ax3.plot(df["time"], df["Q_cascade_kW"], label="Q kaskada")
        ax3.plot(df["time"], df["Q_total_kW"], label="Q skupaj")
        ax3.set_ylabel("P [kW]")
        ax3.grid(True, alpha=0.3)
        ax3.legend()
        fig3.tight_layout()

        if show_combined:
            self.plot()

        return (fig1, ax1), (fig2, ax2), (fig3, ax3)

    def plot_heatmap(self):
        if len(self.T_layers_arr) == 0:
            raise RuntimeError("Najprej pokliči sim.run().")

        fig, ax = plt.subplots(figsize=(15, 7))

        im = ax.imshow(
            self.T_layers_arr.T,
            aspect="auto",
            origin="upper",
            interpolation="nearest",
        )

        ax.set_title("Temperaturni profil zalogovnika skozi čas")
        ax.set_xlabel("Časovni korak")
        ax.set_ylabel("Plast (0 = vrh)")

        cbar = fig.colorbar(im, ax=ax)
        cbar.set_label("T [°C]")

        fig.tight_layout()

        return fig, ax