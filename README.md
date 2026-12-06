# NSE Day Trader — Live Tracker (cloud)

Runs itself on GitHub Actions every 5 minutes during NSE market hours
(09:15–15:30 IST, Mon–Fri). No PC needs to be on.

- Watches 6 verified shares: Reliance, HDFC Bank, ICICI Bank, TCS, Infosys, SBI
- Opening-range breakout + candle-body filter + ML brain (v2, walk-forward
  tested: 54.6% hit rate on its picks, +0.14R per trade)
- Live page (GitHub Pages): verdict per share, updated every ~5 minutes
- Permanent journal in `journal/`, signals remembered in `state.json`,
  every signal graded after market close (target / stop / neither)

Paper analysis only — never places orders.
