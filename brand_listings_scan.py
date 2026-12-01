"""READ-ONLY (2026-12-01): which LIVE OnBuy listings belong to the blocked brands (brand_denylist.txt)?

The sheet scan (brand_rows_scan.py) answers for the sheet; this one answers for OnBuy itself, because a listing
can outlive its row (purge_dead_rows removes brand-blocked rows but a created listing may remain). Sweeps every
listing (listing_sweep.sweep), matches the listing's product name against the denylist (brand_denylist.mentions -
any mention anywhere in the name counts here, this is a report for a human, not a removal decision) and writes
brand_listings.csv (sku, opc, product name, price, stock) plus brand_listing_skus.txt. Touches nothing.
Env: BRANDS (brands separated by |; empty = the store's blocklist)."""
import csv
import os

import brand_denylist
import listing_sweep
from onbuy_client import OnBuyClient

BRANDS = [b.strip() for b in (os.getenv("BRANDS") or "").split("|") if b.strip()]
LISTED = brand_denylist.compile_names([(b, [b]) for b in BRANDS]) if BRANDS else brand_denylist.names()


def main():
    onbuy = OnBuyClient()
    onbuy.authenticate()
    listings, short, _meta, pages = listing_sweep.sweep(onbuy)
    print(f"swept {len(listings)} listings over {pages} pages (short pages after re-fetch: {len(short)})")
    print("brands: " + (", ".join(n for n, _ in LISTED) or "(none)"))

    hits = []
    for it in listings:
        name = str(it.get("product_name") or it.get("name") or "").strip()
        which = brand_denylist.mentions(name, LISTED)
        if not which:
            continue
        hits.append({"sku": str(it.get("sku") or ""), "opc": str(it.get("opc") or ""),
                     "which": which, "price": it.get("price"), "stock": it.get("stock"),
                     "status": str(it.get("status") or ""), "name": name[:120]})

    print(f"\nBRAND LISTINGS: {len(hits)}")
    for h in hits[:400]:
        print(f"   {h['sku']} | {h['which']} | stock {h['stock']} | {h['price']} | {h['status'] or '-'} | {h['name']}")

    with open("brand_listing_skus.txt", "w", encoding="utf-8") as fh:
        fh.write("\n".join(h["sku"] for h in hits) + ("\n" if hits else ""))
    with open("brand_listings.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["sku", "opc", "which", "price", "stock", "status", "name"])
        w.writeheader()
        w.writerows(hits)
    print(f"wrote brand_listing_skus.txt ({len(hits)} SKUs) and brand_listings.csv")


if __name__ == "__main__":
    main()
