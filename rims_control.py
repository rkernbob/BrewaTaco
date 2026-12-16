import math


class AdaptiveRIMSCutoff:
    def __init__(
        self,
        near_target_delta_c,
        cold_mash_delta_c,
        full_warmup_error_c,
        hysteresis_c,
    ):
        self.near_target_delta_c = float(near_target_delta_c)
        self.cold_mash_delta_c = float(cold_mash_delta_c)
        self.full_warmup_error_c = float(full_warmup_error_c)
        self.hysteresis_c = float(hysteresis_c)
        if not all(
            math.isfinite(value)
            for value in (
                self.near_target_delta_c,
                self.cold_mash_delta_c,
                self.full_warmup_error_c,
                self.hysteresis_c,
            )
        ):
            raise ValueError("RIMS delta control parameters must be finite.")
        if self.near_target_delta_c < 0:
            raise ValueError("near_target_delta_c must be non-negative.")
        if self.cold_mash_delta_c < self.near_target_delta_c:
            raise ValueError("cold_mash_delta_c must be at least near_target_delta_c.")
        if self.full_warmup_error_c <= 0:
            raise ValueError("full_warmup_error_c must be greater than zero.")
        if self.hysteresis_c < 0:
            raise ValueError("hysteresis_c must be non-negative.")
        self.limited = False

    def reset(self):
        self.limited = False

    def update(self, mash_temp, rims_temp, setpoint, hard_limit):
        error = max(0.0, float(setpoint) - float(mash_temp))
        blend = min(1.0, error / self.full_warmup_error_c)
        allowed_delta = self.near_target_delta_c + blend * (
            self.cold_mash_delta_c - self.near_target_delta_c
        )
        cutoff = min(float(hard_limit), float(mash_temp) + allowed_delta)

        if self.limited:
            if float(rims_temp) <= cutoff - self.hysteresis_c:
                self.limited = False
        elif float(rims_temp) >= cutoff:
            self.limited = True

        return cutoff, self.limited
