"""Move a supplier URL out of the Title column into Supplier URL (user paste gone one column wide,
2026-12-05: GTV Amazon rows 5254+ held the Amazon link in Title with Supplier URL empty, so every
sync skipped them as "no supplier link" and they never ran).

Only a row INSIDE the given range whose Supplier URL is EMPTY and whose Title looks like an Amazon
or eBay link is touched: Supplier URL = the normalised link, Title = "" (the sync writes the real
product title on its first visit). Everything else is left exactly as it is.

Env: TAB (default Amazon), ROWS (e.g. 5254-5506), DRY_RUN (default 1), SHEET_NAME.
"""
import json
import os
import re

import gspread
from oauth2client.service_account import ServiceAccountCredentials

from retry_utils import with_retry

DRY_RUN = (os.getenv("DRY_RUN") or "1").strip().lower() not in ("0", "no", "false", "")
TAB = (os.getenv("TAB") or "Amazon").strip()
ROWS = (os.getenv("ROWS") or "").strip()
SHEET_NAME = os.getenv("SHEET_NAME") or "OnBuy_Feed_Master"
LINK = re.compile(r"(?:https?://)?(?:www\.)?(amazon\.(?:co\.uk|com|de)|ebay\.(?:co\.uk|com))/\S+", re.IGNORECASE)


def parse_rows(spec):
    m = re.fullmatch(r"(\d+)-(\d+)", spec)
    if not m:
        raise SystemExit(f"ROWS must be like 5254-5506, got {spec!r}")
    lo, hi = int(m.group(1)), int(m.group(2))
    if lo < 2 or hi < lo:
        raise SystemExit(f"bad range {spec!r}")
    return lo, hi


def normalise(link):
    link = link.strip()
    if not link.lower().startswith(("http://", "https://")):
        link = "https://" + link.lstrip("/")
    return link


def a1(col_index):
    out = ""
    n = col_index + 1
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def main():
    lo, hi = parse_rows(ROWS)
    creds = ServiceAccountCredentials.from_json_keyfile_dict(
        json.loads(os.environ["GOOGLE_CREDENTIALS"]),
        ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"])
    ws = with_retry(lambda: gspread.authorize(creds).open(SHEET_NAME).worksheet(TAB), what="tab open", max_attempts=3)
    headers = [str(h).strip() for h in with_retry(lambda: ws.row_values(1), what="headers", max_attempts=3)]
    col = {h: i for i, h in enumerate(headers) if h}
    for need in ("SKU", "Supplier URL", "Title"):
        if need not in col:
            raise SystemExit(f"tab {TAB!r} lacks column {need!r}")

    values = with_retry(ws.get_all_values, what="tab read", max_attempts=3)
    updates, held = [], []
    for n in range(lo, min(hi, len(values)) + 1):
        r = values[n - 1]

        def cell(name):
            i = col[name]
            return str(r[i]).strip() if i < len(r) else ""

        sku, url, title = cell("SKU"), cell("Supplier URL"), cell("Title")
        if not sku or url:
            continue
        if not title:
            continue
        if LINK.fullmatch(title):
            updates.append((n, sku, normalise(title)))
        elif "amazon" in title.lower() or "ebay" in title.lower():
            held.append((n, sku, title[:60]))

    print(f"rows {lo}-{hi} on {TAB!r}: {len(updates)} row(s) get their link moved Title -> Supplier URL; {len(held)} held (title not a clean link)")
    for n, sku, t in held:
        print(f"  held row {n} SKU {sku}: {t!r}")
    for n, sku, link in updates[:10]:
        print(f"  row {n} SKU {sku}: {link[:70]}")
    if DRY_RUN:
        print("DRY RUN - nothing written.")
        return
    if updates:
        url_col, title_col = a1(col["Supplier URL"]), a1(col["Title"])
        batch = []
        for n, _sku, link in updates:
            batch.append({"range": f"{url_col}{n}", "values": [[link]]})
            batch.append({"range": f"{title_col}{n}", "values": [[""]]})
        with_retry(lambda: ws.batch_update(batch, value_input_option="RAW"), what="batch update", max_attempts=3)
    print(f"MOVED {len(updates)} link(s) into Supplier URL (titles cleared - the sync writes them on its first visit).")


if __name__ == "__main__":
    main()
