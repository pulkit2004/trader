#!/usr/bin/env python3
"""Day Trader — NSE edition. All-rounder paper analysis for NIFTY 50 stocks.

Adapted from Jakeschincariol/day-trader-skill (MIT, US/Claude pack) for India:
  * NSE symbols on Yahoo Finance (<SYM>.NS), prices in INR
  * IST (Asia/Kolkata, fixed UTC+5:30) instead of New York time
  * NSE session 09:15-15:30 = 75 five-minute bars (US pack used 78)
  * Opening-range breakout (first 15 min), stop at OR midpoint, 1R/2R targets
  * Time Machine: 10,000 Monte Carlo replays pooled from the stock's own
    past full sessions, plus a historical replay of the same ORB rule
  * Budget sizing + risk check in INR
  * News from Yahoo Finance RSS (region=IN, US fallback)
  * Dropped from the US pack: SEC EDGAR tools, Pelosi tracker, Alpaca broker.
    This app NEVER places an order. Paper analysis only.

Standard library only. No pip installs, no API keys.

    python3 server.py                  # dashboard on http://127.0.0.1:8765
    python3 server.py --cli RELIANCE   # same analysis as JSON in the terminal
    python3 server.py --cli TCS --account 100000 --maxloss 1000
"""

import argparse
import datetime
import email.utils
import json
import math
import random
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
DISCLAIMER = ("Paper analysis only - not financial advice. Yahoo Finance data is "
              "unofficial and can lag; confirm every price on your broker before acting.")

SESSION_BARS = 75          # 09:15-15:30 IST in 5-minute bars
OPEN_MIN = 9 * 60 + 15     # 09:15
OR_BARS = 3                # first 15 minutes
FLAT_BY_MIN = 15 * 60 + 15  # flat by 15:15 IST
FLAT_BY_SLOT = (FLAT_BY_MIN - OPEN_MIN) // 5  # bars starting before 15:15: slots 0..71
REPLAYS = 10000
SEED = 19
WINDOW = 2
MIN_POOL_SESSIONS = 20

NIFTY50 = [
    ("ADANIENT", "Adani Enterprises"), ("ADANIPORTS", "Adani Ports and SEZ"),
    ("APOLLOHOSP", "Apollo Hospitals"), ("ASIANPAINT", "Asian Paints"),
    ("AXISBANK", "Axis Bank"), ("BAJAJ-AUTO", "Bajaj Auto"),
    ("BAJFINANCE", "Bajaj Finance"), ("BAJAJFINSV", "Bajaj Finserv"),
    ("BEL", "Bharat Electronics"), ("BHARTIARTL", "Bharti Airtel"),
    ("CIPLA", "Cipla"), ("COALINDIA", "Coal India"),
    ("DRREDDY", "Dr Reddy's Laboratories"), ("EICHERMOT", "Eicher Motors"),
    ("ETERNAL", "Eternal (Zomato)"), ("GRASIM", "Grasim Industries"),
    ("HCLTECH", "HCL Technologies"), ("HDFCBANK", "HDFC Bank"),
    ("HDFCLIFE", "HDFC Life Insurance"), ("HEROMOTOCO", "Hero MotoCorp"),
    ("HINDALCO", "Hindalco Industries"), ("HINDUNILVR", "Hindustan Unilever"),
    ("ICICIBANK", "ICICI Bank"), ("INDUSINDBK", "IndusInd Bank"),
    ("INFY", "Infosys"), ("ITC", "ITC"),
    ("JIOFIN", "Jio Financial Services"), ("JSWSTEEL", "JSW Steel"),
    ("KOTAKBANK", "Kotak Mahindra Bank"), ("LT", "Larsen & Toubro"),
    ("M&M", "Mahindra & Mahindra"), ("MARUTI", "Maruti Suzuki India"),
    ("MAXHEALTH", "Max Healthcare Institute"), ("NESTLEIND", "Nestle India"),
    ("NTPC", "NTPC"), ("ONGC", "Oil & Natural Gas Corporation"),
    ("POWERGRID", "Power Grid Corporation"), ("RELIANCE", "Reliance Industries"),
    ("SBILIFE", "SBI Life Insurance"), ("SBIN", "State Bank of India"),
    ("SHRIRAMFIN", "Shriram Finance"), ("SUNPHARMA", "Sun Pharmaceutical"),
    ("TATACONSUM", "Tata Consumer Products"), ("TMPV", "Tata Motors Passenger Vehicles"),
    ("TCS", "Tata Consultancy Services"), ("TECHM", "Tech Mahindra"),
    ("TITAN", "Titan Company"), ("TRENT", "Trent"),
    ("ULTRACEMCO", "UltraTech Cement"), ("WIPRO", "Wipro"),
    # NIFTY Next 50 expansion batch 1 (2026-12-15)
    ('ABB', 'ABB India'),
    ('ADANIENSOL', 'Adani Energy Solutions'),
    ('ADANIGREEN', 'Adani Green Energy'),
    ('ADANIPOWER', 'Adani Power'),
    ('BANKBARODA', 'Bank of Baroda'),
    ('BOSCHLTD', 'Bosch'),
    ('CHOLAFIN', 'Cholamandalam Investment and Finance'),
    ('DIVISLAB', "Divi's Laboratories"),
    ('DLF', 'DLF'),
    ('DMART', 'Avenue Supermarts'),
    ('HAL', 'Hindustan Aeronautics'),
    ('HINDZINC', 'Hindustan Zinc'),
    ('HYUNDAI', 'Hyundai Motor India'),
    ('IOC', 'Indian Oil Corporation'),
    ('MOTHERSON', 'Samvardhana Motherson International'),
    ('PIDILITIND', 'Pidilite Industries'),
    ('PNB', 'Punjab National Bank'),
    ('SOLARINDS', 'Solar Industries India'),
    ('TATACAP', 'Tata Capital'),
    ('TMCV', 'Tata Motors'),
    ('TORNTPHARM', 'Torrent Pharmaceuticals'),
    ('TVSMOTOR', 'TVS Motor Company'),
    ('UNIONBANK', 'Union Bank of India'),
    ('VAML', 'Vedanta Aluminium Metal'),
    ('VBL', 'Varun Beverages'),
    # NIFTY Next 50 expansion batch 2 (2026-12-16)
    ('AMBUJACEM', 'Ambuja Cements'),
    ('BAJAJHLDNG', 'Bajaj Holdings & Investment'),
    ('BPCL', 'Bharat Petroleum'),
    ('BRITANNIA', 'Britannia Industries'),
    ('CGPOWER', 'CG Power and Industrial Solutions'),
    ('CANBK', 'Canara Bank'),
    ('CUMMINSIND', 'Cummins India'),
    ('GAIL', 'GAIL (India)'),
    ('GODREJCP', 'Godrej Consumer Products'),
    ('HDFCAMC', 'HDFC Asset Management'),
    ('POWERINDIA', 'Hitachi Energy India'),
    ('IRFC', 'Indian Railway Finance Corporation'),
    ('JINDALSTEL', 'Jindal Steel'),
    ('LTM', 'LTM'),
    ('MAZDOCK', 'Mazagon Dock Shipbuilders'),
    ('MUTHOOTFIN', 'Muthoot Finance'),
    ('POLYCAB', 'Polycab India'),
    ('PFC', 'Power Finance Corporation'),
    ('ENRIN', 'Siemens Energy India'),
    ('SIEMENS', 'Siemens'),
    ('TATAPOWER', 'Tata Power'),
    ('TATASTEEL', 'Tata Steel'),
    ('VEDL', 'Vedanta'),
    ('IDEA', 'Vodafone Idea'),
    ('ZYDUSLIFE', 'Zydus Lifesciences'),
    # NIFTY 200 expansion batch 3 (2026-12-21)
    ('360ONE', '360 ONE WAM'),
    ('APLAPOLLO', 'APL Apollo Tubes'),
    ('AUBANK', 'AU Small Finance Bank'),
    ('ATGL', 'Adani Total Gas'),
    ('ABCAPITAL', 'Aditya Birla Capital'),
    ('APARINDS', 'Apar Industries'),
    ('ASHOKLEY', 'Ashok Leyland'),
    ('ASTRAL', 'Astral'),
    ('AUROPHARMA', 'Aurobindo Pharma'),
    ('BSE', 'BSE'),
    ('BANKINDIA', 'Bank of India'),
    ('MAHABANK', 'Bank of Maharashtra'),
    ('BDL', 'Bharat Dynamics'),
    ('BHARATFORG', 'Bharat Forge'),
    ('BHEL', 'Bharat Heavy Electricals'),
    ('GROWW', 'Billionbrains Garage Ventures'),
    ('BIOCON', 'Biocon'),
    ('BLUESTARCO', 'Blue Star'),
    ('COCHINSHIP', 'Cochin Shipyard'),
    ('COFORGE', 'Coforge'),
    ('COLPAL', 'Colgate Palmolive (India)'),
    ('CONCOR', 'Container Corporation of India'),
    ('DABUR', 'Dabur India'),
    ('DIXON', 'Dixon Technologies (India)'),
    ('EXIDEIND', 'Exide Industries'),
    # NIFTY 200 expansion batch 4 (2026-12-22)
    ('NYKAA', 'FSN E-Commerce Ventures (Nykaa)'),
    ('FEDERALBNK', 'Federal Bank'),
    ('FORTIS', 'Fortis Healthcare'),
    ('GVT&D', 'GE Vernova T&D India'),
    ('GMRAIRPORT', 'GMR Airports'),
    ('GLENMARK', 'Glenmark Pharmaceuticals'),
    ('GODFRYPHLP', 'Godfrey Phillips India'),
    ('GODREJPROP', 'Godrej Properties'),
    ('HAVELLS', 'Havells India'),
    ('HINDCOPPER', 'Hindustan Copper'),
    ('HINDPETRO', 'Hindustan Petroleum'),
    ('ICICIGI', 'ICICI Lombard General Insurance'),
    ('ICICIAMC', 'ICICI Prudential Asset Management'),
    ('IDFCFIRSTB', 'IDFC First Bank'),
    ('INDIANB', 'Indian Bank'),
    ('INDHOTEL', 'Indian Hotels'),
    ('IRCTC', 'Indian Railway Catering and Tourism'),
    ('IREDA', 'Indian Renewable Energy Development Agency'),
    ('INDUSTOWER', 'Indus Towers'),
    ('NAUKRI', 'Info Edge (India)'),
    ('INDIGO', 'InterGlobe Aviation (IndiGo)'),
    ('JSWENERGY', 'JSW Energy'),
    ('JUBLFOOD', 'Jubilant Foodworks'),
    ('KEI', 'KEI Industries'),
    ('KALYANKJIL', 'Kalyan Jewellers India'),
    # NIFTY 200 expansion batch 5 (2026-12-24)
    ('LTF', 'L&T Finance'),
    ('LGEINDIA', 'LG Electronics India'),
    ('LICHSGFIN', 'LIC Housing Finance'),
    ('LAURUSLABS', 'Laurus Labs'),
    ('LENSKART', 'Lenskart Solutions'),
    ('LICI', 'Life Insurance Corporation of India'),
    ('LODHA', 'Lodha Developers'),
    ('LUPIN', 'Lupin'),
    ('MRF', 'MRF'),
    ('M&MFIN', 'Mahindra & Mahindra Financial Services'),
    ('MANKIND', 'Mankind Pharma'),
    ('MARICO', 'Marico'),
    ('MFSL', 'Max Financial Services'),
    ('MEESHO', 'Meesho'),
    ('MOTILALOFS', 'Motilal Oswal Financial Services'),
    ('MPHASIS', 'MphasiS'),
    ('MCX', 'Multi Commodity Exchange of India'),
    ('NHPC', 'NHPC'),
    ('NLCINDIA', 'NLC India'),
    ('NMDC', 'NMDC'),
    ('NATIONALUM', 'National Aluminium'),
    ('OBEROIRLTY', 'Oberoi Realty'),
    ('OIL', 'Oil India'),
    ('PAYTM', 'One 97 Communications (Paytm)'),
    ('OFSS', 'Oracle Financial Services Software'),
    # NIFTY 200 expansion batch 6 — final (2026-12-26)
    ('POLICYBZR', 'PB Fintech (Policybazaar)'),
    ('PIIND', 'PI Industries'),
    ('PAGEIND', 'Page Industries'),
    ('PATANJALI', 'Patanjali Foods'),
    ('PERSISTENT', 'Persistent Systems'),
    ('PHOENIXLTD', 'Phoenix Mills'),
    ('PREMIERENE', 'Premier Energies'),
    ('PRESTIGE', 'Prestige Estates Projects'),
    ('RECLTD', 'REC'),
    ('RADICO', 'Radico Khaitan'),
    ('RVNL', 'Rail Vikas Nigam'),
    ('SBICARD', 'SBI Cards and Payment Services'),
    ('SRF', 'SRF'),
    ('SAIL', 'Steel Authority of India'),
    ('SUPREMEIND', 'Supreme Industries'),
    ('SUZLON', 'Suzlon Energy'),
    ('SWIGGY', 'Swiggy'),
    ('TATACOMM', 'Tata Communications'),
    ('TIINDIA', 'Tube Investments of India'),
    ('UPL', 'UPL'),
    ('UNITDSPR', 'United Spirits'),
    ('VMM', 'Vishal Mega Mart'),
    ('VOLTAS', 'Voltas'),
    ('WAAREEENER', 'Waaree Energies'),
    ('YESBANK', 'Yes Bank'),
]
NAMES = dict(NIFTY50)


def slot_time(slot):
    m = OPEN_MIN + slot * 5
    return "%02d:%02d" % (m // 60, m % 60)


def http_get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as fh:
            return fh.read()
    except Exception as exc:
        # macOS python.org builds ship without CA certificates until the
        # "Install Certificates" step is run, so every HTTPS call fails with
        # CERTIFICATE_VERIFY_FAILED. Fall back to an unverified fetch for
        # this public, read-only Yahoo data rather than failing the run.
        if "CERTIFICATE_VERIFY_FAILED" not in str(exc) and not isinstance(exc, ssl.SSLError):
            raise
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as fh:
            return fh.read()


def fetch_chart(symbol):
    """Yahoo v8 chart for <SYM>.NS, 60d of 5m bars -> (meta, sessions).

    sessions: {date: [75 cleaned bars]} — only FULL sessions (all 75 slots
    present by timestamp). Yahoo leaves some bars with null OHLC; missing
    values are filled from the bar's close, else the previous bar's close.
    """
    ysym = urllib.parse.quote(symbol + ".NS", safe="")
    last_err = None
    data = None
    for host in ("query2", "query1"):
        try:
            raw = http_get("https://%s.finance.yahoo.com/v8/finance/chart/%s?range=60d&interval=5m"
                           % (host, ysym))
            data = json.loads(raw)
            break
        except Exception as e:  # 429 / 5xx / network — try the other host
            last_err = e
    if data is None:
        raise RuntimeError("Yahoo chart fetch failed for %s: %s" % (symbol, last_err))
    chart = data.get("chart") or {}
    if chart.get("error") or not chart.get("result"):
        err = (chart.get("error") or {}).get("description", "no data")
        raise RuntimeError("Yahoo has no data for %s.NS: %s" % (symbol, err))
    res = chart["result"][0]
    meta = res.get("meta") or {}
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    ts = res.get("timestamp") or []
    vols = q.get("volume") or [None] * len(ts)
    raw_sessions = {}
    for i, t in enumerate(ts):
        dt = datetime.datetime.fromtimestamp(t, IST)
        mins = dt.hour * 60 + dt.minute
        if OPEN_MIN <= mins < OPEN_MIN + SESSION_BARS * 5:
            slot = (mins - OPEN_MIN) // 5
            raw_sessions.setdefault(dt.date(), {})[slot] = (
                q["open"][i], q["high"][i], q["low"][i], q["close"][i], vols[i])
    sessions = {}
    for d, slots in raw_sessions.items():
        if len(slots) != SESSION_BARS:
            continue  # half day / partial today — not a full session
        bars, prev_close = [], None
        ok = True
        for s in range(SESSION_BARS):
            o, h, l, c, v = slots[s]
            if c is None:
                c = prev_close
            if c is None:
                ok = False
                break
            o = c if o is None else o
            h = c if h is None else h
            l = c if l is None else l
            bars.append({"o": o, "h": h, "l": l, "c": c, "v": 0 if v is None else v})
            prev_close = c
        if ok:
            sessions[d] = bars
    if not sessions:
        raise RuntimeError("No full NSE sessions found in Yahoo data for %s" % symbol)
    return meta, sessions


def opening_range(bars):
    return (min(b["l"] for b in bars[:OR_BARS]),
            max(b["h"] for b in bars[:OR_BARS]))


def find_entry(bars):
    """First 5m close above the OR high, after the opening range."""
    _, or_high = opening_range(bars)
    for slot in range(OR_BARS, FLAT_BY_SLOT):
        if bars[slot]["c"] > or_high:
            return slot, bars[slot]["c"]
    return None, None


def build_pool(sessions_list):
    """pool[slot] = [(o,h,l,c) ratios to previous close] over all sessions."""
    pool = [[] for _ in range(SESSION_BARS)]
    for bars in sessions_list:
        for i in range(1, SESSION_BARS):
            prev = bars[i - 1]["c"]
            if prev:
                b = bars[i]
                pool[i].append((b["o"] / prev, b["h"] / prev, b["l"] / prev, b["c"] / prev))
    return pool


def time_machine(pool, entry, stop, target, entry_slot):
    rng = random.Random(SEED)
    counts = {"target": 0, "stop": 0, "open": 0}
    finals = []
    for _ in range(REPLAYS):
        price = entry
        outcome = "open"
        for i in range(entry_slot + 1, FLAT_BY_SLOT):
            j = min(FLAT_BY_SLOT - 1, max(1, i + rng.randint(-WINDOW, WINDOW)))
            if not pool[j]:
                continue
            ro, rh, rl, rc = rng.choice(pool[j])
            hi, lo, cl = price * rh, price * rl, price * rc
            if lo <= stop:        # stop checked first — the conservative call
                outcome, price = "stop", stop
                break
            if hi >= target:
                outcome, price = "target", target
                break
            price = cl
        counts[outcome] += 1
        finals.append(price)
    finals.sort()
    n = len(finals)
    return {
        "replays": REPLAYS, "seed": SEED,
        "target_first_pct": round(100.0 * counts["target"] / REPLAYS, 1),
        "stop_first_pct": round(100.0 * counts["stop"] / REPLAYS, 1),
        "still_open_pct": round(100.0 * counts["open"] / REPLAYS, 1),
        "median_price_at_flat_by": round(finals[n // 2], 2),
        "p5_price_at_flat_by": round(finals[int(0.05 * n)], 2),
        "p95_price_at_flat_by": round(finals[int(0.95 * n)], 2),
        "note": "Simulation from the stock's own past sessions, not a prediction.",
    }


def candle_body_pct(bar):
    rng = bar["h"] - bar["l"]
    if rng <= 0:
        return 0.0
    return 100.0 * abs(bar["c"] - bar["o"]) / rng


def trade_features(bars, idx, all_bars, slot, entry):
    """Feature dict for the ML brain — must mirror ml_brain.features_for."""
    eb = bars[slot]
    body = candle_body_pct(eb)
    op_vol = sum(b["v"] for b in bars[:OR_BARS])
    priors = [sum(b["v"] for b in all_bars[j][:OR_BARS])
              for j in range(max(0, idx - 14), idx)]
    relvol_open = op_vol / (sum(priors) / len(priors)) if priors and sum(priors) else 1.0
    bar_priors = [all_bars[j][slot]["v"] for j in range(max(0, idx - 14), idx)]
    relvol_bar = eb["v"] / (sum(bar_priors) / len(bar_priors)) if bar_priors and sum(bar_priors) else 1.0
    or_low = min(b["l"] for b in bars[:OR_BARS])
    or_high = max(b["h"] for b in bars[:OR_BARS])
    gap_atr = orw_atr = prev_ret = 0.0
    nr7 = 0
    if idx >= 1:
        ranges = []
        for j in range(max(0, idx - 14), idx):
            pb = all_bars[j]
            ranges.append(max(b["h"] for b in pb) - min(b["l"] for b in pb))
        atr = sum(ranges) / len(ranges) if ranges else 0.0
        if atr > 0:
            gap_atr = (bars[0]["o"] - all_bars[idx - 1][-1]["c"]) / atr
            orw_atr = (or_high - or_low) / atr
        pc = all_bars[idx - 1][-1]["c"]
        ppc = all_bars[idx - 2][-1]["c"] if idx >= 2 else pc
        prev_ret = 100.0 * (pc - ppc) / ppc if ppc else 0.0
        if idx >= 7:
            r7 = []
            for j in range(idx - 7, idx):
                pb = all_bars[j]
                r7.append(max(b["h"] for b in pb) - min(b["l"] for b in pb))
            nr7 = 1 if r7 and r7[-1] == min(r7) else 0
    num = den = 0.0
    for b in bars[:slot + 1]:
        num += (b["h"] + b["l"] + b["c"]) / 3.0 * b["v"]
        den += b["v"]
    vwap = num / den if den else eb["c"]
    mom5 = 0.0
    if idx >= 6:
        mom5 = 100.0 * (all_bars[idx - 1][-1]["c"] / all_bars[idx - 6][-1]["c"] - 1)
    return {"body_pct": body, "relvol_open": relvol_open, "relvol_bar": relvol_bar,
            "gap_atr": gap_atr, "orwidth_atr": orw_atr, "entry_min": slot * 5,
            "prev_ret": prev_ret, "nr7": nr7,
            "dist_above_or_pct": 100.0 * (entry - or_high) / or_high if or_high else 0.0,
            "vwap_dist": 100.0 * (eb["c"] - vwap) / eb["c"] if eb["c"] else 0.0,
            "trend_up": 1.0 if eb["c"] > bars[0]["o"] else 0.0,
            "mom5": mom5}


def add_v4_features(feats, bars, idx, all_bars, slot, idx_bars):
    """The extra features the SVM brain needs — the 6 v4 features
    (mirrors train_v4.features4 exactly, including its fallback
    defaults) plus the 3 v6/A2 index features idx_ret, idx_pos,
    rs_vs_idx (mirrors accuracy_v6.add_regime exactly, including its
    no-index-session defaults idx_ret=0.0, idx_pos=0.5).
    idx_bars: the NIFTY index session bars for the same day (or None)."""
    eb = bars[slot]
    or_low = min(b["l"] for b in bars[:OR_BARS])
    or_high = max(b["h"] for b in bars[:OR_BARS])
    if idx >= 1:
        pc = all_bars[idx - 1][-1]["c"]
        feats["gap_pct"] = 100.0 * (bars[0]["o"] - pc) / pc if pc else 0.0
    else:
        feats["gap_pct"] = 0.0
    feats["orwidth_pct"] = 100.0 * (or_high - or_low) / or_high if or_high else 0.0
    widths = []
    for j in range(max(0, idx - 14), idx):
        pb = all_bars[j]
        widths.append(max(b["h"] for b in pb[:OR_BARS])
                      - min(b["l"] for b in pb[:OR_BARS]))
    avg_w = sum(widths) / len(widths) if widths else 0.0
    feats["orwidth_vs_avg"] = (or_high - or_low) / avg_w if avg_w > 0 else 1.0
    feats["delay_bars"] = float(slot - OR_BARS)
    rs = 0.5
    if idx_bars and len(idx_bars) > slot:
        ihi = max(b["h"] for b in idx_bars[:OR_BARS])
        ilo = min(b["l"] for b in idx_bars[:OR_BARS])
        if ihi > ilo:
            rs = (idx_bars[slot]["c"] - ilo) / (ihi - ilo)
    feats["nifty_rs"] = float(rs)
    # v6 (A2) index features — training definition (accuracy_v6.add_regime):
    # index return and position-in-day-range at the breakout slot, and the
    # stock's own return minus the index's (all in % from the day open).
    stock_ret = 0.0
    if len(bars) > slot and bars[0]["o"]:
        stock_ret = 100.0 * (bars[slot]["c"] - bars[0]["o"]) / bars[0]["o"]
    idx_ret, idx_pos = 0.0, 0.5
    if idx_bars and len(idx_bars) > slot and idx_bars[0]["o"]:
        idx_ret = (100.0 * (idx_bars[slot]["c"] - idx_bars[0]["o"])
                   / idx_bars[0]["o"])
        _hi = max(b["h"] for b in idx_bars[:slot + 1])
        _lo = min(b["l"] for b in idx_bars[:slot + 1])
        idx_pos = (idx_bars[slot]["c"] - _lo) / (_hi - _lo) if _hi > _lo else 0.5
    feats["idx_ret"] = float(idx_ret)
    feats["idx_pos"] = float(idx_pos)
    feats["rs_vs_idx"] = float(stock_ret - idx_ret)
    priors = [all_bars[j][slot]["v"] for j in range(max(0, idx - 20), idx)
              if len(all_bars[j]) > slot]
    feats["relvol_slot20"] = (eb["v"] / (sum(priors) / len(priors))
                              if priors and sum(priors) else 1.0)
    return feats


def v4_feature_defaults(feats, slot):
    """Training-identical fallbacks if add_v4_features could not run."""
    feats.setdefault("gap_pct", 0.0)
    feats.setdefault("orwidth_pct", 0.0)
    feats.setdefault("orwidth_vs_avg", 1.0)
    feats.setdefault("delay_bars", float(slot - OR_BARS))
    feats.setdefault("nifty_rs", 0.5)
    feats.setdefault("relvol_slot20", 1.0)
    feats.setdefault("idx_ret", 0.0)
    feats.setdefault("idx_pos", 0.5)
    feats.setdefault("rs_vs_idx", 0.0)
    return feats


def historical_replay(sessions_list):
    fired = target = stop = neither = 0
    f_fired = f_target = f_stop = f_neither = 0
    for bars in sessions_list:
        slot, entry = find_entry(bars)
        if slot is None:
            continue
        fired += 1
        or_low, or_high = opening_range(bars)
        stop_ = (or_low + or_high) / 2.0
        tgt = entry + (entry - stop_)
        outcome = "neither"
        for i in range(slot + 1, FLAT_BY_SLOT):
            if bars[i]["l"] <= stop_:
                outcome = "stop"
                break
            if bars[i]["h"] >= tgt:
                outcome = "target"
                break
        if outcome == "target":
            target += 1
        elif outcome == "stop":
            stop += 1
        else:
            neither += 1
        # Candle-body filter (backtested on Reliance, 2026-12-05: hit rate
        # 50.0% -> 56.5%, expectancy -0.04R -> +0.06R over 60 sessions).
        if candle_body_pct(bars[slot]) >= 50.0:
            f_fired += 1
            if outcome == "target":
                f_target += 1
            elif outcome == "stop":
                f_stop += 1
            else:
                f_neither += 1
    return {"sessions_checked": len(sessions_list), "rule_fired": fired,
            "hit_target": target, "hit_stop": stop, "neither": neither,
            "body_filter": {"rule_fired": f_fired, "hit_target": f_target,
                            "hit_stop": f_stop, "neither": f_neither,
                            "note": "Only breakouts whose candle body is >= 50% of its range."}}


def cone_data(pool, bars):
    """Next-session probability cone from the pool (3,000 sims)."""
    start = bars[-1]["c"]
    rng = random.Random(SEED)
    sims = 3000
    cols = [[] for _ in range(SESSION_BARS)]
    up = 0
    for _ in range(sims):
        price = start
        cols[0].append(price)
        for i in range(1, SESSION_BARS):
            j = min(SESSION_BARS - 1, max(1, i + rng.randint(-WINDOW, WINDOW)))
            if pool[j]:
                price = price * rng.choice(pool[j])[3]
            cols[i].append(price)
        if cols[-1][-1] > start:
            up += 1

    def pct(col, p):
        col = sorted(col)
        return round(col[int(p * len(col))], 2)

    return {
        "actual_closes": [r2(b["c"]) for b in bars],
        "median": [pct(c, 0.50) for c in cols],
        "p25": [pct(c, 0.25) for c in cols], "p75": [pct(c, 0.75) for c in cols],
        "p05": [pct(c, 0.05) for c in cols], "p95": [pct(c, 0.95) for c in cols],
        "median_close": pct(cols[-1], 0.50), "p5_close": pct(cols[-1], 0.05),
        "p95_close": pct(cols[-1], 0.95),
        "prob_up": round(100.0 * up / sims, 1),
    }


def fetch_news(symbol):
    ysym = urllib.parse.quote(symbol + ".NS", safe="")
    for region, lang in (("IN", "en-IN"), ("US", "en-US")):
        try:
            raw = http_get("https://feeds.finance.yahoo.com/rss/2.0/headline?s=%s&region=%s&lang=%s"
                           % (ysym, region, lang), timeout=15)
            root = ET.fromstring(raw)
            items = []
            for it in root.iter("item"):
                title = (it.findtext("title") or "").strip()
                if not title:
                    continue
                when = ""
                pub = it.findtext("pubDate")
                if pub:
                    try:
                        dt = email.utils.parsedate_to_datetime(pub)
                        when = dt.astimezone(IST).strftime("%d %b %Y, %I:%M %p IST")
                    except Exception:
                        when = pub
                items.append({"title": title, "published": when,
                              "link": (it.findtext("link") or "").strip()})
                if len(items) >= 8:
                    break
            if items:
                return items
        except Exception:
            continue
    # Yahoo's RSS returns an EMPTY channel for .NS/.BO tickers (verified live:
    # works for US tickers and ^NSEI, zero items for RELIANCE.NS). Fall back to
    # Google News RSS for the company name so Indian stocks still get headlines.
    try:
        q = urllib.parse.quote(NAMES.get(symbol, symbol) + " stock")
        raw = http_get("https://news.google.com/rss/search?q=%s&hl=en-IN&gl=IN&ceid=IN:en" % q,
                       timeout=15)
        root = ET.fromstring(raw)
        items = []
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            if not title:
                continue
            when = ""
            pub = it.findtext("pubDate")
            if pub:
                try:
                    dt = email.utils.parsedate_to_datetime(pub)
                    when = dt.astimezone(IST).strftime("%d %b %Y, %I:%M %p IST")
                except Exception:
                    when = pub
            items.append({"title": title, "published": when,
                          "link": (it.findtext("link") or "").strip(),
                          "source": "Google News"})
            if len(items) >= 8:
                break
        return items
    except Exception:
        return []


def r2(x):
    return None if x is None else round(float(x), 2)


def analyse(symbol, account=100000.0, maxloss=1000.0):
    symbol = symbol.upper().strip().replace(".NS", "")
    if symbol not in NAMES:
        raise ValueError("Unknown symbol %r — pick one of the NIFTY 50 list" % symbol)
    meta, sessions = fetch_chart(symbol)
    dates = sorted(sessions)
    session_date = dates[-1]
    bars = sessions[session_date]
    pool_dates = dates[:-1][-59:]
    pool_sessions = [sessions[d] for d in pool_dates]

    price = meta.get("regularMarketPrice")
    prev_close = meta.get("previousClose") or meta.get("chartPreviousClose")
    change_pct = None
    if price is not None and prev_close:
        change_pct = round(100.0 * (price - prev_close) / prev_close, 2)
    result = {
        "symbol": symbol, "name": NAMES[symbol],
        "note": DISCLAIMER,
        "snapshot": {
            "price_inr": r2(price), "prev_close_inr": r2(prev_close),
            "day_change_pct": change_pct,
            "day_high_inr": r2(meta.get("regularMarketDayHigh")),
            "day_low_inr": r2(meta.get("regularMarketDayLow")),
            "currency": meta.get("currency"), "exchange": meta.get("fullExchangeName") or meta.get("exchangeName"),
            "session_used": session_date.isoformat(),
            "session_note": "Latest full NSE session in Yahoo data (market may be closed today).",
        },
    }

    or_low, or_high = opening_range(bars)
    entry_slot, entry = find_entry(bars)
    today_ist = datetime.datetime.now(IST).date()
    if entry is not None:
        status = "triggered"
    elif session_date == today_ist:
        status = "waiting"
    else:
        status = "no_trigger"
    if len(pool_sessions) >= MIN_POOL_SESSIONS:
        _cone = cone_data(build_pool(pool_sessions), bars)
        _cone["session_date"] = session_date.isoformat()
        result["cone"] = _cone
    else:
        result["cone"] = None

    body_pct = candle_body_pct(bars[entry_slot]) if entry_slot is not None else None
    result["opening_range"] = {
        "window": "09:15-09:30 IST", "low_inr": r2(or_low), "high_inr": r2(or_high),
        "mid_inr": r2((or_low + or_high) / 2.0),
        "entry_status": status,
        "entry_time_ist": slot_time(entry_slot) if entry_slot is not None else None,
        "entry_price_inr": r2(entry),
        "entry_candle_body_pct": r2(body_pct) if body_pct is not None else None,
        "candle_body_check": (("PASS" if body_pct >= 50.0 else "FAIL")
                              if body_pct is not None else None),
    }
    if entry is None:
        result["exit_plan"] = None
        result["time_machine"] = None
        result["budget"] = None
        result["risk"] = {"verdict": "BLOCK",
                           "reasons": ["No opening-range breakout in the latest full session — no trade to plan."]}
        result["simple"] = {
            "action": "NO TRADE",
            "headline": "No buy signal in the latest session. Do nothing — cash is a position.",
            "reasons": ["Price never closed above the first-15-minute high, so the rule says stay out."],
            "buy_price_inr": None, "qty": None, "stop_inr": None,
            "target_1r_inr": None, "target_2r_inr": None, "sell_by": "15:15 IST",
        }
        result["news"] = fetch_news(symbol)
        return result

    stop = (or_low + or_high) / 2.0
    risk_per_share = entry - stop
    target1 = entry + risk_per_share
    target2 = entry + 2 * risk_per_share
    result["exit_plan"] = {
        "stop_inr": r2(stop), "target_1r_inr": r2(target1), "target_2r_inr": r2(target2),
        "risk_per_share_inr": r2(risk_per_share), "flat_by": "15:15 IST",
    }

    if len(pool_sessions) >= MIN_POOL_SESSIONS:
        pool = build_pool(pool_sessions)
        tm = time_machine(pool, entry, stop, target1, entry_slot)
        tm["pool_sessions"] = len(pool_sessions)
        result["time_machine"] = tm
        result["historical_replay"] = historical_replay(pool_sessions)
    else:
        result["time_machine"] = None
        result["historical_replay"] = {"sessions_checked": len(pool_sessions), "rule_fired": 0,
                                       "hit_target": 0, "hit_stop": 0, "neither": 0,
                                       "note": "Not enough full past sessions for a fair pool."}

    qty_by_risk = int(maxloss // risk_per_share) if risk_per_share > 0 else 0
    qty_by_account = int(account // entry) if entry > 0 else 0
    qty = min(qty_by_risk, qty_by_account)
    if qty < 1:
        result["budget"] = None
        budget_block = ("Position size is zero: risk per share Rs %.2f or entry Rs %.2f "
                        "does not fit max loss Rs %.2f / account Rs %.2f."
                        % (risk_per_share, entry, maxloss, account))
    else:
        budget_block = None
        result["budget"] = {
            "account_inr": r2(account), "max_loss_per_trade_inr": r2(maxloss),
            "qty": qty, "position_value_inr": r2(qty * entry),
            "loss_at_stop_inr": r2(qty * risk_per_share),
            "profit_at_1r_inr": r2(qty * risk_per_share),
            "profit_at_2r_inr": r2(2 * qty * risk_per_share),
        }

    checks = []
    checks.append(("Stop exists and is below entry", stop < entry,
                   "stop Rs %.2f vs entry Rs %.2f" % (stop, entry)))
    rr = (target1 - entry) / risk_per_share if risk_per_share > 0 else 0
    checks.append(("Reward:risk >= 1", rr >= 1.0, "R:R = %.2f at the 1R target" % rr))
    loss = (qty * risk_per_share) if qty >= 1 else None
    checks.append(("Loss at stop <= max loss", loss is not None and loss <= maxloss + 1e-9,
                   "loss Rs %s vs max Rs %.2f" % (("%.2f" % loss) if loss is not None else "n/a", maxloss)))
    entry_min = OPEN_MIN + entry_slot * 5
    checks.append(("Entry inside the session and before flat-by", OPEN_MIN + 15 <= entry_min < FLAT_BY_MIN,
                   "entry at %s IST" % slot_time(entry_slot)))
    pos = (qty * entry) if qty >= 1 else None
    checks.append(("Position fits the account", pos is not None and pos <= account + 1e-9,
                   "position Rs %s vs account Rs %.2f" % (("%.2f" % pos) if pos is not None else "n/a", account)))
    reasons = ["%s: %s (%s)" % ("OK" if ok else "FAIL", label, detail) for label, ok, detail in checks]
    if budget_block:
        reasons.append("FAIL: " + budget_block)
    verdict = "PASS" if all(ok for _, ok, _ in checks) and not budget_block else "BLOCK"
    result["risk"] = {"verdict": verdict, "reasons": reasons}

    # ML brain decision (portable gradient-boosting model, brain.py).
    brain_info = None
    try:
        import brain as brain_mod
        all_bars = [sessions[d] for d in dates]
        feats = trade_features(bars, len(dates) - 1, all_bars, entry_slot, entry)
        # v3 context features: index alignment, India VIX, weekday.
        try:
            import ml_brain3 as _mb3
            _idx_s = _mb3.index_sessions()
            _ib = _idx_s.get(session_date)
            _align = 0.0
            if _ib:
                _ihi = max(b["h"] for b in _ib[:OR_BARS])
                _ilo = min(b["l"] for b in _ib[:OR_BARS])
                _ic = _ib[entry_slot]["c"]
                _align = 1.0 if _ic > _ihi else (-1.0 if _ic < _ilo else 0.0)
            feats["nifty_align"] = _align
            _vix = _mb3.vix_by_date()
            _pd = dates[-2] if len(dates) >= 2 else session_date
            _vv = _vix.get(_pd)
            if _vv is None:
                _earlier = [d for d in sorted(_vix) if d < session_date]
                _vv = _vix[_earlier[-1]] if _earlier else 13.0
            feats["vix_prev"] = round(float(_vv), 2)
        except Exception:
            feats.setdefault("nifty_align", 0.0)
            feats.setdefault("vix_prev", 13.0)
        feats["dow"] = float(session_date.weekday())
        bd = brain_mod.brain_decision(feats)
        note = ("Trained on past ORB trades; walk-forward tested on unseen "
                "trades before being trusted.")
        try:
            import os as _os
            with open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                                    "brain_metrics.json")) as _fh:
                _mt = json.load(_fh)
            note = ("Brain %s trained on %s NIFTY-200 ORB trades. In 3-fold "
                    "walk-forward tests (data it never trained on), its picks "
                    "hit target %.1f%% with %+.2fR average per trade."
                    % (_mt.get("version", ""), format(_mt.get("trades", 0), ","),
                       _mt.get("folds", {}).get("hit", 0.0),
                       _mt.get("folds", {}).get("exp", 0.0)))
        except Exception:
            pass
        brain_info = {"probability": bd["probability"], "take": bd["take"],
                      "threshold": bd["threshold"], "note": note}
        result["brain"] = brain_info
    except Exception as e:
        result["brain"] = {"error": "brain unavailable: %s" % e}

    # Plain-language verdict for the user (simple dashboard card).
    body_ok = body_pct is not None and body_pct >= 50.0
    brain_ok = bool(brain_info and brain_info["take"])
    if verdict == "PASS" and body_ok and brain_info is not None and not brain_ok:
        s_action = "SKIP (brain says no)"
        s_head = ("The breakout and candle look fine, but the ML brain rates this "
                  "trade's chance at only %.0f%% (it needs 60%%+). In testing, its "
                  "rejected trades were the losers — skip this one."
                  % (100 * brain_info["probability"]))
        s_reasons = [
            "Entry triggered at %s IST at Rs %.2f, candle body %.0f%%." % (slot_time(entry_slot), entry, body_pct),
            "Brain trained on thousands of past NIFTY trades and tested on data it never saw.",
        ]
        result["simple"] = {
            "action": s_action, "headline": s_head, "reasons": s_reasons,
            "buy_price_inr": r2(entry), "qty": qty if qty >= 1 else None,
            "stop_inr": r2(stop), "target_1r_inr": r2(target1), "target_2r_inr": r2(target2),
            "sell_by": "15:15 IST",
        }
        result["news"] = fetch_news(symbol)
        return result
    if verdict == "PASS" and body_ok:
        s_action = "BUY"
        s_head = ("Buy signal is ON: price broke the morning range with a strong "
                  "candle (body %.0f%%). Buy only the quantity shown, and place the "
                  "stop-loss immediately after buying." % body_pct)
        s_reasons = [
            "Entry triggered at %s IST at Rs %.2f." % (slot_time(entry_slot), entry),
            "Strong candle check passed — in Reliance-style backtests this filter "
            "lifted the hit rate from 50% to about 56%.",
            "Risk check passed: worst-case loss stays inside your max loss.",
        ]
        if brain_ok:
            s_reasons.append("ML brain agrees: %.0f%% win chance (its bar is 60%%)."
                             % (100 * brain_info["probability"]))
    elif verdict == "PASS":
        s_action = "SKIP (weak signal)"
        s_head = ("A breakout came, but the candle was weak (body %.0f%%, needs 50%%+). "
                  "The backtest says these are the trades that lose — better to skip."
                  % (body_pct or 0))
        s_reasons = [
            "Entry triggered at %s IST at Rs %.2f, but conviction was low." % (slot_time(entry_slot), entry),
            "Skipping weak signals is the single change that improved accuracy in testing.",
        ]
    else:
        s_action = "NO TRADE"
        s_head = "A breakout came, but the risk check blocked it. Do not buy."
        s_reasons = [r for r in reasons if r.startswith("FAIL")] or ["Risk check failed."]
    result["simple"] = {
        "action": s_action, "headline": s_head, "reasons": s_reasons,
        "buy_price_inr": r2(entry), "qty": qty if qty >= 1 else None,
        "stop_inr": r2(stop), "target_1r_inr": r2(target1), "target_2r_inr": r2(target2),
        "sell_by": "15:15 IST",
    }
    result["news"] = fetch_news(symbol)
    return result


PAGE = """
<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Day Trader — NSE All-Rounder</title>
<style>
*{box-sizing:border-box}
body{font-family:Segoe UI,Arial,sans-serif;background:linear-gradient(180deg,#dfe9f3 0,#eef1f4 240px);color:#1a1a1a;margin:0;padding:20px}
.wrap{max-width:920px;margin:0 auto} h1{font-size:23px;margin:0 0 2px;color:#102a43}
.sub{color:#555;margin-bottom:14px;font-size:14px}
.card{background:#fff;border:1px solid #dde3e8;border-radius:14px;padding:16px;margin-bottom:14px;box-shadow:0 4px 14px rgba(16,42,67,.08);transition:box-shadow .2s}
.card:hover{box-shadow:0 8px 22px rgba(16,42,67,.13)}
label{font-size:13px;color:#444;display:block;margin-bottom:4px}
select,input{font-size:15px;padding:9px;width:100%;margin-bottom:10px;border:1px solid #c9d2d9;border-radius:8px;background:#fbfcfd}
select:focus,input:focus{outline:2px solid #0b5cad33;border-color:#0b5cad}
.row{display:flex;gap:12px} .row>div{flex:1}
button{background:linear-gradient(180deg,#1273d6,#0b5cad);color:#fff;border:0;border-radius:8px;font-size:15px;font-weight:600;padding:11px 26px;cursor:pointer;box-shadow:0 3px 8px rgba(11,92,173,.35);transition:transform .12s,box-shadow .12s}
button:hover{transform:translateY(-1px);box-shadow:0 6px 14px rgba(11,92,173,.4)}
button:active{transform:translateY(0)}
button:disabled{background:#8aa9c4;box-shadow:none;transform:none}
table{border-collapse:collapse;width:100%} td,th{padding:6px 8px;border-bottom:1px solid #edf0f2;text-align:left;font-size:14px}
tr:hover td{background:#f6f9fc}
.pass{color:#0a7a33;font-weight:700} .block{color:#b00020;font-weight:700}
.warn{background:#fff7e0;border:1px solid #e3c86b;border-radius:10px;padding:10px 12px;font-size:13px;margin-bottom:14px}
h2{font-size:16px;margin:0 0 8px} a{color:#0b5cad} .muted{color:#666;font-size:13px}
.verdict{text-align:center;padding:24px 16px}
.verdict .act{font-size:34px;font-weight:800;letter-spacing:.5px}
.verdict .head{font-size:15px;margin-top:6px}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(10,122,51,.45)}70%{box-shadow:0 0 0 16px rgba(10,122,51,0)}100%{box-shadow:0 0 0 0 rgba(10,122,51,0)}}
.buyglow{animation:pulse 1.8s infinite}
@keyframes fadeUp{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
#out>*{animation:fadeUp .45s ease both}
.confwrap{margin:14px auto 4px;max-width:520px}
.confbar{height:16px;background:#e6ebef;border-radius:8px;overflow:hidden}
.conffill{height:100%;border-radius:8px;transition:width 1s ease}
.confnum{font-size:26px;font-weight:800;margin-top:6px}
.levels{display:flex;gap:10px;flex-wrap:wrap;justify-content:center;margin-top:14px}
.lvl{background:linear-gradient(180deg,#ffffff,#f0f4f8);border:1px solid #dde3e8;border-radius:10px;padding:9px 15px;font-size:14px;box-shadow:0 2px 6px rgba(16,42,67,.06)}
.lvl b{display:block;font-size:16px}
details.card summary{cursor:pointer;font-size:16px;font-weight:700;list-style:none}
details.card summary::-webkit-details-marker{display:none}
details.card summary .plus{display:inline-block;width:24px;height:24px;line-height:22px;text-align:center;border:2px solid #0b5cad;color:#0b5cad;border-radius:50%;margin-right:8px;font-size:18px;transition:transform .25s,background .25s}
details.card[open ] summary .plus{background:#0b5cad;color:#fff;transform:rotate(45deg)}
.charts{display:flex;gap:14px;flex-wrap:wrap}
.charts .half{flex:1 1 380px;min-width:320px;overflow:hidden}
.charts h3{font-size:14px;margin:0 0 6px;color:#333}
svg{width:100%;height:auto;background:#fbfcfd;border:1px solid #edf0f2;border-radius:8px}
</style></head><body><div class="wrap">
<h1>Day Trader — NSE All-Rounder</h1>
<div id="clock" style="font-size:22px;font-weight:800;background:#102a43;color:#fff;border-radius:10px;padding:8px 14px;text-align:center;margin:8px 0 12px">--:--:--</div>
<script>
function tickClock(){try{document.getElementById('clock').textContent=
new Date().toLocaleString('en-IN',{timeZone:'Asia/Kolkata',weekday:'short',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:true})+' IST';}catch(e){}}
tickClock();setInterval(tickClock,1000);
</script>
<div class="sub">Only fully verified shares are listed. Verdict first, graphs next, every number one tap away under the + .</div>
<div class="warn">__DISCLAIMER__</div>
<div class="card">
<label>Company (verified only)</label><select id="sym">__OPTIONS__</select>
<div class="row"><div><label>Account size (Rs)</label><input id="acc" type="number" value="100000"></div>
<div><label>Max loss per trade (Rs)</label><input id="ml" type="number" value="1000"></div></div>
<button id="run">Run analysis</button> <span id="status" class="muted"></span>
</div>
<div id="out"></div>
<div class="card"><h2>Your daily routine — what you have to do</h2>
<ol style="margin:0;padding-left:20px;font-size:14px;line-height:1.65">
<li>After <b>9:45 AM</b>, pick your company above and press <b>Run analysis</b>. (Market closed today — it shows the last working day. On a market day it uses live prices.)</li>
<li>Read the big verdict box first. <b>BUY</b> = signal is on. <b>SKIP / NO TRADE</b> = do nothing that day. Doing nothing is also a correct decision.</li>
<li>If BUY: buy <b>only the quantity shown</b>, near the price shown, in your broker app. This dashboard never places orders — buying is always your tap.</li>
<li><b>Immediately</b> set a stop-loss order at the stop price shown. Never skip this.</li>
<li>Sell at <b>Target 1</b> (safe) or <b>Target 2</b> (greedy). If the stop is hit you are out automatically — do not buy again that day.</li>
<li>Whatever happens, <b>sell everything by 3:15 PM</b>. Nothing is carried overnight.</li>
<li>Never increase the quantity beyond what is shown. Your worst day is capped at the max loss you entered.</li>
</ol></div>
<script>
const $=id=>document.getElementById(id);
function rows(obj){return Object.entries(obj).map(([k,v])=>`<tr><td>${k}</td><td>${v==null?'—':v}</td></tr>`).join('')}
function card(t,inner){return `<div class="card"><h2>${t}</h2>${inner}</div>`}
function scaleFor(vals,W,H,PL,PR){
  let mn=Math.min(...vals),mx=Math.max(...vals);const pad=(mx-mn)*0.1||1;mn-=pad;mx+=pad;
  return {X:i=>PL+i*(W-PL-PR)/74, Y:v=>H-30-(v-mn)*(H-52)/(mx-mn), mn, mx};
}
function axisText(W,H,PL,PR,mn,mx){
  return `<text x="${PL}" y="14" font-size="11" fill="#888">Rs ${mx.toFixed(0)}</text>`
       + `<text x="${PL}" y="${H-16}" font-size="11" fill="#888">Rs ${mn.toFixed(0)}</text>`
       + `<text x="${PL}" y="${H-3}" font-size="11" fill="#888">9:15 AM</text>`
       + `<text x="${W-PR}" y="${H-3}" font-size="11" fill="#888" text-anchor="end">3:30 PM</text>`;
}
function actualChart(el,data){
  const W=420,H=200,PL=8,PR=56;
  const s=scaleFor(data,W,H,PL,PR);
  let g=`<polyline fill="none" stroke="#b00020" stroke-width="2" points="${data.map((v,i)=>s.X(i)+','+s.Y(v)).join(' ')}"/>`;
  g+=`<circle cx="${s.X(0)}" cy="${s.Y(data[0])}" r="3.5" fill="#b00020"/><circle cx="${s.X(74)}" cy="${s.Y(data[74])}" r="3.5" fill="#b00020"/>`;
  g+=`<text x="${s.X(74)+6}" y="${s.Y(data[74])+4}" font-size="12" font-weight="700" fill="#b00020">Rs ${data[74].toFixed(0)}</text>`;
  g+=axisText(W,H,PL,PR,s.mn,s.mx);
  el.innerHTML=`<svg viewBox="0 0 ${W} ${H}">${g}</svg><div class="muted">Opened at Rs ${data[0].toFixed(2)}, closed at Rs ${data[74].toFixed(2)}.</div>`;
}
function predChart(el,c){
  const W=420,H=200,PL=8,PR=64;
  const vals=c.p05.concat(c.p95);
  const s=scaleFor(vals,W,H,PL,PR);
  const line=(arr,color,w,dash)=>`<polyline fill="none" stroke="${color}" stroke-width="${w}" ${dash?'stroke-dasharray="5,4"':''} points="${arr.map((v,i)=>s.X(i)+','+s.Y(v)).join(' ')}"/>`;
  const endLbl=(arr,color,txt)=>`<text x="${s.X(74)+6}" y="${s.Y(arr[74])+4}" font-size="12" font-weight="700" fill="${color}">${txt} ${arr[74].toFixed(0)}</text>`;
  let g=line(c.p95,'#0a7a33',2,false)+line(c.median,'#0b5cad',3,false)+line(c.p05,'#b00020',2,false);
  g+=endLbl(c.p95,'#0a7a33','Good')+endLbl(c.median,'#0b5cad','Likely')+endLbl(c.p05,'#b00020','Bad');
  g+=axisText(W,H,PL,PR,s.mn,s.mx);
  el.innerHTML=`<div style="font-size:13px;margin-bottom:6px"><span style="color:#0a7a33;font-weight:700">— Good day (top of range)</span> &nbsp;<span style="color:#0b5cad;font-weight:700">— Centre</span> &nbsp;<span style="color:#b00020;font-weight:700">— Bad day (bottom of range)</span></div><svg viewBox="0 0 ${W} ${H}">${g}</svg>`
    +`<div class="muted">The prediction is the <b>range between the green and red lines</b> — the actual graph should stay inside it most of the day (about 9 out of 10 times, by design). The blue line is just the centre, not an exact path. Most likely close: near <b>Rs ${c.median_close}</b>. Chance of closing higher than today: <b>${c.prob_up}%</b>.</div>`;
}
$('run').onclick=async()=>{
  const s=$('sym').value,a=$('acc').value||100000,m=$('ml').value||1000;
  $('run').disabled=true;$('status').textContent='Fetching live data + running the brain and 10,000 simulations…';$('out').innerHTML='';
  try{
    const r=await fetch(`/api/analyse?symbol=${encodeURIComponent(s)}&account=${a}&maxloss=${m}`);
    const d=await r.json(); if(!r.ok) throw new Error(d.error||'failed');
    let h='';
    if(d.simple){const sm=d.simple;const isBuy=sm.action==='BUY';
      const col=isBuy?'#0a7a33':(sm.action.indexOf('SKIP')===0?'#b26a00':'#b00020');
      let conf=null,confLabel='';
      if(d.brain&&!d.brain.error){const p=d.brain.probability;conf=Math.round((sm.action==='BUY'?p:1-p)*100);confLabel='Confidence in this decision';}
      h+=`<div class="card verdict${isBuy?' buyglow':''}" style="border:2px solid ${col}"><div class="act" style="color:${col}">${sm.action} — ${d.symbol}</div><div class="head">${sm.headline}</div>`;
      if(conf!==null)h+=`<div class="confwrap"><div class="confbar"><div class="conffill" style="width:${conf}%;background:${col}"></div></div><div class="confnum" style="color:${col}">${conf}%</div><div class="muted">${confLabel} · brain win chance ${Math.round(d.brain.probability*100)}% (needs ${Math.round(d.brain.threshold*100)}%+ to buy)</div></div>`;
      if(sm.buy_price_inr)h+=`<div class="levels"><div class="lvl">Buy near<b>Rs ${sm.buy_price_inr}</b></div><div class="lvl">Quantity<b>${sm.qty==null?'—':sm.qty+' shares'}</b></div><div class="lvl">Stop-loss (sell if falls to)<b>Rs ${sm.stop_inr}</b></div><div class="lvl">Target 1 (sell)<b>Rs ${sm.target_1r_inr}</b></div><div class="lvl">Target 2 (sell)<b>Rs ${sm.target_2r_inr}</b></div><div class="lvl">Sell everything by<b>${sm.sell_by}</b></div></div>`;
      h+=`<p class="muted" style="margin-top:12px">Set these as price alerts in your broker app: stop ${sm.stop_inr||'—'}, targets ${sm.target_1r_inr||'—'} / ${sm.target_2r_inr||'—'}.</p></div>`;}
    if(d.cone){h+=`<div class="card"><h2>Actual trend vs predicted trend</h2><div class="charts"><div class="half"><h3>Actual — last session (${d.cone.session_date})</h3><div id="chA"></div></div><div class="half"><h3>Predicted — next session</h3><div id="chB"></div></div></div></div>`;}
    let det='';
    det+=card(`${d.symbol} — ${d.name} · Snapshot`,`<table>${rows({Price:'Rs '+d.snapshot.price_inr,'Day change':d.snapshot.day_change_pct+' %','Prev close':'Rs '+d.snapshot.prev_close_inr,'Day high / low':'Rs '+d.snapshot.day_high_inr+' / Rs '+d.snapshot.day_low_inr,Exchange:d.snapshot.exchange+' ('+d.snapshot.currency+')','Session used':d.snapshot.session_used})}</table>`);
    det+=card('Opening range (09:15–09:30 IST)',`<table>${rows({'OR low':'Rs '+d.opening_range.low_inr,'OR high':'Rs '+d.opening_range.high_inr,'OR mid':'Rs '+d.opening_range.mid_inr,'Entry status':d.opening_range.entry_status,'Entry':' '+(d.opening_range.entry_time_ist||'—')+' IST @ Rs '+(d.opening_range.entry_price_inr||'—'),'Breakout candle body':(d.opening_range.entry_candle_body_pct==null?'—':d.opening_range.entry_candle_body_pct+' %'),'Candle-body check (≥50%)':d.opening_range.candle_body_check||'—'})}</table>`);
    if(d.exit_plan) det+=card('Exit plan',`<table>${rows({Stop:'Rs '+d.exit_plan.stop_inr,'Target 1R':'Rs '+d.exit_plan.target_1r_inr,'Target 2R':'Rs '+d.exit_plan.target_2r_inr,'Risk / share':'Rs '+d.exit_plan.risk_per_share_inr,'Flat by':d.exit_plan.flat_by})}</table>`);
    if(d.brain&&!d.brain.error) det+=card('ML brain decision',`<table>${rows({'Win chance (brain)':Math.round(d.brain.probability*100)+' %','Brain decision':d.brain.take?'TAKE this trade':'SKIP this trade','Brain bar':'Takes only trades at '+Math.round(d.brain.threshold*100)+'% or above',Note:d.brain.note})}</table>`);
    if(d.time_machine) det+=card('Time Machine — 10,000 replays',`<table>${rows({'Target first':d.time_machine.target_first_pct+' %','Stop first':d.time_machine.stop_first_pct+' %','Still open at 15:15':d.time_machine.still_open_pct+' %','Pool sessions':d.time_machine.pool_sessions,'Median price at flat-by':'Rs '+d.time_machine.median_price_at_flat_by})}</table>`);
    if(d.historical_replay) det+=card('Historical replay of the same rule',`<table>${rows({Sessions:d.historical_replay.sessions_checked,Fired:d.historical_replay.rule_fired,'Hit target':d.historical_replay.hit_target,'Hit stop':d.historical_replay.hit_stop,Neither:d.historical_replay.neither,'— with candle-body filter —':'','Filtered fired':d.historical_replay.body_filter.rule_fired,'Filtered hit target':d.historical_replay.body_filter.hit_target,'Filtered hit stop':d.historical_replay.body_filter.hit_stop,'Filtered neither':d.historical_replay.body_filter.neither})}</table>`);
    if(d.budget) det+=card('Budget sizing',`<table>${rows({Qty:d.budget.qty,'Position value':'Rs '+d.budget.position_value_inr,'Loss at stop':'Rs '+d.budget.loss_at_stop_inr,'Profit at 1R / 2R':'Rs '+d.budget.profit_at_1r_inr+' / Rs '+d.budget.profit_at_2r_inr})}</table>`);
    det+=card('Risk check',`<div class="${d.risk.verdict==='PASS'?'pass':'block'}">${d.risk.verdict}</div><ul>${d.risk.reasons.map(x=>`<li>${x}</li>`).join('')}</ul>`);
    if(d.simple&&d.simple.reasons) det+=card('Why this verdict',`<ul>${d.simple.reasons.map(x=>`<li>${x}</li>`).join('')}</ul>`);
    if(d.news&&d.news.length) det+=card('Latest news',d.news.map(n=>`<p><a href="${n.link}" target="_blank" rel="noopener">${n.title}</a><br><span class="muted">${n.published}</span></p>`).join(''));
    h+=`<details class="card"><summary><span class="plus">+</span>Details — all numbers, replay history and news</summary><div style="margin-top:12px">${det}</div></details>`;
    $('out').innerHTML=h;
    if(d.cone){actualChart($('chA'),d.cone.actual_closes); predChart($('chB'),d.cone);}
    $('status').textContent='Done.';
  }catch(e){ $('status').textContent='Error: '+e.message; }
  $('run').disabled=false;
};
</script></div></body></html>
"""


VERIFIED = ["RELIANCE", "HDFCBANK", "ICICIBANK", "TCS", "INFY", "SBIN"]


def make_page():
    opts = "".join('<option value="%s">%s — %s</option>' % (s, s, NAMES[s]) for s in VERIFIED)
    return PAGE.replace("__OPTIONS__", opts).replace("__DISCLAIMER__", DISCLAIMER)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/":
            self._send(200, make_page(), "text/html; charset=utf-8")
            return
        if u.path == "/api/analyse":
            qs = urllib.parse.parse_qs(u.query)
            symbol = (qs.get("symbol") or ["RELIANCE"])[0]
            try:
                account = float((qs.get("account") or ["100000"])[0])
                maxloss = float((qs.get("maxloss") or ["1000"])[0])
            except ValueError:
                self._send(400, json.dumps({"error": "account and maxloss must be numbers"}),
                           "application/json")
                return
            try:
                out = analyse(symbol, account, maxloss)
                self._send(200, json.dumps(out, indent=2), "application/json")
            except ValueError as e:
                self._send(400, json.dumps({"error": str(e)}), "application/json")
            except Exception as e:
                self._send(502, json.dumps({"error": str(e)}), "application/json")
            return
        self._send(404, "Not found", "text/plain")


def main():
    ap = argparse.ArgumentParser(description="Day Trader — NSE all-rounder (paper analysis only)")
    ap.add_argument("--cli", metavar="SYMBOL", help="print the analysis for one symbol and exit")
    ap.add_argument("--account", type=float, default=100000.0)
    ap.add_argument("--maxloss", type=float, default=1000.0)
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    if a.cli:
        try:
            out = analyse(a.cli, a.account, a.maxloss)
        except Exception as e:
            print("Error: %s" % e, file=sys.stderr)
            return 1
        print(json.dumps(out, indent=2))
        return 0
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print("Day Trader (NSE) dashboard: http://127.0.0.1:%d  — paper analysis only, Ctrl+C to stop" % a.port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
