"""Everything the user can change, and the rules that keep it consistent.

The velocity is stored as a vector fixed in space (x to the right, y up), not
as radial and transverse parts. Moving the object therefore never touches the
velocity; only the split into v_r and v_t changes, because the line of sight
points somewhere else.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .physics import (
    C_KM_S, MAX_BETA, Cosmology, Mode, Shift, compute_shift,
)

# Galaxy mode starts at 0.5 Mpc, not 1, so that the 0.78 Mpc preset fits.
DISTANCE_RANGE = {Mode.STAR: (1.0, 100_000.0), Mode.GALAXY: (0.5, 10_000.0)}
DISTANCE_UNIT = {Mode.STAR: "ly", Mode.GALAXY: "Mpc"}
TEMPERATURE_RANGE = (3_000.0, 30_000.0)
H0_RANGE = (50.0, 100.0)
OMEGA_M_RANGE = (0.05, 1.0)

DEFAULT_TEMPERATURE = 5_800.0
DEFAULT_ANGLE = math.radians(32.0)


@dataclass(frozen=True)
class Preset:
    key: str
    label: str
    mode: Mode
    distance: float
    beta_r: float
    beta_t: float
    hint: str


PRESETS = (
    Preset("approaching", "Approaching star", Mode.STAR, 1_000.0, -0.1, 0.0,
           "1,000 ly away, coming toward you at 0.1c"),
    Preset("receding", "Receding star", Mode.STAR, 1_000.0, 0.1, 0.0,
           "1,000 ly away, moving away at 0.1c"),
    Preset("sideways", "Sideways star", Mode.STAR, 1_000.0, 0.0, 0.5,
           "1,000 ly away, moving straight across your view at 0.5c"),
    Preset("andromeda", "Andromeda-like", Mode.GALAXY, 0.78, -300.0 / C_KM_S, 0.0,
           "0.78 Mpc away, coming toward you at 300 km/s"),
    Preset("distant", "Distant galaxy", Mode.GALAXY, 3_000.0, 0.0, 0.0,
           "3,000 Mpc away with no motion of its own"),
    Preset("balanced", "Balanced", Mode.GALAXY, 10.0, -673.6 / C_KM_S, 0.0,
           "10 Mpc away, approaching just fast enough to cancel the expansion"),
)

_START = {
    Mode.STAR: next(p for p in PRESETS if p.key == "receding"),
    Mode.GALAXY: next(p for p in PRESETS if p.key == "distant"),
}


def _clamp(value: float, limits: tuple[float, float]) -> float:
    if not math.isfinite(value):
        return limits[0]
    return min(max(value, limits[0]), limits[1])


class State:
    def __init__(self) -> None:
        self.revision = 0
        self.mode = Mode.STAR
        self.exaggerate = False
        self._distance = {mode: _START[mode].distance for mode in Mode}
        self.reset()

    def _touch(self) -> None:
        self.revision += 1
        self._shift: Shift | None = None

    # --- mode, presets, reset -------------------------------------------------

    def set_mode(self, mode: Mode) -> None:
        """Switch mode. Direction and velocity carry over; each mode remembers
        its own distance, because the units differ."""
        if mode is not self.mode:
            self.mode = mode
            self._touch()

    def reset(self) -> None:
        """Back to the starting point of the current mode."""
        self.temperature = DEFAULT_TEMPERATURE
        self.exaggerate = False
        self.apply_preset(_START[self.mode])

    def apply_preset(self, preset: Preset) -> None:
        """Load a preset. The cosmology returns to its default values, because
        the galaxy presets are only correct for those."""
        self.mode = preset.mode
        self.cosmology = Cosmology()
        self.angle = DEFAULT_ANGLE
        self._distance[preset.mode] = preset.distance
        self.heading = self.angle  # direction of the arrow while the speed is 0
        self._set_components(preset.beta_r, preset.beta_t)
        self._touch()

    # --- position -------------------------------------------------------------

    @property
    def distance(self) -> float:
        return self._distance[self.mode]

    @property
    def distance_range(self) -> tuple[float, float]:
        return DISTANCE_RANGE[self.mode]

    @property
    def unit(self) -> str:
        return DISTANCE_UNIT[self.mode]

    def set_distance(self, distance: float) -> None:
        self._distance[self.mode] = _clamp(distance, self.distance_range)
        self._touch()

    def set_position(self, angle: float, distance: float) -> None:
        """Move the object. Deliberately leaves the velocity vector alone."""
        self.angle = angle
        self.set_distance(distance)

    # --- velocity -------------------------------------------------------------

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)

    @property
    def beta_r(self) -> float:
        """Radial speed; positive means moving away."""
        return self.vx * math.cos(self.angle) + self.vy * math.sin(self.angle)

    @property
    def beta_t(self) -> float:
        """Transverse speed; positive means counterclockwise around Earth."""
        return -self.vx * math.sin(self.angle) + self.vy * math.cos(self.angle)

    def set_velocity(self, speed: float, heading: float) -> None:
        """Set speed (fraction of c) and direction, as the arrow does."""
        speed = min(max(speed, 0.0), MAX_BETA)
        self.heading = heading
        self.vx = speed * math.cos(heading)
        self.vy = speed * math.sin(heading)
        self._touch()

    def set_beta_r(self, beta_r: float) -> None:
        """Set the radial part. The transverse part only shrinks if the total
        would pass the 0.9c cap."""
        beta_r = _clamp(beta_r, (-MAX_BETA, MAX_BETA))
        room = math.sqrt(max(MAX_BETA**2 - beta_r**2, 0.0))
        self._set_components(beta_r, _clamp(self.beta_t, (-room, room)))
        self._touch()

    def set_beta_t(self, beta_t: float) -> None:
        """Set the transverse part; mirrors set_beta_r."""
        beta_t = _clamp(beta_t, (-MAX_BETA, MAX_BETA))
        room = math.sqrt(max(MAX_BETA**2 - beta_t**2, 0.0))
        self._set_components(_clamp(self.beta_r, (-room, room)), beta_t)
        self._touch()

    def _set_components(self, beta_r: float, beta_t: float) -> None:
        cos, sin = math.cos(self.angle), math.sin(self.angle)
        self.vx = beta_r * cos - beta_t * sin
        self.vy = beta_r * sin + beta_t * cos
        if self.speed > 1e-12:
            self.heading = math.atan2(self.vy, self.vx)
        else:
            self.vx = self.vy = 0.0

    # --- the rest -------------------------------------------------------------

    def set_temperature(self, kelvin: float) -> None:
        self.temperature = _clamp(kelvin, TEMPERATURE_RANGE)
        self._touch()

    def set_cosmology(self, h0: float | None = None, omega_m: float | None = None) -> None:
        self.cosmology = Cosmology(
            _clamp(self.cosmology.h0 if h0 is None else h0, H0_RANGE),
            _clamp(self.cosmology.omega_m if omega_m is None else omega_m, OMEGA_M_RANGE),
        )
        self._touch()

    def set_exaggerate(self, on: bool) -> None:
        self.exaggerate = bool(on)
        self._touch()

    @property
    def shift(self) -> Shift:
        if self._shift is None:
            self._shift = compute_shift(
                self.mode, self.distance, self.beta_r, self.beta_t, self.cosmology)
        return self._shift

    @property
    def observed_temperature(self) -> float:
        return self.temperature / self.shift.factor
