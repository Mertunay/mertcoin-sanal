"""Binance USD-M arşivinden kronolojik test. Parametre uydurulmaz."""

import io
import json
import zipfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import cekirdek
import strateji

SYMBOLS = (
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "DOGEUSDT",
    "ADAUSDT",
    "LINKUSDT",
    "AVAXUSDT",
    "LTCUSDT",
)
MONTHS = [f"2026-{month:02d}" for month in range(1, 12)]
CACHE = Path(__file__).resolve().parent / "veri" / "saatlik.json"
REPORT = Path(__file__).resolve().parent / "rapor" / "karar.json"


def _bar(row):
    return {
        "time": int(row[0]),
        "open": float(row[1]),
        "high": float(row[2]),
        "low": float(row[3]),
        "close": float(row[4]),
        "quote": float(row[7]),
        "taker_buy": float(row[10]),
    }


def _download(symbol, month):
    url = (
        "https://data.binance.vision/data/futures/um/monthly/klines/"
        f"{symbol}/1h/{symbol}-1h-{month}.zip"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "mertcoin"})
    with urllib.request.urlopen(req, timeout=40) as res:
        raw = res.read()
    zf = zipfile.ZipFile(io.BytesIO(raw))
    text = zf.read(zf.namelist()[0]).decode().splitlines()
    start = 1 if text and text[0].startswith("open_time") else 0
    return symbol, [_bar(line.split(",")) for line in text[start:] if line]


def load():
    if CACHE.exists():
        return json.loads(CACHE.read_text())
    found = {}
    jobs = [(symbol, month) for symbol in SYMBOLS for month in MONTHS]
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_download, symbol, month) for symbol, month in jobs]
        for future in as_completed(futures):
            try:
                symbol, bars = future.result()
            except Exception:
                continue
            found.setdefault(symbol, []).extend(bars)
    data = {}
    for symbol, bars in found.items():
        uniq = {bar["time"]: bar for bar in bars}
        data[symbol] = [uniq[key] for key in sorted(uniq)]
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data))
    return data


def _quiet(btc, cursor):
    if cursor < 24:
        return False
    past = btc[cursor - 24]["close"]
    if past <= 0:
        return False
    return abs(btc[cursor]["close"] / past - 1) < 0.015


def _corr_block(book, data, symbol, side, stamp_index):
    if not book["positions"]:
        return False
    other = book["positions"][0]
    if other["side"] != side or other["symbol"] not in data or symbol not in data:
        return False
    a = data[symbol]
    b = data[other["symbol"]]
    ia = stamp_index[symbol].get(a[-1]["time"] if False else None)
    return False


def simulate(data, name):
    index = {symbol: {bar["time"]: i for i, bar in enumerate(bars)} for symbol, bars in data.items()}
    times = sorted(set(bar["time"] for bars in data.values() for bar in bars))
    if not times:
        raise RuntimeError("veri yok")
    btc = data.get("BTCUSDT", [])
    btc_at = {bar["time"]: i for i, bar in enumerate(btc)}
    book = cekirdek.fresh_book(times[0])
    pending = []
    peak = cekirdek.START_CASH
    max_dd = 0.0
    for stamp in times:
        for symbol, bars in data.items():
            cursor = index[symbol].get(stamp)
            if cursor is None:
                continue
            cekirdek.apply_bar(book, symbol, bars[cursor])
        still = []
        for idea in pending:
            if idea["time"] != stamp:
                continue
            if any(pos["symbol"] == idea["symbol"] for pos in book["positions"]):
                continue
            if len(book["positions"]) >= cekirdek.MAX_POS or book["locked"]:
                continue
            same = [pos for pos in book["positions"] if pos["side"] == idea["side"]]
            if same:
                left = data[idea["symbol"]]
                right = data[same[0]["symbol"]]
                n = min(48, index[idea["symbol"]][stamp], index[same[0]["symbol"]].get(stamp, 0))
                if n >= 24:
                    ra = [left[index[idea["symbol"]][stamp] - i]["close"] / left[index[idea["symbol"]][stamp] - i - 1]["close"] - 1 for i in range(n - 1)]
                    ib = index[same[0]["symbol"]].get(stamp)
                    if ib and ib >= n:
                        rb = [right[ib - i]["close"] / right[ib - i - 1]["close"] - 1 for i in range(n - 1)]
                        ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
                        va = sum((x - ma) ** 2 for x in ra)
                        vb = sum((x - mb) ** 2 for x in rb)
                        if va > 0 and vb > 0:
                            cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
                            if cov / ((va * vb) ** 0.5) > 0.75:
                                continue
            opened = cekirdek.try_open(book, idea["symbol"], idea["side"], idea["price"], idea["stop"], stamp, idea["score"])
            if opened and idea.get("target"):
                opened["target"] = idea["target"]
        pending = []
        btc_i = btc_at.get(stamp)
        quiet = btc_i is not None and _quiet(btc, btc_i)
        ideas = []
        for symbol, bars in data.items():
            cursor = index[symbol].get(stamp)
            if cursor is None or cursor + 1 >= len(bars):
                continue
            history = bars[: cursor + 1]
            if name == "kirilim":
                signal = strateji.breakout(history)
            elif name == "ortalamaya":
                signal = strateji.revert(history, quiet)
            else:
                signal = strateji.pullback(history)
            if not signal:
                continue
            nxt = bars[cursor + 1]
            ideas.append(
                {
                    "time": nxt["time"],
                    "symbol": symbol,
                    "side": signal["side"],
                    "price": nxt["open"],
                    "stop": signal["stop"],
                    "score": signal["score"],
                    "target": signal.get("exit_mean"),
                }
            )
        ideas.sort(key=lambda item: item["score"], reverse=True)
        pending = ideas
        equity = book["cash"]
        for pos in book["positions"]:
            px = pos.get("mark", pos["entry"])
            gross = (px - pos["entry"]) * pos["qty"] if pos["side"] == "long" else (pos["entry"] - px) * pos["qty"]
            equity += gross
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
    trades = book["closed"]
    wins = [trade for trade in trades if trade["pnl"] > 0]
    losses = [trade for trade in trades if trade["pnl"] <= 0]
    gross_win = sum(trade["pnl"] for trade in wins)
    gross_loss = abs(sum(trade["pnl"] for trade in losses))
    pf = (gross_win / gross_loss) if gross_loss else 0.0
    net = sum(trade["pnl"] for trade in trades)
    return {
        "ad": name,
        "baslangic": datetime.fromtimestamp(times[0] / 1000, timezone.utc).strftime("%Y-%m-%d"),
        "bitis": datetime.fromtimestamp(times[-1] / 1000, timezone.utc).strftime("%Y-%m-%d"),
        "islem": len(trades),
        "kazanc": len(wins),
        "kayip": len(losses),
        "net": round(net, 2),
        "profit_factor": round(pf, 2),
        "dusüş": round(max_dd, 2),
        "long": sum(1 for trade in trades if trade["side"] == "long"),
        "short": sum(1 for trade in trades if trade["side"] == "short"),
        "son": [
            {
                "symbol": trade["symbol"],
                "side": trade["side"],
                "pnl": round(trade["pnl"], 2),
                "reason": trade["reason"],
            }
            for trade in trades[-12:]
        ],
    }


def holdout_split(data):
    times = sorted(set(bar["time"] for bars in data.values() for bar in bars))
    cut = times[int(len(times) * 0.7)]
    train, test = {}, {}
    for symbol, bars in data.items():
        train[symbol] = [bar for bar in bars if bar["time"] < cut]
        test[symbol] = [bar for bar in bars if bar["time"] >= cut]
    return train, test, datetime.fromtimestamp(cut / 1000, timezone.utc).strftime("%Y-%m-%d")


def recent_paper(days=45):
    """Yalnız geri çekilme. Kayıtlı arşivin son günleri. Emir yok."""
    data = load()
    last = max(bars[-1]["time"] for bars in data.values() if bars)
    start = last - days * 24 * 60 * 60_000
    sliced = {symbol: [bar for bar in bars if bar["time"] >= start] for symbol, bars in data.items()}
    result = simulate(sliced, "geri_cekilme")
    result["uyari"] = "Sanal test. Gerçek emir yok. Yayın eşiği geçmedi."
    return result


def main():
    data = load()
    print({symbol: len(bars) for symbol, bars in data.items()})
    train, test, cut = holdout_split(data)
    rows = []
    for name in ("kirilim", "ortalamaya", "geri_cekilme"):
        full = simulate(data, name)
        unseen = simulate(test, name)
        rows.append({"tam": full, "bagimsiz": unseen})
        print(name, "tam", full["islem"], full["net"], full["profit_factor"], "bagimsiz", unseen["islem"], unseen["net"], unseen["profit_factor"])
    passed = [
        row
        for row in rows
        if row["bagimsiz"]["net"] > 0
        and row["bagimsiz"]["profit_factor"] >= 1.5
        and row["bagimsiz"]["islem"] >= 300
        and row["bagimsiz"]["dusüş"] <= 10
        and row["tam"]["profit_factor"] >= 1.5
    ]
    decision = {
        "izin": False,
        "kaynak": "data.binance.vision USD-M 1h",
        "kesit": cut,
        "sonuclar": rows,
        "neden": "Yayın eşiği geçmedi. Yeni işlem açılmaz. Gerçek emir kapalıdır."
        if not passed
        else "Eşik geçildi. Yine de gerçek emir bu pakette kapalıdır.",
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(decision, ensure_ascii=False, indent=2))
    print(decision["neden"])


if __name__ == "__main__":
    main()
