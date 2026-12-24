"""Mappings between physical values and screen lengths. No interface code.

Everything here is about *drawing*. None of it feeds back into the numbers.
"""

from __future__ import annotations

import math

from .physics import MAX_BETA

# Speeds span 0.1 km/s to 0.9c, so arrows and speed sliders are linear below
# about 90 km/s and logarithmic above it.
_BETA_KNEE = 3e-4
_BETA_SPAN = math.log1p(MAX_BETA / _BETA_KNEE)


def speed_to_fraction(beta: float) -> float:
    """Speed (0..0.9c, sign allowed) -> length fraction (-1..1)."""
    size = math.log1p(min(abs(beta), MAX_BETA) / _BETA_KNEE) / _BETA_SPAN
    return math.copysign(size, beta)


def fraction_to_speed(fraction: float) -> float:
    """Inverse of speed_to_fraction."""
    size = min(abs(fraction), 1.0)
    beta = min(_BETA_KNEE * math.expm1(size * _BETA_SPAN), MAX_BETA)
    return math.copysign(beta, fraction)


def log_fraction(value: float, low: float, high: float) -> float:
    """Position of value between low and high on a logarithmic scale (0..1)."""
    return math.log(value / low) / math.log(high / low)


def log_value(fraction: float, low: float, high: float) -> float:
    """Inverse of log_fraction, clamped to the range."""
    fraction = min(max(fraction, 0.0), 1.0)
    return min(max(low * (high / low) ** fraction, low), high)


def exaggerate(log_shift: float) -> float:
    """Boost ln(1+z) so that tiny shifts become visible.

    Keeps the sign, keeps zero at zero and keeps the ordering, so a bigger
    real shift still looks bigger and a balanced galaxy still looks balanced.
    """
    if math.isinf(log_shift):
        return log_shift
    size = abs(log_shift)
    return math.copysign(size + 0.22 * math.log10(1.0 + size / 1e-4), log_shift)


WAVE_REST_PX = 26.0
_WAVE_TRUE_UP_TO = 4.0
_WAVE_MAX_PX = 260.0


def wave_length_px(log_shift: float) -> float:
    """Drawn wavelength for a given ln(1+z).

    True to scale up to four times the rest wavelength. Beyond that the wave
    would be longer than the screen, so the growth is slowed down.
    """
    if log_shift <= math.log(_WAVE_TRUE_UP_TO):
        return WAVE_REST_PX * math.exp(max(log_shift, -2.2))
    extra = log_shift - math.log(_WAVE_TRUE_UP_TO)
    return min(WAVE_REST_PX * _WAVE_TRUE_UP_TO * (1.0 + 0.6 * extra), _WAVE_MAX_PX)
