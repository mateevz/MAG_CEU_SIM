import numpy as np


class Razdelilnik:
    def __init__(self, volumen, T_init, rho=1000.0):
        self.volumen = float(volumen)
        self.rho = float(rho)
        self.T_init = float(T_init)
        self.mass_razdelilnik = self.volumen * self.rho
        self.T = float(T_init)

    def mix(self, T_in_tank, m_in_tank, m_in_kaskade, T_in_kaskade, dt):
        m_in_tank = float(max(m_in_tank, 0.0))
        m_in_kaskade = float(max(m_in_kaskade, 0.0))
     

        # kg/s -> kg v enem časovnem koraku
        m_step_tank = m_in_tank * dt
        m_step_kaskade = m_in_kaskade * dt
        m_in_total = m_step_tank + m_step_kaskade

        if m_in_total <= 1e-12:
            return float(self.T)

        T_in_razdelilnik = (
            T_in_tank * m_step_tank + T_in_kaskade * m_step_kaskade
        ) / m_in_total

        self.T = (
            self.T * self.mass_razdelilnik + T_in_razdelilnik * m_in_total
        ) / (self.mass_razdelilnik + m_in_total)

        return float(self.T)