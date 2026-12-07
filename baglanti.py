"""Binance USD-M bağlantı adresleri. Eski köksüz soket kullanılmaz."""

import json
import urllib.request

# 2026 dokümantasyonu: köksüz wss://fstream.binance.com/ws yalnızca /public verisini taşır.
# markPrice ve aggTrade /market yolundadır. Derinlik /public yolundadır.
WS_MARKET = "wss://fstream.binance.com/market/stream?streams=btcusdt@markPrice@1s/btcusdt@aggTrade"
WS_PUBLIC = "wss://fstream.binance.com/public/stream?streams=btcusdt@depth20@100ms"
REST = "https://fapi.binance.com"


def binance_rest(path):
    req = urllib.request.Request(REST + path, headers={"User-Agent": "mertcoin"})
    with urllib.request.urlopen(req, timeout=12) as res:
        return json.loads(res.read().decode())


def probe():
    """Canlı REST var mı. Yoksa nedenini döndürür. WebSocket bu süreçte emir taşımaz."""
    try:
        data = binance_rest("/fapi/v1/ping")
        return {"kaynak": "binance", "tamam": True, "govde": data}
    except Exception as error:
        code = getattr(error, "code", None)
        return {"kaynak": "yok", "tamam": False, "kod": code, "neden": "Binance REST bu ortamdan açılmadı."}
