"""Guards on refresh.py's INGEST_FETCHERS list.

This list is a set of bare strings passed to a subprocess, so a name that does not
correspond to a working `ingest.py` command fails only at runtime, as a WARNING line
buried in the journal, while the affected dashboard silently goes stale.

That is exactly what happened twice:
  - `smard-imbalance-de` stayed in the list after being disabled, so every refresh
    raised and /imbalance froze for 11 days.
  - `entso-e-hydro` was never added, so the hydro tables froze for 7 weeks while the
    UI presented mid-June reservoir levels as current.

These tests turn both failure modes into a red test instead of a log line.
"""

from __future__ import annotations

import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import refresh  # noqa: E402
from refresh import (  # noqa: E402
    DEFAULT_INGEST_TIMEOUT,
    INGEST_ARGS,
    INGEST_FETCHERS,
    INGEST_TIMEOUTS,
)

MARKET_DATA_DIR = Path(__file__).resolve().parents[3] / "market-data"
MARKET_DATA_VENV = MARKET_DATA_DIR / ".venv" / "bin" / "python"

# Fetchers that exist as CLI commands but must never be called: they raise on invocation.
DISABLED_FETCHERS = {"smard-imbalance-de"}


def _cli_commands() -> set[str]:
    """Return the command names `ingest.py --help` advertises."""
    result = subprocess.run(
        [str(MARKET_DATA_VENV), "ingest.py", "--help"],
        cwd=str(MARKET_DATA_DIR),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"ingest.py --help failed: {result.stderr[:500]}"
    # Click lists commands as two-space-indented "  name  description".
    return set(re.findall(r"^\s{2}([a-z0-9][a-z0-9-]*)\s{2,}", result.stdout, re.MULTILINE))


needs_market_data = pytest.mark.skipif(
    not MARKET_DATA_VENV.exists(),
    reason="market-data venv not present; CLI name check needs the sibling repo",
)


def test_ingest_fetchers_has_no_duplicates():
    assert len(INGEST_FETCHERS) == len(set(INGEST_FETCHERS))


def test_ingest_fetchers_excludes_disabled_fetchers():
    listed = DISABLED_FETCHERS & set(INGEST_FETCHERS)
    assert not listed, (
        f"{sorted(listed)} raise on invocation and must not be in INGEST_FETCHERS. "
        "reBAP comes from `rebap-de` (Netztransparenz), not SMARD."
    )


def test_imbalance_and_hydro_sources_are_ingested():
    """The series that silently froze (or would silently go stale next to one that doesn't)
    must stay wired up. nrv-saldo-de writes the same table as rebap-de (imbalance_prices_de)
    and feeds build_rebap_signal's nrv_dev_lag1 feature - if it drops out of the list while
    rebap-de stays in, nrv_mean_mw goes stale silently next to columns that keep updating.
    """
    for fetcher in ("rebap-de", "nrv-saldo-de", "entso-e-hydro"):
        assert fetcher in INGEST_FETCHERS, (
            f"{fetcher} missing: its table stops updating while the UI still labels it current"
        )


def test_ingest_timeout_keys_are_all_ingested_fetchers():
    """A timeout override for a fetcher that is not run is a leftover, not a setting."""
    unknown = set(INGEST_TIMEOUTS) - set(INGEST_FETCHERS)
    assert not unknown, f"INGEST_TIMEOUTS has entries for non-ingested fetchers: {sorted(unknown)}"


def test_ingest_timeouts_are_positive_and_at_least_the_default():
    for fetcher, timeout in INGEST_TIMEOUTS.items():
        assert timeout >= DEFAULT_INGEST_TIMEOUT, (
            f"{fetcher} override ({timeout}s) is below the {DEFAULT_INGEST_TIMEOUT}s default; "
            "an override exists to give a slow fetcher more room, not less"
        )


@needs_market_data
def test_every_ingest_fetcher_is_a_real_cli_command():
    commands = _cli_commands()
    assert commands, "parsed no commands from ingest.py --help; the parser needs updating"
    missing = [f for f in INGEST_FETCHERS if f not in commands]
    assert not missing, f"not valid `ingest.py` commands: {missing}"


@needs_market_data
@pytest.mark.parametrize("fetcher", sorted(INGEST_ARGS))
def test_ingest_options_are_ones_the_command_takes(fetcher):
    assert fetcher in INGEST_FETCHERS
    shown = subprocess.run(
        [str(MARKET_DATA_VENV), "ingest.py", fetcher, "--help"],
        cwd=str(MARKET_DATA_DIR),
        capture_output=True,
        text=True,
        timeout=60,
    ).stdout
    for option in (a for a in INGEST_ARGS[fetcher] if a.startswith("--")):
        assert f"{option} " in shown, f"{fetcher} has no {option}"


def test_run_ingest_passes_the_options(monkeypatch):
    seen = []

    def fake_run(cmd, **kwargs):
        seen.append(cmd[2:])
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(refresh.subprocess, "run", fake_run)
    assert refresh.run_ingest("entso-e-load") is None
    assert refresh.run_ingest("agsi") is None
    assert seen == [
        ["entso-e-load", "--zone", "IT-NORD", "--kind", "forecast", "--ahead", "1"],
        ["agsi"],
    ]


class _FakeClock:
    """Each fake fetch advances time by its scripted duration."""

    def __init__(self, durations: dict[str, float]):
        self.now = 0.0
        self.durations = durations
        self.calls: list[tuple[str, float]] = []

    def clock(self) -> float:
        return self.now

    def run(self, fetcher: str, timeout: float) -> str | None:
        self.calls.append((fetcher, timeout))
        self.now += min(self.durations.get(fetcher, 10.0), timeout)
        return "timed out" if self.durations.get(fetcher, 10.0) > timeout else None


def test_ingest_phase_skips_fetchers_once_the_budget_is_spent():
    # a eats 2000 s of a 2700 s budget, b eats 650 s: 50 s remain, under the 60 s floor,
    # so c is skipped and the rebuild still gets its time (the 2026-12-09 failure mode).
    from refresh import run_ingest_phase

    fake = _FakeClock({"a": 2000, "b": 650, "c": 10})
    failed = run_ingest_phase(["a", "b", "c"], budget_s=2700, run=fake.run, clock=fake.clock)
    assert list(failed) == ["c"] and "skipped" in failed["c"]
    assert [f for f, _ in fake.calls] == ["a", "b"]


def test_ingest_phase_caps_each_timeout_to_the_remaining_budget():
    # b is handed 700 s (2700 - 2000), not its own ceiling: a slow b cannot overrun.
    from refresh import run_ingest_phase

    fake = _FakeClock({"a": 2000, "b": 5000})
    failed = run_ingest_phase(["a", "b"], budget_s=2700, run=fake.run, clock=fake.clock)
    assert fake.calls[1] == ("b", 700.0)
    assert fake.now == 2700.0
    assert failed == {"b": "timed out"}


def test_ingest_phase_runs_everything_when_fetchers_are_fast():
    from refresh import run_ingest_phase

    fake = _FakeClock({})
    assert run_ingest_phase(["a", "b", "c"], budget_s=2700, run=fake.run, clock=fake.clock) == {}
    assert len(fake.calls) == 3


def test_ingest_budget_leaves_room_for_the_rebuild_inside_the_unit_timeout():
    from refresh import INGEST_BUDGET_S

    assert INGEST_BUDGET_S <= 3600 - 600


def test_entso_e_shares_no_lane_with_another_source():
    """A slow ENTSO-E must only cost ENTSO-E: whatever follows it in a lane is skipped."""
    from refresh import INGEST_LANES

    kinds = [{f.startswith("entso-e-") for f in lane} for lane in INGEST_LANES]
    assert all(len(k) == 1 for k in kinds)
    assert 1 <= sum(k == {True} for k in kinds) <= 2, "each ENTSO-E lane adds 8 requests at once"


def test_the_ecb_fixing_is_fetched_before_the_british_prices_it_converts():
    from refresh import INGEST_LANES

    lane = next(lane for lane in INGEST_LANES if "gb-market-index" in lane)
    assert lane.index("ecb-fx") < lane.index("gb-market-index")


def test_ingest_lanes_run_together_and_in_order_inside_a_lane():
    from refresh import run_ingest_lanes

    both_started = threading.Barrier(2, timeout=5)  # breaks, and so fails, if one lane waits
    calls = []

    def run(fetcher: str, timeout: float) -> str | None:
        if fetcher in ("a1", "b1"):
            both_started.wait()
        calls.append(fetcher)
        return None

    assert run_ingest_lanes([["a1", "a2"], ["b1", "b2"]], run=run) == {}
    assert sorted(calls) == ["a1", "a2", "b1", "b2"]
    assert calls.index("a1") < calls.index("a2") and calls.index("b1") < calls.index("b2")


def test_ingest_lanes_report_the_failures_of_every_lane():
    from refresh import run_ingest_lanes

    errors = {"a1": "timed out", "b2": "exit 1"}
    failed = run_ingest_lanes([["a1", "a2"], ["b1", "b2"]], run=lambda f, timeout: errors.get(f))
    assert failed == errors


def test_generation_is_fetched_before_the_border_fetchers():
    """gen-full has no other scheduled run; the nightly ingest covers ntc and scheduled."""
    from refresh import INGEST_LANES

    for lane in INGEST_LANES:
        if "entso-e-gen-full" in lane:
            before = lane[: lane.index("entso-e-gen-full")]
            assert not {"entso-e-ntc", "entso-e-scheduled"} & set(before)


@needs_market_data
def test_ingest_alert_waits_for_four_runs_and_says_which_source(tmp_path, monkeypatch):
    from loaders import run_health
    from refresh import ingest_alert

    monkeypatch.setattr(run_health, "HEALTH_DIR", tmp_path)
    alerts = [ingest_alert({"entso-e-ntc": "timed out after 565s"}, 24) for _ in range(5)]
    assert [bool(a) for a in alerts] == [False, False, False, True, False]
    assert "entso-e-ntc: 4 runs in a row" in alerts[3] and "timed out" in alerts[3]
    assert ingest_alert({}, 24) == ""


@needs_market_data
def test_ingest_alert_is_immediate_when_a_quarter_of_the_sources_fail(tmp_path, monkeypatch):
    from loaders import run_health
    from refresh import ingest_alert

    monkeypatch.setattr(run_health, "HEALTH_DIR", tmp_path)
    assert "6 of 24" in ingest_alert({f"s{i}": "down" for i in range(6)}, 24)
