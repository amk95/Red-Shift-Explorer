"""Number formatting and the one-sentence explanation. No interface code."""

from __future__ import annotations

import math

from .physics import C_KM_S, MLY_PER_MPC, NO_SHIFT_LIMIT, Mode
from .state import State

MINUS = "\u2212"
NBSP = "\u00a0"
HEADLINE = {
    "red": "REDSHIFT",
    "blue": "BLUESHIFT",
    "none": "NO SHIFT",
    "horizon": "OUT OF SIGHT",
}


def number(value: float, decimals: int, sign: bool = False) -> str:
    text = f"{abs(value):,.{decimals}f}"
    if not any(ch in "123456789" for ch in text):
        return text
    if value < 0:
        return MINUS + text
    return ("+" if sign else "") + text


def redshift(z: float) -> str:
    if math.isinf(z):
        return "\u221e"
    size = abs(z)
    decimals = 6 if size < 0.01 else 4 if size < 10 else 2 if size < 1000 else 0
    return number(z, decimals, sign=True)


def percent(value: float) -> str:
    if math.isinf(value):
        return "\u221e"
    size = abs(value)
    decimals = 4 if size < 1 else 2 if size < 1000 else 0
    return number(value, decimals, sign=True) + NBSP + "%"


def _loose_percent(z: float) -> str:
    """Unsigned percentage for running text."""
    size = abs(z) * 100
    if size < 0.0001:
        return f"less than 0.0001{NBSP}%"
    decimals = max(0, min(4, 2 - math.floor(math.log10(size)))) if size < 100 else 0
    return f"{size:,.{decimals}f}{NBSP}%"


def distance(value: float, unit: str) -> str:
    decimals = 2 if value < 100 else 1 if value < 1000 else 0
    return f"{value:,.{decimals}f} {unit}"


def light_years(mpc: float) -> str:
    mly = mpc * MLY_PER_MPC
    return f"{mly / 1000:,.2f} billion ly" if mly >= 1000 else f"{mly:,.1f} million ly"


def speed_km_s(beta: float, sign: bool = False) -> str:
    km_s = beta * C_KM_S
    return number(km_s, 1 if abs(km_s) < 1000 else 0, sign) + NBSP + "km/s"


def speed_c(beta: float, sign: bool = False) -> str:
    text = number(beta, 6 if abs(beta) < 0.01 else 4, sign)
    return ("0" if text == "0.000000" else text) + " c"


def speed_short(beta: float) -> str:
    """The more readable of the two units, for labels and sentences."""
    return f"{abs(beta):.3f}c" if abs(beta) >= 0.01 else speed_km_s(abs(beta))


def wavelengths(values: list[float]) -> list[str]:
    """Wavelengths in one shared unit: nm, or µm once any of them is long."""
    if max(values) >= 9_999.5:
        return [f"{nm / 1000:,.2f} µm" for nm in values]
    return [f"{nm:,.2f}" for nm in values]


def wavelength(nm: float) -> str:
    text = wavelengths([nm])[0]
    return text if "µm" in text else text + " nm"


def explain(state: State) -> str:
    return _explain_star(state) if state.mode is Mode.STAR else _explain_galaxy(state)


def _explain_star(state: State) -> str:
    shift, beta_r = state.shift, state.beta_r
    if state.speed * C_KM_S < 0.05:
        return ("The star is not moving relative to you, so its light arrives with "
                "its wavelength unchanged.")
    # 1 + z = (1 + v_r/c) * gamma: a path-length part and a time-dilation part.
    path = math.log1p(beta_r)
    dilation = shift.log_dop - path
    if shift.kind == "none":
        if dilation < NO_SHIFT_LIMIT:
            return (f"The star moves at only {speed_short(state.speed)}, too slowly to "
                    "change its light by a noticeable amount.")
        return ("The star's approach squeezes the light exactly as much as time dilation "
                "stretches it, so the two cancel.")
    amount = _loose_percent(shift.z_total)
    if shift.kind == "blue":
        return (f"The star is coming toward you at {speed_short(beta_r)}, so each wave "
                "crest has a shorter trip than the one before and the light arrives "
                f"squeezed by {amount}.")
    if beta_r < 0 and dilation > -path:
        return (f"The star is coming closer, but at {speed_short(state.speed)} time "
                "dilation slows its light more than the approach squeezes it, leaving "
                f"it stretched by {amount}.")
    if dilation > path:
        path_name = "straight" if abs(beta_r) < 1e-4 * state.speed else "mostly"
        return (f"The star moves {path_name} sideways, and at {speed_short(state.speed)} "
                "time dilation makes its light tick more slowly, stretching each wave by "
                f"{amount}.")
    return (f"The star is moving away at {speed_short(beta_r)}, so each wave crest has a "
            "longer trip than the one before and the light arrives stretched by "
            f"{amount}.")


def _explain_galaxy(state: State) -> str:
    shift = state.shift
    if shift.beyond_horizon:
        return ("With these settings, light from this far away has not had time to reach "
                "you since the Big Bang, so there is nothing to see yet.")
    space = _loose_percent(shift.z_cos)
    if abs(shift.z_dop) < NO_SHIFT_LIMIT:
        return ("The galaxy is not moving through space, but space itself expanded while "
                f"its light travelled to you, stretching the light by {space}.")
    motion = _loose_percent(shift.z_dop)
    if shift.kind == "none":
        return ("The galaxy's motion toward you squeezes the light exactly as much as the "
                "expansion of space stretches it, so the two cancel.")
    if shift.z_dop > 0:
        bigger = "expansion" if shift.log_cos > shift.log_dop else "motion"
        return (f"Both effects stretch the light, the galaxy's own motion by {motion} and "
                f"the expansion of space by {space}, so {bigger} contributes more.")
    if max(abs(shift.z_dop), shift.z_cos) >= 0.1:
        # Large percentages mislead here: -50 % beats +80 %, because factors
        # multiply. Say the factors instead.
        winner = "expansion" if shift.kind == "red" else "motion"
        return (f"The galaxy's motion toward you squeezes each wave to "
                f"{1 + shift.z_dop:.3f} times its length and the expansion of space "
                f"stretches it {1 + shift.z_cos:.3f} times, so {winner} wins.")
    if shift.kind == "red":
        return (f"The galaxy's motion toward you squeezes the light by {motion}, but the "
                f"expansion of space stretches it by {space}, so expansion wins.")
    return (f"The galaxy's motion toward you squeezes the light by {motion}, more than the "
            f"{space} stretch from the expansion of space, so motion wins.")
