"""Sharpe ratios for the JSON payloads, computed by quant-lib.

quant_lib.validation.sharpe returns NaN for a short or zero-variance series, which would
break the JSON the API serves, so every number that reaches a payload goes through
``sharpe_or_none``: ``None`` (JSON ``null``) wherever the old inline closures returned
``None``. Payload rounding stays here, in energy.

Sample standard deviation (ddof=1) everywhere, as in quant-lib. Until 2026-12-10 the
numpy closures used the population std (ddof=0), which put those Sharpes higher by
``sqrt(n / (n - 1))`` (0.2 to 0.7 % at n = 70-250); see docs/CHANGELOG.md.
"""

from __future__ import annotations

import numpy as np

from quant_lib.validation import TRADING_DAYS, sharpe


def sharpe_or_none(pnl, *, min_obs: int = 10, nd: int | None = 3) -> float | None:
    """Annualised Sharpe of a daily P&L array, or ``None`` below ``min_obs`` / at zero vol."""
    a = np.asarray(pnl, dtype=float)
    if len(a) < min_obs:
        return None
    value = sharpe(a, TRADING_DAYS)
    if not np.isfinite(value):
        return None
    return float(round(value, nd)) if nd is not None else float(value)
