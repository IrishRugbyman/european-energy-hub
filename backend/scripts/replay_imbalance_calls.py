"""Replay the imbalance direction call on history: the number the live calls are held to.

Run by hand after a change to the rule, never by the refresh. It applies the live function
(``analytics.imbalance_calls.predictions``) to every past day and writes
``results/imbalance_calls_backtest.csv``, committed, which the refresh loads.

    cd ~/quant/energy/backend && PYTHONPATH=. heavy .venv/bin/python scripts/replay_imbalance_calls.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analytics import imbalance_calls as ic  # noqa: E402


def main() -> None:
    """Score every past day and write the CSV."""
    pred = ic.predictions(ic.load_daily())
    end = pred["excess"].last_valid_index().date()
    run_id = f"replay-{ic.MODEL}-{ic.MODEL_VERSION}-{end}"
    out = pd.DataFrame(ic.score_replay(pred)).assign(run_id=run_id)
    out.to_csv(ic.BACKTEST_CSV, index=False)
    print(out.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
