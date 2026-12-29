#!/usr/bin/env python3
"""IPO screen: reads ipos.json, writes docs/ipo.html. Standard library only.
It screens out weak issues. It does not predict listing price or returns."""
import datetime, hashlib, html, json, os, re, sys, time
import urllib.parse, urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

# (field, label, test that means RED FLAG). Thresholds are starting
# judgements, not proven predictors. Change them before screening, not after.
CHECKS = [
    ("loss_years_of_3", "Loss in any of the last 3 years", lambda v: v >= 1),
    ("negative_cfo_years_of_3", "Operating cash flow negative in 2+ of 3 years", lambda v: v >= 2),
    ("debt_to_equity", "Debt to equity above 1.5 (not for banks/NBFCs)", lambda v: v > 1.5),
    ("ofs_share_pct", "Over half the issue is existing holders selling", lambda v: v > 50),
    ("pe_vs_peer_median", "P/E more than 25% above peer median", lambda v: v > 1.25),
    ("receivables_growth_minus_revenue_growth_pct", "Receivables growing much faster than sales", lambda v: v > 20),
    ("top_customer_revenue_pct", "One customer gives over 25% of revenue", lambda v: v > 25),
    ("serious_promoter_litigation", "Serious case against promoters (see RHP)", lambda v: bool(v)),
]

def screen(ipo):
    flags, missing = [], []
    for key, label, is_red in CHECKS:
        v = ipo.get(key)
        # Wrong-typed values (e.g. "false", "70") count as not filled in,
        # never crash the screen and never silently pass a check.
        if key == "serious_promoter_litigation":
            if not isinstance(v, bool) and v not in (0, 1):
                missing.append(label)
                continue
        elif isinstance(v, bool) or not isinstance(v, (int, float)):
            missing.append(label)
            continue
        if is_red(v):
            flags.append(label)
    if len(flags) >= 2:
        verdict = "AVOID"
    elif missing or not ipo.get("rhp_url"):
        verdict = "NOT ENOUGH DATA"
    elif flags:
        verdict = "CAUTION"
    else:
        verdict = "PASSES SCREEN - read the RHP"
    return verdict, flags, missing

def news(name, limit=5):
    """Recent headlines. Shown for reading; they never change the verdict."""
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": '"%s" IPO when:14d' % name, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            root = ET.fromstring(r.read(1000000))  # bounded read
    except Exception as e:
        print("news failed for %s: %s" % (name, e), file=sys.stderr)
        return None
    return [(i.findtext("title", ""), i.findtext("link", ""), i.findtext("pubDate", ""))
            for i in root.iter("item")][:limit]

def link(url, text):
    if not str(url).startswith("https://"):
        return html.escape(text)
    return '<a href="%s" rel="noopener">%s</a>' % (html.escape(url, quote=True), html.escape(text))

def render(ipos, fetch=news):
    cards = []
    for ipo in ipos:
        verdict, flags, missing = screen(ipo)
        items = fetch(ipo["name"])
        if items is None:
            heads = "<li>News could not be loaded</li>"
        else:
            heads = "".join("<li>%s <small>%s</small></li>" % (link(u, t), html.escape(d))
                            for t, u, d in items) or "<li>No recent headlines found</li>"
        facts = "".join("<li>%s</li>" % html.escape(str(f))
                        for f in ipo.get("facts") or [])
        facts = "<ul>%s</ul>" % facts if facts else ""
        cards.append(
            "<section><h2>%s</h2><p>Closes %s</p>%s<h3>%s</h3><p>Red flags: %s</p>"
            "<p>Not filled in: %s</p><p>%s</p><p>Headlines (unverified):</p><ul>%s</ul></section>" % (
                html.escape(ipo["name"]), html.escape(str(ipo.get("closes", "unknown"))), facts, verdict,
                html.escape("; ".join(flags) or "none found"),
                html.escape("; ".join(missing) or "nothing"),
                link(ipo.get("rhp_url", ""), "Red Herring Prospectus"), heads))
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>IPO screen</title><style>body{font-family:sans-serif;max-width:560px;margin:auto;padding:16px}"
            "section{border:1px solid #ccc;border-radius:12px;padding:12px;margin:12px 0}</style>"
            '<p><a href="index.html">&larr; Day Trader dashboard</a></p>'
            "<h1>IPO screen</h1><p><b>A filter, not buy advice.</b> Passing it does not mean the price will rise.</p>"
            "<p>Updated %s IST</p>%s" % (datetime.datetime.now(IST).strftime("%d %b %Y %H:%M"),
                                       "".join(cards) or "<p>No IPOs entered.</p>"))

def generate():
    """Write docs/ipo.html; stamp it with the ipos.json hash + epoch."""
    with open(os.path.join(HERE, "ipos.json"), "rb") as f:
        raw = f.read()
    ipos = json.loads(raw.decode("utf-8"))
    stamp = "<!-- ipos-sha256:%s epoch:%d -->" % (
        hashlib.sha256(raw).hexdigest(), int(time.time()))
    os.makedirs(os.path.join(HERE, "docs"), exist_ok=True)
    with open(os.path.join(HERE, "docs", "ipo.html"), "w", encoding="utf-8") as f:
        f.write(stamp + render(ipos))

def generate_if_stale(max_age_hours=6):
    """Regenerate only if ipos.json changed or the page is old.

    News fetching is the slow part; the tracker runs every 5 minutes
    and must not refetch headlines each run. Checkout mtimes are
    useless in CI, so freshness is read from the stamp in the page.
    Returns True if regenerated."""
    try:
        with open(os.path.join(HERE, "ipos.json"), "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        with open(os.path.join(HERE, "docs", "ipo.html"), encoding="utf-8") as f:
            head = f.read(200)
        m = re.search(r"ipos-sha256:([0-9a-f]{64}) epoch:(\d+)", head)
        if m and m.group(1) == digest and \
                time.time() - int(m.group(2)) < max_age_hours * 3600:
            return False
    except Exception:
        pass
    generate()
    return True

def main():
    generate()

if __name__ == "__main__":
    main()
