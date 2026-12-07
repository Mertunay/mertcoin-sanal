"""Önceden tanımlı üç strateji. Parametre sonuca bakılarak değiştirilmez."""


def ema(values, n):
    if len(values) < n:
        return None
    k = 2 / (n + 1)
    acc = sum(values[:n]) / n
    for price in values[n:]:
        acc = price * k + acc * (1 - k)
    return acc


def atr(bars, n=14):
    if len(bars) < n + 1:
        return None
    total = 0.0
    for i in range(-n, 0):
        prev = bars[i - 1]["close"]
        total += max(bars[i]["high"] - bars[i]["low"], abs(bars[i]["high"] - prev), abs(bars[i]["low"] - prev))
    return total / n


def to_4h(bars):
    buckets = {}
    for bar in bars:
        key = bar["time"] // (4 * 60 * 60_000)
        slot = buckets.get(key)
        if slot is None:
            buckets[key] = dict(bar)
        else:
            slot["high"] = max(slot["high"], bar["high"])
            slot["low"] = min(slot["low"], bar["low"])
            slot["close"] = bar["close"]
            slot["quote"] = slot["quote"] + bar["quote"]
    return [buckets[key] for key in sorted(buckets)]


def breakout(bars):
    """Dört saatlik 20 mum kırılımı. Trend filtresi EMA50. Stop 2 ATR."""
    slow = to_4h(bars)
    four = 4 * 60 * 60_000
    if bars[-1]["time"] % four != 3 * 60 * 60_000:
        return None
    if len(slow) < 55:
        return None
    last = slow[-1]
    window = slow[-21:-1]
    if len(window) < 20:
        return None
    width = atr(slow, 14)
    closes = [bar["close"] for bar in slow]
    trend = ema(closes, 50)
    if not width or not trend or width / last["close"] < 0.004:
        return None
    stop_dist = 2 * width
    if last["close"] > max(bar["high"] for bar in window) and last["close"] > trend:
        return {"side": "long", "stop": last["close"] - stop_dist, "score": 70}
    if last["close"] < min(bar["low"] for bar in window) and last["close"] < trend:
        return {"side": "short", "stop": last["close"] + stop_dist, "score": 70}
    return None


def revert(bars, btc_quiet):
    """Sakin piyasada 48 saatlik ortalamadan 2 standart sapma sapma."""
    if not btc_quiet or len(bars) < 60:
        return None
    closes = [bar["close"] for bar in bars[-48:]]
    mean = sum(closes) / len(closes)
    var = sum((price - mean) ** 2 for price in closes) / len(closes)
    if var <= 0:
        return None
    z = (bars[-1]["close"] - mean) / (var ** 0.5)
    width = atr(bars, 14)
    if not width:
        return None
    if z <= -2:
        return {"side": "long", "stop": bars[-1]["close"] - 1.5 * width, "score": 60, "exit_mean": mean}
    if z >= 2:
        return {"side": "short", "stop": bars[-1]["close"] + 1.5 * width, "score": 60, "exit_mean": mean}
    return None


def pullback(bars):
    """Dört saatlik trend içinde, saatlik ortalamaya geri dönüş."""
    slow = to_4h(bars)
    if len(slow) < 55 or len(bars) < 30:
        return None
    closes = [bar["close"] for bar in slow]
    fast = ema(closes, 20)
    trend = ema(closes, 50)
    hour = [bar["close"] for bar in bars]
    guide = ema(hour, 20)
    if not fast or not trend or not guide:
        return None
    avg_quote = sum(bar["quote"] for bar in bars[-20:]) / 20
    if avg_quote <= 0 or bars[-1]["quote"] < avg_quote * 1.2:
        return None
    width = atr(bars, 14)
    if not width:
        return None
    prev = bars[-2]["close"]
    last = bars[-1]["close"]
    if fast > trend and prev < guide and last > guide:
        floor = min(bar["low"] for bar in bars[-3:])
        return {"side": "long", "stop": floor - 0.2 * width, "score": 65}
    if fast < trend and prev > guide and last < guide:
        cap = max(bar["high"] for bar in bars[-3:])
        return {"side": "short", "stop": cap + 0.2 * width, "score": 65}
    return None
