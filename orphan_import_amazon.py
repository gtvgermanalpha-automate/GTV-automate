"""Append NAMED orphan listings as rows of the Amazon tab (user 2026-12-05: "Paste GTV's without alphabet
orphans into Amazon tab ... out of stock on onbuy for now till i add the links").

Each list line is  sku|price|title  (from the orphan scan). The new row gets SKU, Title, Selling Price and
Stock 0; Sync Status says what it is and what is missing. No Supplier URL is set, so the sync skips the row
(bucket "no supplier link") until the user fills the link - then the row prices and adopts the existing
listing like any other. import_missing_listings.py is NOT this tool: it sweeps every live listing, compares
against Sheet1 only and appends there - wrong tab and no filter for this job.

Skipped, never appended: a SKU already on ANY product tab (comma-stripped match, both tabs), a protected SKU,
a duplicate inside the list itself. Appends use table_range="A1" in one chunk (the bare-append column-drift
gotcha, 2026-08-12).

Env: LIST_FILE (lines "sku|price|title"), DRY_RUN (default 1), TAB (default "Amazon"), SHEET_NAME.
"""
import json
import os
from datetime import datetime, timedelta, timezone

import gspread
from oauth2client.service_account import ServiceAccountCredentials

import held_skus
from retry_utils import with_retry

DRY_RUN = (os.getenv("DRY_RUN") or "1").strip().lower() not in ("0", "no", "false", "")
LIST_FILE = (os.getenv("LIST_FILE") or "").strip()
TAB = (os.getenv("TAB") or "Amazon").strip()
SHEET_NAME = os.getenv("SHEET_NAME") or "OnBuy_Feed_Master"
PK_TZ = timezone(timedelta(hours=5))
STATUS = f"Orphan import {datetime.now(PK_TZ).strftime('%Y-%m-%d')} - stock held at 0, add the supplier link"


def load_list(path):
    out, seen = [], set()
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split("|", 2)
            if len(parts) < 3 or not parts[0].strip():
                raise SystemExit(f"bad line (want sku|price|title): {line!r}")
            sku = parts[0].strip()
            if sku in seen:
                continue
            seen.add(sku)
            out.append((sku, parts[1].strip(), parts[2].strip()))
    return out


def tab_skus(ws):
    headers = [str(h).strip() for h in with_retry(lambda: ws.row_values(1), what=f"{ws.title} header", max_attempts=3)]
    if "SKU" not in headers:
        return set()
    col = with_retry(lambda: ws.col_values(headers.index("SKU") + 1), what=f"{ws.title} SKU column", max_attempts=3)
    return {str(v).replace(",", "").strip() for v in col[1:] if str(v).strip()}


def main():
    if not LIST_FILE:
        raise SystemExit("LIST_FILE is required")
    items = load_list(os.path.join(os.path.dirname(os.path.abspath(__file__)), LIST_FILE))
    protected = held_skus.load_skus(os.path.join(os.path.dirname(os.path.abspath(__file__)), held_skus.PROTECTED_FILE))

    creds = ServiceAccountCredentials.from_json_keyfile_dict(
        json.loads(os.environ["GOOGLE_CREDENTIALS"]),
        ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"])
    book = with_retry(lambda: gspread.authorize(creds).open(SHEET_NAME), what="sheet open", max_attempts=3)
    ws = with_retry(lambda: book.worksheet(TAB), what=f"tab {TAB}", max_attempts=3)
    headers = [str(h).strip() for h in with_retry(lambda: ws.row_values(1), what="headers", max_attempts=3)]
    col = {h: i for i, h in enumerate(headers) if h}
    for need in ("SKU", "Title", "Selling Price (£)", "Stock", "Sync Status"):
        if need not in col:
            raise SystemExit(f"tab {TAB!r} lacks column {need!r} - headers: {headers}")

    existing = set()
    for w in with_retry(lambda: book.worksheets(), what="worksheets", max_attempts=3):
        if w.title.lower() in ("sheet1", "amazon", "germany"):
            existing |= tab_skus(w)

    rows, skipped = [], []
    for sku, price, title in items:
        if sku.replace(",", "").strip() in existing:
            skipped.append((sku, "already on a product tab"))
        elif held_skus.is_held(sku, protected):
            skipped.append((sku, "protected"))
        else:
            row = [""] * len(headers)
            row[col["SKU"]] = sku
            row[col["Title"]] = title
            row[col["Selling Price (£)"]] = price
            row[col["Stock"]] = 0
            row[col["Sync Status"]] = STATUS
            rows.append(row)

    print(f"list: {len(items)} | to append to {TAB!r}: {len(rows)} | skipped: {len(skipped)}")
    for sku, why in skipped:
        print(f"  skipped {sku}: {why}")
    for r in rows[:10]:
        print(f"  row: {r[col['SKU']]} | {r[col['Title']][:50]} | {r[col['Selling Price (£)']]}")
    if DRY_RUN:
        print("DRY RUN - nothing written.")
        return
    if rows:
        with_retry(lambda: ws.append_rows(rows, value_input_option="RAW", table_range="A1"),
                   what="append rows", max_attempts=3)
    print(f"APPENDED {len(rows)} row(s) to {TAB!r} with stock 0.")


if __name__ == "__main__":
    main()
