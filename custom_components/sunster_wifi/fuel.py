"""Fuel consumption rate and total usage estimator for Sunster heaters."""
from __future__ import annotations

import time

from .const import (
    DEFAULT_FUEL_MAX_RATE,
    DEFAULT_FUEL_MIN_RATE,
    DEFAULT_FUEL_PLUS_RATE,
    RUN_MODE_MAX_HEAT,
    RUN_MODE_VENTILATION,
)

# Skip integration across large poll gaps (e.g. HA downtime or prolonged disconnect).
MAX_INTEGRATION_GAP_SECONDS = 300.0


class FuelEstimator:
    """Linearly interpolate fuel burn rate from heater level and integrate total liters."""

    def __init__(
        self,
        min_rate: float = DEFAULT_FUEL_MIN_RATE,
        max_rate: float = DEFAULT_FUEL_MAX_RATE,
        plus_rate: float = DEFAULT_FUEL_PLUS_RATE,
    ) -> None:
        self._min_rate = max(0.0, float(min_rate))
        self._max_rate = max(self._min_rate, float(max_rate))
        self._plus_rate = max(0.0, float(plus_rate))
        self._total_liters: float = 0.0
        self._current_rate: float = 0.0
        self._last_update: float | None = None

    @property
    def current_rate(self) -> float:
        """Return current estimated burn rate in L/h."""
        return round(self._current_rate, 3)

    @property
    def total_liters(self) -> float:
        """Return cumulative estimated fuel used in liters."""
        return round(self._total_liters, 4)

    def configure(self, min_rate: float, max_rate: float, plus_rate: float) -> None:
        """Update fuel calibration rates."""
        self._min_rate = max(0.0, float(min_rate))
        self._max_rate = max(self._min_rate, float(max_rate))
        self._plus_rate = max(0.0, float(plus_rate))

    def restore_total(self, liters: float) -> None:
        """Restore persisted total liters from Home Assistant state storage."""
        if liters >= 0:
            self._total_liters = float(liters)

    def reset(self) -> None:
        """Reset cumulative fuel counter to zero."""
        self._total_liters = 0.0

    def rate_for_state(
        self,
        *,
        online: bool,
        is_on: bool,
        run_mode: int | None,
        run_gear: int | None,
        shift_min: int = 1,
        shift_max: int = 10,
    ) -> float:
        """Compute instantaneous burn rate (L/h) for the given heater state."""
        if not online or not is_on or run_mode == RUN_MODE_VENTILATION:
            return 0.0
        if run_mode == RUN_MODE_MAX_HEAT or (run_gear is not None and run_gear > shift_max):
            return self._plus_rate
        if run_gear is None or run_gear <= 0:
            return 0.0

        span = max(1, shift_max - shift_min)
        clamped = max(shift_min, min(shift_max, run_gear))
        fraction = (clamped - shift_min) / span
        return self._min_rate + fraction * (self._max_rate - self._min_rate)

    def update(
        self,
        *,
        online: bool,
        is_on: bool,
        run_mode: int | None,
        run_gear: int | None,
        shift_min: int = 1,
        shift_max: int = 10,
        now: float | None = None,
    ) -> float:
        """Integrate elapsed fuel usage and return the updated rate (L/h)."""
        timestamp = time.monotonic() if now is None else now
        new_rate = self.rate_for_state(
            online=online,
            is_on=is_on,
            run_mode=run_mode,
            run_gear=run_gear,
            shift_min=shift_min,
            shift_max=shift_max,
        )

        if self._last_update is not None:
            elapsed = timestamp - self._last_update
            if 0 < elapsed <= MAX_INTEGRATION_GAP_SECONDS:
                # Average previous and current rate over the interval.
                avg_rate = (self._current_rate + new_rate) / 2.0
                self._total_liters += avg_rate * (elapsed / 3600.0)

        self._last_update = timestamp
        self._current_rate = new_rate
        return self.current_rate
