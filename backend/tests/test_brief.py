"""The daily brief: which moves it finds, what it says on a bad day, what text it refuses.

Expected values are worked by hand in the comments; none comes from running the code under test.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import duckdb
import pandas as pd
import pytest
from analytics import brief as b
from analytics import brief_writer as w

TODAY = date(2027, 1, 1)  # a Friday: the newest auction is for Saturday 2 January
DAY = date(2027, 1, 2)


def power_frame(moves: dict[str, float], days: int = 400, skip: tuple[str, ...] = ()):
    """Each market at 100 with a weekly wobble of +-1 on Saturdays, then ``moves`` on the last day."""
    rows = []
    for zone in b.POWER_ZONES:
        for k in range(days, -1, -1):
            d = DAY - timedelta(days=k)
            if k == 0 and zone in skip:
                continue
            level = 100.0
            if d.weekday() == 5:
                level += 1.0 if (k // 7) % 2 else -1.0
            if k == 0:
                level = 100.0 + moves.get(zone, 1.0)
            rows.append((zone, d, level))
    return pd.DataFrame(rows, columns=["zone", "price_date", "base_eur"])


def facts_of(make, frame, today=TODAY) -> b.Facts:
    out = b.Facts(today=today)
    make(frame, today, out)
    return out


def by_id(out: b.Facts, fact_id: str) -> b.Fact:
    return next(f for f in out.facts if f.id == fact_id)


# ---------------------------------------------------------------- facts


def test_power_facts_state_level_change_and_rank_the_unusual_market_first():
    out = facts_of(b.power_facts, power_frame({"ES": -40.0, "DE-LU": 20.5}))
    de, es = by_id(out, "power:DE-LU"), by_id(out, "power:ES")
    assert de.text == (
        "Day-ahead power in Germany averages 120.5 EUR/MWh for Saturday 2 January, "
        "up 20.5 from the day before."
    )
    assert (de.directions, es.directions) == (("up",), ("down",))
    # 52 Saturdays in the 364 days before, every one a move of 1, all smaller than 40.
    assert (es.beats, es.n) == (52, 52)
    assert abs(es.z) > abs(de.z) > b.NOTABLE_Z


def test_power_breadth_counts_markets_and_averages_their_changes():
    # 16 markets +1, Germany +20.5, Spain -40: mean (16 + 20.5 - 40) / 18 = -0.194 -> down 0.2
    out = facts_of(b.power_facts, power_frame({"ES": -40.0, "DE-LU": 20.5}))
    assert by_id(out, "power:breadth").text == (
        "Day-ahead power rises in 17 of 18 European markets for Saturday 2 January and falls in 1; "
        "the average change is down 0.2 EUR/MWh."
    )
    assert out.headline == "Power rises in 17 of 18 European markets for Saturday 2 January"


def test_power_facts_missing_zone_is_named_and_not_replaced_by_its_old_price():
    out = facts_of(b.power_facts, power_frame({}, skip=("IT-NORD", "FR")))
    assert out.missing == ["Day-ahead power for Saturday 2 January: France, northern Italy"]
    assert not {"power:FR", "power:IT-NORD"} & {f.id for f in out.facts}
    assert "in 16 of 16 European" in by_id(out, "power:breadth").text


def test_power_facts_when_most_markets_lack_the_new_day_tell_the_day_before():
    only = ("DE-LU", "FR")
    skip = tuple(z for z in b.POWER_ZONES if z not in only)
    out = facts_of(b.power_facts, power_frame({}, skip=skip))
    assert {f.day for f in out.facts} == {"2027-01-01"}
    assert len([f for f in out.facts if f.group == "power"]) == 18


def test_power_facts_old_table_gives_no_fact():
    out = facts_of(b.power_facts, power_frame({}), today=date(2027, 1, 5))  # 3 days, limit is 2
    assert out.facts == []
    assert out.missing == ["Day-ahead power: no recent prices"]


def test_power_facts_without_the_day_before_say_nothing_about_the_change():
    frame = power_frame({"DE-LU": 30.0})
    gap = (frame["zone"] == "DE-LU") & (frame["price_date"] == DAY - timedelta(days=1))
    out = facts_of(b.power_facts, frame[~gap])
    assert "power:DE-LU" not in {f.id for f in out.facts}
    assert out.missing == ["Day-ahead power for Saturday 2 January: Germany"]


def test_fuel_facts_date_a_carried_forward_price_to_the_day_it_traded():
    # TTF traded 29 and 30 December, then was carried to 1 January. EUA last moved on 20 December.
    days = [date(2026, 12, 19) + timedelta(days=k) for k in range(14)]
    ttf = [60.0] * 10 + [64.0, 63.7, 63.7, 63.7]
    eua = [80.0] + [81.0] * 13
    frame = pd.DataFrame({"price_date": days, "ttf_eur_mwh": ttf, "eua_eur_t": eua})
    out = facts_of(b.fuel_facts, frame)
    assert [f.text for f in out.facts] == [
        "TTF gas was 63.7 EUR/MWh on Wednesday 30 December, down 0.3 from Tuesday 29 December."
    ]
    assert out.missing == ["EU carbon: last price is Sunday 20 December"]
    assert out.facts[0].z is None  # two past changes are not a history


def storage_frame(last: date, now: float, past: float, week_ago: float) -> pd.DataFrame:
    """Five past years flat at ``past``; this year ``week_ago`` until a week before, then ``now``."""
    start = date(last.year - 5, 1, 1)
    days = [start + timedelta(days=k) for k in range((last - start).days + 1)]
    values = [
        past
        if d.year < last.year
        else (now if (last - d).days == 0 else week_ago)
        for d in days
    ]  # fmt: skip
    return pd.DataFrame({"gas_day": days, "full_pct": values})


def test_storage_fact_compares_with_five_earlier_years_not_with_itself():
    # 48.4 against a past average of 62.5 is 14.1 below. Counting the day itself in the average
    # would give (4 x 62.5 + 48.4) / 5 = 59.7 and 11.3 below.
    frame = storage_frame(date(2026, 12, 30), now=48.4, past=62.5, week_ago=48.9)
    (fact,) = facts_of(b.storage_facts, frame).facts
    assert fact.text == (
        "EU gas storage was 48.4% full on Wednesday 30 December, 14.1 points below its 5-year "
        "average for the date, and down 0.5 points in a week."
    )
    assert fact.directions == ("below", "down")


def test_storage_fact_on_29_february_uses_the_28th_of_other_years():
    frame = storage_frame(date(2028, 2, 29), now=50.0, past=40.0, week_ago=50.0)
    (fact,) = facts_of(b.storage_facts, frame, today=date(2028, 3, 1)).facts
    assert "10.0 points above its 5-year average" in fact.text
    assert "unchanged in a week" in fact.text


def test_flow_fact_names_the_direction_of_the_power_and_a_reversal():
    days = [date(2026, 12, 30), date(2026, 12, 31)]
    frame = pd.DataFrame(
        [
            (days[0], "DE-LU", "FR", -1000.0),
            (days[1], "DE-LU", "FR", -2429.0),  # France to Germany, 1,429 more
            (days[0], "BE", "DE-LU", -730.0),
            (days[1], "BE", "DE-LU", 373.0),
            (days[0], "NL", "NO-2", 100.0),  # stops a day early: left out
        ],
        columns=["price_date", "from_zone", "to_zone", "net_flow_mw"],
    )
    out = facts_of(b.flow_facts, frame)
    assert {f.text for f in out.facts} == {
        "Power flow from France to Germany averaged 2,429 MW on Thursday 31 December, "
        "up 1,429 from the day before.",
        "Power flow from Belgium to Germany averaged 373 MW on Thursday 31 December, "
        "against 730 MW the other way the day before.",
    }


def test_score_needs_a_history_and_some_variation():
    assert b.score(5.0, pd.Series([1.0, -1.0] * 9)) == {}  # 18 changes, 20 needed
    assert b.score(5.0, pd.Series([0.0] * 30)) == {}
    # Mean 0; sample variance of fifteen +1 and fifteen -1 is 30/29, so z = 5 / 1.01709 = 4.92
    assert b.score(5.0, pd.Series([1.0, -1.0] * 15)) == {"z": 4.92, "beats": 30, "n": 30}


def test_score_counts_distance_from_the_usual_change_not_size():
    # The series usually falls by 9 or 11. A rise of 2 is smaller than all of those falls, and
    # further from the usual fall of 10 (12 away) than any of them (1 away).
    assert b.score(2.0, pd.Series([-9.0, -11.0] * 15))["beats"] == 30


def fact(fact_id: str, group: str, z: float | None, text: str = "x", **kw) -> b.Fact:
    return b.Fact(fact_id, group, text, "2027-01-02", "/power", kw.pop("directions", ()), z=z, **kw)


def test_select_keeps_the_fixed_facts_and_caps_each_group():
    ranked = [
        fact("power:CH", "power", 5.0),
        fact("power:RO", "power", -4.0),
        fact("power:HU", "power", 3.9),  # Germany, CH and RO already fill the group
        fact("flow:a", "flow", 3.0),
        fact("flow:b", "flow", 2.9),
        fact("fuel:ttf", "fuel", 1.4),  # under the threshold
        fact("power:breadth", "breadth", 0.1),
        fact("power:DE-LU", "power", 0.1),
        fact("storage:EU", "storage", None),
    ]
    assert [f.id for f in b.select(ranked)] == [
        "power:breadth", "power:DE-LU", "power:CH", "power:RO", "flow:a", "storage:EU",
    ]  # fmt: skip


# ---------------------------------------------------------------- what a model may not say

CHOSEN = [
    fact(
        "power:DE-LU", "power", 2.4,
        "Day-ahead power in Germany averages 120.4 EUR/MWh for Saturday 2 January, up 75.6 from "
        "the day before.",
        directions=("up",), places=("Germany",),
    ),
    fact(
        "spread:DE-LU", "spread", 2.0,
        "The clean spark spread in Germany was -112.6 EUR/MWh on Friday 1 January, down 33.0 from "
        "the day before.",
        directions=("down",), places=("Germany",),
    ),
]  # fmt: skip

GOOD = {
    "headline": {"text": "German power up 75.6 EUR/MWh", "facts": ["power:DE-LU"]},
    "sentences": [
        {
            "text": "Power in Germany averages 120.4 EUR/MWh for Saturday 2 January, 75.6 higher "
            "than the day before.",
            "facts": ["power:DE-LU"],
        },
        {
            "text": "The clean spark spread in Germany fell 33.0 to -112.6 EUR/MWh on Friday "
            "1 January.",
            "facts": ["spread:DE-LU"],
        },
    ],
}


def good() -> dict:
    return json.loads(json.dumps(GOOD | {"headline": {
        "text": "Power in Germany up 75.6 EUR/MWh for Saturday 2 January", "facts": ["power:DE-LU"],
    }}))  # fmt: skip


def test_problems_accepts_a_faithful_rewording():
    assert w.problems(good(), CHOSEN) == []


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Power in Germany averages 120 EUR/MWh for Saturday 2 January.", "numbers not in"),
        ("Power in Germany is up 75.6 EUR/MWh for Sunday 3 January.", "dates not in"),
        ("Power in Germany is up 75.6 EUR/MWh for Sunday 2 January.", "weekday"),
        ("Power in Germany is up 75.6 EUR/MWh for Saturday.", "without its full date"),
        ("Power in Germany fell 75.6 EUR/MWh for Saturday 2 January.", "no cited fact goes down"),
        ("Power in Germany is 120.4 EUR/MWh, above average.", "no cited fact goes above"),
        ("Power in France is up 75.6 EUR/MWh.", "places"),
        ("French power is up 75.6 EUR/MWh.", "places"),
        ("Power in Germany is up 75.6 EUR/MWh because of low wind.", "a cause"),
        ("Power in Germany is up 75.6 EUR/MWh, a record.", "a superlative"),
        ("Power in Germany is up 75.6 EUR/MWh tomorrow.", "a relative day"),
        ("Power in Germany doubled to 120.4 EUR/MWh.", "a number in words"),
        ("Power in Germany is up 75.6 EUR/MWh \u2014 a move.", "dash"),
    ],
)
def test_check_sentence_refuses_what_the_fact_does_not_say(text, reason):
    bad = w.check_sentence(text, [CHOSEN[0]])
    assert any(reason in p for p in bad), bad


def test_check_sentence_refuses_a_lost_minus_sign():
    bad = w.check_sentence("The clean spark spread in Germany fell to 112.6 EUR/MWh.", [CHOSEN[1]])
    assert bad == ["lost the minus sign of: 112.6"]


def test_check_sentence_does_not_borrow_a_number_from_a_fact_it_does_not_cite():
    bad = w.check_sentence("Power in Germany is up 33.0 EUR/MWh.", [CHOSEN[0]])
    assert bad == ["numbers not in the cited facts: 33.0"]


def test_problems_refuses_a_forgotten_fact_and_an_invented_id():
    answer = good()
    answer["sentences"].pop()
    answer["headline"]["facts"] = ["power:XX"]
    bad = " | ".join(w.problems(answer, CHOSEN))
    assert "unknown fact ids power:XX" in bad
    assert "facts not told: spread:DE-LU" in bad


def asker(*replies):
    """A stand-in for the API: gives ``replies`` in turn and keeps what it was asked."""
    asked, queue = [], list(replies)

    def ask(messages):
        asked.append(messages[0]["content"])
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return w.Answer(json.dumps(reply), 1000, 200)

    return ask, asked


DAY_FACTS = b.Facts(today=TODAY, facts=CHOSEN, headline="Power rises")


def test_compose_sends_the_reasons_back_once_then_shows_the_second_text():
    wrong = good()
    wrong["sentences"][0]["text"] = "Power in Germany averages 121 EUR/MWh."
    ask, asked = asker(wrong, good())
    out = w.compose(DAY_FACTS, ask)
    assert (out["source"], out["attempts"]) == ("model", 2)
    assert (out["input_tokens"], out["output_tokens"]) == (2000, 400)
    assert "numbers not in the cited facts: 121" in asked[1]


def test_compose_after_two_bad_texts_shows_the_template_word_for_word():
    wrong = good()
    wrong["sentences"][0]["text"] = "Power in Germany soared because of the cold."
    ask, asked = asker(wrong, wrong)
    out = w.compose(DAY_FACTS, ask)
    assert out["source"] == "template"
    assert len(asked) == 2
    assert [s["text"] for s in out["sentences"]] == [f.text for f in CHOSEN]
    assert "a cause" in out["note"]


def test_compose_when_the_api_fails_shows_the_template():
    ask, _ = asker(RuntimeError("no usable answer: refusal"))
    out = w.compose(DAY_FACTS, ask)
    assert (out["source"], out["headline"]) == ("template", "Power rises")
    assert "refusal" in out["note"]


def test_write_without_a_key_calls_nobody(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(w, "KEY_FILE", tmp_path / "absent")
    monkeypatch.setattr(w, "claude", lambda *a: pytest.fail("called the API without a key"))
    out = w.write(DAY_FACTS)
    assert (out["source"], out["note"], out["attempts"]) == ("template", "no API key", 0)


def test_read_key_takes_the_environment_first_then_the_file(monkeypatch, tmp_path):
    file = tmp_path / "env"
    file.write_text("# key for the refresh\nOTHER=1\nANTHROPIC_API_KEY='from-file'\n")
    monkeypatch.setattr(w, "KEY_FILE", file)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert w.read_key() == "from-file"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-env")
    assert w.read_key() == "from-env"


# ---------------------------------------------------------------- the pass and the endpoint


def snapshot(path, **frames) -> None:
    """A database with the tables the brief reads, empty unless given."""
    columns = {
        "power_daily": "zone VARCHAR, price_date DATE, base_eur REAL",
        "multi_zone_spreads": "zone VARCHAR, price_date DATE, css REAL",
        "prices_daily": "price_date DATE, ttf_eur_mwh REAL, eua_eur_t REAL",
        "storage_history": "country VARCHAR, gas_day DATE, full_pct REAL",
        "borders_daily": "price_date DATE, from_zone VARCHAR, to_zone VARCHAR, net_flow_mw REAL",
        "track_record_daily": "model VARCHAR, delivery_day DATE, crps REAL, crps_baseline REAL",
        "hub_calls_ledger": "zone VARCHAR, target_date DATE, direction VARCHAR, strength VARCHAR, "
        "status VARCHAR, hit BOOLEAN, naive_hit BOOLEAN, counted BOOLEAN",
    }
    conn = duckdb.connect(str(path))
    for name, cols in columns.items():
        conn.execute(f"CREATE TABLE {name} ({cols})")
        if name in frames:
            conn.register("_f", frames[name])
            conn.execute(f"INSERT INTO {name} SELECT * FROM _f")
            conn.unregister("_f")
    conn.close()


def plain(facts: b.Facts) -> dict:
    return {**b.template(facts), "source": "template"}


def test_finish_snapshot_writes_one_row_and_dates_it_in_berlin(tmp_path):
    path = tmp_path / "s.duckdb"
    snapshot(path, power_daily=power_frame({"DE-LU": 20.5}))
    # 23:30 UTC on 31 December is already 1 January in Berlin.
    now = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)
    assert b.finish_snapshot(path, now, write=plain) == ""
    conn = duckdb.connect(str(path), read_only=True)
    (payload, _), = conn.execute("SELECT * FROM daily_brief").fetchall()  # fmt: skip
    brief = json.loads(payload)
    assert brief["as_of"] == "2027-01-01"
    assert brief["moves"][0]["id"] == "power:DE-LU"
    assert brief["calls"]["desk"]["n_days"] == 0
    assert {"No spreads data", "No storage data"} <= set(brief["missing"])


def test_finish_snapshot_failure_leaves_an_empty_table_and_the_reason(tmp_path):
    path = tmp_path / "s.duckdb"
    snapshot(path)

    def broken(_):
        raise ValueError("boom")

    assert "boom" in b.finish_snapshot(path, write=broken)
    conn = duckdb.connect(str(path), read_only=True)
    assert conn.execute("SELECT count(*) FROM daily_brief").fetchone() == (0,)
    (error,) = conn.execute("SELECT value FROM meta WHERE key = 'brief_build_error'").fetchone()
    assert "boom" in error


def test_build_calls_scores_the_last_30_days_and_shows_only_open_calls():
    conn = duckdb.connect()
    conn.execute(
        "CREATE TABLE track_record_daily AS SELECT * FROM (VALUES "
        "('blend_wx_hb', DATE '2026-12-30', 10.0, 30.0), ('blend_wx_hb', DATE '2026-12-31', 20.0, 40.0), "
        "('blend_wx_hb', DATE '2026-11-01', 99.0, 99.0)) t(model, delivery_day, crps, crps_baseline)"
    )
    conn.execute(
        "CREATE TABLE hub_calls_ledger AS SELECT * FROM (VALUES "
        "('FR', DATE '2026-12-30', 'up', 'MILD', 'observed', true, false, true), "
        "('FR', DATE '2026-12-31', 'up', 'MILD', 'observed', false, false, true), "
        "('FR', DATE '2027-01-04', 'down', 'STRONG', 'pending', NULL, NULL, true), "
        "('NL', DATE '2026-12-31', 'up', 'MILD', 'observed', true, true, true)) "
        "t(zone, target_date, direction, strength, status, hit, naive_hit, counted)"
    )
    calls = b.build_calls(lambda sql: conn.execute(sql).df(), TODAY)
    assert calls["desk"] == {
        "model": "blend_wx_hb", "n_days": 2, "crps": 15.0, "crps_baseline": 35.0,
    }  # fmt: skip
    fr, nl = calls["readings"]
    assert (fr["direction"], fr["target_date"], fr["hit_rate"]) == ("down", "2027-01-04", 0.5)
    assert (nl["direction"], nl["n_scored"], nl["hit_rate"]) == (None, 1, 1.0)


def test_api_brief_serves_the_seeded_brief(client):
    body = client.get("/api/brief").json()
    assert body["built_at"]
    assert body["text"]["source"] == "template"
    assert body["text"]["sentences"]
    assert {m["id"] for m in body["moves"]} >= {
        i for s in body["text"]["sentences"] for i in s["facts"]
    }


def test_api_brief_on_a_snapshot_without_it_is_empty_and_valid(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main.db, "query", lambda *a, **k: pd.DataFrame())
    answer = client.get("/api/brief")
    assert answer.status_code == 200
    assert answer.json()["text"] is None
