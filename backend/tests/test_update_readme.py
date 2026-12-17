"""README numbers come from the endpoints: every block is filled, nothing else moves."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from update_readme import README, apply, render  # noqa: E402

SIGNAL = {
    "as_of": "2026-11-30",
    "n_oos": 666,
    "accuracy_pct": 65.6,
    "naive_accuracy_pct": 49.2,
    "naive_pos_rate_pct": 98.1,
    "cost_per_mwh": 2.0,
    "model": {"sharpe": 4.434},
    "structural_long": {"sharpe": 26.634},
}
BOOK = {
    "as_of": "2026-12-17",
    "diversification_ratio": 1.265,
    "portfolio_oos": {"sharpe": 3.849},
    "de_lu": {"sharpe": 1.164},
    "significance": {
        "n_trials": 25,
        "portfolio_oos": {"dsr": 0.9867},
        "de_lu": {"dsr": 0.2278},
        "bootstrap_portfolio_oos": {"ci_low": 2.747, "ci_high": 5.224},
        "bootstrap_de_lu": {"ci_low": 0.207, "ci_high": 2.076},
    },
}


def test_render_portfolio_table_keeps_portfolio_and_single_zone_apart():
    table = render(SIGNAL, BOOK)["portfolio-table"]
    assert "| OOS Sharpe | 3.85 | 1.16 |" in table
    assert "| Deflated Sharpe (25-trial haircut) | 0.99 | 0.23 |" in table
    assert "| [2.75, 5.22] | [0.21, 2.08] |" in table


def test_apply_replaces_only_between_markers_and_is_stable():
    text = "a 1.0 <!-- live:x -->old<!-- /live --> b <!-- live:y --><!-- /live --> 2.0"
    once = apply(text, {"x": "new", "y": "Y"})
    assert once == "a 1.0 <!-- live:x -->new<!-- /live --> b <!-- live:y -->Y<!-- /live --> 2.0"
    assert apply(once, {"x": "new", "y": "Y"}) == once


def test_apply_lost_marker_is_an_error():
    with pytest.raises(ValueError, match="do not match"):
        apply("no markers", {"x": "new"})


def test_readme_carries_every_marker():
    text = apply(README.read_text(), render(SIGNAL, BOOK))
    assert "**65.6%** vs 49.2% naive (n = 666, data to 2026-11-30)" in text
