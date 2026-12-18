import datetime as dt, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import fx_rsi2 as f


def rows_with_dip(n=260):
    # ανοδική τάση, στο τέλος 2 απότομες πτώσεις ώστε RSI(2) < 10 πάνω από SMA200
    d0 = dt.date(2025, 1, 1)
    out, p = [], 1.0
    for i in range(n):
        o = p
        p = p * (1.0015 if i < n - 2 else 0.99)
        out.append(((d0 + dt.timedelta(days=i)).isoformat(), o, p))
    return out


def test_opens_long_then_closes_and_keeps_accounting():
    rows = rows_with_dip()
    last_completed = dt.date.fromisoformat(rows[-1][0])
    today = last_completed + dt.timedelta(days=1)
    rows.append((today.isoformat(), rows[-1][2], rows[-1][2] * 1.03))
    now = dt.datetime.combine(today, dt.time(10, 0))
    st = f.new_state(now)
    f.cycle(st, now, {"EURUSD": rows})
    assert len(st["positions"]) == 1 and st["positions"][0]["side"] == 1
    assert abs(f.equity(st) - 100) < 0.5
    # δεύτερο τρέξιμο την ίδια μέρα δεν ανοίγει ξανά
    f.cycle(st, now, {"EURUSD": rows})
    assert len(st["positions"]) == 1 and st["next_id"] == 2
    # επόμενη μέρα: το κλείσιμο ήταν πάνω από SMA5 -> έξοδος
    t2 = today + dt.timedelta(days=1)
    rows.append((t2.isoformat(), rows[-1][2], rows[-1][2]))
    now2 = dt.datetime.combine(t2, dt.time(10, 0))
    f.cycle(st, now2, {"EURUSD": rows})
    assert len(st["positions"]) == 0 and len(st["closed"]) == 1
    assert abs(st["balance"] - f.equity(st)) < 1e-9


def test_no_data_no_crash():
    now = dt.datetime(2026, 12, 18, 10)
    st = f.new_state(now)
    f.cycle(st, now, {"EURUSD": []})
    assert f.equity(st) == 100.0
