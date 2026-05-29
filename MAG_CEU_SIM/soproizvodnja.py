"""TODO: zelo simpl prencip, isto ko boiler, damo ji spodnjo temperaturo, vrze nam fiksno zgornjo temperaturo, masni tok vrjetno
spreminjamo---skor loh copy paste"""

import numpy as np


class Soproizvodnja:
    """
    Preprost dinamični model Soproizvodnje.

    Ideja je naslednja:
    - soproizvodnja ima nazivno moč P_bm [kW]
    - ko ga vključimo, moč ne skoči takoj na maksimum,
      ampak se mu približuje s časovno konstanto tau_bm
    - ko ga izključimo, pada nazaj proti 0 kW po isti logiki

    Ta model je namenoma poenostavljen, da je odziv pregleden
    in numerično miren.
    """

    def __init__(self, P_bm=150.0, tau_bm=20 * 60.0, t_s=60.0, T_out = 85, cp= 4200):
        self.P_bm = float(P_bm)
        self.tau_bm = float(tau_bm)
        self.t_s = float(t_s)
        self.T_out_bm = float(T_out) #°C
        self.stanje = True
        self.cp = cp
        self.Q_trenutna = 0.0  # trenutna razpoložljiva moč kotla [kW]

    def output(self, Q_available_kW, T_bottom):
        """
        Iz razpoložljive moči kotla in temperature dna določimo masni tok,
        temperaturo vstopa v tank in dejansko moč, ki jo pošljemo v tank.
        """
        m_source = Q_available_kW*1000/(self.cp*(self.T_out_bm-T_bottom))

        return m_source, self.T_out_bm

    def set_state(self, stanje):
        """Vklop / izklop kotla."""

        self.stanje = bool(stanje)

    def get_state(self):
        """Vrne trenutno stanje kotla."""
        return self.stanje

    def step(self):
        """
        Naredimo en časovni korak in vrnemo trenutno moč kotla [kW].

        Uporabimo 1. red:
            dQ/dt = (Q_cilj - Q) / tau
        diskretizirano v enostavni obliki.
        """
        Q_cilj = self.P_bm if self.stanje else 0.0

        if self.tau_bm <= 0.0:
            alpha = 1.0
        else:
            alpha = min(self.t_s / self.tau_bm, 1.0)

        self.Q_trenutna += alpha * (Q_cilj - self.Q_trenutna)




        return self.Q_trenutna
