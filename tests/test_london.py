import datetime as dt, os, sys
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backtest import fx_london as L

LON = ZoneInfo("Europe/London")


def day(moves):
    """Ένα κερί ανά ώρα 0..20 μιας Τρίτης. moves: {ώρα: (o,h,l,c)}, αλλιώς επίπεδο στο 1.1000."""
    d = dt.datetime(2026, 3, 3, tzinfo=LON)
    return [(d + dt.timedelta(hours=h), *moves.get(h, (1.1, 1.1005, 1.0995, 1.1))) for h in range(21)]


def test_long_breakout_exits_at_17_with_costs():
    rows = day({8: (1.1, 1.1020, 1.1, 1.1015), **{h: (1.1015 + (h - 9) * 0.0005,) * 4 for h in range(9, 21)}})
    t = L.trades_for_pair(rows, 0.0001, 1, "A")
    assert len(t) == 1 and t[0]["side"] == 1 and t[0]["reason"] == "17:00"
    assert abs(t[0]["ret"] - (1.1055 - 0.0001 - 1.1016) / 1.1016) < 1e-9


def test_stop_and_one_trade_per_day():
    rows = day({8: (1.1, 1.1010, 1.1, 1.1008), 9: (1.1008, 1.1008, 1.0990, 1.0992), 10: (1.0992, 1.0992, 1.0980, 1.0985)})
    t = L.trades_for_pair(rows, 0.0001, 1, "A")
    assert len(t) == 1 and t[0]["reason"] == "stop" and t[0]["ret"] < 0


def test_target_variant_b():
    rows = day({8: (1.1, 1.1010, 1.1, 1.1008), 9: (1.1008, 1.1030, 1.1007, 1.1025)})
    t = L.trades_for_pair(rows, 0.0001, 1, "B")
    assert t[0]["reason"] == "στόχος" and t[0]["ret"] > 0


def test_portfolio_risk_and_leverage_cap():
    r = L.portfolio([{"time": "a", "ret": -0.0005, "stop_frac": 0.0005}])
    assert abs(r["total_pct"] + 0.04) < 1e-9  # μικρό stop: όριο 5/6 της αξίας (83,3$ x 0,05%)
    r = L.portfolio([{"time": "a", "ret": -0.01, "stop_frac": 0.01}])
    assert abs(r["total_pct"] + 0.83) < 1e-9  # 1% stop: 1% ρίσκο θα ήθελε 100$, όριο 83,3$


def test_short_target_is_below_entry():
    rows = day({8: (1.1, 1.1, 1.0990, 1.0992), 9: (1.0992, 1.0993, 1.0970, 1.0975)})
    t = L.trades_for_pair(rows, 0.0001, 1, "B")
    assert t[0]["side"] == -1 and t[0]["reason"] == "στόχος" and t[0]["ret"] > 0
