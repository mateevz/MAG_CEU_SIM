import numpy as np


class GasCascade:
    def __init__(self, dt=60.0, kp=0.05, ki=0.001, kd=0.0, d_u=0.01,
                 tau=180.0, T_max=55.0, T_out_init=30.0, P_max_kW=420.0, cp=4200.0):
        self.dt = float(dt)
        self.kp = float(kp)
        self.ki = float(ki)
        self.kd = float(kd)

        self.d_u = float(d_u)  # Maximum change in output per time step 

        self.tau = float(tau)
        self.T_max = float(T_max)
        self.P_max_kW = float(P_max_kW)
        self.cp = float(cp)

        self.integral = 0.0
        self.prev_error = 0.0
        self.active = bool(False)

        self.power= 0.0

        self.T_out = float(T_out_init)
    def set_state(self, state):
        self.active = state

    def get_state(self):
        return self.active

    def reset(self):
        self.integral = 0.0
        self.prev_error = 0.0


    def step(self, T_set, y2_set, T_supply, T_return,T_max,m_kaskade=0.0):
        """
        T_set     ... želena temperatura sistema
        y2_set    ... signal uporabe kaskade (0..1), interpretiran kot omejitev moči
        T_supply  ... dejanska temperatura v zbiralniku / razdelilniku
        T_return  ... povratna temperatura veje skozi kaskado
        m_kaskade ... masni tok skozi kaskado [kg/s]
        """

        # če kaskada ni zahtevana, naj počasi zdrsne proti povratku
        if not self.get_state():
            self.reset()
            a = 1.0 - np.exp(-self.dt / self.tau)
            self.T_out += a * (T_return - self.T_out)
            return self.T_out

        error = T_set - T_supply

        # PID
        integral_candidate = self.integral + error * self.dt
        derivative = (error - self.prev_error) / self.dt

        power_raw = (
            self.kp * error +
            self.ki * self.integral +
            self.kd * derivative
        )

        # omejitev moči glede na signal uporabe kaskade
        power_sat = min(max(power_raw, 0.0), y2_set)

     
        self.integral = integral_candidate

        #--- rate limiting ---
        d_power= power_sat - self.power
        d_power = max(min(d_power, self.d_u), -self.d_u)
        self.power += d_power

        self.power = max(min(power_sat, y2_set), 0.0)  # Ensure power stays within [0, y2_set]


        self.prev_error = error

        # ciljna temperatura veje kaskade
        #TODO: KAJ JE ZDEJ TLE S TO ENERGIJO KJE JE MASNI TOK CP ITD
        T_target =  T_return + self.power * (T_set - T_return) 

        # Omejitev moči: če je m_kaskade > 0, preveri ali bi moč presegla P_max_kW
       

        # dinamika 1. reda
        #TODO stvar za pregledat, omejitve na gor enake omejitvam na dol ipd
        a = 1.0 - np.exp(-self.dt / self.tau)
        self.T_out += a * (T_target - self.T_out)

        return self.T_out