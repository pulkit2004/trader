#!/usr/bin/env python3
"""Cloud tracker — one-shot run inside GitHub Actions every 5 minutes.

Evaluates 200 tracked companies (NIFTY 50 + NIFTY Next 50 + 100 from NIFTY 200) with the ML brain, writes a phone-friendly
page (docs/index.html + docs/status.json), keeps a permanent journal in the
repo, remembers fired signals in state.json, and grades them after close.
Stdlib only. Paper analysis — never places orders.
"""
import datetime
import html as _html
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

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

from server import (http_get as _server_http_get, fetch_chart,
                    opening_range, candle_body_pct, trade_features,
                    add_v4_features, v4_feature_defaults,
                    IST, OPEN_MIN, SESSION_BARS, OR_BARS, NAMES)
import server as _server_mod
import brain as brain_mod
try:
    import ipo as ipo_mod
except Exception:
    ipo_mod = None

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def http_get(url, timeout=25):
    """Guarded fetch (Claude speed review): retry HTTP 429 once with
    backoff. On GitHub Actions the unverified-TLS fallback in
    server.http_get is disabled — a cert error fails the fetch.
    Locally (Mac, no GITHUB_ACTIONS env) the fallback stays."""
    for attempt in (0, 1):
        try:
            if os.environ.get("GITHUB_ACTIONS"):
                req = urllib.request.Request(url, headers={"User-Agent": _UA})
                with urllib.request.urlopen(req, timeout=timeout) as fh:
                    return fh.read()
            return _server_http_get(url, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt == 0:
                time.sleep(2.0)
                continue
            raise


# fetch_chart etc. resolve http_get in server's namespace; point them
# at the guarded version so every Yahoo call gets 429/TLS handling.
_server_mod.http_get = http_get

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
        st.setdefault("verdicts", {})
        st.setdefault("graded_dates", [])
        return st
    return {"fired": {}, "verdicts": {}, "graded_dates": []}


def save_state(st):
    with open(STATE_PATH, "w") as fh:
        json.dump(st, fh, indent=1)


def journal(ev):
    os.makedirs(JOURNAL_DIR, exist_ok=True)
    ev = dict(ev)
    # One slim row per breakout: never journal chart markup/points.
    ev.pop("chart", None)
    ev.pop("chart_points", None)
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
        exam = (" Brain %s exam: %+.3fR gross per trade "
                "(before costs)." % (ver, exp))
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


def _fetch_symbol(symbol):
    """Both Yahoo fetches for one symbol (thread-safe: no shared state).
    Returns (sessions, day, bars); raises exactly as the sequential
    evaluate() path did, so error dicts in main() are unchanged."""
    _, sessions = fetch_chart(symbol)
    day, bars = fetch_today(symbol)
    return sessions, day, bars


def evaluate(symbol, state, prefetched=None):
    if prefetched is None:
        sessions, day, bars = _fetch_symbol(symbol)
    else:
        sessions, day, bars = prefetched
    dates = sorted(sessions)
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
    out["chart_points"] = [[b["slot"], round(b["c"], 2)] for b in bars]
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
    # Speed: if a frozen verdict with a stored score already exists,
    # the recomputed brain decision is discarded below anyway — skip
    # the 6,022-support-vector scoring. Output is identical.
    _key0 = "%s:%s" % (symbol, day.isoformat())
    _frozen0 = (state.get("verdicts") or {}).get(_key0) or \
        (state.get("fired") or {}).get(_key0)
    if _frozen0 is not None and "brain_pct" in _frozen0:
        bd = {"probability": _frozen0["brain_pct"] / 100.0,
              "take": _frozen0.get("verdict", "BUY") == "BUY"}
    else:
        bd = brain_mod.brain_decision(feats)
    stop = or_low + (or_high - or_low) / 2.0
    risk = entry - stop
    out.update({"state": "breakout", "entry": round(entry, 2),
                "body_pct": round(body, 1), "brain_pct": round(bd["probability"] * 100),
                "stop": round(stop, 2), "target1": round(entry + risk, 2),
                "target2": round(entry + 2 * risk, 2)})
    key = "%s:%s" % (symbol, day.isoformat())
    live = (day == now_ist().date())
    state.setdefault("verdicts", {})
    # A6: first completed close above the range gets ONE final verdict
    # per symbol per day — BUY or SKIP — persisted in state. Later runs
    # display it as fixed, even if the recomputed brain score drifts.
    frozen_rec = state["verdicts"].get(key) or state["fired"].get(key)
    if frozen_rec is not None and "verdict" not in frozen_rec:
        frozen_rec = dict(frozen_rec, verdict="BUY")  # legacy fired BUY
    if frozen_rec is not None:
        out["verdict"] = frozen_rec["verdict"]
        out.pop("msg", None)
        for field in ("entry", "stop", "target1", "brain_pct", "body_pct"):
            if field in frozen_rec:
                out[field] = frozen_rec[field]
        if "target1" in frozen_rec and "entry" in frozen_rec:
            out["target2"] = round(frozen_rec["entry"] + 2 * (frozen_rec["target1"] - frozen_rec["entry"]), 2)
        out["frozen"] = True
        if out["verdict"] == "SKIP":
            out["msg"] = frozen_rec.get("msg") or "Breakout rejected"
    else:
        out["verdict"] = "BUY" if (body >= BODY_MIN and bd["take"]) else "SKIP"
        if out["verdict"] == "SKIP":
            # No exact brain % in the message (false precision, B1);
            # reason only. Exact score stays in journal/status.json.
            reasons = []
            if body < BODY_MIN:
                reasons.append("candle body below 50%")
            if not bd["take"]:
                reasons.append("brain below the bar")
            out["msg"] = "Breakout rejected — " + " and ".join(reasons)
        if live:
            rec = {"symbol": symbol, "date": day.isoformat(),
                   "verdict": out["verdict"],
                   "candle_close_time": slot_time(slot + 1),
                   "alert_time": slot_time(slot + 1),
                   "run_time": now_ist().strftime("%I:%M %p").lstrip("0"),
                   "alert_epoch": int(now_ist().timestamp()),
                   "entry": round(entry, 2), "entry_slot": slot,
                   "stop": round(stop, 2),
                   "target1": round(entry + risk, 2),
                   "brain_pct": out["brain_pct"],
                   "body_pct": out["body_pct"],
                   "msg": out.get("msg")}
            state["verdicts"][key] = rec
            out["frozen"] = True
            if out["verdict"] == "BUY":
                state["fired"][key] = rec
                journal({"type": "BUY_SIGNAL", **rec})
            else:
                journal({"type": "signal_check", **rec})
    fired = frozen_rec
    # ---- signal detail: alert time, status, too-late, qty/cost ----
    entry_slot = (fired or {}).get("entry_slot", slot)
    out["candle_close_time"] = (fired or {}).get("candle_close_time") or slot_time(entry_slot + 1)
    out["alert_time"] = out["candle_close_time"]
    out["run_time"] = (fired or {}).get("run_time")
    out["score_fixed_time"] = out["candle_close_time"]
    out["entry_slot"] = entry_slot
    # Expiry: 10 minutes after the alert/run time (fallback: candle
    # close). After expiry there is no ACTION wording.
    alert_epoch = (fired or {}).get("alert_epoch")
    if alert_epoch is None:
        base = datetime.datetime.combine(day, datetime.time(9, 15), tzinfo=IST)
        alert_epoch = int((base + datetime.timedelta(minutes=(entry_slot + 1) * 5)).timestamp())
    out["alert_epoch"] = alert_epoch
    out["expiry_epoch"] = alert_epoch + 600
    out["expiry_time"] = datetime.datetime.fromtimestamp(
        out["expiry_epoch"], IST).strftime("%I:%M %p").lstrip("0")
    out["expired"] = bool(live and now_ist().timestamp() > out["expiry_epoch"])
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
        out["actionable"] = bool(live and st == "open" and not out["too_late"]
                                 and not out["expired"])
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
            # Complete exit plan: half at T1, half at T2/stop/15:15.
            entry, stop, t1 = ev["entry"], ev["stop"], ev["target1"]
            risk = entry - stop
            t2 = entry + 2 * risk
            exit_r, hit1 = None, False
            for b in bars:
                if b["slot"] <= ev["entry_slot"] or b["slot"] >= FLAT_SLOT:
                    continue
                if not hit1:
                    if b["l"] <= stop:
                        exit_r = -1.0
                        break
                    if b["h"] >= t1:
                        hit1 = True
                else:
                    if b["l"] <= stop:
                        exit_r = 0.0
                        break
                    if b["h"] >= t2:
                        exit_r = 1.5
                        break
            if exit_r is None and risk > 0:
                flat = [b for b in bars if b["slot"] < FLAT_SLOT]
                end_r = (flat[-1]["c"] - entry) / risk if flat else 0.0
                exit_r = round(0.5 + 0.5 * end_r, 3) if hit1 else round(end_r, 3)
            journal({"type": "signal_outcome", "symbol": ev["symbol"],
                     "date": today.isoformat(), "outcome": outcome,
                     "exit_r": exit_r,
                     "exit_note": "partial half@T1/half@T2, stop-first intra-bar, flat 15:15"})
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


def _partial_r_from_closes(closes, entry_slot, entry, stop):
    """Complete exit plan from journal closes (close-based approx:
    wicks between closes are missed). closes = {slot: close}.
    Half at T1, half at T2/stop/15:15 (slot FLAT_SLOT)."""
    risk = entry - stop
    if risk <= 0 or not closes:
        return None
    t1, t2 = entry + risk, entry + 2 * risk
    hit1 = False
    last = None
    for slot in sorted(closes):
        if slot <= entry_slot or slot >= FLAT_SLOT:
            continue
        c = closes[slot]
        last = c
        if not hit1:
            if c <= stop:
                return -1.0
            if c >= t1:
                hit1 = True
        else:
            if c <= stop:
                return 0.0
            if c >= t2:
                return 1.5
    if last is None:
        return None
    end_r = (last - entry) / risk
    return round(0.5 + 0.5 * end_r, 3) if hit1 else round(end_r, 3)


def history_data():
    """ALL journal days (incl. no-signal days), every BUY alert, graded
    on the complete exit plan. Gross R preference: (1) exit_r journalled
    by grade() (intra-bar partial), (2) partial R from journal closes
    (close-based approximation, labelled), (3) legacy outcome
    target=+1/stop=-1/neither=0 (approximation, labelled).
    Net = gross - estimated cost R (Rs 1,000 risk)."""
    import re as _re
    rows = []
    if os.path.isdir(JOURNAL_DIR):
        for fn in sorted(os.listdir(JOURNAL_DIR), reverse=True):
            if not fn.endswith(".jsonl"):
                continue
            signals = {}
            outcomes = {"target": 0, "stop": 0, "neither": 0}
            closes_by_sym = {}
            try:
                with open(os.path.join(JOURNAL_DIR, fn)) as fh:
                    for line in fh:
                        try:
                            ev = json.loads(line)
                        except Exception:
                            continue
                        sym = ev.get("symbol")
                        if ev.get("type") == "BUY_SIGNAL" and sym:
                            signals.setdefault(sym, ev)
                        elif ev.get("type") == "signal_outcome":
                            o = ev.get("outcome")
                            if o in outcomes:
                                outcomes[o] += 1
                            if sym in signals:
                                signals[sym]["outcome"] = o
                                if ev.get("exit_r") is not None:
                                    signals[sym]["exit_r"] = ev["exit_r"]
                        # Journal closes: signal_check rows carry chart
                        # HTML with data-pts="close|time,..." (legacy)
                        # or chart_points [[slot, close], ...].
                        if sym and ev.get("chart_points"):
                            d = closes_by_sym.setdefault(sym, {})
                            for slot, c in ev["chart_points"]:
                                d[int(slot)] = c
                        elif sym and ev.get("chart"):
                            m = _re.search(r'data-pts="([^"]+)"', ev["chart"])
                            if m:
                                d = closes_by_sym.setdefault(sym, {})
                                for part in m.group(1).split(","):
                                    if "|" not in part:
                                        continue
                                    val, tlabel = part.split("|", 1)
                                    try:
                                        dt = datetime.datetime.strptime(
                                            tlabel.strip(), "%I:%M %p")
                                    except Exception:
                                        continue
                                    slot = (dt.hour * 60 + dt.minute
                                            - OPEN_MIN) // 5
                                    try:
                                        d[slot] = float(val)
                                    except Exception:
                                        pass
            except Exception:
                continue
            trades = []
            for sym, ev in signals.items():
                gross, approx = None, None
                if ev.get("exit_r") is not None:
                    gross = ev["exit_r"]
                else:
                    gross = _partial_r_from_closes(
                        closes_by_sym.get(sym) or {},
                        ev.get("entry_slot", 0),
                        ev.get("entry") or 0, ev.get("stop") or 0)
                    if gross is not None:
                        approx = "close-based"
                    elif ev.get("outcome"):
                        gross = {"target": 1.0, "stop": -1.0,
                                 "neither": 0.0}.get(ev["outcome"])
                        approx = "legacy outcome"
                est = cost_estimate(ev.get("entry") or 0, ev.get("stop") or 0)
                cost_r = est["cost_r"] if est else None
                net = (round(gross - cost_r, 3)
                       if gross is not None and cost_r is not None else None)
                trades.append({"symbol": sym, "outcome": ev.get("outcome"),
                               "gross_r": gross, "cost_r": cost_r,
                               "net_r": net, "approx": approx,
                               "alert_time": ev.get("alert_time")})
            rows.append((fn[:-6], len(signals), outcomes, trades))
    return rows


def live_record(hist):
    """Honest live paper record from journal history: graded trades,
    gross/net R totals, first signal date, t-stat of net R."""
    nets, grosses, first = [], [], None
    for date_s, _n, _oc, trades in hist:
        for t in trades:
            if t["net_r"] is not None:
                nets.append(t["net_r"])
                grosses.append(t["gross_r"] or 0.0)
                if first is None or date_s < first:
                    first = date_s
    tstat = None
    if len(nets) >= 2:
        mean = sum(nets) / len(nets)
        var = sum((x - mean) ** 2 for x in nets) / (len(nets) - 1)
        if var > 0:
            tstat = mean / ((var ** 0.5) / (len(nets) ** 0.5))
    return {"trades": len(nets), "gross_r": round(sum(grosses), 2),
            "net_r": round(sum(nets), 2), "start": first,
            "t": round(tstat, 2) if tstat is not None else None}


def _ipo_html():
    """IPO screen cards inline for the IPO tab. Reads ipos.json and
    reuses ipo.py's screen logic only — no news fetch here (slow);
    headlines live on the full ipo.html page. Any failure degrades
    to a plain note + link, never breaks the dashboard."""
    head = ('<div class="sched"><b>A filter, not buy advice.</b> '
            'Passing it does not mean the price will rise. '
            '<a href="ipo.html">Full IPO screen with headlines</a></div>')
    try:
        if ipo_mod is None:
            raise ImportError("ipo.py unavailable")
        with open(os.path.join(_HERE0, "ipos.json"), encoding="utf-8") as fh:
            ipos = json.load(fh)
        cards = []
        for ipo in ipos:
            verdict, flags, missing = ipo_mod.screen(ipo)
            cls = {"AVOID": "skip", "CAUTION": "skip"}.get(
                verdict, "buy" if verdict.startswith("PASSES") else "watch")
            facts = "".join("<li>%s</li>" % _html.escape(str(f))
                            for f in ipo.get("facts") or [])
            facts = '<ul class="ipofacts">%s</ul>' % facts if facts else ""
            cards.append(
                '<div class="card"><div class="sym">%s</div>'
                '<div class="muted">Closes %s</div>%s'
                '<div class="badge %s">%s</div>'
                '<p>Red flags: %s</p><p>Not filled in: %s</p>'
                '<p>%s</p></div>'
                % (_html.escape(str(ipo.get("name", "unknown"))),
                   _html.escape(str(ipo.get("closes", "unknown"))),
                   facts, cls, _html.escape(verdict),
                   _html.escape("; ".join(flags) or "none found"),
                   _html.escape("; ".join(missing) or "nothing"),
                   ipo_mod.link(ipo.get("rhp_url", ""),
                                "Red Herring Prospectus")))
        body = "".join(cards) or (
            '<div class="sched">No IPOs entered.</div>')
    except Exception:
        body = ('<div class="sched">IPO screen could not load here — '
                'see the <a href="ipo.html">full IPO screen</a>.</div>')
    return head + body


_PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="60">
<title>NSE Day Trader — Live</title>
<script>try{var t=localStorage.getItem('nt-theme');if(t==='dark'||(!t&&window.matchMedia('(prefers-color-scheme: dark)').matches))document.documentElement.classList.add('dark')}catch(e){}</script>
<style>
:root{--bg1:#dfe9f3;--bg2:#eef1f4;--card:#ffffff;--text:#1a1a1a;--muted:#5a6b7a;--border:#dde3e8;--soft:#eef1f4;--softtext:#40536a;--chartbg:#f7fafc;--chartborder:#e2e8f0;--link:#0b5cad;--waitbg:#fff7e0;--waitborder:#ecd28a;--waittext:#5c4a00}
html.dark{--bg1:#0b1526;--bg2:#0e1a2e;--card:#16233a;--text:#e8eef5;--muted:#93a5b8;--border:#2a3c58;--soft:#1d2f4d;--softtext:#b8c7da;--chartbg:#101c30;--chartborder:#2a3c58;--link:#6db3f2;--waitbg:#3a3013;--waitborder:#8a7433;--waittext:#f0d48a}
*{box-sizing:border-box}
body{font-family:Segoe UI,Arial,sans-serif;background:linear-gradient(180deg,var(--bg1) 0,var(--bg2) 260px);margin:0;padding:16px;color:var(--text)}
.wrap{max-width:560px;margin:0 auto}
.muted{color:var(--muted);font-size:13px}
.card{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:14px;margin-bottom:12px;box-shadow:0 4px 14px rgba(16,42,67,.08)}
.sym{font-size:18px;font-weight:700;margin-bottom:2px}
.badge{border-radius:9px;padding:10px;font-weight:800;font-size:17px;text-align:center;margin:10px 0 8px;color:#fff}
.badge.buy{background:linear-gradient(180deg,#0d9440,#0a7a33)}
.badge.skip{background:linear-gradient(180deg,#cf8500,#b26a00)}
.badge.watch{background:var(--soft);color:var(--softtext)}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(10,122,51,.45)}70%{box-shadow:0 0 0 16px rgba(10,122,51,0)}100%{box-shadow:0 0 0 0 rgba(10,122,51,0)}}
p{margin:6px 0;font-size:14px;line-height:1.55}
.action{border-radius:12px;padding:12px 14px;font-size:15px;line-height:1.55;margin-bottom:10px}
.action.go{background:linear-gradient(180deg,#0d9440,#0a7a33);color:#fff;font-size:16px}
.action.wait{background:var(--waitbg);border:1px solid var(--waitborder);color:var(--waittext)}
.sched{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:10px 14px;font-size:13px;line-height:1.65;color:var(--softtext);margin-bottom:12px}
svg{width:100%;height:auto;background:var(--chartbg);border:1px solid var(--chartborder);border-radius:8px;margin-top:6px}
.foot{color:var(--muted);font-size:12px;margin-top:4px}
.readout{font-size:13px;color:var(--softtext);background:var(--soft);border-radius:8px;padding:6px 9px;margin-top:6px}
.fullbtn{margin:6px 0 2px;padding:6px 11px;border-radius:8px;border:1px solid var(--border);background:var(--soft);color:var(--link);font-size:13px;font-weight:600;cursor:pointer}
#detail{position:fixed;inset:0;background:linear-gradient(180deg,var(--bg1),var(--bg2));overflow-y:auto;z-index:60;padding:16px}
.dwrap{max-width:560px;margin:0 auto}
#dbtn{padding:9px 13px;border-radius:10px;border:1px solid var(--border);background:var(--card);color:var(--text);font-size:14px;cursor:pointer;margin-bottom:12px}
.statgrid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}
.stat{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:10px 12px}
.stat span{color:var(--muted);font-size:12px;display:block}
.stat b{font-size:16px}
#dchart svg{height:190px}
.sticky{position:sticky;top:8px;z-index:50;background:linear-gradient(180deg,var(--bg1),var(--bg2));border-radius:16px;padding:10px;box-shadow:0 6px 18px rgba(16,42,67,.12);margin-bottom:12px}
.hero{background:linear-gradient(135deg,#102a43,#0b5cad);border-radius:12px;padding:12px 14px;color:#fff}
.hero h1{color:#fff;font-size:20px;margin:0}
.titlerow{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
#themeBtn{padding:8px 12px;border-radius:10px;border:1px solid rgba(255,255,255,.45);background:rgba(255,255,255,.14);color:#fff;font-size:13px;cursor:pointer;white-space:nowrap}
.herosub{color:rgba(255,255,255,.88);font-size:12.5px;margin-top:3px;line-height:1.65}
.paperbadge{display:inline-block;background:#b26a00;color:#fff;font-weight:800;font-size:11.5px;padding:2px 9px;border-radius:999px;margin:4px 0}
.pill{display:inline-block;padding:1px 9px;border-radius:999px;font-weight:800;font-size:11px;color:#fff}
.pill.open{background:#0d9440}
.pill.closed{background:#7c8a99}
#clock{font-size:23px;font-weight:800;color:#fff;padding:6px 0 1px;text-align:center}
.tabbar{display:flex;gap:5px;margin-top:8px}
.tabbtn{flex:1;padding:9px 1px;border-radius:10px;border:1px solid var(--border);background:var(--card);color:var(--softtext);font-weight:700;font-size:12.5px;cursor:pointer}
.ipofacts{margin:6px 0;padding-left:18px;font-size:13.5px;line-height:1.55}
.ipofacts li{margin:2px 0}
.tabbtn.on{background:#0b5cad;color:#fff;border-color:#0b5cad}
.sechead{font-size:16px;margin:2px 0 10px}
.arow{display:flex;align-items:center;gap:8px;background:var(--card);border:1px solid var(--border);border-radius:10px;padding:9px 12px;margin-bottom:6px;cursor:pointer}
.asym{font-weight:700;font-size:13.5px;min-width:86px}
.aname{flex:1;color:var(--muted);font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.aprice{font-weight:700;font-size:13.5px;white-space:nowrap}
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
<div class="paperbadge">PAPER ONLY — v6 failed the real-money test</div>
<div class="herosub">__STATUS__<br>Updated: __TS__ · <span id="dataAge"></span> · auto-refresh 1 min</div>
<div id="clock">--:--:--</div>
</div>
<div class="tabbar"><button type="button" class="tabbtn on" data-tab="today">Today</button><button type="button" class="tabbtn" data-tab="signals">Signals</button><button type="button" class="tabbtn" data-tab="all">All Companies</button><button type="button" class="tabbtn" data-tab="history">History</button><button type="button" class="tabbtn" data-tab="ipo">IPO</button></div>
</div>
<section id="tab-today">
__ACTION__
<h2 class="sechead">Open paper trades</h2>
__CARDS__
__RECORD__
<div class="foot">__BRAINLABEL__ This page never places orders. <a href="ipo.html">IPO screen</a></div>
</section>
<section id="tab-signals" style="display:none">
<h2 class="sechead">Today's breakouts</h2>
__SIGNALS__
</section>
<section id="tab-all" style="display:none">
<h2 class="sechead">All companies</h2>
__ALLROWS__
</section>
<section id="tab-history" style="display:none">
<h2 class="sechead">All days</h2>
__HISTORY__
</section>
<section id="tab-ipo" style="display:none">
<h2 class="sechead">IPO screen</h2>
__IPO__
</section>
</div>
<div id="detail" style="display:none"><div class="dwrap">
<button id="dbtn" type="button">← Back</button>
<div id="dtitle"></div>
<div id="dbadge"></div>
<div id="dchart"></div>
<div id="dstats" class="statgrid"></div>
</div></div>
<script type="application/json" id="cdata">__CDATA__</script>
<script>
var UPDATED_EPOCH=__UPDATED_EPOCH__;
function tick(){try{document.getElementById('clock').textContent=
new Date().toLocaleString('en-IN',{timeZone:'Asia/Kolkata',weekday:'short',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:true})+' IST';}catch(e){}
var age=Math.max(0,Math.round((Date.now()/1000-UPDATED_EPOCH)/60));
document.getElementById('dataAge').textContent='data '+age+' min old';}
tick();setInterval(tick,1000);
function staleCheck(){
  var el=document.getElementById('staleWarn'); if(!el)return;
  var ageMin=(Date.now()/1000-UPDATED_EPOCH)/60;
  var ist=new Date(new Date().toLocaleString('en-US',{timeZone:'Asia/Kolkata'}));
  var mins=ist.getHours()*60+ist.getMinutes();
  var inHours=ist.getDay()>=1&&ist.getDay()<=5&&mins>=555&&mins<930;
  el.innerHTML=(inHours&&ageMin>10)?'<div class="action wait">⚠ <b>Data is over 10 minutes old</b> ('+Math.round(ageMin)+' min). Do not act until it refreshes.</div>':'';
}
staleCheck();setInterval(staleCheck,30000);
var detailSym=null;
function saveView(){
  try{sessionStorage.setItem('nt-view',JSON.stringify({
    tab:(document.querySelector('.tabbtn.on')||{dataset:{}}).dataset.tab||'today',
    detail:detailSym,scroll:window.scrollY}))}catch(e){}
}
var tb=document.getElementById('themeBtn');
function themeLabel(){tb.textContent=document.documentElement.classList.contains('dark')?'☀️ Light':'🌙 Dark'}
tb.addEventListener('click',function(){
  var d=document.documentElement.classList.toggle('dark');
  try{localStorage.setItem('nt-theme',d?'dark':'light')}catch(e){}
  themeLabel();
});
themeLabel();
function showTab(name){
  ['today','signals','all','history','ipo'].forEach(function(t){
    document.getElementById('tab-'+t).style.display=(t===name)?'':'none';
  });
  document.querySelectorAll('.tabbtn').forEach(function(b){b.classList.toggle('on',b.dataset.tab===name)});
  window.scrollTo(0,0);
}
document.querySelectorAll('.tabbtn').forEach(function(b){
  b.addEventListener('click',function(){showTab(b.dataset.tab); saveView();});
});
var CDATA=JSON.parse(document.getElementById('cdata').textContent);
function fmt(v){return (v===null||v===undefined)?'—':v}
var CHARTS=null;
function slotTime(slot){var m=555+slot*5,h=Math.floor(m/60),mm=m%60;
  return (h%12||12)+':'+(mm<10?'0':'')+mm+' '+(h<12?'AM':'PM');}
function buildChart(c){
  if(!c||!c.pts||c.pts.length<2)return '<p class="muted">Chart not available yet.</p>';
  var pts=c.pts,W=330,H=120,PAD=6;
  var closes=pts.map(function(p){return p[1]});
  var lo=Math.min(Math.min.apply(null,closes),c.or_low||1e18);
  var hi=Math.max(Math.max.apply(null,closes),c.or_high||-1e18);
  if(hi<=lo)hi=lo+1;
  function X(i){return PAD+i*(W-2*PAD)/(pts.length-1)}
  function Y(p){return H-PAD-(p-lo)/(hi-lo)*(H-2*PAD)}
  var line=pts.map(function(p,i){return X(i).toFixed(1)+','+Y(p[1]).toFixed(1)}).join(' ');
  var area=line+' '+X(pts.length-1).toFixed(1)+','+(H-PAD)+' '+X(0).toFixed(1)+','+(H-PAD);
  var lines='';
  [[c.or_high,'#0a7a33','OR high'],[c.or_low,'#c0392b','OR low']].forEach(function(a){
    if(a[0]==null)return; var y=Y(a[0]);
    lines+='<line x1="'+PAD+'" x2="'+(W-PAD)+'" y1="'+y.toFixed(1)+'" y2="'+y.toFixed(1)+'" stroke="'+a[1]+'" stroke-width="1" stroke-dasharray="4 3"/><text x="'+(W-PAD-66)+'" y="'+(y>12?y-2:y+9).toFixed(1)+'" font-size="8" fill="'+a[1]+'">'+a[2]+' '+a[0].toFixed(1)+'</text>';
  });
  var data=pts.map(function(p){return p[1].toFixed(2)+'|'+slotTime(p[0])}).join(',');
  return '<div class="chartwrap"><div class="readout">Last Rs '+closes[closes.length-1].toFixed(2)+' — touch or drag on the chart to see any point</div>'
    +'<svg class="chart" viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" data-lo="'+lo.toFixed(2)+'" data-hi="'+hi.toFixed(2)+'" data-pts="'+data+'">'
    +'<polygon points="'+area+'" fill="rgba(11,92,173,.10)"/>'
    +'<polyline points="'+line+'" fill="none" stroke="#0b5cad" stroke-width="1.6"/>'+lines
    +'<line class="vline" y1="0" y2="'+H+'" stroke="#0b5cad" stroke-width="1" opacity=".45" style="display:none"/>'
    +'<circle class="dot" r="4.5" fill="#0b5cad" stroke="#ffffff" stroke-width="1.5" style="display:none"/>'
    +'<text x="'+PAD+'" y="10" font-size="8" fill="#5a6b7a">High '+fmt(c.day_high)+'</text>'
    +'<text x="'+PAD+'" y="'+(H-3)+'" font-size="8" fill="#5a6b7a">Low '+fmt(c.day_low)+'</text></svg></div>';
}
function openDetail(sym){
  var d=CDATA[sym]; if(!d)return;
  detailSym=sym; saveView();
  var chg=(d.chg_pct===null||d.chg_pct===undefined)?'':' ('+(d.chg_pct>=0?'+':'')+Number(d.chg_pct).toFixed(2)+'%)';
  document.getElementById('dtitle').innerHTML='<div class="sym" style="font-size:22px">'+sym+' — '+d.name+'</div><div class="muted">Price Rs '+fmt(d.price)+chg+' · '+fmt(d.date)+'</div>';
  var verdict=d.verdict||(d.state==='watching'?'WATCHING':'WAITING');
  var cls=verdict==='BUY'?'buy':(verdict==='SKIP'?'skip':'watch');
  var note='';
  if(verdict==='BUY'){note='<p>Candle closed <b>'+fmt(d.candle_close_time)+'</b> · alert sent <b>'+fmt(d.run_time||d.candle_close_time)+'</b><br>Status: <b>'+fmt(d.signal_status_label)+'</b>'+(d.expired?'<br><b>Expired '+fmt(d.expiry_time)+' — do not chase.</b>':'')+(d.too_late?'<br><b>⚠ Too late — do not chase.</b>':'')+'<br>Entry <b>Rs '+fmt(d.entry)+'</b> · Stop <b>Rs '+fmt(d.stop)+'</b> · Targets <b>Rs '+fmt(d.target1)+' / '+fmt(d.target2)+'</b><br>For Rs 1,000 risk: qty <b>'+fmt(d.qty)+'</b> · position about <b>Rs '+fmt(d.position_rs)+'</b> · estimated cost <b>Rs '+fmt(d.cost_rs)+' ('+fmt(d.cost_r)+'R)</b><br>Brain: <b>'+fmt(d.brain_bar)+'</b><br>Sell half at Target 1, keep the rest for Target 2. Sell everything left by 3:15 PM</p>';}
  else if(d.state==='breakout'){note='<p><b>Do nothing.</b> '+fmt(d.msg)+'<br>Brain: <b>'+fmt(d.brain_bar)+'</b> · score fixed at '+fmt(d.candle_close_time)+'</p>';}
  else if(d.state==='watching'){var dist=(d.price&&d.or_high)?' ('+((d.or_high/d.price-1)*100).toFixed(2)+'% below)':'';note='<p><b>Do nothing yet.</b> Price Rs '+fmt(d.price)+' · range high Rs '+fmt(d.or_high)+dist+'.</p>';}
  else{note='<p>'+fmt(d.msg)+'</p>';}
  document.getElementById('dbadge').innerHTML='<div class="badge '+cls+'">'+verdict+'</div>'+note;
  var stats=[['Open','Rs '+fmt(d.day_open)],['Day high','Rs '+fmt(d.day_high)],['Day low','Rs '+fmt(d.day_low)],['Opening range','Rs '+fmt(d.or_low)+' – '+fmt(d.or_high)]];
  if(d.state==='breakout'){stats.push(['Brain',fmt(d.brain_bar)],['Breakout entry','Rs '+fmt(d.entry)],['Stop loss','Rs '+fmt(d.stop)],['Target 1','Rs '+fmt(d.target1)],['Target 2','Rs '+fmt(d.target2)]);}
  document.getElementById('dstats').innerHTML=stats.map(function(s){return '<div class="stat"><span>'+s[0]+'</span><b>'+s[1]+'</b></div>'}).join('');
  var slot=document.getElementById('dchart');
  slot.innerHTML='<p class="muted">Loading chart…</p>';
  function show(){slot.innerHTML=buildChart(CHARTS?CHARTS[sym]:null); bindCharts(slot);}
  if(CHARTS){show();}
  else{fetch('charts.json').then(function(r){return r.json()}).then(function(j){CHARTS=j;show();}).catch(function(){slot.innerHTML='<p class="muted">Chart could not load.</p>';});}
  var det=document.getElementById('detail');
  det.style.display='block'; det.scrollTop=0;
  document.body.style.overflow='hidden';
}
function closeDetail(){
  detailSym=null; saveView();
  document.getElementById('detail').style.display='none';
  document.body.style.overflow='';
}
document.getElementById('dbtn').addEventListener('click',closeDetail);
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
function expireCheck(){
  var now=Date.now()/1000;
  var b=document.getElementById('actionBanner');
  if(b&&b.dataset.expiry&&now>parseFloat(b.dataset.expiry)){
    b.className='action wait'; b.removeAttribute('id');
    b.innerHTML='⏳ <b>Signal expired — do not chase.</b> The 10-minute window has passed.';
  }
  document.querySelectorAll('.card[data-expiry]').forEach(function(c){
    if(now>parseFloat(c.dataset.expiry)){
      c.style.animation='none';
      var bd=c.querySelector('.badge.buy');
      if(bd&&bd.textContent.indexOf('expired')<0)bd.textContent+=' · expired — do not chase';
      c.removeAttribute('data-expiry');
    }
  });
}
expireCheck();setInterval(expireCheck,1000);
function statusPoll(){
  fetch('status.json',{cache:'no-store'}).then(function(r){return r.json()})
  .then(function(j){
    if(j&&j.updated_epoch&&j.updated_epoch>UPDATED_EPOCH){saveView();location.reload();}
  }).catch(function(){});
}
setInterval(statusPoll,15000);
window.addEventListener('beforeunload',saveView);
try{
  var v=JSON.parse(sessionStorage.getItem('nt-view')||'null');
  if(v){
    if(v.tab)showTab(v.tab);
    if(v.detail&&CDATA[v.detail])openDetail(v.detail);
    else if(v.scroll)window.scrollTo(0,v.scroll);
  }
}catch(e){}
</script>
</body></html>
"""



def _brain_bar(r):
    # A BUY only fires when the brain passed at firing time. Legacy
    # pre-freeze BUYs have no stored score, so the recomputed brain_pct
    # can drift below 60 later in the day — never contradict the verdict.
    if r.get("verdict") == "BUY":
        return "passed the bar"
    return "passed the bar" if (r.get("brain_pct") or 0) >= 60 else "below the bar"


def _card(r):
    """B3 field order. No exact brain % anywhere (B1)."""
    sym, name = r["symbol"], r["name"]
    fixed = r.get("score_fixed_time") or r.get("candle_close_time") or "—"
    if r.get("verdict") == "BUY":
        status = r.get("signal_status_label", "Open")
        if r.get("expired") and r.get("signal_status") == "open":
            status += " · expired %s — do not chase" % r.get("expiry_time", "")
        elif r.get("signal_status") == "open":
            status += " · expires %s" % r.get("expiry_time", "")
        if r.get("too_late"):
            status += " · ⚠ too late, price ran past entry"
        body = (
            '<div class="badge buy">BUY — %s</div>'
            '<div class="sym">%s — %s</div>'
            '<p>Candle closed <b>%s</b> · alert sent <b>%s</b> · score fixed at %s<br>'
            'Current <b>Rs %s</b> · entry <b>Rs %s</b><br>'
            'Stop <b>Rs %s</b><br>'
            'Targets <b>Rs %s / %s</b> — sell half at Target 1, rest at '
            'Target 2, everything left by 3:15 PM<br>'
            'For Rs 1,000 risk: qty <b>%s</b> · position about <b>Rs %s</b><br>'
            'Estimated cost <b>Rs %s (%.3fR)</b><br>'
            'Brain: <b>%s</b></p>'
            % (status, sym, name, r.get("candle_close_time", "—"),
               r.get("run_time") or r.get("candle_close_time", "—"), fixed,
               r.get("price", "—"), r.get("entry", "—"), r.get("stop", "—"),
               r.get("target1", "—"), r.get("target2", "—"),
               r.get("qty", "—"),
               format(r["position_rs"], ",") if r.get("position_rs") else "—",
               r.get("cost_rs", "—"), r.get("cost_r") or 0, _brain_bar(r)))
        vattr = "BUY"
    elif r.get("state") == "breakout":
        body = (
            '<div class="sym">%s — %s</div>'
            '<div class="badge skip">SKIP</div>'
            '<p><b>Do nothing.</b> %s<br>'
            'Brain: <b>%s</b> · score fixed at %s</p>'
            % (sym, name, r.get("msg", "Breakout rejected"),
               _brain_bar(r), fixed))
        vattr = "SKIP"
    elif r.get("state") == "watching":
        dist = ""
        if r.get("price") is not None and r.get("or_high"):
            dist = " · %.2f%% below the range high" % (
                (r["or_high"] / r["price"] - 1) * 100)
        body = (
            '<div class="sym">%s — %s</div>'
            '<div class="badge watch">WATCHING</div>'
            '<p>Price <b>Rs %s</b> · range high <b>Rs %s</b>%s<br>'
            '<b>Do nothing yet.</b></p>'
            % (sym, name, r.get("price", "—"), r.get("or_high", "—"), dist))
        vattr = "WATCHING"
    else:
        body = ('<div class="sym">%s — %s</div>'
                '<div class="badge watch">WAITING</div><p>%s</p>'
                % (sym, name, r.get("msg", "")))
        vattr = "WAITING"
    glow = (' style="animation:pulse 1.8s infinite"'
            if r.get("verdict") == "BUY" and r.get("actionable") else "")
    exp_attr = (' data-expiry="%d"' % r["expiry_epoch"]
                if r.get("verdict") == "BUY" and r.get("expiry_epoch") else "")
    return ('<div class="card" data-sym="%s" data-verdict="%s"%s%s>%s'
            '<button type="button" class="fullbtn" data-open="%s">'
            'Chart &amp; details →</button></div>'
            % (sym, vattr, exp_attr, glow, body, sym))


def render(results, market_open, nifty=None, failures=0):
    ts = now_ist().strftime("%d %b %Y, %I:%M %p IST")
    prio = {"BUY": 0, "watching": 1, "waiting": 2}
    results = sorted(results, key=lambda r: prio.get(
        r.get("verdict") or r.get("state"), 3))
    buys = [r for r in results if r.get("verdict") == "BUY"]
    # ---- All Companies compact rows ----
    arows = ""
    for r in sorted(results, key=lambda r: r["symbol"]):
        v = r.get("verdict") or ("WATCHING" if r.get("state") == "watching"
                                 else "WAITING")
        cls = {"BUY": "buy", "SKIP": "skip"}.get(v, "watch")
        price = ("Rs %s" % r["price"]) if r.get("price") is not None else "—"
        arows += ('<div class="arow" data-open="%s"><span class="asym">%s</span>'
                  '<span class="aname">%s</span><span class="aprice">%s</span>'
                  '<span class="sbadge %s">%s</span></div>'
                  % (r["symbol"], r["symbol"], r["name"], price, cls, v))
    # ---- History: every journal day, every alert, net R, cumulative ----
    hist = history_data()
    rec = live_record(hist)
    if hist:
        running = {}
        total_net = 0.0
        total_trades = 0
        for date_s, buys_n, oc, trades in reversed(hist):
            day_net = sum(t["net_r"] for t in trades if t["net_r"] is not None)
            day_n = sum(1 for t in trades if t["net_r"] is not None)
            total_net += day_net
            total_trades += day_n
            running[date_s] = (day_net, day_n, total_net, total_trades)
        hrows = ('<div class="sched"><b>All days, net R after estimated '
                 'costs:</b> %+.2fR over %d graded trade%s. Exit graded on '
                 'the complete plan — half at Target 1, half at Target 2 / '
                 'stop / 3:15 PM. Where only journal closes survive it is '
                 'close-based (wicks missed) and labelled. Paper only.</div>'
                 % (total_net, total_trades, "" if total_trades == 1 else "s"))
        for date_s, buys_n, oc, trades in hist:
            try:
                dlabel = datetime.datetime.strptime(
                    date_s, "%Y-%m-%d").strftime("%a %d %b %Y")
            except Exception:
                dlabel = date_s
            day_net, day_n, run_net, run_n = running[date_s]
            if not trades:
                line = "no signals"
            elif day_n:
                line = ("net %+.2fR (%d trades) · cumulative %+.2fR (%d)"
                        % (day_net, day_n, run_net, run_n))
            else:
                line = "net R pending"
            tlines = "".join(
                "<br>%s: %s · gross %sR − cost %sR = <b>net %sR</b>%s"
                % (t["symbol"], t["outcome"] or "graded",
                   "%+.2f" % t["gross_r"] if t["gross_r"] is not None else "—",
                   "%.3f" % t["cost_r"] if t["cost_r"] is not None else "—",
                   "%+.2f" % t["net_r"] if t["net_r"] is not None else "—",
                   " (%s)" % t["approx"] if t.get("approx") else "")
                for t in trades)
            hrows += ('<div class="hrow"><b>%s</b><span>%d BUY alert%s</span>'
                      '<span>%s</span>'
                      '<span class="muted" style="flex-basis:100%%">%s</span></div>'
                      % (dlabel, buys_n, "" if buys_n == 1 else "s", line,
                         tlines.lstrip("<br>") if tlines else "no trades"))
        history_html = hrows
    else:
        history_html = ('<div class="sched">No journal days yet — history '
                        'starts with the first session.</div>')
    # ---- B2 record / exam / gate strip ----
    start_txt = rec["start"] or "—"
    t_txt = ("%+.2f" % rec["t"]) if rec["t"] is not None else "—"
    record_html = (
        '<div class="sched"><b>Live paper record</b> (from %s): %d graded '
        'trades · gross %+.2fR · <b>net %+.2fR</b> after estimated costs.<br>'
        '<b>Latest exam:</b> net −0.130R/trade, 113 trades, 23 Dec — '
        'below zero after costs.<br>'
        '<b>Real-money gate:</b> %d / 80 trades · t %s / 3 · net must be '
        'above 0. Gate not passed — paper only.</div>'
        % (start_txt, rec["trades"], rec["gross_r"], rec["net_r"],
           rec["trades"], t_txt))
    # ---- detail data (slim; charts load on open from charts.json) ----
    detail = {}
    charts = {}
    for r in results:
        detail[r["symbol"]] = {k: r.get(k) for k in (
            "name", "price", "chg_pct", "date", "state", "verdict",
            "body_pct", "entry", "stop", "target1", "target2", "or_high",
            "or_low", "day_open", "day_high", "day_low", "bars_seen", "msg",
            "candle_close_time", "run_time", "expiry_time", "expired",
            "signal_status_label", "too_late", "qty", "position_rs",
            "cost_rs", "cost_r")}
        detail[r["symbol"]]["brain_bar"] = (
            _brain_bar(r) if r.get("state") == "breakout" else None)
        if r.get("chart_points"):
            charts[r["symbol"]] = {
                "pts": r["chart_points"], "or_high": r.get("or_high"),
                "or_low": r.get("or_low"), "day_high": r.get("day_high"),
                "day_low": r.get("day_low")}
    cdata = json.dumps(detail, separators=(",", ":"))
    # ---- cards: Today = open paper trades; Signals = all breakouts ----
    open_buys = [r for r in buys
                 if r.get("signal_status") in ("open", "target1")]
    today_cards = "".join(_card(r) for r in open_buys)
    if not today_cards:
        today_cards = ('<div class="sched">No open paper trades right now. '
                       'All companies are in the All Companies tab.</div>')
    breakouts = [r for r in results if r.get("state") == "breakout"]
    signals_html = "".join(_card(r) for r in breakouts) or (
        '<div class="sched">No breakouts yet — signals appear here once a '
        'price crosses its opening range.</div>')
    # ---- action banner (B6 one line; expiry honoured) ----
    n = now_ist()
    mins = n.hour * 60 + n.minute
    data_dates = [r["date"] for r in results if r.get("date")]
    data_date = max(data_dates) if data_dates else None
    today_s = n.date().isoformat()
    holiday = bool(n.weekday() < 5 and mins >= OPEN_MIN
                   and data_date and data_date < today_s)
    effective_open = bool(market_open and data_date == today_s)
    fresh = [r for r in buys if r.get("actionable")] if effective_open else []

    def buy_lines(rows):
        return "".join(
            "<br>BUY <b>%s</b> · candle closed %s · alert %s · now Rs %s · "
            "entry Rs %s · stop Rs %s · targets Rs %s / %s · %s%s%s"
            % (r["symbol"], r.get("candle_close_time", "—"),
               r.get("run_time") or r.get("candle_close_time", "—"),
               r.get("price", "—"),
               r.get("entry", "—"), r.get("stop", "—"),
               r.get("target1", "—"), r.get("target2", "—"),
               r.get("signal_status_label", "Open"),
               " · expired — do not chase" if r.get("expired")
               and r.get("signal_status") == "open" else "",
               " · ⚠ too late" if r.get("too_late") else "")
            for r in rows)

    if fresh:
        _exp = min(r["expiry_epoch"] for r in fresh)
        action = ('<div class="action go" id="actionBanner" data-expiry="%d">'
                  '✅ ACTION NOW (paper signal):%s<br>'
                  '<b>Sell half at Target 1, keep the rest for Target 2. '
                  'Sell everything left by 3:15 PM — no overnight holding.</b></div>'
                  % (_exp, buy_lines(fresh)))
        rest = [r for r in buys if r not in fresh]
        if rest:
            action += ('<div class="action wait">Other signals today — '
                       'do not chase:%s</div>' % buy_lines(rest))
    elif effective_open and buys:
        action = ('<div class="action wait">⏳ <b>No fresh buy right now — '
                  'do not chase.</b> Signals today:%s</div>' % buy_lines(buys))
    elif effective_open:
        action = ('<div class="action wait">⏳ <b>No buy right now — do '
                  'nothing.</b> Verdicts refresh every 5 minutes on '
                  'completed candles.</div>')
    elif holiday:
        action = ('<div class="action wait">🌙 <b>Market closed today — '
                  'holiday / no session.</b> Showing the last session '
                  '(%s). Nothing to do.</div>' % data_date)
        if buys:
            action += ('<div class="action wait"><b>Signal closed</b> '
                       '(last session):%s</div>' % buy_lines(buys))
    elif n.weekday() < 5 and mins < OPEN_MIN + OR_BARS * 5 + 5:
        action = ('<div class="action wait">⏳ <b>Do nothing now.</b> '
                  'First verdicts come from <b>9:35 AM</b>, once the '
                  'opening range and the first completed candle after it '
                  'are in.</div>')
    else:
        d = n.date() + datetime.timedelta(days=1)
        while d.weekday() >= 5:
            d += datetime.timedelta(days=1)
        action = ('<div class="action wait">🌙 <b>Market closed — nothing '
                  'to do.</b> Next session: %s, 9:15 AM. First verdicts '
                  'from 9:35 AM.</div>' % d.strftime("%A %d %b"))
        if buys:
            action += ('<div class="action wait"><b>Signal closed</b> — '
                       'today\'s signals, for the record only:%s</div>'
                       % buy_lines(buys))
    stale_html = ""
    if effective_open:
        done_mins = [r.get("completed_bars", 0) * 5 + OPEN_MIN
                     for r in results]
        if done_mins and mins - max(done_mins) > 10:
            stale_html = ('<div class="action wait">⚠ <b>Data may be '
                          'stale</b> — last completed candle ended over '
                          '10 minutes ago. Do not act until it '
                          'refreshes.</div>')
    action = stale_html + '<div id="staleWarn"></div>' + action
    fail_txt = ""
    if failures:
        fail_txt = " · ⚠ %d of %d symbols failed to load" % (failures, len(results))
        if failures > 0.05 * len(results):
            fail_txt += " — data incomplete, do not trust signals"
    status = ('<span class="pill %s">● %s</span> %s · %d companies'
              % ("open" if effective_open else "closed",
                 "OPEN" if effective_open else "CLOSED",
                 "Live tracking" if effective_open else
                 ("Holiday / no session — last session %s" % data_date
                  if holiday else "Showing the last session"),
                 len(results)) + fail_txt)
    html = _PAGE
    html = (html.replace("__STATUS__", status).replace("__TS__", ts)
            .replace("__ACTION__", action)
            .replace("__RECORD__", record_html)
            .replace("__CARDS__", today_cards)
            .replace("__SIGNALS__", signals_html)
            .replace("__ALLROWS__", arows)
            .replace("__HISTORY__", history_html)
            .replace("__BRAINLABEL__", brain_label())
            .replace("__UPDATED_EPOCH__", str(int(now_ist().timestamp())))
            .replace("__CDATA__", cdata)
            .replace("__IPO__", _ipo_html()))
    os.makedirs(DOCS, exist_ok=True)
    with open(os.path.join(DOCS, "index.html"), "w") as fh:
        fh.write(html)
    with open(os.path.join(DOCS, "charts.json"), "w") as fh:
        json.dump(charts, fh, separators=(",", ":"))
    with open(os.path.join(DOCS, "status.json"), "w") as fh:
        # Additive fields only — existing keys/format unchanged.
        json.dump({"updated": ts, "market_open": market_open,
                   "effective_open": effective_open, "holiday": holiday,
                   "data_date": data_date, "paper_only": True,
                   "updated_epoch": int(now_ist().timestamp()),
                   "live_record": rec, "failed_symbols": failures,
                   "results": results}, fh, indent=1)


def main():
    n = now_ist()
    mins = n.hour * 60 + n.minute
    market_open = n.weekday() < 5 and OPEN_MIN <= mins < OPEN_MIN + SESSION_BARS * 5
    state = load_state()
    # Speed: the 400 Yahoo fetches (chart + today per symbol) dominate
    # the run (~60s+ sequential). Fetch in parallel with bounded
    # workers, then evaluate sequentially in the original order so
    # state/journal writes and verdicts are identical to before.
    fetch_index_today()  # warm the per-run cache before threads start
    from concurrent.futures import ThreadPoolExecutor
    fetched = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_fetch_symbol, s): s for s in VERIFIED}
        for fut, symbol in futures.items():
            try:
                fetched[symbol] = fut.result()
            except Exception as e:
                fetched[symbol] = e
    results = []
    for symbol in VERIFIED:
        try:
            pre = fetched[symbol]
            if isinstance(pre, Exception):
                raise pre
            results.append(evaluate(symbol, state, prefetched=pre))
        except Exception as e:
            results.append({"symbol": symbol, "name": NAMES.get(symbol, symbol),
                            "state": "error", "msg": str(e)})
    failures = sum(1 for r in results if r.get("state") == "error")
    if failures:
        print("WARNING: %d of %d symbols failed to load%s"
              % (failures, len(results),
                 " (>5%% — data incomplete)" if failures > 0.05 * len(results) else ""))
    newest = max((r.get("last_completed_time") for r in results
                  if r.get("last_completed_time")), default=None)
    print("newest completed candle:", newest, "run at",
          n.strftime("%H:%M:%S IST"))
    if n.weekday() < 5 and mins >= OPEN_MIN + SESSION_BARS * 5:
        grade(state)
    save_state(state)
    render(results, market_open, failures=failures)
    print("done:", [(r["symbol"], r.get("state"), r.get("verdict")) for r in results])


if __name__ == "__main__":
    sys.exit(main())
