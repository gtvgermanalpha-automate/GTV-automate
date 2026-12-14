"""Read-only probe (2026-12-10): what stock-quantity data Keepa returns for our ASINs and at what
token cost, under three parameter sets - our current one (stats+buybox), +stock, and +offers+stock.
Prints field names and small samples only; touches neither the sheet nor OnBuy."""
import json
import os

import requests

API_KEY = os.environ["KEEPA_API_KEY"]
DOMAIN = int(os.getenv("KEEPA_DOMAIN") or "2")  # 2 = amazon.co.uk
ASINS = [a.strip() for a in (os.getenv("ASINS") or "").replace(";", ",").split(",") if a.strip()]


def fetch(extra, label):
    params = {"key": API_KEY, "domain": DOMAIN, "asin": ",".join(ASINS), "stats": 90, "history": 0}
    params.update(extra)
    body = requests.get("https://api.keepa.com/product", params=params, timeout=90).json()
    print(f"=== {label}: tokensConsumed={body.get('tokensConsumed')} tokensLeft={body.get('tokensLeft')} error={body.get('error')}")
    for p in body.get("products") or []:
        stats = p.get("stats") or {}
        report = {
            "asin": p.get("asin"),
            "availabilityAmazon": p.get("availabilityAmazon"),
            "buyBoxPrice": stats.get("buyBoxPrice"),
            "buyBoxIsAmazon": stats.get("buyBoxIsAmazon"),
            "stats_stock_fields": {k: v for k, v in stats.items() if "tock" in k.lower()},
            "product_stock_fields": {k: type(v).__name__ for k, v in p.items() if "tock" in k.lower()},
            # Keepa minutes -> age in hours (KeepaTime = unix/60 - 21564000); how stale the snapshot is.
            "ages_hours": {k: round((__import__("time").time() / 60 - 21564000 - p[k]) / 60, 1)
                           for k in ("lastUpdate", "lastStockUpdate", "lastPriceChange", "lastOffersUpdate")
                           if isinstance(p.get(k), int) and p[k] > 0},
        }
        offers = p.get("offers") or []
        report["offers_count"] = len(offers)
        report["offers_sample"] = [
            {k: o.get(k) for k in ("sellerId", "isBuyBoxWinner", "isAmazon", "stockCSV", "stock") if k in o}
            for o in offers[:4]
        ]
        print(json.dumps(report, default=str))


if __name__ == "__main__":
    if not ASINS:
        raise SystemExit("ASINS input is empty")
    fetch({"buybox": 1}, "A: stats+buybox (what the syncs use now)")
    fetch({"buybox": 1, "stock": 1}, "B: + stock=1")
    fetch({"buybox": 1, "offers": 20, "stock": 1}, "C: + offers=20 + stock=1")
