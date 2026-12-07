import cekirdek

now = 1_780_000_000_000
book = cekirdek.fresh_book(now)
opened = cekirdek.try_open(book, "BTCUSDT", "long", 100.0, 98.0, now, 70)
assert opened and opened["initial_stop"] == 98.0
bar = {"time": now + 3_600_000, "open": 100, "high": 101, "low": 97.5, "close": 99}
cekirdek.apply_bar(book, "BTCUSDT", bar)
assert book["positions"] == []
assert book["closed"][-1]["pnl"] < 0

order = cekirdek.size_order(100, 100, 0.01)
assert order and order["risk"] <= cekirdek.RISK_CAP + 1e-9

book = cekirdek.fresh_book(now)
book["locked"] = True
assert cekirdek.try_open(book, "BTCUSDT", "long", 100, 98, now, 80) is None
print("cekirdek ok")
