import numpy as np


class Ventili_PID:
    def __init__(self, dt=60.0, kp=0.08, ki=0.0015, kd=0.0, u_min=0.05, u_max=0.9, dy_max=0.05):
        self.dt = float(dt)
        self.kp = float(kp)
        self.ki = float(ki)
        self.kd = float(kd)

        self.dy_max = float(dy_max)  # Maximum change in valve opening per time step

        self.u_min = float(u_min)
        self.u_max = float(u_max)

        self.integral = 0.0
        self.prev_error = 0.0

        # odprtost tanka
        self.y1 = 0.0

    def reset(self):
        self.integral = 0.0
        self.prev_error = 0.0
    
    def step_tank(self, T_set, T_supply):
        """
        T_set    ... želena temperatura sistema
        T_supply ... dejanska temperatura v zbiralniku
        """

        error = T_set - T_supply

        # --- derivative ---
        derivative = (error - self.prev_error) / self.dt

        # --- candidate integral ---
        integral_candidate = self.integral + error * self.dt

        # --- raw PID output ---
        y_raw = (
            self.kp * error +
            self.ki * integral_candidate +
            self.kd * derivative
        )

        # --- saturation ---
        y_sat = min(max(y_raw, self.u_min), self.u_max)

        # --- anti-windup (clamping) ---
        if not (
            (y_raw > self.u_max and error > 0) or
            (y_raw < self.u_min and error < 0)
        ):
            self.integral = integral_candidate

        # --- rate limiting (ADDED) ---
        dy = y_sat - self.y1
        dy = max(min(dy, self.dy_max), -self.dy_max)
        self.y1 += dy

        # --- final clamp (safety) ---
        self.y1 = min(max(self.y1, self.u_min), self.u_max)

        self.prev_error = error

        return self.y1