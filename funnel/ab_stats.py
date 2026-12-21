"""A/B test statistics with the standard library only."""

from __future__ import annotations

import math


def norm_cdf(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def two_proportion_test(x_c: int, n_c: int, x_t: int, n_t: int, alpha: float = 0.05) -> dict:
    """Two-sided z-test for p_t - p_c, with a Wald CI on the absolute difference."""
    p_c, p_t = x_c / n_c, x_t / n_t
    pooled = (x_c + x_t) / (n_c + n_t)
    se_pooled = math.sqrt(pooled * (1 - pooled) * (1 / n_c + 1 / n_t))
    z = (p_t - p_c) / se_pooled
    p_value = 2 * (1 - norm_cdf(abs(z)))
    se = math.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)
    zc = 1.959964 if alpha == 0.05 else _z(1 - alpha / 2)
    diff = p_t - p_c
    return {
        "control_rate": p_c, "treatment_rate": p_t, "abs_lift_pp": diff * 100,
        "rel_lift_pct": diff / p_c * 100 if p_c else float("nan"),
        "ci95_pp": ((diff - zc * se) * 100, (diff + zc * se) * 100),
        "z": z, "p_value": p_value, "significant": p_value < alpha,
    }


def srm_check(n_c: int, n_t: int, expected_split: float = 0.5) -> dict:
    """Sample-ratio mismatch: chi-square goodness of fit, 1 dof."""
    total = n_c + n_t
    e_c, e_t = total * expected_split, total * (1 - expected_split)
    chi2 = (n_c - e_c) ** 2 / e_c + (n_t - e_t) ** 2 / e_t
    p = 1 - _chi2_1dof_cdf(chi2)
    return {"chi2": chi2, "p_value": p, "srm_detected": p < 0.001}


def mde(baseline: float, n_per_arm: int, alpha: float = 0.05, power: float = 0.8) -> float:
    """Minimum detectable absolute effect (in percentage points) for a given sample size."""
    z_a, z_b = _z(1 - alpha / 2), _z(power)
    return (z_a + z_b) * math.sqrt(2 * baseline * (1 - baseline) / n_per_arm) * 100


def sample_size(baseline: float, abs_effect: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Users per arm to detect an absolute effect (as a fraction, e.g. 0.03)."""
    z_a, z_b = _z(1 - alpha / 2), _z(power)
    p2 = baseline + abs_effect
    pbar = (baseline + p2) / 2
    n = ((z_a * math.sqrt(2 * pbar * (1 - pbar)) + z_b * math.sqrt(baseline * (1 - baseline) + p2 * (1 - p2))) ** 2
         / abs_effect ** 2)
    return math.ceil(n)


def _z(p: float) -> float:
    """Inverse normal CDF by bisection (plenty accurate for reporting)."""
    lo, hi = -10.0, 10.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if norm_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _chi2_1dof_cdf(x: float) -> float:
    return math.erf(math.sqrt(x / 2)) if x > 0 else 0.0
