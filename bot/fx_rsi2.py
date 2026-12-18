"""Paper agent: RSI(2) mean reversion σε ημερήσια forex (6 major ζεύγη). Δικά του 100$.

ΠΕΙΡΑΜΑ ΜΕ ΠΡΟΒΛΕΨΗ ΓΡΑΜΜΕΝΗ ΕΞ ΑΡΧΗΣ: το backtest 2010–2026 βγήκε στο μηδέν μετά τα κόστη
(PF 0,98 εντός δείγματος, 0,99 εκτός, 0,93 με διπλά κόστη). Περιμένουμε αυτό το paper agent να
κάνει περίπου 0 ή ελαφρώς αρνητικό αποτέλεσμα. Αν βγει θετικό μετά από 20+ trades, θα το
θεωρήσουμε τύχη μέχρι να αποδειχθεί αλλιώς. Απόσυρση: 20+ κλειστά trades και αξία κάτω από 92$.

Κανόνες (ίδιοι με το backtest, δες README): long όταν κλείσιμο > SMA200 και RSI(2) < 10, short όταν
κλείσιμο < SMA200 και RSI(2) > 90. Είσοδος στο άνοιγμα της επόμενης μέρας. Έξοδος στο άνοιγμα της
επόμενης μέρας όταν το κλείσιμο περάσει την SMA5, ή μετά από 10 μέρες. Κόστος 1 pip ανά πλευρά.
Μέγεθος θέσης: 1/6 της αξίας ανά ζεύγος (συνολικά το πολύ 1:1 μόχλευση). Μόνο paper.
"""
import json, os, sys, datetime as dt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backtest.fx_rsi2 import PAIRS, fetch, rsi2, sma  # noqa: E402

EPOCH = "2026-12-18-fx-rsi2"
STATE = os.path.join(os.path.dirname(__file__), "..", "docs", "lab", "fx_rsi2.json")
START = 100.0
COST_PIPS = 1
MAX_HOLD = 10
SLOTS = 6


def new_state(now):
    return {"version": 1, "epoch": EPOCH, "started_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "start_balance": START,
            "balance": START, "positions": [], "closed": [], "log": [], "equity_history": [], "last": {}, "next_id": 1}


def equity(st):
    return st["balance"] + sum(p["value"] for p in st["positions"])


def _log(st, now, msg):
    st["log"].append({"t": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "msg": msg})
    st["log"] = st["log"][-40:]


def _ret(p, price, pip):
    d = p["side"]
    exit_fill = price - d * COST_PIPS * pip
    return d * (exit_fill - p["entry"]) / p["entry"]


def _close(st, p, price, now, reason, pip):
    r = _ret(p, price, pip)
    pnl = p["cost"] * r
    st["balance"] += p["cost"] + pnl
    st["positions"].remove(p)
    st["closed"].append({"id": p["id"], "name": p["name"], "side": "long" if p["side"] == 1 else "short",
                         "entry_time": p["entry_time"], "exit_time": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "entry_market": p["entry"], "exit_market": price, "pnl": round(pnl, 4),
                         "pnl_pct": round(100 * r, 3), "reason": reason})
    _log(st, now, f"ΚΛΕΙΣΙΜΟ {p['name']} ({'long' if p['side']==1 else 'short'}) — {reason} — {pnl:+.2f}$")


def cycle(st, now, data):
    """data: {ζεύγος: [(ημερομηνία, open, close), ...]}. Καθαρή συνάρτηση πάνω στο state (για tests)."""
    today = now.strftime("%Y-%m-%d")
    for pair, rows in data.items():
        pip = PAIRS[pair]
        if not rows:
            continue
        completed = [r for r in rows if r[0] < today]
        if len(completed) < 210:
            continue
        latest = rows[-1]
        closes = [r[2] for r in completed]
        i = len(completed) - 1
        r2, s200, s5 = rsi2(closes)[i], sma(closes, 200)[i], sma(closes, 5)[i]
        if latest[0] == today and st["last"].get(pair) != today and None not in (r2, s200, s5):
            open_px = latest[1]
            pos = next((p for p in st["positions"] if p["name"] == pair), None)
            if pos:
                held = len([r for r in completed if r[0] >= pos["entry_time"][:10]]) - 1
                d = pos["side"]
                if (d == 1 and closes[i] > s5) or (d == -1 and closes[i] < s5):
                    _close(st, pos, open_px, now, "κλείσιμο πέρασε SMA5", pip)
                elif held >= MAX_HOLD:
                    _close(st, pos, open_px, now, "10 μέρες", pip)
            elif len(st["positions"]) < SLOTS:
                side = 1 if (closes[i] > s200 and r2 < 10) else -1 if (closes[i] < s200 and r2 > 90) else 0
                size = min(equity(st) / SLOTS, st["balance"])
                if side and size > 1:
                    entry = open_px + side * COST_PIPS * pip
                    st["balance"] -= size
                    st["positions"].append({"id": st["next_id"], "name": pair, "side": side, "entry": entry, "cost": round(size, 4),
                                            "value": round(size, 4), "entry_time": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "last_pct": 0.0})
                    st["next_id"] += 1
                    _log(st, now, f"{'LONG' if side==1 else 'SHORT'} {pair} {size:.2f}$ @ {open_px} (RSI2 {r2:.1f})")
            st["last"][pair] = today
        # αποτίμηση με την τελευταία τιμή
        for p in st["positions"]:
            if p["name"] == pair:
                r = _ret(p, latest[2], pip)
                p["value"] = round(p["cost"] * (1 + r), 4)
                p["last_pct"] = round(100 * r, 3)
    st["equity_history"].append([now.strftime("%Y-%m-%dT%H:%M:%SZ"), round(equity(st), 4)])
    st["equity_history"] = st["equity_history"][-600:]
    st["last_run"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    return st


def main():
    ctrl = json.load(open(os.path.join(os.path.dirname(__file__), "..", "control.json")))
    if ctrl.get("live") != "off":
        sys.exit("control.json: το live δεν είναι off. Σταματάω.")
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    st = json.load(open(STATE)) if os.path.exists(STATE) else new_state(now)
    data = {}
    for p in PAIRS:
        try:
            data[p] = fetch(p)
        except Exception as e:
            print("ΑΠΟΤΥΧΙΑ", p, e)
    if not data:
        sys.exit("Καμία πηγή δεδομένων. Δεν γράφω τίποτα.")
    cycle(st, now, data)
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(st, open(STATE, "w"), ensure_ascii=False, indent=1)
    print("αξία", round(equity(st), 2), "θέσεις", len(st["positions"]), "κλειστά", len(st["closed"]))


if __name__ == "__main__":
    main()
