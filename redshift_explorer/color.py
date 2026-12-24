"""Colours of light: blackbodies and single wavelengths. No interface code."""

from __future__ import annotations

import math

import numpy as np

VISIBLE_NM = (380.0, 750.0)
WIEN_NM_K = 2_897_771.955

_T_LOW, _T_HIGH = 700.0, 400_000.0


def _cie_xyz(nm: np.ndarray) -> np.ndarray:
    """CIE 1931 colour matching functions (Wyman, Sloan & Shirley 2013 fit)."""

    def lobe(centre, left, right):
        width = np.where(nm < centre, left, right)
        return np.exp(-0.5 * ((nm - centre) * width) ** 2)

    x = (1.056 * lobe(599.8, 0.0264, 0.0323) + 0.362 * lobe(442.0, 0.0624, 0.0374)
         - 0.065 * lobe(501.1, 0.0490, 0.0382))
    y = 0.821 * lobe(568.8, 0.0213, 0.0247) + 0.286 * lobe(530.9, 0.0613, 0.0322)
    z = 1.217 * lobe(437.0, 0.0845, 0.0278) + 0.681 * lobe(459.0, 0.0385, 0.0725)
    return np.stack([x, y, z])


_XYZ_TO_RGB = np.array([
    [3.2404542, -1.5371385, -0.4985314],
    [-0.9692660, 1.8760108, 0.0415560],
    [0.0556434, -0.2040259, 1.0572252],
])


def _build_blackbody_table(size: int = 1024) -> np.ndarray:
    nm = np.arange(380.0, 781.0, 5.0)
    temperature = np.geomspace(_T_LOW, _T_HIGH, size)
    exponent = 1.438776877e7 / (nm[None, :] * temperature[:, None])
    # Planck's law in logs, scaled per row, so cool bodies do not underflow.
    log_power = -5.0 * np.log(nm)[None, :] - exponent - np.log(-np.expm1(-exponent))
    power = np.exp(log_power - log_power.max(axis=1, keepdims=True))
    rgb = np.clip(power @ _cie_xyz(nm).T @ _XYZ_TO_RGB.T, 0.0, None)
    rgb /= rgb.max(axis=1, keepdims=True)
    return np.where(rgb <= 0.0031308, 12.92 * rgb, 1.055 * rgb ** (1 / 2.4) - 0.055)


_BLACKBODY = _build_blackbody_table()


def blackbody_rgb(temperature: float) -> tuple[int, int, int]:
    """Hue of a blackbody, scaled to full brightness."""
    t = min(max(temperature, _T_LOW), _T_HIGH)
    row = (len(_BLACKBODY) - 1) * math.log(t / _T_LOW) / math.log(_T_HIGH / _T_LOW)
    r, g, b = _BLACKBODY[round(row)]
    return round(255 * r), round(255 * g), round(255 * b)


def glow_strength(temperature: float) -> float:
    """How brightly to draw it: cool bodies fade out of visible light."""
    if temperature <= 0:
        return 0.0
    return min(max(math.log(temperature / 600.0) / math.log(2600.0 / 600.0), 0.0), 1.0)


def spectrum_rgb(nm: np.ndarray, invisible: tuple[int, int, int]) -> np.ndarray:
    """Rainbow colours for an array of wavelengths, as uint8 rows of RGB.

    Outside the visible range the result fades into the `invisible` colour.
    """
    nm = np.asarray(nm, dtype=float)
    stops = [380, 410, 440, 490, 510, 580, 645, 750]
    rgb = np.stack([
        np.interp(nm, stops, [120, 126, 0, 0, 0, 255, 255, 205]),
        np.interp(nm, stops, [0, 0, 0, 255, 255, 255, 0, 0]),
        np.interp(nm, stops, [160, 219, 255, 255, 0, 0, 0, 0]),
    ], axis=-1)
    weight = np.interp(nm, [372, 405, 690, 765], [0.0, 1.0, 1.0, 0.0])[..., None]
    base = np.asarray(invisible, dtype=float)
    return np.rint(base + (0.88 * rgb - base) * weight).astype(np.uint8)


def light_band(nm: float) -> str:
    if nm < VISIBLE_NM[0]:
        return "ultraviolet"
    return "visible" if nm <= VISIBLE_NM[1] else "infrared"
