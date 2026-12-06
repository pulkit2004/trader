#!/usr/bin/env python3
"""Cloud tracker — one-shot run inside GitHub Actions every 5 minutes.

Evaluates the full NIFTY 50 with the ML brain, writes a phone-friendly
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

# The brain model ships in 3 parts (upload size limits); rejoin if needed.
_HERE0 = os.path.dirname(os.path.abspath(__file__))
_joined = os.path.join(_HERE0, "brain_model.json")
if not os.path.exists(_joined):
    _parts = [os.path.join(_HERE0, "brain_model_p%d.json" % i) for i in (1, 2, 3)]
    if all(os.path.exists(p) for p in _parts):
        with open(_joined, "wb") as _out:
            for _p in _parts:
                with open(_p, "rb") as _fh:
                    _out.write(_fh.read())

from server import (http_get, fetch_chart, opening_range, candle_body_pct,
                    trade_features, IST, OPEN_MIN, SESSION_BARS, OR_BARS, NAMES)
import brain as brain_mod

HERE = os.path.dirname(os.path.abspath(__file__))
VERIFIED = ['ADANIENT', 'ADANIPORTS', 'APOLLOHOSP', 'ASIANPAINT', 'AXISBANK',
            'BAJAJ-AUTO', 'BAJFINANCE', 'BAJAJFINSV', 'BEL', 'BHARTIARTL',
            'CIPLA', 'COALINDIA', 'DRREDDY', 'EICHERMOT', 'ETERNAL', 'GRASIM',
            'HCLTECH', 'HDFCBANK', 'HDFCLIFE', 'HEROMOTOCO', 'HINDALCO',
            'HINDUNILVR', 'ICICIBANK', 'INDUSINDBK', 'INFY', 'ITC', 'JIOFIN',
            'JSWSTEEL', 'KOTAKBANK', 'LT', 'M&M', 'MARUTI', 'MAXHEALTH',
            'NESTLEIND', 'NTPC', 'ONGC', 'POWERGRID', 'RELIANCE', 'SBILIFE',
            'SBIN', 'SHRIRAMFIN', 'SUNPHARMA', 'TATACONSUM', 'TMPV', 'TCS',
            'TECHM', 'TITAN', 'TRENT', 'ULTRACEMCO', 'WIPRO']
BODY_MIN = 50.0
STATE_PATH = os.path.join(HERE, "state.json")
DOCS = os.path.join(HERE, "docs")
JOURNAL_DIR = os.path.join(HERE, "journal")


def now_ist():
    return datetime.datetime.now(IST)


def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as fh:
            return json.load(fh)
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
                "o": q["open"][i] or q["close"][i], "h": q["high"][i] or q["close"][i],
                "l": q["low"][i] or q["close"][i], "c": q["close"][i],
                "v": 0 if vols[i] is None else vols[i]}
    if not by_day:
        return None, []
    day = max(by_day)
    slots = by_day[day]
    return day, [slots[s] for s in sorted(slots)]


def day_chart(closes, or_high, or_low, w=330, h=120, pad=6):
    """Inline SVG of the day's 5-minute price path with opening-range lines."""
    if len(closes) < 2:
        return ""
    lo = min(min(closes), or_low)
    hi = max(max(closes), or_high)
    if hi <= lo:
        hi = lo + 1.0

    def X(i):
        return pad + i * (w - 2 * pad) / (len(closes) - 1)

    def Y(p):
        return h - pad - (p - lo) / (hi - lo) * (h - 2 * pad)

    pts = " ".join("%.1f,%.1f" % (X(i), Y(p)) for i, p in enumerate(closes))
    area = "%s %.1f,%.1f %.1f,%.1f" % (pts, X(len(closes) - 1), h - pad, X(0), h - pad)
    lines = ""
    for val, col, lab in ((or_high, "#0a7a33", "OR high"), (or_low, "#c0392b", "OR low")):
        y = Y(val)
        lines += ('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="%s" stroke-width="1" '
                  'stroke-dasharray="4 3"/><text x="%.1f" y="%.1f" font-size="8" fill="%s">%s %.0f</text>'
                  % (pad, w - pad, y, y, col, w - pad - 62,
                     (y - 2 if y > 12 else y + 9), col, lab, val))
    return ('<svg viewBox="0 0 %d %d" preserveAspectRatio="none">'
            '<polygon points="%s" fill="rgba(11,92,173,.10)"/>'
            '<polyline points="%s" fill="none" stroke="#0b5cad" stroke-width="1.6"/>%s'
            '<text x="%d" y="10" font-size="8" fill="#5a6b7a">High %.0f</text>'
            '<text x="%d" y="%d" font-size="8" fill="#5a6b7a">Low %.0f</text></svg>'
            % (w, h, area, pts, lines, pad, max(closes), pad, h - 3, min(closes)))


def evaluate(symbol, state):
    _, sessions = fetch_chart(symbol)
    dates = sorted(sessions)
    day, bars = fetch_today(symbol)
    out = {"symbol": symbol, "name": NAMES.get(symbol, symbol)}
    if day is None or len(bars) <= OR_BARS:
        out.update({"state": "waiting", "msg": "Not enough bars yet today"})
        return out
    hist = [d for d in dates if d < day]
    all_bars = [sessions[d] for d in hist] + [bars]
    idx = len(all_bars) - 1
    or_low, or_high = opening_range(bars)
    out.update({"date": day.isoformat(), "price": round(bars[-1]["c"], 2),
                "or_high": round(or_high, 2), "bars_seen": len(bars)})
    out["or_low"] = round(or_low, 2)
    out["day_open"] = round(bars[0]["o"], 2)
    out["day_high"] = round(max(b["h"] for b in bars), 2)
    out["day_low"] = round(min(b["l"] for b in bars), 2)
    out["chart"] = day_chart([b["c"] for b in bars], or_high, or_low)
    slot = entry = None
    for s in range(OR_BARS, len(bars)):
        if bars[s]["c"] > or_high:
            slot, entry = s, bars[s]["c"]
            break
    if entry is None:
        out.update({"state": "watching", "msg": "Inside opening range — no breakout yet"})
        return out
    body = candle_body_pct(bars[slot])
    feats = trade_features(bars, idx, all_bars, slot, entry)
    feats["nifty_align"] = 0.0
    feats["vix_prev"] = 13.0
    feats["dow"] = float(day.weekday())
    bd = brain_mod.brain_decision(feats)
    stop = or_low + (or_high - or_low) / 2.0
    risk = entry - stop
    out.update({"state": "breakout", "entry": round(entry, 2),
                "body_pct": round(body, 1), "brain_pct": round(bd["probability"] * 100),
                "stop": round(stop, 2), "target1": round(entry + risk, 2),
                "target2": round(entry + 2 * risk, 2)})
    key = "%s:%s" % (symbol, day.isoformat())
    live = (day == now_ist().date())
    if body >= BODY_MIN and bd["take"]:
        out["verdict"] = "BUY"
        if live and key not in state["fired"]:
            state["fired"][key] = {"symbol": symbol, "date": day.isoformat(),
                                    "entry": round(entry, 2), "entry_slot": slot,
                                    "stop": round(stop, 2),
                                    "target1": round(entry + risk, 2)}
            journal({"type": "BUY_SIGNAL", **state["fired"][key]})
    else:
        out["verdict"] = "SKIP"
        out["msg"] = "Breakout rejected — candle body %.0f%%, brain %d%% (needs 60%%)" % (
            body, out["brain_pct"])
        if live:
            journal({"type": "signal_check", **out})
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


def render(results, market_open):
    ts = now_ist().strftime("%d %b %Y, %I:%M %p IST")
    prio = {"BUY": 0, "watching": 1, "waiting": 2}
    results = sorted(results, key=lambda r: prio.get(
        r.get("verdict") or r.get("state"), 3))
    cards = ""
    for r in results:
        confbar = ""
        if r.get("state") == "breakout":
            confbar = ('<div class="confbar"><div class="conffill" style="width:%d%%;background:%s"></div></div>'
                       '<div class="muted">Brain confidence %d%% (needs 60%% to buy)</div>'
                       % (r["brain_pct"], "#0a7a33" if r.get("verdict") == "BUY" else "#b26a00",
                          r["brain_pct"]))
        if r.get("verdict") == "BUY":
            badge = '<div class="badge buy">BUY</div>'
            extra = ("<p>Buy near <b>Rs %s</b> · Stop <b>Rs %s</b> · Targets <b>Rs %s / %s</b><br>"
                     "Sell everything by 3:15 PM</p>"
                     % (r["entry"], r["stop"], r["target1"], r["target2"]))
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
        glow = ' style="animation:pulse 1.8s infinite"' if r.get("verdict") == "BUY" else ""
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
        cards += ('<div class="card"%s><div class="sym">%s — %s</div>'
                  '<div class="muted">Price Rs %s · %s</div>%s%s%s%s</div>'
                  % (glow, r["symbol"], r["name"], r.get("price", "—"),
                     r.get("date", ""), badge, confbar, extra, det))
    # ---- plain-language action banner: what to do, and when ----
    buys = [r for r in results if r.get("verdict") == "BUY"]
    n = now_ist()
    mins = n.hour * 60 + n.minute
    if buys:
        lines = "".join(
            "<br>BUY <b>%s</b> near Rs %s · Stop Rs %s · Targets Rs %s / %s"
            % (r["symbol"], r.get("entry", "—"), r.get("stop", "—"),
               r.get("target1", "—"), r.get("target2", "—")) for r in buys)
        action = ('<div class="action go">✅ ACTION NOW:%s<br>'
                  '<b>Sell everything by 3:15 PM — no overnight holding.</b></div>' % lines)
    elif market_open:
        action = ('<div class="action wait">⏳ <b>No buy right now — do nothing.</b> '
                  'Verdicts refresh every 5 minutes. A BUY appears only when a breakout '
                  'clears the brain\'s 60% bar.</div>')
    elif n.weekday() < 5 and mins < OPEN_MIN:
        action = ('<div class="action wait">⏳ <b>Do nothing now.</b> Market opens 9:15 AM today — '
                  'first verdicts come at 9:30 AM, after the opening range forms.</div>')
    else:
        d = n.date() + datetime.timedelta(days=1)
        while d.weekday() >= 5:
            d += datetime.timedelta(days=1)
        action = ('<div class="action wait">🌙 <b>Market closed — nothing to do.</b> '
                  'Next session: %s, 9:15 AM. Open this page at 9:30 AM for the first verdicts.</div>'
                  % d.strftime("%A %d %b"))
    schedule = ('<div class="sched"><b>Your day:</b> 9:15 market opens (nothing to do) · '
                '9:30 first verdicts · 9:30–3:00 act only on a green BUY card · '
                '3:15 sell everything · 3:30 day closes and gets graded</div>')
    status = ("🟢 Market OPEN — live tracking" if market_open else
              "Market closed — showing the last session") + " · %d companies tracked" % len(results)
    html = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="120">
<title>NSE Day Trader — Live</title>
<style>
*{box-sizing:border-box}
body{font-family:Segoe UI,Arial,sans-serif;background:linear-gradient(180deg,#dfe9f3 0,#eef1f4 260px);margin:0;padding:16px;color:#1a1a1a}
.wrap{max-width:560px;margin:0 auto}
h1{font-size:21px;margin:0 0 2px;color:#102a43}
.muted{color:#5a6b7a;font-size:13px}
#clock{font-size:25px;font-weight:800;background:linear-gradient(135deg,#102a43,#0b5cad);color:#fff;border-radius:12px;padding:12px 14px;text-align:center;margin:10px 0 14px;box-shadow:0 4px 14px rgba(16,42,67,.25);letter-spacing:.4px}
.card{background:#fff;border:1px solid #dde3e8;border-radius:14px;padding:14px;margin-bottom:12px;box-shadow:0 4px 14px rgba(16,42,67,.08);animation:fadeUp .45s ease both}
.sym{font-size:18px;font-weight:700;margin-bottom:2px}
.badge{border-radius:9px;padding:10px;font-weight:800;font-size:20px;text-align:center;margin:10px 0 8px;color:#fff}
.badge.buy{background:linear-gradient(180deg,#0d9440,#0a7a33)}
.badge.skip{background:linear-gradient(180deg,#cf8500,#b26a00)}
.badge.watch{background:#eef1f4;color:#40536a}
.confbar{height:12px;background:#e6ebef;border-radius:6px;overflow:hidden;margin:8px 0 4px}
.conffill{height:100%;border-radius:6px}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(10,122,51,.45)}70%{box-shadow:0 0 0 16px rgba(10,122,51,0)}100%{box-shadow:0 0 0 0 rgba(10,122,51,0)}}
@keyframes fadeUp{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
p{margin:6px 0;font-size:14px;line-height:1.5}
.action{border-radius:12px;padding:12px 14px;font-size:15px;line-height:1.55;margin-bottom:10px}
.action.go{background:linear-gradient(180deg,#0d9440,#0a7a33);color:#fff;font-size:16px}
.action.wait{background:#fff7e0;border:1px solid #ecd28a;color:#5c4a00}
.sched{background:#fff;border:1px solid #dde3e8;border-radius:12px;padding:10px 14px;font-size:13px;line-height:1.6;color:#40536a;margin-bottom:12px}
details{margin-top:8px}
summary{cursor:pointer;color:#0b5cad;font-weight:600;font-size:14px;padding:4px 0}
svg{width:100%;height:auto;background:#f7fafc;border:1px solid #e2e8f0;border-radius:8px;margin-top:6px}
.foot{color:#777;font-size:12px;margin-top:4px}
</style></head>
<body><div class="wrap">
<h1>NSE Day Trader — Live Tracker</h1>
<div class="muted">__STATUS__<br>Updated: __TS__ · page auto-refreshes every 2 minutes</div>
<div id="clock">--:--:--</div>
<script>
function tick(){try{document.getElementById('clock').textContent=
new Date().toLocaleString('en-IN',{timeZone:'Asia/Kolkata',weekday:'short',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:true})+' IST';}catch(e){}}
tick();setInterval(tick,1000);
</script>
__ACTION__
__SCHEDULE__
__CARDS__
<div class="foot">Paper analysis only — this page never places orders.
Brain v2: picks hit target 54.6% in honest walk-forward tests. Skipping is a valid result.</div>
</div></body></html>"""
    html = (html.replace("__STATUS__", status).replace("__TS__", ts)
            .replace("__ACTION__", action).replace("__SCHEDULE__", schedule)
            .replace("__CARDS__", cards))
    os.makedirs(DOCS, exist_ok=True)
    with open(os.path.join(DOCS, "index.html"), "w") as fh:
        fh.write(html)
    with open(os.path.join(DOCS, "status.json"), "w") as fh:
        json.dump({"updated": ts, "market_open": market_open, "results": results}, fh, indent=1)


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
    render(results, market_open)
    print("done:", [(r["symbol"], r.get("state"), r.get("verdict")) for r in results])


if __name__ == "__main__":
    sys.exit(main())
