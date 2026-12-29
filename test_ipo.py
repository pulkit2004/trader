import json, ipo
good = {k: 0 for k, _, _ in ipo.CHECKS}; good.update(name="G", rhp_url="https://x")
assert ipo.screen(good)[0].startswith("PASSES")
assert ipo.screen({"name": "empty"})[0] == "NOT ENOUGH DATA"
assert ipo.screen(dict(good, ofs_share_pct=80))[0] == "CAUTION"
ex = json.load(open("ipos_example.json"))
assert ipo.screen(ex[0])[0] == "AVOID"
page = ipo.render(ex + [dict(good, name="<script>")], fetch=lambda n: [("t", "javascript:x", "d")])
assert "<script>" not in page and "javascript:" not in page
assert "could not be loaded" in ipo.render(ex, fetch=lambda n: None)
print("all tests passed")
