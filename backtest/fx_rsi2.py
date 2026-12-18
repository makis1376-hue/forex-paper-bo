"""Backtest 1: RSI(2) mean reversion σε ημερήσια forex. Κανόνες στο README (γραμμένοι πριν το τρέξιμο)."""
import json, os, sys, time, urllib.request, datetime as dt

PAIRS = {"EURUSD": 0.0001, "GBPUSD": 0.0001, "USDJPY": 0.01, "USDCHF": 0.0001, "AUDUSD": 0.0001, "USDCAD": 0.0001}
IS_END = "2019-12-31"
OOS_START = "2020-01-01"


def fetch(pair):
    p1 = int(dt.datetime(2007, 1, 1).timestamp())
    p2 = int(time.time())
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{pair}=X?interval=1d&period1={p1}&period2={p2}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.load(r)
    res = j["chart"]["result"][0]
    ts = res["timestamp"]
    q = res["indicators"]["quote"][0]
    rows = []
    for i, t in enumerate(ts):
        o, c = q["open"][i], q["close"][i]
        if o is None or c is None:
            continue
        rows.append((dt.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d"), o, c))
    return rows


def rsi2(closes):
    out = [None] * len(closes)
    if len(closes) < 4:
        return out
    gains = [max(closes[i] - closes[i - 1], 0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0) for i in range(1, len(closes))]
    ag = sum(gains[:2]) / 2
    al = sum(losses[:2]) / 2
    for i in range(2, len(closes)):
        if i > 2:
            ag = (ag * 1 + gains[i - 1]) / 2
            al = (al * 1 + losses[i - 1]) / 2
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def sma(vals, n):
    out = [None] * len(vals)
    s = 0.0
    for i, v in enumerate(vals):
        s += v
        if i >= n:
            s -= vals[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def run_pair(rows, pip, cost_pips):
    dates = [r[0] for r in rows]
    opens = [r[1] for r in rows]
    closes = [r[2] for r in rows]
    r2 = rsi2(closes)
    s200 = sma(closes, 200)
    s5 = sma(closes, 5)
    trades = []
    pos = None  # (dir, entry_price, entry_idx)
    pending = None  # "enter_long", "enter_short", "exit"
    cost = cost_pips * pip
    for i in range(len(rows)):
        # εκτέλεση εντολών της προηγούμενης μέρας στο άνοιγμα
        if pending and i > 0:
            if pending in ("enter_long", "enter_short") and pos is None:
                d = 1 if pending == "enter_long" else -1
                pos = (d, opens[i] + d * cost, i)
            elif pending == "exit" and pos is not None:
                d, ep, ei = pos
                xp = opens[i] - d * cost
                trades.append((dates[ei], dates[i], d * (xp - ep) / ep))
                pos = None
            pending = None
        if s200[i] is None or r2[i] is None or s5[i] is None:
            continue
        if pos is None:
            if closes[i] > s200[i] and r2[i] < 10:
                pending = "enter_long"
            elif closes[i] < s200[i] and r2[i] > 90:
                pending = "enter_short"
        else:
            d, ep, ei = pos
            held = i - ei
            if (d == 1 and closes[i] > s5[i]) or (d == -1 and closes[i] < s5[i]) or held >= 10:
                pending = "exit"
    return trades


def stats(trades):
    n = len(trades)
    if n == 0:
        return {"trades": 0}
    rets = [t[2] for t in trades]
    wins = [x for x in rets if x > 0]
    gl = -sum(x for x in rets if x < 0)
    pf = (sum(wins) / gl) if gl > 0 else None
    eq, peak, mdd = 0.0, 0.0, 0.0
    for x in rets:
        eq += x
        peak = max(peak, eq)
        mdd = max(mdd, peak - eq)
    return {"trades": n, "win_pct": round(100 * len(wins) / n, 1), "pf": None if pf is None else round(pf, 2),
            "avg_pct": round(100 * sum(rets) / n, 4), "total_pct": round(100 * sum(rets), 2),
            "max_dd_pct": round(100 * mdd, 2), "worst_pct": round(100 * min(rets), 2)}


def split(trades):
    a = [t for t in trades if t[1] <= IS_END]
    b = [t for t in trades if t[1] >= OOS_START]
    return a, b


def main():
    data = {}
    for p in PAIRS:
        try:
            data[p] = fetch(p)
            print(p, len(data[p]), "κεριά", data[p][0][0], "→", data[p][-1][0])
        except Exception as e:
            print("ΑΠΟΤΥΧΙΑ", p, e)
    if not data:
        sys.exit("Δεν κατέβηκαν δεδομένα")
    result = {"generated": dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"), "runs": {}}
    lines = ["| κόστος | δείγμα | ζεύγος | trades | επιτυχία % | PF | μέσο % | σύνολο % | χειρ. πτώση % | χειρ. trade % |", "|---|---|---|---|---|---|---|---|---|---|"]
    for cp in (1, 2):
        pooled = []
        for p, rows in data.items():
            tr = run_pair(rows, PAIRS[p], cp)
            pooled += [(a, b, c) for a, b, c in tr]
            ins, oos = split(tr)
            for name, t in (("εντός", ins), ("εκτός", oos)):
                s = stats(t)
                result["runs"][f"{cp}pip|{name}|{p}"] = s
                if s["trades"]:
                    lines.append(f"| {cp} pip | {name} | {p} | {s['trades']} | {s['win_pct']} | {s['pf']} | {s['avg_pct']} | {s['total_pct']} | {s['max_dd_pct']} | {s['worst_pct']} |")
        pooled.sort(key=lambda t: t[1])
        ins, oos = split(pooled)
        for name, t in (("εντός", ins), ("εκτός", oos)):
            s = stats(t)
            result["runs"][f"{cp}pip|{name}|ΟΛΑ"] = s
            if s["trades"]:
                lines.append(f"| **{cp} pip** | **{name}** | **ΟΛΑ** | {s['trades']} | {s['win_pct']} | {s['pf']} | {s['avg_pct']} | {s['total_pct']} | {s['max_dd_pct']} | {s['worst_pct']} |")
    os.makedirs("docs", exist_ok=True)
    json.dump(result, open("docs/backtest_rsi2.json", "w"), ensure_ascii=False, indent=1)
    md = "\n".join(lines)
    print(md)
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        open(summ, "a").write("## Backtest RSI(2) forex\n\n" + md + "\n")


if __name__ == "__main__":
    main()
