"""Narejeno po članku https://doi.org/10.1016/j.enconman.2023.117652 """
import numpy as np


class StratifiedTankClank:

    """TODO: treba prilgodit tank da ma dva vhoda?...-vrjetno lahko združimo masne tokove in povprečimo T--Temperature sta si zelo podobni
glej CEU_PLOT--temps_elementi"""

    """
    Stratificiran hranilnik po implicitni shemi.

    Indeksiranje temperatur:
    - T[0]  = vrh
    - T[-1] = dno

    Konvencija tokov:
    - boiler vstopa v izbrano plast in izstopa na dnu,
    - povratek od odjema vstopa v izbrano plast in izstopa na vrhu.

    Medplastne tokove računamo po mejah med plastmi.
    Za vsak interface velja:
    - pozitiven tok  = navzdol,
    - negativen tok  = navzgor.
    """

    def __init__(
        self,
        N=50,
        r=1.6,
        H=5.5,
        T_init=0.0,
        T_amb=12.5,
        rho=1000.0,
        cp=4200.0,
        k_cond=0.01,
        U_loss=0.5,
        T_max=95.0,
        dt=10.0,
    ):
        #TODO: Treba preverit dejanske dimenzije--posebnosti dimenzij
        self.N = int(N)
        self.r = float(r)
        self.H = float(H)
        self.T_amb = float(T_amb)
        self.rho = float(rho)
        self.cp = float(cp)
        self.k_cond = float(k_cond)
        self.U_loss = float(U_loss)
        self.T_max = float(T_max)
        self.dt = float(dt)

        if self.N < 2:
            raise ValueError("N mora biti vsaj 2.")
        if self.H <= 0.0:
            raise ValueError("H mora biti > 0.")
        if self.r <= 0.0:
            raise ValueError("r mora biti > 0.")
        if self.dt <= 0.0:
            raise ValueError("dt mora biti > 0.")

        self.V_total = float(np.pi * self.r ** 2 * self.H)
        self.V_layer = self.V_total / self.N
        self.m_layer = self.V_layer * self.rho
        self.dz = self.H / self.N

        # geometrija
        self.A_cross = float(np.pi * self.r ** 2)
        self.A_side_layer = float(2.0 * np.pi * self.r * self.dz)

        # začetni profil
        self.T_old = np.ones(self.N, dtype=float) * float(T_init)
        self.T = self.T_old.copy()

        # fiksna izstopa
        self.N_bt_out = self.N   # iz tanka proti boilerju = dno
        self.N_ts_out = 1        # iz tanka proti odjemu = vrh

        # začetna vhoda; v step() se nato nastavita glede na vhodni temperaturi
        self.N_bt_in = 1
        self.N_ts_in = self.N

    def get_top_temperature(self):
        return float(self.T[0])

    def get_bottom_temperature(self):
        return float(self.T[-1])

    def _find_inlet_layer(self, T_profile, T_in):
        """
        Izberemo plast, v katero se dovodni tok po temperaturi najbolj smiselno vsede.

        Uporabimo konvencijo top -> bottom. Če profil ni popolnoma monoton,
        najprej iščemo prvo smiselno prečkanje od vrha navzdol, sicer vzamemo
        temperaturno najbližjo plast.

        fora cela je, da mi ne pelemo vode zgoraj, čeprav 99% časa gre itak na vrh, ampak rečemo ja ta voda najde svoje mesto v tanku
        """
        T_profile = np.asarray(T_profile, dtype=float)
        T_in = float(T_in)

        if T_in >= T_profile[0]:
            return 1
        if T_in <= T_profile[-1]:
            return self.N

        for n in range(2, self.N + 1):
            T_above = T_profile[n - 2]
            T_here = T_profile[n - 1]

            if (T_above >= T_in >= T_here) or (T_above <= T_in <= T_here):
                return n

        # fallback: izberemo temperaturno najbližjo plast
        idx = int(np.argmin(np.abs(T_profile - T_in)))
        return idx + 1

    def _build_interface_flow(self, m_bt, m_ts):
        """
        Neto masni tok po medplastnih mejah.

        interface_flow[k] predstavlja tok med plastjo k in k+1 v 0-based zapisu.
        Pozitivno = navzdol, negativno = navzgor.


        """
        interface_flow = np.zeros(self.N - 1, dtype=float)

        # Boiler: vstop v N_bt_in, izstop na dnu -> tok navzdol skozi vse meje pod vstopom.
        if m_bt > 0.0 and self.N_bt_in < self.N:
            interface_flow[self.N_bt_in - 1 :] += m_bt

        # Return: vstop v N_ts_in, izstop na vrhu -> tok navzgor skozi vse meje nad vstopom.
        if m_ts > 0.0 and self.N_ts_in > 1:
            interface_flow[: self.N_ts_in - 1] -= m_ts

        return interface_flow

    def _build_old_style_flow_arrays(self, interface_flow):
        """
        Samo za diagnostiko / kompatibilnost z obstoječimi izhodi.

        m_down[i] ... tok iz plasti i navzdol v plast i+1
        m_up[i]   ... tok iz plasti i navzgor v plast i-1
        """
        m_up = np.zeros(self.N, dtype=float)
        m_down = np.zeros(self.N, dtype=float)

        for k, q in enumerate(interface_flow):
            if q > 0.0:
                m_down[k] = q
            elif q < 0.0:
                m_up[k + 1] = -q

        return m_up, m_down

    def step(self, T_old, T_bo_in, T_rt_in, m_bt, m_ts, T_amb=None, dt=None):
        """
        T_old   : array dolžine N, top -> bottom
        T_bo_in : temperatura dovoda iz boilerja v tank
        T_rt_in : temperatura povratka iz odjema v tank
        m_bt    : masni tok boiler -> tank [kg/s]
        m_ts    : masni tok return side -> tank [kg/s]
        T_amb   : ambient [°C]
        dt      : časovni korak [s]
        """
        T_old = np.asarray(T_old, dtype=float).copy()

        if T_old.size != self.N:
            raise ValueError("T_old mora imeti dolžino N.")

        if T_amb is None:
            T_amb = self.T_amb
        if dt is None:
            dt = self.dt

        m_bt = float(max(m_bt, 0.0))
        m_ts = float(max(m_ts, 0.0))
        T_bo_in = float(T_bo_in)
        T_rt_in = float(T_rt_in)
        T_amb = float(T_amb)
        dt = float(dt)

        if dt <= 0.0:
            raise ValueError("dt mora biti > 0.")

        N = self.N

        # -----------------------------------
        # 1) vhodne / izhodne plasti
        # -----------------------------------
        if m_bt > 0.0:
            self.N_bt_in = self._find_inlet_layer(T_old, T_bo_in)
        else:
            self.N_bt_in = 1

        if m_ts > 0.0:
            self.N_ts_in = self._find_inlet_layer(T_old, T_rt_in)
        else:
            self.N_ts_in = self.N

        F_bt_in = np.zeros(N, dtype=float)
        F_ts_in = np.zeros(N, dtype=float)
        F_bt_out = np.zeros(N, dtype=float)
        F_ts_out = np.zeros(N, dtype=float)

        if m_bt > 0.0:
            F_bt_in[self.N_bt_in - 1] = 1.0
        if m_ts > 0.0:
            F_ts_in[self.N_ts_in - 1] = 1.0

        F_bt_out[self.N_bt_out - 1] = 1.0
        F_ts_out[self.N_ts_out - 1] = 1.0

        # -----------------------------------
        # 2) neto tokovi po medplastnih mejah
        # -----------------------------------
        interface_flow = self._build_interface_flow(m_bt, m_ts)
        m_up, m_down = self._build_old_style_flow_arrays(interface_flow)

        # -----------------------------------
        # 3) sestavimo A in b
        # -----------------------------------
        A = np.zeros((N, N), dtype=float)
        b = np.zeros(N, dtype=float)

        Mn = self.m_layer
        UA = self.U_loss * self.A_side_layer
        a_cond = self.k_cond * self.A_cross / self.dz
        Cdt = Mn * self.cp / dt # kapacitivnost plasti v časovnem koraku--koliko energije lahko shranimo v plasti v enem časovnem koraku

        for i in range(N): #matrika A je matrika koeficientov pri T_new, vektor b je vektor neodvisnih členov, ki vsebuje vse znane vrednosti (T_old, T_amb, T_bo_in, T_rt_in) in tokove (m_bt, m_ts)
            rhs = Cdt * T_old[i] + UA * T_amb
            diag = Cdt + UA

            # zunanji vhodi
            if F_bt_in[i] > 0.5:
                rhs += m_bt * self.cp * T_bo_in
            if F_ts_in[i] > 0.5:
                rhs += m_ts * self.cp * T_rt_in

            # zunanji izhodi
            if F_bt_out[i] > 0.5:
                diag += m_bt * self.cp
            if F_ts_out[i] > 0.5:
                diag += m_ts * self.cp

            # prevod toplote--odvod toplote zaradi prevoda skozi stene med plastmi
            if i > 0:
                A[i, i - 1] -= a_cond
                diag += a_cond
            if i < N - 1:
                A[i, i + 1] -= a_cond
                diag += a_cond

            # advekcija preko zgornje meje plasti i
            if i > 0:
                q_above = interface_flow[i - 1]

                if q_above > 0.0:
                    # tok iz plasti i-1 v plast i
                    A[i, i - 1] -= q_above * self.cp
                elif q_above < 0.0:
                    # tok iz plasti i navzgor v plast i-1
                    diag += (-q_above) * self.cp

            # advekcija preko spodnje meje plasti i
            if i < N - 1:
                q_below = interface_flow[i]

                if q_below > 0.0:
                    # tok iz plasti i navzdol v plast i+1
                    diag += q_below * self.cp
                elif q_below < 0.0:
                    # tok iz plasti i+1 navzgor v plast i
                    A[i, i + 1] -= (-q_below) * self.cp

            A[i, i] = diag
            b[i] = rhs

        # -----------------------------------
        # 4) implicitna rešitev
        # -----------------------------------
        try:
            T_new = np.linalg.solve(A, b)
        except np.linalg.LinAlgError as exc:
            raise np.linalg.LinAlgError(
                "Rešitev sistema A*T=b ni uspela. Preveri vhodne tokove, dt in sestavo matrike A."
            ) from exc

        if not np.all(np.isfinite(T_new)):
            raise FloatingPointError("V T_new so se pojavile neveljavne vrednosti (NaN ali inf).")

        # zgornja meja je fizična zaščita; spodnje meje ne režemo, da ne vnašamo umetne energije
        T_new = np.minimum(T_new, self.T_max)

        # -----------------------------------
        # 5) posodobitev stanja in izhodi
        # -----------------------------------
        T_to_substation = float(T_new[0])
        T_to_boiler = float(T_new[-1])

        self.T_old = T_new.copy()
        self.T = T_new.copy()

        return {
            "T_new": T_new,
            "T_to_substation": T_to_substation,
            "T_to_boiler": T_to_boiler,
            "A": A,
            "b": b,
            "interface_flow": interface_flow,
            "m_up": m_up,
            "m_down": m_down,
            "F_bt_in": F_bt_in,
            "F_ts_in": F_ts_in,
            "F_bt_out": F_bt_out,
            "F_ts_out": F_ts_out,
            "N_bt_in": self.N_bt_in,
            "N_ts_in": self.N_ts_in,
        }
