"""Backtest 3: breakout της συνεδρίας του Λονδίνου. Κανόνες στο README (γραμμένοι πριν το τρέξιμο)."""
import json, os, sys, time, random, urllib.request, datetime as dt
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backtest.fx_rsi2 import PAIRS  # noqa: E402

LON = ZoneInfo("Europe/London")
RISK = 0.01
MAX_NOTIONAL = 5 / 6
OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "backtest_london.json")


def fetch_1h(pair):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{pair}=X?interval=1h&range=730d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.load(r)
    res = j["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    rows = []
    for i, t in enumerate(res["timestamp"]):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        rows.append((dt.datetime.fromtimestamp(t, LON), o, h, l, c))
    return rows


def trades_for_pair(rows, pip, cost_pips, variant):
    """rows: [(datetime ώρας Λονδίνου, o, h, l, c)]. Επιστρέφει trades: dict με ret (μετά κόστη), stop_frac."""
    days = {}
    for r in rows:
        if r[0].weekday() < 5:
            days.setdefault(r[0].date(), []).append(r)
    out = []
    cost = cost_pips * pip
    for d in sorted(days):
        bars = sorted(days[d], key=lambda r: r[0])
        asia = [b for b in bars if b[0].hour < 8]
        if len(asia) < 6:
            continue
        hi, lo = max(b[2] for b in asia), min(b[3] for b in asia)
        if hi <= lo:
            continue
        later = [b for b in bars if b[0].hour >= 8]
        for k, b in enumerate(later):
            if b[0].hour > 11:
                break
            side = 1 if b[4] > hi else -1 if b[4] < lo else 0
            if not side or k + 1 >= len(later):
                continue
            eb = later[k + 1]
            if eb[0].hour >= 17:
                break
            entry_mkt = eb[1]
            stop = lo if side == 1 else hi
            if side * (entry_mkt - stop) <= 0:
                break  # άνοιξε ήδη πέρα από το stop
            target = 2 * entry_mkt - stop if variant == "B" else None  # 1R προς την κατεύθυνση του trade
            exit_px, reason = None, None
            for j, x in enumerate(later[k + 1:]):
                if x[0].hour >= 17:
                    exit_px, reason = x[1], "17:00"
                    break
                o, h, l = x[1], x[2], x[3]
                if j > 0 and side * (o - stop) <= 0:
                    exit_px, reason = o, "stop (κενό)"
                    break
                if (side == 1 and l <= stop) or (side == -1 and h >= stop):
                    exit_px, reason = stop, "stop"
                    break
                if target is not None and ((side == 1 and h >= target) or (side == -1 and l <= target)):
                    exit_px, reason = target, "στόχος"
                    break
            if exit_px is None:
                exit_px, reason = later[-1][4], "τέλος δεδομένων"
            entry = entry_mkt + side * cost
            ex = exit_px - side * cost
            out.append({"time": eb[0].isoformat(), "side": side, "ret": side * (ex - entry) / entry,
                        "gross": side * (exit_px - entry_mkt) / entry_mkt, "cost_frac": 2 * cost / entry_mkt,
                        "stop_frac": abs(entry - stop) / entry, "reason": reason})
            break
    return out


def portfolio(trades, start=100.0):
    eq, peak, mdd, worst, pnls = start, start, 0.0, 0.0, []
    for t in sorted(trades, key=lambda t: t["time"]):
        notional = min(RISK * eq / max(t["stop_frac"], 1e-9), MAX_NOTIONAL * eq)
        pnl = notional * t["ret"]
        worst = min(worst, 100 * pnl / eq)
        eq += pnl
        pnls.append(pnl)
        peak = max(peak, eq)
        mdd = max(mdd, 100 * (peak - eq) / peak)
    gains = sum(p for p in pnls if p > 0)
    losses = -sum(p for p in pnls if p < 0)
    return {"trades": len(pnls), "win_pct": round(100 * sum(p > 0 for p in pnls) / len(pnls), 1) if pnls else 0,
            "pf": round(gains / losses, 2) if losses else None, "total_pct": round(eq - start, 2),
            "max_dd_pct": round(mdd, 2), "worst_pct": round(worst, 2)}


def random_pf(trades, n=500, seed=1):
    rnd = random.Random(seed)
    pfs = []
    for _ in range(n):
        tt = []
        for t in trades:
            s = rnd.choice((1, -1))  # ίδιες ώρες εισόδου/εξόδου, τυχαία κατεύθυνση, ίδια κόστη
            tt.append({**t, "ret": s * t["gross"] - t["cost_frac"]})
        pf = portfolio(tt)["pf"]
        pfs.append(pf if pf is not None else 99)
    pfs.sort()
    return pfs[int(0.95 * len(pfs))]


def main():
    data = {}
    for p in PAIRS:
        try:
            data[p] = fetch_1h(p)
        except Exception as e:
            print("ΑΠΟΤΥΧΙΑ", p, e)
    if not data:
        sys.exit("Καμία πηγή δεδομένων.")
    t0 = min(r[0][0] for r in data.values() if r)
    t1 = max(r[-1][0] for r in data.values() if r)
    split = (t0 + (t1 - t0) * 0.6).isoformat()
    res = {"generated": dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
           "from": t0.date().isoformat(), "to": t1.date().isoformat(), "split": split[:10], "runs": {}}
    for cp in (1, 2):
        for v in ("A", "B"):
            allt = []
            for p, rows in data.items():
                for t in trades_for_pair(rows, PAIRS[p], cp, v):
                    t["pair"] = p
                    allt.append(t)
            for name, sel in (("εντός", [t for t in allt if t["time"] < split]),
                              ("εκτός", [t for t in allt if t["time"] >= split])):
                r = portfolio(sel)
                months = max((t1 - t0).days / 30.4 * (0.6 if name == "εντός" else 0.4), 1)
                r["trades_per_month"] = round(r["trades"] / months, 1)
                if cp == 1:
                    r["random_pf_95"] = random_pf(sel)
                res["runs"][f"{cp}pip|{v}|{name}"] = r
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
