# NSE Day Trader — Live Tracker (cloud)

Runs itself on GitHub Actions every 5 minutes during NSE market hours
(09:15–15:30 IST, Mon–Fri). No PC needs to be on.

- Watches 200 companies (NIFTY 50 + NIFTY Next 50 + 100 from NIFTY 200)
- Opening-range breakout + candle-body filter + ML brain (v6, walk-forward
  exam: 59.0% hit, +0.238R gross per trade before costs; paper only,
  not proven after costs — do not use real money on this yet)
- Live page (GitHub Pages): verdict per share, updated every ~5 minutes
- Permanent journal in `journal/`, signals remembered in `state.json`,
  every signal graded after market close (target / stop / neither)

Paper analysis only — never places orders.
