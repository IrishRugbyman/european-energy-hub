"""Rewrite the headline numbers of README.md from the live API.

The numbers sit between ``<!-- live:NAME -->`` and ``<!-- /live -->`` markers; everything else in
the README is left alone. Run by hand after a model refit, then commit:

    .venv/bin/python scripts/update_readme.py            # rewrite
    .venv/bin/python scripts/update_readme.py --check    # exit 1 if the README is out of date
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

README = Path(__file__).resolve().parents[2] / "README.md"
API = "http://127.0.0.1:8004/api"
_BLOCK = re.compile(r"(<!-- live:([a-z-]+) -->)(.*?)(<!-- /live -->)", re.DOTALL)


def render(signal: dict, book: dict) -> dict[str, str]:
    """Text of every block, from /api/imbalance/signal and /api/spreads/portfolio-backtest."""
    acc, sharpe = f"{signal['accuracy_pct']:.1f}%", f"{signal['model']['sharpe']:.2f}"
    oos, solo, sig = book["portfolio_oos"], book["de_lu"], book["significance"]
    dsr, dsr_solo = sig["portfolio_oos"]["dsr"], sig["de_lu"]["dsr"]
    ci, ci_solo = sig["bootstrap_portfolio_oos"], sig["bootstrap_de_lu"]
    return {
        "imbalance-row": f"{acc} directional accuracy, Sharpe {sharpe} OOS",
        "imbalance-signal": (
            f"Model accuracy on the excess-above-trend target: **{acc}** vs "
            f"{signal['naive_accuracy_pct']:.1f}% naive (n = {signal['n_oos']}, data to "
            f"{signal['as_of']}). OOS Sharpe **{sharpe}** net of "
            f"{signal['cost_per_mwh']:g} EUR/MWh round-trip cost."
        ),
        "imbalance-naive": (
            f"The naive always-long baseline earns Sharpe {signal['structural_long']['sharpe']:.0f}"
            " - this is structural, not skill, because reBAP is positive "
            f"{signal['naive_pos_rate_pct']:.1f}% of OOS days."
        ),
        "portfolio-headline": (
            f"OOS portfolio Sharpe {oos['sharpe']:.2f} vs {solo['sharpe']:.2f} for DE-LU alone "
            f"(data to {book['as_of']}). Diversification ratio "
            f"{book['diversification_ratio']:.2f}x."
        ),
        "portfolio-table": (
            "\n| Metric | Portfolio | DE-LU alone |\n|---|---|---|\n"
            f"| OOS Sharpe | {oos['sharpe']:.2f} | {solo['sharpe']:.2f} |\n"
            f"| Deflated Sharpe ({sig['n_trials']}-trial haircut) | {dsr:.2f} | {dsr_solo:.2f} |\n"
            "| Block-bootstrap 90% CI (10-day blocks, 2000 resamples) "
            f"| [{ci['ci_low']:.2f}, {ci['ci_high']:.2f}] "
            f"| [{ci_solo['ci_low']:.2f}, {ci_solo['ci_high']:.2f}] |\n"
        ),
    }


def apply(text: str, blocks: dict[str, str]) -> str:
    """Put each block between its markers; a missing or unknown marker is an error."""
    found = [m[2] for m in _BLOCK.finditer(text)]
    if sorted(found) != sorted(blocks):
        raise ValueError(f"README markers {sorted(found)} do not match {sorted(blocks)}")
    return _BLOCK.sub(lambda m: f"{m[1]}{blocks[m[2]]}{m[4]}", text)


def _get(path: str) -> dict:
    with urllib.request.urlopen(f"{API}{path}", timeout=60) as resp:
        return json.load(resp)


def main() -> int:
    """Rewrite or check the README; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report whether it is current")
    args = parser.parse_args()
    before = README.read_text()
    after = apply(before, render(_get("/imbalance/signal"), _get("/spreads/portfolio-backtest")))
    if before == after:
        print("README is up to date")
        return 0
    if args.check:
        print("README numbers are out of date: run scripts/update_readme.py")
        return 1
    README.write_text(after)
    print("README updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
