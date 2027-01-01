"""The daily brief of past days: the template, Haiku and Sonnet side by side, and how often each passes.

Run by hand after a change to the facts, the prompt, the checks or the model. Reads the live
snapshot, cut at each past day, and writes nothing but the comparison file. Needs the API key of
``brief_writer.read_key``; ``--template`` needs none and shows the facts only.

    PYTHONPATH=. heavy .venv/bin/python scripts/replay_brief.py --days 20
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import duckdb
import pandas as pd
from loguru import logger

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from analytics import brief, brief_writer  # noqa: E402

MODELS = ("claude-haiku-5-5", "claude-sonnet-5-6")
STEP_DAYS = 9  # not a multiple of 7, so that every weekday and many months are covered


def cost(model: str, text: dict) -> float:
    """USD spent on one brief, failed attempt included."""
    price_in, price_out = brief_writer.PRICES[model]
    return (text["input_tokens"] * price_in + text["output_tokens"] * price_out) / 1e6


def main() -> None:
    """Write the comparison file and print the pass rates."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=20)
    parser.add_argument("--template", action="store_true", help="facts only, no API call")
    parser.add_argument("--out", type=Path, default=BACKEND / "data" / "brief_replay.md")
    args = parser.parse_args()

    key = None if args.template else brief_writer.read_key()
    if key is None and not args.template:
        sys.exit(f"no API key: set ANTHROPIC_API_KEY or put it in {brief_writer.KEY_FILE}")
    models = () if args.template else MODELS

    conn = duckdb.connect(str(BACKEND / "data" / "energy_hub.duckdb"), read_only=True)
    frames = brief.load_frames(lambda sql: conn.execute(sql).df())
    last = pd.to_datetime(frames["power"]["price_date"]).max().date() - timedelta(days=1)
    days = [last - timedelta(days=STEP_DAYS * k) for k in range(args.days)]
    facts = {d: brief.build_facts(brief.frames_as_of(frames, d), d) for d in days}

    logger.remove()  # refusals are in the file
    jobs = [(d, m) for d in days for m in models]
    with ThreadPoolExecutor(4) as pool:
        texts = pool.map(
            lambda j: brief_writer.compose(facts[j[0]], brief_writer.claude(key, j[1]), j[1]), jobs
        )
        written = dict(zip(jobs, texts, strict=True))

    lines = ["# Daily brief, past days", ""]
    for d in days:
        options = {"template": brief.template(facts[d])} | {m: written[d, m] for m in models}
        lines += [f"## {d}", ""]
        for name, text in options.items():
            state = ""
            if name != "template":
                state = f" ({text['source']}, {text['attempts']} attempts)"
            lines += [f"**{name}**{state}: {text['headline']}", ""]
            lines += [" ".join(s["text"] for s in text["sentences"]), ""]
            if text.get("note"):
                lines += [f"Refused: {text['note']}", ""]
    for m in models:
        done = [written[d, m] for d in days]
        passed = [t for t in done if t["source"] == "model"]
        first = sum(t["attempts"] == 1 for t in passed)
        spent = sum(cost(m, t) for t in done)
        line = (
            f"{m}: {len(passed)} of {len(done)} shown, {first} at the first attempt, "
            f"{spent / len(done) * 100:.3f} US cents a brief"
        )
        lines.append(f"- {line}")
        print(line)
    args.out.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
