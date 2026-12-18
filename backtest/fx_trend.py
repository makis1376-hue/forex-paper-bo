"""Backtest 2: τάση 120 ημερών σε ημερήσια forex. Κανόνες στο README (γραμμένοι πριν το τρέξιμο)."""
import json, os, sys, datetime as dt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backtest.fx_rsi2 import PAIRS, fetch, stats, split  # noqa: E402

LOOKBACK = 120


def run_pair(rows, pip, cost_pips):
    dates = [r[0] for r in rows]
    opens = [r[1] for r in rows]
    closes = [r[2] for r in rows]
    cost = cost_pips * pip
    trades, pos, want = [], None, 0
    for i in range(len(rows)):
        if i > 0 and want != (pos[0] if pos else 0):
            if pos:
                d, ep, ei = pos
                xp = opens[i] - d * cost
                trades.append((dates[ei], dates[i], d * (xp - ep) / ep))
                pos = None
            if want:
                pos = (want, opens[i] + want * cost, i)
        if i >= LOOKBACK:
            diff = closes[i] - closes[i - LOOKBACK]
            want = 1 if diff > 0 else -1 if diff < 0 else 0
    return trades


def main():
    data = {}
    for p in PAIRS:
        try:
            data[p] = fetch(p)
            print(p, len(data[p]), "κεριά")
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
            pooled += tr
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
    json.dump(result, open("docs/backtest_trend.json", "w"), ensure_ascii=False, indent=1)
    md = "\n".join(lines)
    print(md)
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        open(summ, "a").write("## Backtest τάσης 120 ημερών forex\n\n" + md + "\n")


if __name__ == "__main__":
    main()
