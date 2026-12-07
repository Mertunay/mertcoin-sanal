"""Kağıt üzerinde risk ve pozisyon kuralları. Emir göndermez."""

from datetime import datetime, timezone

START_CASH = 100.0
RISK = 1.0
RISK_CAP = 2.0
DAILY = 5.0
MAX_POS = 2
LEVERAGE = 3
LEVERAGE_CAP = 10
MARGIN_CAP = 0.40
FEE = 0.0005
SLIP = 0.0002
MIN_NOTIONAL = 10.0


def day_key(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def fresh_book(now):
    return {
        "cash": START_CASH,
        "day": day_key(now),
        "day_pnl": 0.0,
        "positions": [],
        "closed": [],
        "locked": False,
    }


def size_order(cash, price, stop_frac):
    if not (price > 0 and stop_frac > 0):
        return None
    risk = min(RISK, RISK_CAP)
    qty = risk / (price * stop_frac)
    notional = qty * price
    margin = notional / LEVERAGE
    room = cash * MARGIN_CAP
    if margin > room and room > 0:
        notional = room * LEVERAGE
        qty = notional / price
    if notional < MIN_NOTIONAL or qty * price * stop_frac > RISK_CAP + 1e-9:
        return None
    planned = qty * price * stop_frac
    if planned < 0.25:
        return None
    return {"qty": qty, "notional": notional, "risk": planned}


def _fee(notional):
    return notional * (FEE + SLIP)


def mark_stop(pos, bar):
    if pos["side"] == "long":
        return bar["low"] <= pos["stop"]
    return bar["high"] >= pos["stop"]


def apply_bar(book, symbol, bar):
    """Açık pozisyonun stopunu işletir. Stop gevşetilmez."""
    now = bar["time"]
    if book["day"] != day_key(now):
        book["day"] = day_key(now)
        book["day_pnl"] = 0.0
        book["locked"] = False
    still = []
    for pos in book["positions"]:
        if pos["symbol"] != symbol:
            still.append(pos)
            continue
        if pos["side"] == "long":
            pos["peak"] = max(pos["peak"], bar["high"])
        else:
            pos["peak"] = min(pos["peak"], bar["low"])
        dist = abs(pos["entry"] - pos.get("initial_stop", pos["stop"])) or pos["entry"] * 0.01
        old_stop = pos["stop"]
        target = pos.get("target")
        hit_stop = bar["low"] <= old_stop if pos["side"] == "long" else bar["high"] >= old_stop
        hit_target = False
        if target:
            hit_target = bar["high"] >= target if pos["side"] == "long" else bar["low"] <= target
        if not hit_stop and not hit_target:
            if pos["side"] == "long":
                if bar["high"] >= pos["entry"] + 1.5 * dist:
                    pos["stop"] = max(pos["stop"], pos["entry"])
                if bar["high"] >= pos["entry"] + 3 * dist:
                    pos["stop"] = max(pos["stop"], bar["high"] - dist)
            else:
                if bar["low"] <= pos["entry"] - 1.5 * dist:
                    pos["stop"] = min(pos["stop"], pos["entry"])
                if bar["low"] <= pos["entry"] - 3 * dist:
                    pos["stop"] = min(pos["stop"], bar["low"] + dist)
            still.append(pos)
            continue
        fill = old_stop * (1 - SLIP) if pos["side"] == "long" else old_stop * (1 + SLIP)
        reason = "stop"
        if not hit_stop and hit_target:
            fill = target * (1 - SLIP) if pos["side"] == "long" else target * (1 + SLIP)
            reason = "hedef"
        gross = (fill - pos["entry"]) * pos["qty"] if pos["side"] == "long" else (pos["entry"] - fill) * pos["qty"]
        pnl = gross - _fee(fill * pos["qty"])
        book["cash"] += pnl
        book["day_pnl"] += pnl
        book["closed"].append({**pos, "exit": fill, "pnl": pnl, "closed_at": now, "reason": reason})
    book["positions"] = still
    open_loss = 0.0
    for pos in book["positions"]:
        px = bar["close"] if pos["symbol"] == symbol else pos.get("mark", pos["entry"])
        if pos["symbol"] == symbol:
            pos["mark"] = bar["close"]
            px = bar["close"]
        gross = (px - pos["entry"]) * pos["qty"] if pos["side"] == "long" else (pos["entry"] - px) * pos["qty"]
        open_loss += min(0.0, gross)
    if book["day_pnl"] + open_loss <= -DAILY:
        book["locked"] = True
    return book


def try_open(book, symbol, side, price, stop, now, score):
    if book["locked"] or any(pos["symbol"] == symbol for pos in book["positions"]):
        return None
    if len(book["positions"]) >= MAX_POS:
        return None
    if side == "long" and not (stop < price):
        return None
    if side == "short" and not (stop > price):
        return None
    stop_frac = abs(price - stop) / price
    order = size_order(book["cash"], price, stop_frac)
    if not order:
        return None
    fill = price * (1 + SLIP) if side == "long" else price * (1 - SLIP)
    fee = _fee(fill * order["qty"])
    book["cash"] -= fee
    book["day_pnl"] -= fee
    pos = {
        "symbol": symbol,
        "side": side,
        "qty": order["qty"],
        "entry": fill,
        "stop": stop,
        "peak": fill,
        "opened_at": now,
        "score": score,
        "mark": fill,
        "risk": order["risk"],
        "initial_stop": stop,
    }
    book["positions"].append(pos)
    return pos


def tighten(pos, new_stop):
    if pos["side"] == "long" and new_stop > pos["stop"] and new_stop < pos["mark"]:
        pos["stop"] = new_stop
    elif pos["side"] == "short" and new_stop < pos["stop"] and new_stop > pos["mark"]:
        pos["stop"] = new_stop
