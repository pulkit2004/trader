#!/usr/bin/env python3
"""Cloud tracker — one-shot run inside GitHub Actions every 5 minutes.

Evaluates 200 tracked companies (NIFTY 50 + NIFTY Next 50 + 100 from NIFTY 200) with the ML brain, writes a phone-friendly
page (docs/index.html + docs/status.json), keeps a permanent journal in the
repo, remembers fired signals in state.json, and grades them after close.
Stdlib only. Paper analysis — never places orders.
"""
import datetime
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# The brain model ships in numbered parts (upload size limits); rejoin
# however many parts exist (brain_model_p1.json, p2, ...) if needed.
_HERE0 = os.path.dirname(os.path.abspath(__file__))
_joined = os.path.join(_HERE0, "brain_model.json")
if not os.path.exists(_joined):
    import glob as _glob
    import re as _re

    def _part_no(p):
        m = _re.search(r"_p(\d+)\.json$", p)
        return int(m.group(1)) if m else 0

    _parts = sorted(_glob.glob(os.path.join(_HERE0, "brain_model_p*.json")),
                    key=_part_no)
    if _parts:
        with open(_joined, "wb") as _out:
            for _p in _parts:
                with open(_p, "rb") as _fh:
                    _out.write(_fh.read())

from server import (http_get, fetch_chart, opening_range, candle_body_pct,
                    trade_features, add_v4_features, v4_feature_defaults,
                    IST, OPEN_MIN, SESSION_BARS, OR_BARS, NAMES)
import brain as brain_mod

HERE = os.path.dirname(os.path.abspath(__file__))
VERIFIED = ['ADANIENT', 'ADANIPORTS', 'APOLLOHOSP', 'ASIANPAINT', 'AXISBANK',
            'BAJAJ-AUTO', 'BAJFINANCE', 'BAJAJFINSV', 'BEL', 'BHARTIARTL',
            'CIPLA', 'COALINDIA', 'DRREDDY', 'EICHERMOT', 'ETERNAL',
            'GRASIM', 'HCLTECH', 'HDFCBANK', 'HDFCLIFE', 'HEROMOTOCO',
            'HINDALCO', 'HINDUNILVR', 'ICICIBANK', 'INDUSINDBK', 'INFY',
            'ITC', 'JIOFIN', 'JSWSTEEL', 'KOTAKBANK', 'LT',
            'M&M', 'MARUTI', 'MAXHEALTH', 'NESTLEIND', 'NTPC',
            'ONGC', 'POWERGRID', 'RELIANCE', 'SBILIFE', 'SBIN',
            'SHRIRAMFIN', 'SUNPHARMA', 'TATACONSUM', 'TMPV', 'TCS',
            'TECHM', 'TITAN', 'TRENT', 'ULTRACEMCO', 'WIPRO',
            'ABB', 'ADANIENSOL', 'ADANIGREEN', 'ADANIPOWER', 'BANKBARODA',
            'BOSCHLTD', 'CHOLAFIN', 'DIVISLAB', 'DLF', 'DMART',
            'HAL', 'HINDZINC', 'HYUNDAI', 'IOC', 'MOTHERSON',
            'PIDILITIND', 'PNB', 'SOLARINDS', 'TATACAP', 'TMCV',
            'TORNTPHARM', 'TVSMOTOR', 'UNIONBANK', 'VAML', 'VBL',
            'AMBUJACEM', 'BAJAJHLDNG', 'BPCL', 'BRITANNIA', 'CGPOWER',
            'CANBK', 'CUMMINSIND', 'GAIL', 'GODREJCP', 'HDFCAMC',
            'POWERINDIA', 'IRFC', 'JINDALSTEL', 'LTM', 'MAZDOCK',
            'MUTHOOTFIN', 'POLYCAB', 'PFC', 'ENRIN', 'SIEMENS',
            'TATAPOWER', 'TATASTEEL', 'VEDL', 'IDEA', 'ZYDUSLIFE',
            '360ONE', 'APLAPOLLO', 'AUBANK', 'ATGL', 'ABCAPITAL',
            'APARINDS', 'ASHOKLEY', 'ASTRAL', 'AUROPHARMA', 'BSE',
            'BANKINDIA', 'MAHABANK', 'BDL', 'BHARATFORG', 'BHEL',
            'GROWW', 'BIOCON', 'BLUESTARCO', 'COCHINSHIP', 'COFORGE',
            'COLPAL', 'CONCOR', 'DABUR', 'DIXON', 'EXIDEIND',
            'NYKAA', 'FEDERALBNK', 'FORTIS', 'GVT&D', 'GMRAIRPORT',
            'GLENMARK', 'GODFRYPHLP', 'GODREJPROP', 'HAVELLS', 'HINDCOPPER',
            'HINDPETRO', 'ICICIGI', 'ICICIAMC', 'IDFCFIRSTB', 'INDIANB',
            'INDHOTEL', 'IRCTC', 'IREDA', 'INDUSTOWER', 'NAUKRI',
            'INDIGO', 'JSWENERGY', 'JUBLFOOD', 'KEI', 'KALYANKJIL',
            'LTF', 'LGEINDIA', 'LICHSGFIN', 'LAURUSLABS', 'LENSKART',
            'LICI', 'LODHA', 'LUPIN', 'MRF', 'M&MFIN',
            'MANKIND', 'MARICO', 'MFSL', 'MEESHO', 'MOTILALOFS',
            'MPHASIS', 'MCX', 'NHPC', 'NLCINDIA', 'NMDC',
            'NATIONALUM', 'OBEROIRLTY', 'OIL', 'PAYTM', 'OFSS',
            'POLICYBZR', 'PIIND', 'PAGEIND', 'PATANJALI', 'PERSISTENT',
            'PHOENIXLTD', 'PREMIERENE', 'PRESTIGE', 'RECLTD', 'RADICO',
            'RVNL', 'SBICARD', 'SRF', 'SAIL', 'SUPREMEIND',
            'SUZLON', 'SWIGGY', 'TATACOMM', 'TIINDIA', 'UPL',
            'UNITDSPR', 'VMM', 'VOLTAS', 'WAAREEENER', 'YESBANK']
BODY_MIN = 50.0
RISK_RS = 1000.0          # paper risk per signal, for qty/cost display
SLIP_BPS = 3.0            # assumed slippage per leg, basis points
FLAT_SLOT = 72            # 15:15 IST = slot starting 15:15; flat by then
STATE_PATH = os.path.join(HERE, "state.json")
DOCS = os.path.join(HERE, "docs")
JOURNAL_DIR = os.path.join(HERE, "journal")


def now_ist():
    return datetime.datetime.now(IST)


def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as fh:
            st = json.load(fh)
        st.setdefault("fired", {})
        st.setdefault("graded_dates", [])
        return st
    return {"fired": {}, "graded_dates": []}


def save_state(st):
    with open(STATE_PATH, "w") as fh:
        json.dump(st, fh, indent=1)


def journal(ev):
    os.makedirs(JOURNAL_DIR, exist_ok=True)
    ev = dict(ev)
    ev["ts"] = now_ist().isoformat(timespec="seconds")
    path = os.path.join(JOURNAL_DIR, "%s.jsonl" % now_ist().date().isoformat())
    with open(path, "a") as fh:
        fh.write(json.dumps(ev) + "\n")


def fetch_today(symbol):
    ysym = urllib.parse.quote(symbol + ".NS", safe="")
    raw = http_get("https://query2.finance.yahoo.com/v8/finance/chart/%s"
                   "?range=5d&interval=5m" % ysym)
    res = json.loads(raw)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    ts = res.get("timestamp") or []
    vols = q.get("volume") or [None] * len(ts)
    by_day = {}
    for i, t in enumerate(ts):
        dt = datetime.datetime.fromtimestamp(t, IST)
        mins = dt.hour * 60 + dt.minute
        if OPEN_MIN <= mins < OPEN_MIN + SESSION_BARS * 5 and q["close"][i] is not None:
            slot = (mins - OPEN_MIN) // 5
            by_day.setdefault(dt.date(), {})[slot] = {
                "slot": slot,
                "o": q["open"][i] or q["close"][i], "h": q["high"][i] or q["close"][i],
                "l": q["low"][i] or q["close"][i], "c": q["close"][i],
                "v": 0 if vols[i] is None else vols[i]}
    if not by_day:
        return None, []
    day = max(by_day)
    slots = by_day[day]
    return day, [slots[s] for s in sorted(slots)]


_index_cache = {}


def fetch_index_today():
    """Latest session's NIFTY index 5-minute bars (for the nifty_rs
    feature). Cached per run; [] on any failure — callers then fall back
    to the training-identical defaults in add_v4_features."""
    if "bars" in _index_cache:
        return _index_cache["bars"]
    bars = []
    try:
        raw = http_get("https://query2.finance.yahoo.com/v8/finance/chart/"
                       "%5ENSEI?range=5d&interval=5m")
        res = json.loads(raw)["chart"]["result"][0]
        q = res["indicators"]["quote"][0]
        ts = res.get("timestamp") or []
        by_day = {}
        for i, t in enumerate(ts):
            dt = datetime.datetime.fromtimestamp(t, IST)
            mins = dt.hour * 60 + dt.minute
            if OPEN_MIN <= mins < OPEN_MIN + SESSION_BARS * 5 and q["close"][i] is not None:
                slot = (mins - OPEN_MIN) // 5
                by_day.setdefault(dt.date(), {})[slot] = {
                    "o": q["open"][i] or q["close"][i],
                    "h": q["high"][i] or q["close"][i],
                    "l": q["low"][i] or q["close"][i],
                    "c": q["close"][i], "v": 0}
        if by_day:
            slots = by_day[max(by_day)]
            bars = [slots[s] for s in sorted(slots)]
    except Exception:
        bars = []
    _index_cache["bars"] = bars
    return bars


def slot_time(slot):
    mins = OPEN_MIN + slot * 5
    hh, mm = divmod(mins, 60)
    return "%d:%02d %s" % (hh % 12 or 12, mm, "AM" if hh < 12 else "PM")


def completed_bars(bars, day):
    """Only completed 5-min candles may judge a signal. The bar for the
    current 5-minute slot is still forming, so drop it (and anything
    later) when `day` is today. Past sessions are fully completed."""
    n = now_ist()
    if day != n.date():
        return bars
    cur_slot = (n.hour * 60 + n.minute - OPEN_MIN) // 5
    return [b for b in bars if b["slot"] < cur_slot]


def cost_estimate(entry, stop):
    """Qty / position value / estimated round-trip cost for Rs 1,000
    paper risk. Discount broker Rs 20/order cap (0.03%), STT 0.025% on
    sells, exchange ~0.00297% both sides, stamp 0.003% on buy, GST 18%
    on brokerage+exchange, slippage SLIP_BPS per leg. Partial exit =
    1 buy + 2 sells. Same model as the Dec rupee exam."""
    risk_ps = entry - stop
    if risk_ps <= 0 or entry <= 0:
        return None
    qty = max(1, int(RISK_RS // risk_ps))
    value = qty * entry
    brok = min(20, 0.0003 * value) + 2 * min(20, 0.0003 * value / 2)
    exch = 0.0000297 * 2 * value
    gst = 0.18 * (brok + exch)
    stt = 0.00025 * value
    stamp = 0.00003 * value
    slip = SLIP_BPS / 10000.0 * 2 * value
    cost = brok + exch + gst + stt + stamp + slip
    return {"qty": qty, "position_rs": round(value),
            "cost_rs": round(cost), "cost_r": round(cost / RISK_RS, 3)}


def signal_status(bars, entry_slot, entry, stop, target1, target2):
    """Walk completed bars after the entry candle, stop-first within a
    bar (conservative). Returns open / target1 / target2 / stopped /
    time_exit. Partial exit: half booked at Target 1."""
    hit1 = False
    last_slot = entry_slot
    for b in bars:
        if b["slot"] <= entry_slot:
            continue
        last_slot = b["slot"]
        if not hit1:
            if b["l"] <= stop:
                return "stopped"
            if b["h"] >= target1:
                hit1 = True
        else:
            if b["l"] <= stop:
                return "target1_then_stopped"
            if b["h"] >= target2:
                return "target2"
    if last_slot >= FLAT_SLOT - 1:
        return "time_exit"
    return "target1" if hit1 else "open"


STATUS_LABEL = {"open": "Open", "target1": "Target 1 hit — half booked, rest running",
                "target2": "Target 2 hit — closed",
                "target1_then_stopped": "Target 1 hit, then stopped — closed",
                "stopped": "Stopped out — closed",
                "time_exit": "Time exit (3:15 PM) — closed"}


def brain_label():
    """Paper-only honesty line, figures read from brain_metrics.json."""
    ver, hit, exp = "v6", None, None
    try:
        with open(os.path.join(HERE, "brain_metrics.json")) as fh:
            m = json.load(fh)
        ver = m.get("version", ver)
        hit = (m.get("folds") or {}).get("hit")
        exp = (m.get("folds") or {}).get("exp")
    except Exception:
        pass
    exam = ""
    if hit is not None and exp is not None:
        exam = (" Brain %s exam: %.1f%% hit, %+.3fR gross per trade "
                "(before costs)." % (ver, hit, exp))
    return ("Paper only — not proven after costs. Do not use real money "
            "on this yet.%s Skipping is a valid result." % exam)


def day_chart(points, or_high, or_low, day_high, day_low, w=330, h=120, pad=6):
    """Interactive inline SVG: the day's 5-minute price path with
    opening-range lines and a draggable dot (touch/drag shows the value)."""
    if len(points) < 2:
        return ""
    closes = [c for _, c in points]
    lo = min(min(closes), or_low)
    hi = max(max(closes), or_high)
    if hi <= lo:
        hi = lo + 1.0

    def X(i):
        return pad + i * (w - 2 * pad) / (len(points) - 1)

    def Y(p):
        return h - pad - (p - lo) / (hi - lo) * (h - 2 * pad)

    pts = " ".join("%.1f,%.1f" % (X(i), Y(c)) for i, c in enumerate(closes))
    area = "%s %.1f,%.1f %.1f,%.1f" % (pts, X(len(closes) - 1), h - pad, X(0), h - pad)
    lines = ""
    for val, col, lab in ((or_high, "#0a7a33", "OR high"), (or_low, "#c0392b", "OR low")):
        y = Y(val)
        lines += ('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="%s" stroke-width="1" '
                  'stroke-dasharray="4 3"/><text x="%.1f" y="%.1f" font-size="8" fill="%s">%s %.1f</text>'
                  % (pad, w - pad, y, y, col, w - pad - 66,
                     (y - 2 if y > 12 else y + 9), col, lab, val))
    data = ",".join("%.2f|%s" % (c, slot_time(s)) for s, c in points)
    svg = ('<svg class="chart" viewBox="0 0 %d %d" preserveAspectRatio="none" '
           'data-lo="%.2f" data-hi="%.2f" data-pts="%s">'
           '<polygon points="%s" fill="rgba(11,92,173,.10)"/>'
           '<polyline points="%s" fill="none" stroke="#0b5cad" stroke-width="1.6"/>%s'
           '<line class="vline" y1="0" y2="%d" stroke="#0b5cad" stroke-width="1" opacity=".45" style="display:none"/>'
           '<circle class="dot" r="4.5" fill="#0b5cad" stroke="#ffffff" stroke-width="1.5" style="display:none"/>'
           '<text x="%d" y="10" font-size="8" fill="#5a6b7a">High %.1f</text>'
           '<text x="%d" y="%d" font-size="8" fill="#5a6b7a">Low %.1f</text></svg>'
           % (w, h, lo, hi, data, area, pts, lines, h, pad, day_high, pad, h - 3, day_low))
    return ('<div class="chartwrap"><div class="readout">Last Rs %.2f — touch or drag '
            'on the chart to see any point</div>%s</div>' % (closes[-1], svg))


def evaluate(symbol, state):
    _, sessions = fetch_chart(symbol)
    dates = sorted(sessions)
    day, bars = fetch_today(symbol)
    out = {"symbol": symbol, "name": NAMES.get(symbol, symbol)}
    # Judge signals on completed candles only; the forming bar may
    # still be shown as current price/chart, never as a trigger.
    cbars = completed_bars(bars, day) if day is not None else []
    if day is None or len(cbars) <= OR_BARS:
        out.update({"state": "waiting", "msg": "Not enough completed bars yet today"})
        if day is not None:
            out.update({"date": day.isoformat(),
                        "price": round(bars[-1]["c"], 2) if bars else None,
                        "bars_seen": len(bars), "completed_bars": len(cbars)})
        return out
    hist = [d for d in dates if d < day]
    all_bars = [sessions[d] for d in hist] + [cbars]
    idx = len(all_bars) - 1
    or_low, or_high = opening_range(cbars)
    out.update({"date": day.isoformat(), "price": round(bars[-1]["c"], 2),
                "or_high": round(or_high, 2), "bars_seen": len(bars),
                "completed_bars": len(cbars),
                "last_completed_time": slot_time(cbars[-1]["slot"] + 1)})
    out["or_low"] = round(or_low, 2)
    out["day_open"] = round(bars[0]["o"], 2)
    out["day_high"] = round(max(b["h"] for b in bars), 2)
    out["day_low"] = round(min(b["l"] for b in bars), 2)
    out["chart"] = day_chart([(b["slot"], b["c"]) for b in bars], or_high, or_low,
                             out["day_high"], out["day_low"])
    if hist:
        prev_close = sessions[hist[-1]][-1]["c"]
        if prev_close:
            out["chg_pct"] = round((bars[-1]["c"] / prev_close - 1) * 100, 2)
    slot = entry = breakout_bar = None
    for s in range(OR_BARS, len(cbars)):
        if cbars[s]["c"] > or_high:
            slot, entry, breakout_bar = cbars[s]["slot"], cbars[s]["c"], cbars[s]
            break
    if entry is None:
        out.update({"state": "watching", "msg": "Inside opening range — no breakout yet"})
        return out
    body = candle_body_pct(breakout_bar)
    feats = trade_features(cbars, idx, all_bars, slot, entry)
    feats["nifty_align"] = 0.0
    feats["vix_prev"] = 13.0
    feats["dow"] = float(day.weekday())
    try:
        add_v4_features(feats, cbars, idx, all_bars, slot, fetch_index_today())
    except Exception:
        v4_feature_defaults(feats, slot)
    bd = brain_mod.brain_decision(feats)
    stop = or_low + (or_high - or_low) / 2.0
    risk = entry - stop
    out.update({"state": "breakout", "entry": round(entry, 2),
                "body_pct": round(body, 1), "brain_pct": round(bd["probability"] * 100),
                "stop": round(stop, 2), "target1": round(entry + risk, 2),
                "target2": round(entry + 2 * risk, 2)})
    key = "%s:%s" % (symbol, day.isoformat())
    live = (day == now_ist().date())
    fired = state["fired"].get(key)
    if fired is not None:
        # Freeze: a BUY already fired today for this symbol. The brain
        # score is recomputed every run and can drift below 60 later
        # (BLUESTARCO 28 Dec: fired >=60, displayed 59% as SKIP).
        # Display the score/verdict/levels as fired, all day.
        out["verdict"] = "BUY"
        out.pop("msg", None)
        for field in ("entry", "stop", "target1", "brain_pct", "body_pct"):
            if field in fired:
                out[field] = fired[field]
        if "target1" in fired and "entry" in fired:
            out["target2"] = round(fired["entry"] + 2 * (fired["target1"] - fired["entry"]), 2)
        out["frozen"] = True
    elif body >= BODY_MIN and bd["take"]:
        out["verdict"] = "BUY"
        if live:
            state["fired"][key] = {"symbol": symbol, "date": day.isoformat(),
                                    "alert_time": slot_time(slot + 1),
                                    "entry": round(entry, 2), "entry_slot": slot,
                                    "stop": round(stop, 2),
                                    "target1": round(entry + risk, 2),
                                    "brain_pct": out["brain_pct"],
                                    "body_pct": out["body_pct"]}
            journal({"type": "BUY_SIGNAL", **state["fired"][key]})
    else:
        out["verdict"] = "SKIP"
        out["msg"] = "Breakout rejected — candle body %.0f%%, brain %d%% (needs 60%%)" % (
            body, out["brain_pct"])
        if live:
            journal({"type": "signal_check", **out})
    # ---- signal detail: alert time, status, too-late, qty/cost ----
    entry_slot = (fired or {}).get("entry_slot", slot)
    out["alert_time"] = (fired or {}).get("alert_time") or slot_time(entry_slot + 1)
    out["entry_slot"] = entry_slot
    risk_ps = out["entry"] - out["stop"]
    out["risk_rs_per_share"] = round(risk_ps, 2)
    est = cost_estimate(out["entry"], out["stop"])
    if est:
        out.update(est)
    if out.get("verdict") == "BUY":
        st = signal_status(cbars, entry_slot, out["entry"], out["stop"],
                           out["target1"], out["target2"])
        out["signal_status"] = st
        out["signal_status_label"] = STATUS_LABEL[st]
        # Too late: price already ran >0.25R past entry while still open.
        out["too_late"] = bool(st == "open" and risk_ps > 0
                               and out["price"] > out["entry"] + 0.25 * risk_ps)
        out["actionable"] = bool(live and st == "open" and not out["too_late"])
    return out


def grade(state):
    today = now_ist().date()
    if today.isoformat() in state["graded_dates"]:
        return
    pending = [v for v in state["fired"].values() if v["date"] == today.isoformat()]
    if not pending:
        state["graded_dates"].append(today.isoformat())
        return
    for ev in pending:
        try:
            _, sessions = fetch_chart(ev["symbol"])
            bars = sessions.get(today)
            if not bars:
                return  # session not complete yet; retry next run
            outcome = "neither"
            for b in bars[ev["entry_slot"] + 1:]:
                if b["l"] <= ev["stop"]:
                    outcome = "stop"
                    break
                if b["h"] >= ev["target1"]:
                    outcome = "target"
                    break
            journal({"type": "signal_outcome", "symbol": ev["symbol"],
                     "date": today.isoformat(), "outcome": outcome})
        except Exception:
            return
    state["graded_dates"].append(today.isoformat())
    journal({"type": "day_graded", "date": today.isoformat(),
             "signals": len(pending)})


def fetch_nifty():
    """NIFTY 50 index level + day change % (best effort; None on failure)."""
    try:
        raw = http_get("https://query2.finance.yahoo.com/v8/finance/chart/"
                       "%5ENSEI?range=5d&interval=1d")
        res = json.loads(raw)["chart"]["result"][0]
        closes = [c for c in res["indicators"]["quote"][0]["close"]
                  if c is not None]
        if len(closes) >= 2 and closes[-2]:
            return {"level": round(closes[-1], 2),
                    "chg_pct": round((closes[-1] / closes[-2] - 1) * 100, 2)}
        if closes:
            return {"level": round(closes[-1], 2), "chg_pct": None}
    except Exception:
        pass
    return None


def history_data():
    """Per-day BUY counts, graded outcomes and estimated NET R from the
    repo journal. Gross R from the old grading: target (Target 1 first)
    = +1R (conservative — partial-exit second half not in journal),
    stop = -1R, neither = 0R (unknown, counted flat). Net subtracts
    the per-trade cost estimate in R for Rs 1,000 risk."""
    rows = []
    if os.path.isdir(JOURNAL_DIR):
        for fn in sorted(os.listdir(JOURNAL_DIR), reverse=True):
            if not fn.endswith(".jsonl"):
                continue
            signals = {}
            outcomes = {"target": 0, "stop": 0, "neither": 0}
            try:
                with open(os.path.join(JOURNAL_DIR, fn)) as fh:
                    for line in fh:
                        try:
                            ev = json.loads(line)
                        except Exception:
                            continue
                        if ev.get("type") == "BUY_SIGNAL":
                            signals[ev.get("symbol")] = ev
                        elif ev.get("type") == "signal_outcome":
                            o = ev.get("outcome")
                            if o in outcomes:
                                outcomes[o] += 1
                            if ev.get("symbol") in signals:
                                signals[ev["symbol"]]["outcome"] = o
            except Exception:
                continue
            trades = []
            for sym, ev in signals.items():
                gross = {"target": 1.0, "stop": -1.0, "neither": 0.0}.get(
                    ev.get("outcome"))
                est = cost_estimate(ev.get("entry") or 0, ev.get("stop") or 0)
                cost_r = est["cost_r"] if est else None
                net = (round(gross - cost_r, 3)
                       if gross is not None and cost_r is not None else None)
                trades.append({"symbol": sym, "outcome": ev.get("outcome"),
                               "gross_r": gross, "cost_r": cost_r, "net_r": net})
            rows.append((fn[:-6], len(signals), outcomes, trades))
    return rows[:7]


def render(results, market_open, nifty=None):
    ts = now_ist().strftime("%d %b %Y, %I:%M %p IST")
    prio = {"BUY": 0, "watching": 1, "waiting": 2}
    results = sorted(results, key=lambda r: prio.get(
        r.get("verdict") or r.get("state"), 3))
    n_buy = sum(1 for r in results if r.get("verdict") == "BUY")
    n_watch = sum(1 for r in results if r.get("state") == "watching")
    n_skip = sum(1 for r in results if r.get("verdict") == "SKIP")
    best = max((r for r in results if r.get("state") == "breakout"),
               key=lambda r: r.get("brain_pct", 0), default=None)
    best_txt = (" · Strongest brain score: %s %d%%" % (best["symbol"], best["brain_pct"])
                if best else "")
    stats = ('<div class="sched"><b>Today:</b> %d BUY · %d WATCHING · %d SKIP%s</div>'
             % (n_buy, n_watch, n_skip, best_txt))
    # ---- hero stat tiles ----
    vals = [r for r in results if r.get("chg_pct") is not None]
    adv = sum(1 for r in vals if r["chg_pct"] > 0)
    dec = sum(1 for r in vals if r["chg_pct"] < 0)
    top = max(vals, key=lambda r: r["chg_pct"], default=None)
    tiles = '<div class="tiles">'
    if nifty:
        nchg = ""
        if nifty.get("chg_pct") is not None:
            nchg = ('<small style="color:%s">%s%.2f%% today</small>'
                    % ("#0a7a33" if nifty["chg_pct"] >= 0 else "#c0392b",
                       "+" if nifty["chg_pct"] >= 0 else "", nifty["chg_pct"]))
        tiles += ('<div class="tile"><span>NIFTY 50</span><b>%s</b>%s</div>'
                  % (format(nifty["level"], ",.2f"), nchg))
    tiles += ('<div class="tile"><span>BUY today</span><b>%d</b>'
              '<small>signals fired</small></div>' % n_buy)
    tiles += ('<div class="tile"><span>WATCHING</span><b>%d</b>'
              '<small>no breakout yet</small></div>' % n_watch)
    tiles += ('<div class="tile"><span>SKIP</span><b>%d</b>'
              '<small>breakouts rejected</small></div>' % n_skip)
    tiles += ('<div class="tile"><span>Breadth</span><b>%d ↑ / %d ↓</b>'
              '<small>advancers / decliners</small></div>' % (adv, dec))
    if top:
        tiles += ('<div class="tile"><span>Top gainer</span><b>%s</b>'
                  '<small style="color:#0a7a33">+%.2f%% today</small></div>'
                  % (top["symbol"], top["chg_pct"]))
    tiles += '</div>'
    # ---- All Companies compact rows ----
    arows = ""
    for r in sorted(results, key=lambda r: r["symbol"]):
        v = r.get("verdict") or ("WATCHING" if r.get("state") == "watching"
                                 else "WAITING")
        cls = {"BUY": "buy", "SKIP": "skip"}.get(v, "watch")
        if r.get("chg_pct") is not None:
            c2 = ('<span class="chg" style="color:%s">%s%.2f%%</span>'
                  % ("#0a7a33" if r["chg_pct"] >= 0 else "#c0392b",
                     "+" if r["chg_pct"] >= 0 else "", r["chg_pct"]))
        else:
            c2 = '<span class="chg muted">—</span>'
        price = ("Rs %s" % r["price"]) if r.get("price") is not None else "—"
        arows += ('<div class="arow" data-open="%s"><span class="asym">%s</span>'
                  '<span class="aname">%s</span><span class="aprice">%s</span>%s'
                  '<span class="sbadge %s">%s</span></div>'
                  % (r["symbol"], r["symbol"], r["name"], price, c2, cls, v))
    # ---- Near misses (breakouts the brain almost passed) ----
    near = [r for r in results if r.get("state") == "breakout"
            and 55 <= (r.get("brain_pct") or 0) <= 59]
    if near:
        nm = "".join("%s — brain %d%% · body %s%%<br>"
                     % (r["symbol"], r["brain_pct"], r.get("body_pct", "—"))
                     for r in near)
        near_html = ('<div class="sched"><b>Near misses</b> — brain 55–59%%, '
                     'almost fired:<br>%s</div>' % nm)
    else:
        near_html = ('<div class="sched"><b>Near misses</b> — none today '
                     '(no breakout scored brain 55–59%).</div>')
    # ---- History from the journal ----
    hist = history_data()
    if hist:
        # Running net-R total in chronological order over shown days.
        running = {}
        total_net = 0.0
        total_trades = 0
        for date_s, buys_n, oc, trades in reversed(hist):
            day_net = sum(t["net_r"] for t in trades if t["net_r"] is not None)
            day_n = sum(1 for t in trades if t["net_r"] is not None)
            total_net += day_net
            total_trades += day_n
            running[date_s] = (day_net, day_n, total_net, total_trades)
        hrows = ('<div class="sched"><b>Net R (after estimated costs):</b> '
                 '%+.2fR over %d graded trade%s shown. Target = +1R gross '
                 '(second half not counted), stop = −1R, neither = 0R; '
                 'cost estimate subtracted per trade. Paper only.</div>'
                 % (total_net, total_trades, "" if total_trades == 1 else "s"))
        for date_s, buys_n, oc, trades in hist:
            try:
                dlabel = datetime.datetime.strptime(
                    date_s, "%Y-%m-%d").strftime("%a %d %b %Y")
            except Exception:
                dlabel = date_s
            if oc["target"] + oc["stop"] + oc["neither"]:
                oline = ("✅ %d target · 🛑 %d stop · ➖ %d neither"
                         % (oc["target"], oc["stop"], oc["neither"]))
            else:
                oline = "not graded yet"
            day_net, day_n, run_net, run_n = running[date_s]
            netline = ("net %+.2fR (%d trades) · running total %+.2fR"
                       % (day_net, day_n, run_net)) if day_n else "net R pending"
            tlines = "".join(
                "<br>%s: %s · gross %sR − cost %sR = <b>net %sR</b>"
                % (t["symbol"], t["outcome"] or "pending",
                   "%+.2f" % t["gross_r"] if t["gross_r"] is not None else "—",
                   "%.3f" % t["cost_r"] if t["cost_r"] is not None else "—",
                   "%+.2f" % t["net_r"] if t["net_r"] is not None else "—")
                for t in trades)
            hrows += ('<div class="hrow"><b>%s</b><span>%d BUY signal%s</span>'
                      '<span class="muted">%s</span><span>%s</span>'
                      '<span class="muted" style="flex-basis:100%%">%s</span></div>'
                      % (dlabel, buys_n, "" if buys_n == 1 else "s", oline,
                         netline, tlines.lstrip("<br>") if tlines else "no trades"))
        history_html = hrows
    else:
        history_html = ('<div class="sched">No graded days yet — grading '
                        'starts with today\'s session.</div>')
    detail = {}
    for r in results:
        detail[r["symbol"]] = {k: r.get(k) for k in (
            "name", "price", "chg_pct", "date", "state", "verdict", "brain_pct",
            "body_pct", "entry", "stop", "target1", "target2", "or_high",
            "or_low", "day_open", "day_high", "day_low", "bars_seen", "msg",
            "alert_time", "signal_status_label", "too_late", "qty",
            "position_rs", "cost_rs", "cost_r", "completed_bars",
            "last_completed_time")}
        # Chart HTML travels with detail data so All Companies can open
        # a full view without rendering 200 cards on the Today tab.
        detail[r["symbol"]]["chart"] = r.get("chart") or ""
    cdata = json.dumps(detail)
    opts = "".join('<option value="%s">%s — %s</option>'
                   % (r["symbol"], r["symbol"], r["name"]) for r in
                   sorted(results, key=lambda r: r["symbol"]))
    controls = ('<div class="controls"><select id="picker">'
                '<option value="ALL">All companies</option>%s</select></div>'
                '<div class="chips">'
                '<button type="button" data-f="ALL" class="chip on">All</button>'
                '<button type="button" data-f="BUY" class="chip">BUY</button>'
                '<button type="button" data-f="WATCHING" class="chip">WATCHING</button>'
                '<button type="button" data-f="SKIP" class="chip">SKIP</button></div>'
                % opts)
    cards = ""
    sig_cards = ""
    for r in results:
        confbar = ""
        if r.get("state") == "breakout":
            confbar = ('<div class="confbar"><div class="conffill" style="width:%d%%;background:%s"></div></div>'
                       '<div class="muted">Brain confidence %d%% (needs 60%% to buy)</div>'
                       % (r["brain_pct"], "#0a7a33" if r.get("verdict") == "BUY" else "#b26a00",
                          r["brain_pct"]))
        if r.get("verdict") == "BUY":
            badge = '<div class="badge buy">BUY</div>'
            late = ('<br><b>⚠ Too late — price already ran past entry. '
                    'Do not chase.</b>' if r.get("too_late") else "")
            extra = ("<p>Paper signal · Alert <b>%s</b> · Current price <b>Rs %s</b><br>"
                     "Status: <b>%s</b>%s<br>"
                     "Buy near <b>Rs %s</b> · Stop <b>Rs %s</b> · Targets <b>Rs %s / %s</b><br>"
                     "For Rs 1,000 risk: qty <b>%s</b> · position about <b>Rs %s</b> · "
                     "estimated cost <b>Rs %s (%.3fR)</b><br>"
                     "Sell <b>half at Target 1</b>, keep the rest for <b>Target 2</b>. "
                     "Sell everything left by 3:15 PM</p>"
                     % (r.get("alert_time", "—"), r.get("price", "—"),
                        r.get("signal_status_label", "Open"), late,
                        r["entry"], r["stop"], r["target1"], r["target2"],
                        r.get("qty", "—"),
                        format(r["position_rs"], ",") if r.get("position_rs") else "—",
                        r.get("cost_rs", "—"), r.get("cost_r") or 0))
        elif r.get("state") == "breakout":
            badge = '<div class="badge skip">SKIP</div>'
            extra = "<p><b>Do nothing.</b> %s</p>" % r.get("msg", "")
        elif r.get("state") == "watching":
            badge = '<div class="badge watch">WATCHING</div>'
            extra = ("<p><b>Do nothing yet.</b> No breakout — a buy can only appear "
                     "if the price crosses Rs %s.</p>" % r.get("or_high", "—"))
        else:
            badge = '<div class="badge watch">WAITING</div>'
            extra = "<p>%s</p>" % r.get("msg", "")
        glow = (' style="animation:pulse 1.8s infinite"'
                if r.get("verdict") == "BUY" and r.get("actionable") else "")
        det = ""
        if r.get("chart"):
            rows = ("Open Rs %s · High Rs %s · Low Rs %s<br>Opening range: Rs %s – %s"
                    % (r.get("day_open", "—"), r.get("day_high", "—"),
                       r.get("day_low", "—"), r.get("or_low", "—"), r.get("or_high", "—")))
            if r.get("state") == "breakout":
                rows += ("<br>Breakout entry Rs %s · Stop Rs %s · Targets Rs %s / %s"
                         % (r.get("entry", "—"), r.get("stop", "—"),
                            r.get("target1", "—"), r.get("target2", "—")))
            det = ('<details><summary>Chart &amp; details — tap to open</summary>%s'
                   '<p>%s</p></details>' % (r["chart"], rows))
        chg = ""
        if r.get("chg_pct") is not None:
            chg = ' <span style="color:%s">(%s%.2f%%)</span>' % (
                "#0a7a33" if r["chg_pct"] >= 0 else "#c0392b",
                "+" if r["chg_pct"] >= 0 else "", r["chg_pct"])
        vattr = r.get("verdict") or (
            "WATCHING" if r.get("state") == "watching" else "WAITING")
        card_html = ('<div class="card" data-sym="%s" data-verdict="%s"%s>'
                  '<div class="sym">%s — %s</div>'
                  '<button type="button" class="fullbtn" data-open="%s">Full dashboard →</button>'
                  '<div class="muted">Price Rs %s%s · %s</div>%s%s%s%s</div>'
                  % (r["symbol"], vattr, glow, r["symbol"], r["name"],
                     r["symbol"], r.get("price", "—"), chg, r.get("date", ""),
                     badge, confbar, extra, det))
        # Today tab = signals/open trades only (breakouts). The full
        # ~200-company list lives in All Companies.
        if r.get("state") == "breakout":
            cards += card_html
            sig_cards += card_html
    if not cards:
        cards = ('<div class="sched">No signals yet today — no breakout so '
                 'far. All companies are in the All Companies tab.</div>')
    if sig_cards:
        signals_html = sig_cards
    else:
        signals_html = ('<div class="sched">No breakouts yet — signals appear '
                        'here once a price crosses its opening range.</div>')
    # ---- plain-language action banner: what to do, and when ----
    # ACTION NOW only when the market is open AND a signal is fresh
    # (still open, price not run >0.25R past entry). After close the
    # same signals read "Signal closed", never ACTION NOW.
    buys = [r for r in results if r.get("verdict") == "BUY"]
    n = now_ist()
    mins = n.hour * 60 + n.minute
    data_dates = [r["date"] for r in results if r.get("date")]
    data_date = max(data_dates) if data_dates else None
    today_s = n.date().isoformat()
    # Weekday, past open, but latest session is not today = holiday /
    # no session (or feed failure) — say closed, show last session.
    holiday = bool(n.weekday() < 5 and mins >= OPEN_MIN
                   and data_date and data_date < today_s)
    effective_open = bool(market_open and data_date == today_s)
    fresh = [r for r in buys if r.get("actionable")] if effective_open else []
    def buy_lines(rows):
        return "".join(
            "<br>BUY <b>%s</b> · alert %s · now Rs %s · entry Rs %s · "
            "Stop Rs %s · Targets Rs %s / %s · %s%s"
            % (r["symbol"], r.get("alert_time", "—"), r.get("price", "—"),
               r.get("entry", "—"), r.get("stop", "—"),
               r.get("target1", "—"), r.get("target2", "—"),
               r.get("signal_status_label", "Open"),
               " · ⚠ Too late" if r.get("too_late") else "")
            for r in rows)
    if fresh:
        action = ('<div class="action go">✅ ACTION NOW (paper signal):%s<br>'
                  '<b>Sell half at Target 1, keep the rest for Target 2. '
                  'Sell everything left by 3:15 PM — no overnight holding.</b></div>'
                  % buy_lines(fresh))
        rest = [r for r in buys if r not in fresh]
        if rest:
            action += ('<div class="action wait">Other signals today — '
                       'do not chase:%s</div>' % buy_lines(rest))
    elif effective_open and buys:
        action = ('<div class="action wait">⏳ <b>No fresh buy right now — '
                  'do not chase.</b> Signals today:%s</div>' % buy_lines(buys))
    elif effective_open:
        action = ('<div class="action wait">⏳ <b>No buy right now — do nothing.</b> '
                  'Verdicts refresh every 5 minutes on completed candles. A BUY '
                  'appears only when a breakout clears the brain\'s 60% bar.</div>')
    elif holiday:
        action = ('<div class="action wait">🌙 <b>Market closed today — holiday / '
                  'no session.</b> Showing the last session (%s). Nothing to do.</div>'
                  % data_date)
        if buys:
            action += ('<div class="action wait"><b>Signal closed</b> (last '
                       'session):%s</div>' % buy_lines(buys))
    elif n.weekday() < 5 and mins < OPEN_MIN and data_date == today_s:
        action = ('<div class="action wait">⏳ <b>Do nothing now.</b> Market opens 9:15 AM today — '
                  'first verdicts come at 9:30 AM, after the opening range forms.</div>')
    else:
        d = n.date() + datetime.timedelta(days=1)
        while d.weekday() >= 5:
            d += datetime.timedelta(days=1)
        action = ('<div class="action wait">🌙 <b>Market closed — nothing to do.</b> '
                  'Next session: %s, 9:15 AM. Open this page at 9:30 AM for the first verdicts.</div>'
                  % d.strftime("%A %d %b"))
        if buys:
            action += ('<div class="action wait"><b>Signal closed</b> — today\'s '
                       'signals, for the record only:%s</div>' % buy_lines(buys))
    # Stale-data warning (server-side; JS re-checks page age live).
    stale_html = ""
    if effective_open:
        last_times = [r["last_completed_time"] for r in results
                      if r.get("last_completed_time")]
        # Completed-bar end should be within ~10 min of now in hours.
        done_mins = [r.get("completed_bars", 0) * 5 + OPEN_MIN for r in results]
        if done_mins and mins - max(done_mins) > 10:
            stale_html = ('<div class="action wait">⚠ <b>Data may be stale</b> — '
                          'last completed candle ended %s, over 10 minutes ago. '
                          'Do not act until it refreshes.</div>'
                          % (last_times[0] if last_times else "—"))
    action = stale_html + '<div id="staleWarn"></div>' + action
    schedule = ('<div class="sched"><b>Your day:</b> 9:15 market opens (nothing to do) · '
                '9:30 first verdicts · 9:30–3:00 act only on a green BUY card · '
                '3:15 sell everything · 3:30 day closes and gets graded</div>')
    status = ('<span class="pill %s">● %s</span> %s · %d companies tracked · Paper only'
              % ("open" if effective_open else "closed",
                 "OPEN" if effective_open else "CLOSED",
                 "Live tracking" if effective_open else
                 ("Holiday / no session — last session %s" % data_date if holiday
                  else "Showing the last session"),
                 len(results)))
    html = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="120">
<title>NSE Day Trader — Live</title>
<script>try{var t=localStorage.getItem('nt-theme');if(t==='dark'||(!t&&window.matchMedia('(prefers-color-scheme: dark)').matches))document.documentElement.classList.add('dark')}catch(e){}</script>
<style>
:root{--bg1:#dfe9f3;--bg2:#eef1f4;--card:#ffffff;--text:#1a1a1a;--muted:#5a6b7a;--border:#dde3e8;--soft:#eef1f4;--softtext:#40536a;--bar:#e6ebef;--chartbg:#f7fafc;--chartborder:#e2e8f0;--link:#0b5cad;--waitbg:#fff7e0;--waitborder:#ecd28a;--waittext:#5c4a00}
html.dark{--bg1:#0b1526;--bg2:#0e1a2e;--card:#16233a;--text:#e8eef5;--muted:#93a5b8;--border:#2a3c58;--soft:#1d2f4d;--softtext:#b8c7da;--bar:#24344f;--chartbg:#101c30;--chartborder:#2a3c58;--link:#6db3f2;--waitbg:#3a3013;--waitborder:#8a7433;--waittext:#f0d48a}
*{box-sizing:border-box}
body{font-family:Segoe UI,Arial,sans-serif;background:linear-gradient(180deg,var(--bg1) 0,var(--bg2) 260px);margin:0;padding:16px;color:var(--text)}
.wrap{max-width:560px;margin:0 auto}
h1{font-size:21px;margin:0 0 2px;color:var(--text)}
.muted{color:var(--muted);font-size:13px}
#clock{font-size:25px;font-weight:800;background:linear-gradient(135deg,#102a43,#0b5cad);color:#fff;border-radius:12px;padding:12px 14px;text-align:center;margin:10px 0 14px;box-shadow:0 4px 14px rgba(16,42,67,.25);letter-spacing:.4px}
.card{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:14px;margin-bottom:12px;box-shadow:0 4px 14px rgba(16,42,67,.08);animation:fadeUp .45s ease both}
.sym{font-size:18px;font-weight:700;margin-bottom:2px}
.badge{border-radius:9px;padding:10px;font-weight:800;font-size:20px;text-align:center;margin:10px 0 8px;color:#fff}
.badge.buy{background:linear-gradient(180deg,#0d9440,#0a7a33)}
.badge.skip{background:linear-gradient(180deg,#cf8500,#b26a00)}
.badge.watch{background:var(--soft);color:var(--softtext)}
.confbar{height:12px;background:var(--bar);border-radius:6px;overflow:hidden;margin:8px 0 4px}
.conffill{height:100%;border-radius:6px}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(10,122,51,.45)}70%{box-shadow:0 0 0 16px rgba(10,122,51,0)}100%{box-shadow:0 0 0 0 rgba(10,122,51,0)}}
@keyframes fadeUp{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
p{margin:6px 0;font-size:14px;line-height:1.5}
.action{border-radius:12px;padding:12px 14px;font-size:15px;line-height:1.55;margin-bottom:10px}
.action.go{background:linear-gradient(180deg,#0d9440,#0a7a33);color:#fff;font-size:16px}
.action.wait{background:var(--waitbg);border:1px solid var(--waitborder);color:var(--waittext)}
.sched{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:10px 14px;font-size:13px;line-height:1.6;color:var(--softtext);margin-bottom:12px}
.controls{display:flex;gap:8px;margin-bottom:8px}
.controls select{flex:1;padding:11px;border-radius:10px;border:1px solid var(--border);background:var(--card);color:var(--text);font-size:15px}
.controls button{padding:11px 13px;border-radius:10px;border:1px solid var(--border);background:var(--card);color:var(--text);font-size:14px;cursor:pointer;white-space:nowrap}
.chips{display:flex;gap:6px;margin-bottom:12px;flex-wrap:wrap}
.chip{padding:7px 13px;border-radius:999px;border:1px solid var(--border);background:var(--card);color:var(--softtext);font-size:13px;font-weight:600;cursor:pointer}
.chip.on{background:#0b5cad;color:#fff;border-color:#0b5cad}
details{margin-top:8px}
summary{cursor:pointer;color:var(--link);font-weight:600;font-size:14px;padding:4px 0}
svg{width:100%;height:auto;background:var(--chartbg);border:1px solid var(--chartborder);border-radius:8px;margin-top:6px}
.foot{color:var(--muted);font-size:12px;margin-top:4px}
.readout{font-size:13px;color:var(--softtext);background:var(--soft);border-radius:8px;padding:6px 9px;margin-top:6px}
.fullbtn{margin:2px 0 6px;padding:6px 11px;border-radius:8px;border:1px solid var(--border);background:var(--soft);color:var(--link);font-size:13px;font-weight:600;cursor:pointer}
#detail{position:fixed;inset:0;background:linear-gradient(180deg,var(--bg1),var(--bg2));overflow-y:auto;z-index:60;padding:16px}
.dwrap{max-width:560px;margin:0 auto}
#dbtn{padding:9px 13px;border-radius:10px;border:1px solid var(--border);background:var(--card);color:var(--text);font-size:14px;cursor:pointer;margin-bottom:12px}
.statgrid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}
.stat{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:10px 12px}
.stat span{color:var(--muted);font-size:12px;display:block}
.stat b{font-size:16px}
#dchart svg{height:190px}
.sticky{position:sticky;top:8px;z-index:50;background:linear-gradient(180deg,var(--bg1),var(--bg2));border-radius:16px;padding:10px;box-shadow:0 6px 18px rgba(16,42,67,.12);margin-bottom:12px}
.hero{background:linear-gradient(135deg,#102a43,#0b5cad);border-radius:12px;padding:12px 14px;color:#fff;box-shadow:0 4px 14px rgba(16,42,67,.25)}
.hero h1{color:#fff;font-size:20px}
.titlerow{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
#themeBtn{padding:8px 12px;border-radius:10px;border:1px solid rgba(255,255,255,.45);background:rgba(255,255,255,.14);color:#fff;font-size:13px;cursor:pointer;white-space:nowrap}
.herosub{color:rgba(255,255,255,.88);font-size:12.5px;margin-top:3px;line-height:1.65}
.pill{display:inline-block;padding:1px 9px;border-radius:999px;font-weight:800;font-size:11px;color:#fff}
.pill.open{background:#0d9440}
.pill.closed{background:#7c8a99}
#clock{font-size:23px;font-weight:800;color:#fff;background:none;box-shadow:none;border-radius:0;padding:6px 0 1px;margin:0;text-align:center;letter-spacing:.4px}
.tabbar{display:flex;gap:6px;margin-top:8px}
.tabbtn{flex:1;padding:9px 2px;border-radius:10px;border:1px solid var(--border);background:var(--card);color:var(--softtext);font-weight:700;font-size:13px;cursor:pointer}
.tabbtn.on{background:#0b5cad;color:#fff;border-color:#0b5cad}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:12px}
.tile{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:10px 12px;box-shadow:0 4px 14px rgba(16,42,67,.08)}
.tile span{color:var(--muted);font-size:10.5px;font-weight:700;letter-spacing:.6px;display:block;text-transform:uppercase}
.tile b{font-size:18px;display:block;margin:2px 0 1px}
.tile small{font-size:11.5px;color:var(--muted);display:block}
section{animation:fadeUp .35s ease both}
.sechead{font-size:16px;margin:2px 0 10px}
.arow{display:flex;align-items:center;gap:8px;background:var(--card);border:1px solid var(--border);border-radius:10px;padding:9px 12px;margin-bottom:6px;cursor:pointer}
.asym{font-weight:700;font-size:13.5px;min-width:86px}
.aname{flex:1;color:var(--muted);font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.aprice{font-weight:700;font-size:13.5px;white-space:nowrap}
.arow .chg{font-size:12px;white-space:nowrap;min-width:58px;text-align:right}
.sbadge{font-size:10px;font-weight:800;padding:3px 7px;border-radius:6px;color:#fff;white-space:nowrap}
.sbadge.buy{background:#0a7a33}
.sbadge.skip{background:#b26a00}
.sbadge.watch{background:var(--soft);color:var(--softtext)}
.hrow{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:baseline;background:var(--card);border:1px solid var(--border);border-radius:10px;padding:10px 12px;margin-bottom:6px;font-size:13.5px}
</style></head>
<body><div class="wrap">
<div class="sticky">
<div class="hero">
<div class="titlerow"><h1>NSE Day Trader</h1><button id="themeBtn" type="button">🌙 Dark</button></div>
<div class="herosub">__STATUS__<br>Updated: __TS__ · page auto-refreshes every 2 minutes</div>
<div id="clock">--:--:--</div>
</div>
<div class="tabbar"><button type="button" class="tabbtn on" data-tab="today">Today</button><button type="button" class="tabbtn" data-tab="signals">Signals</button><button type="button" class="tabbtn" data-tab="all">All Companies</button><button type="button" class="tabbtn" data-tab="history">History</button></div>
</div>
<script>
function tick(){try{document.getElementById('clock').textContent=
new Date().toLocaleString('en-IN',{timeZone:'Asia/Kolkata',weekday:'short',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:true})+' IST';}catch(e){}}
tick();setInterval(tick,1000);
</script>
__TILES__
<section id="tab-today">
__ACTION__
__SCHEDULE__
__STATS__
__CONTROLS__
<div id="nocards" class="sched" style="display:none">No company matches this filter.</div>
__CARDS__
<div class="foot">__BRAINLABEL__ This page never places orders.</div>
</section>
<section id="tab-signals" style="display:none">
<h2 class="sechead">Today's breakouts</h2>
__SIGNALS__
__NEAR__
</section>
<section id="tab-all" style="display:none">
<h2 class="sechead">All companies</h2>
__ALLROWS__
</section>
<section id="tab-history" style="display:none">
<h2 class="sechead">Recent days</h2>
__HISTORY__
</section>
</div>
<div id="detail" style="display:none"><div class="dwrap">
<button id="dbtn" type="button">← All companies</button>
<div id="dtitle"></div>
<div id="dbadge"></div>
<div id="dchart"></div>
<div id="dstats" class="statgrid"></div>
</div></div>
<script type="application/json" id="cdata">__CDATA__</script>
<script>
// Refresh strategy: the page is server-rendered (cards/charts), so a
// fetch(status.json) update would need a second full renderer in JS.
// Instead the 2-minute reload preserves tab/filter/picker/detail/scroll
// in sessionStorage, so the refresh no longer resets the view.
var UPDATED_EPOCH=__UPDATED_EPOCH__;
function saveView(){
  try{sessionStorage.setItem('nt-view',JSON.stringify({
    tab:(document.querySelector('.tabbtn.on')||{}).dataset?document.querySelector('.tabbtn.on').dataset.tab:'today',
    chip:chipF,picker:document.getElementById('picker').value,
    detail:detailSym,scroll:window.scrollY}))}catch(e){}
}
function staleCheck(){
  var el=document.getElementById('staleWarn'); if(!el)return;
  var ageMin=(Date.now()/1000-UPDATED_EPOCH)/60;
  var ist=new Date(new Date().toLocaleString('en-US',{timeZone:'Asia/Kolkata'}));
  var mins=ist.getHours()*60+ist.getMinutes();
  var inHours=ist.getDay()>=1&&ist.getDay()<=5&&mins>=555&&mins<930;
  el.innerHTML=(inHours&&ageMin>10)?'<div class="action wait">⚠ <b>Data is over 10 minutes old</b> ('+Math.round(ageMin)+' min). Do not act until it refreshes.</div>':'';
}
staleCheck();setInterval(staleCheck,30000);
var chipF='ALL';
var detailSym=null;
function applyFilter(){
  var sym=document.getElementById('picker').value, shown=0;
  document.querySelectorAll('#tab-today .card').forEach(function(c){
    var ok=(sym==='ALL'||c.dataset.sym===sym)&&(chipF==='ALL'||c.dataset.verdict===chipF);
    c.style.display=ok?'':'none'; if(ok)shown++;
  });
  document.getElementById('nocards').style.display=shown?'none':'';
}
document.getElementById('picker').addEventListener('change',function(){
  if(this.value==='ALL'){closeDetail(); applyFilter();}
  else{openDetail(this.value);}
});
document.querySelectorAll('.chip').forEach(function(ch){
  ch.addEventListener('click',function(){
    document.querySelectorAll('.chip').forEach(function(x){x.classList.remove('on')});
    ch.classList.add('on'); chipF=ch.dataset.f; applyFilter(); saveView();
  });
});
var tb=document.getElementById('themeBtn');
function themeLabel(){tb.textContent=document.documentElement.classList.contains('dark')?'☀️ Light':'🌙 Dark'}
tb.addEventListener('click',function(){
  var d=document.documentElement.classList.toggle('dark');
  try{localStorage.setItem('nt-theme',d?'dark':'light')}catch(e){}
  themeLabel();
});
themeLabel();
function showTab(name){
  ['today','signals','all','history'].forEach(function(t){
    document.getElementById('tab-'+t).style.display=(t===name)?'':'none';
  });
  document.querySelectorAll('.tabbtn').forEach(function(b){b.classList.toggle('on',b.dataset.tab===name)});
  window.scrollTo(0,0);
}
document.querySelectorAll('.tabbtn').forEach(function(b){
  b.addEventListener('click',function(){showTab(b.dataset.tab); saveView();});
});
var CDATA=JSON.parse(document.getElementById('cdata').textContent);
var moved=null;
function fmt(v){return (v===null||v===undefined)?'—':v}
function openDetail(sym){
  var d=CDATA[sym]; if(!d)return;
  detailSym=sym; saveView();
  var chg=(d.chg_pct===null||d.chg_pct===undefined)?'':' ('+(d.chg_pct>=0?'+':'')+Number(d.chg_pct).toFixed(2)+'%)';
  document.getElementById('dtitle').innerHTML='<div class="sym" style="font-size:22px">'+sym+' — '+d.name+'</div><div class="muted">Price Rs '+fmt(d.price)+chg+' · '+fmt(d.date)+'</div>';
  var verdict=d.verdict||(d.state==='watching'?'WATCHING':'WAITING');
  var cls=verdict==='BUY'?'buy':(verdict==='SKIP'?'skip':'watch');
  var note='';
  if(verdict==='BUY'){note='<p>Paper signal · Alert <b>'+fmt(d.alert_time)+'</b> · Current price <b>Rs '+fmt(d.price)+'</b><br>Status: <b>'+fmt(d.signal_status_label)+'</b>'+(d.too_late?'<br><b>⚠ Too late — do not chase.</b>':'')+'<br>Buy near <b>Rs '+fmt(d.entry)+'</b> · Stop <b>Rs '+fmt(d.stop)+'</b> · Targets <b>Rs '+fmt(d.target1)+' / '+fmt(d.target2)+'</b><br>For Rs 1,000 risk: qty <b>'+fmt(d.qty)+'</b> · position about <b>Rs '+fmt(d.position_rs)+'</b> · estimated cost <b>Rs '+fmt(d.cost_rs)+' ('+fmt(d.cost_r)+'R)</b><br>Sell half at Target 1, keep the rest for Target 2. Sell everything left by 3:15 PM</p>';}
  else if(d.state==='breakout'){note='<p><b>Do nothing.</b> '+fmt(d.msg)+'</p>';}
  else if(d.state==='watching'){note='<p><b>Do nothing yet.</b> No breakout — a buy can only appear if the price crosses Rs '+fmt(d.or_high)+'.</p>';}
  else{note='<p>'+fmt(d.msg)+'</p>';}
  document.getElementById('dbadge').innerHTML='<div class="badge '+cls+'">'+verdict+'</div>'+note;
  var stats=[['Open','Rs '+fmt(d.day_open)],['Day high','Rs '+fmt(d.day_high)],['Day low','Rs '+fmt(d.day_low)],['Opening range','Rs '+fmt(d.or_low)+' – '+fmt(d.or_high)]];
  if(d.state==='breakout'){stats.push(['Brain confidence',fmt(d.brain_pct)+'% (needs 60%)'],['Candle body',fmt(d.body_pct)+'%'],['Breakout entry','Rs '+fmt(d.entry)],['Stop loss','Rs '+fmt(d.stop)],['Target 1','Rs '+fmt(d.target1)],['Target 2','Rs '+fmt(d.target2)]);}
  stats.push(['Bars today',fmt(d.bars_seen)]);
  document.getElementById('dstats').innerHTML=stats.map(function(s){return '<div class="stat"><span>'+s[0]+'</span><b>'+s[1]+'</b></div>'}).join('');
  var card=document.querySelector('.card[data-sym="'+sym+'"]');
  var wrap=card?card.querySelector('.chartwrap'):null;
  var slot=document.getElementById('dchart');
  slot.innerHTML='';
  if(wrap){moved={node:wrap,parent:wrap.parentElement,next:wrap.nextSibling}; slot.appendChild(wrap);}
  else if(d.chart){slot.innerHTML=d.chart; bindCharts(slot);}
  else{slot.innerHTML='<p class="muted">Chart not available yet.</p>';}
  var det=document.getElementById('detail');
  det.style.display='block'; det.scrollTop=0;
  document.body.style.overflow='hidden';
}
function closeDetail(){
  detailSym=null; saveView();
  if(moved){
    if(moved.next){moved.parent.insertBefore(moved.node,moved.next);}
    else{moved.parent.appendChild(moved.node);}
    moved=null;
  }
  document.getElementById('detail').style.display='none';
  document.body.style.overflow='';
}
document.getElementById('dbtn').addEventListener('click',function(){
  document.getElementById('picker').value='ALL'; closeDetail(); applyFilter();
});
document.addEventListener('click',function(e){
  var b=e.target.closest('[data-open]');
  if(b){openDetail(b.dataset.open);}
});
function bindCharts(root){root.querySelectorAll('svg.chart').forEach(function(svg){
  var pts=svg.dataset.pts.split(',').map(function(p){var a=p.split('|');return{v:parseFloat(a[0]),t:a[1]}});
  var lo=parseFloat(svg.dataset.lo),hi=parseFloat(svg.dataset.hi),W=330,H=120,PAD=6;
  var dot=svg.querySelector('.dot'),vl=svg.querySelector('.vline');
  var wrap=svg.closest('.chartwrap');
  var readout=wrap?wrap.querySelector('.readout'):null;
  var lastTxt=readout?readout.textContent:'';
  function pos(i){return{x:PAD+i*(W-2*PAD)/(pts.length-1),y:H-PAD-(pts[i].v-lo)/(hi-lo)*(H-2*PAD)}}
  function show(i){
    var p=pos(i);
    dot.setAttribute('cx',p.x.toFixed(1)); dot.setAttribute('cy',p.y.toFixed(1)); dot.style.display='';
    vl.setAttribute('x1',p.x.toFixed(1)); vl.setAttribute('x2',p.x.toFixed(1)); vl.style.display='';
    if(readout)readout.innerHTML='<b>Rs '+pts[i].v.toFixed(2)+'</b> · '+pts[i].t;
  }
  function hide(){dot.style.display='none'; vl.style.display='none'; if(readout)readout.textContent=lastTxt;}
  function ev(e){
    var r=svg.getBoundingClientRect();
    var x=(e.clientX-r.left)/r.width*W;
    var i=Math.round((x-PAD)/((W-2*PAD)/(pts.length-1)));
    i=Math.max(0,Math.min(pts.length-1,i)); show(i);
  }
  svg.style.touchAction='pan-y';
  svg.addEventListener('pointerdown',function(e){try{svg.setPointerCapture(e.pointerId)}catch(err){} ev(e);});
  svg.addEventListener('pointermove',function(e){if(e.buttons>0)ev(e);});
});}
bindCharts(document);
window.addEventListener('beforeunload',saveView);
// Restore view after the 2-minute auto-refresh.
try{
  var v=JSON.parse(sessionStorage.getItem('nt-view')||'null');
  if(v){
    if(v.chip){chipF=v.chip;document.querySelectorAll('.chip').forEach(function(x){x.classList.toggle('on',x.dataset.f===chipF)});}
    if(v.picker)document.getElementById('picker').value=v.picker;
    if(v.tab)showTab(v.tab);
    applyFilter();
    if(v.detail&&CDATA[v.detail])openDetail(v.detail);
    else if(v.scroll)window.scrollTo(0,v.scroll);
  }
}catch(e){}
</script>
</body></html>"""
    html = (html.replace("__STATUS__", status).replace("__TS__", ts)
            .replace("__TILES__", tiles)
            .replace("__ACTION__", action).replace("__SCHEDULE__", schedule)
            .replace("__STATS__", stats).replace("__CONTROLS__", controls)
            .replace("__CARDS__", cards).replace("__SIGNALS__", signals_html)
            .replace("__NEAR__", near_html).replace("__ALLROWS__", arows)
            .replace("__HISTORY__", history_html)
            .replace("__BRAINLABEL__", brain_label())
            .replace("__UPDATED_EPOCH__", str(int(now_ist().timestamp())))
            .replace("__CDATA__", cdata))
    os.makedirs(DOCS, exist_ok=True)
    with open(os.path.join(DOCS, "index.html"), "w") as fh:
        fh.write(html)
    with open(os.path.join(DOCS, "status.json"), "w") as fh:
        # Additive fields only — existing keys/format unchanged.
        json.dump({"updated": ts, "market_open": market_open,
                   "effective_open": effective_open, "holiday": holiday,
                   "data_date": data_date, "paper_only": True,
                   "updated_epoch": int(now_ist().timestamp()),
                   "results": results}, fh, indent=1)


def main():
    n = now_ist()
    mins = n.hour * 60 + n.minute
    market_open = n.weekday() < 5 and OPEN_MIN <= mins < OPEN_MIN + SESSION_BARS * 5
    state = load_state()
    results = []
    for symbol in VERIFIED:
        try:
            results.append(evaluate(symbol, state))
        except Exception as e:
            results.append({"symbol": symbol, "name": NAMES.get(symbol, symbol),
                            "state": "error", "msg": str(e)})
    if n.weekday() < 5 and mins >= OPEN_MIN + SESSION_BARS * 5:
        grade(state)
    save_state(state)
    render(results, market_open, fetch_nifty())
    print("done:", [(r["symbol"], r.get("state"), r.get("verdict")) for r in results])


if __name__ == "__main__":
    sys.exit(main())
