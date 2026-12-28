"""CSV parsing, cleaning, validation and duplicate detection."""
import csv
import io
import re
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

MAX_BYTES = 1_000_000
MAX_ROWS = 5000
FIELDS = ("date", "description", "amount", "type", "category", "debit", "credit")
ALIASES = {
    "date": ("date", "txn date", "transaction date", "value date"),
    "description": ("description", "narration", "particulars", "details", "remarks", "note"),
    "amount": ("amount", "amount (inr)", "value"),
    "type": ("type", "dr/cr", "transaction type"),
    "category": ("category", "head"),
    "debit": ("debit", "withdrawal", "withdrawals", "paid out"),
    "credit": ("credit", "deposit", "deposits", "paid in"),
}


class CsvError(ValueError):
    pass


def read_csv(content: str) -> tuple[list[str], list[dict]]:
    if len(content.encode()) > MAX_BYTES:
        raise CsvError("File is larger than 1 MB.")
    if "\x00" in content:
        raise CsvError("This looks like a binary file. Upload a plain CSV.")
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    try:
        headers = [h.strip() for h in (reader.fieldnames or [])]
        if len(headers) < 2 or len(set(headers)) != len(headers) or "" in headers:
            raise CsvError("The first row must contain at least two unique, non-empty column names.")
        reader.fieldnames = headers
        rows = [r for r in reader if any(isinstance(v, str) and v.strip() for v in r.values())]
    except csv.Error as exc:
        raise CsvError(f"Could not read the CSV: {exc}") from exc
    if not rows:
        raise CsvError("The file has no data rows.")
    if len(rows) > MAX_ROWS:
        raise CsvError(f"A file can have at most {MAX_ROWS} rows.")
    return headers, rows


def suggest_mapping(headers: list[str]) -> dict:
    lower = {h.lower(): h for h in headers}
    return {f: next((lower[a] for a in ALIASES[f] if a in lower), None) for f in FIELDS}


def parse_date(text: str, day_first: bool) -> date:
    text = text.strip()
    short = ["%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"] if day_first else \
            ["%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%m-%d-%y"]
    for fmt in ["%Y-%m-%d", "%Y/%m/%d", *short, "%d %b %Y", "%d-%b-%Y", "%d-%b-%y"]:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date '{text[:30]}'")


def parse_amount(text: str) -> int:
    """Return signed paise. Accepts ₹, Rs, commas, (negatives)."""
    s = re.sub(r"(?i)₹|inr|rs\.?|,|\s", "", text.strip())
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        value = Decimal(s)
    except InvalidOperation as exc:
        raise ValueError(f"invalid amount '{text[:30]}'") from exc
    if not value.is_finite() or abs(value) > Decimal("1000000000"):
        raise ValueError(f"amount out of range '{text[:30]}'")
    return int((value * 100).quantize(Decimal(1)))


def dup_key(row: dict) -> tuple:
    return (row["date"], row["type"], row["amount"], " ".join(row["description"].lower().split()))


def process(content: str, mapping: dict, day_first: bool, existing: list[dict], today: date) -> dict:
    headers, raw = read_csv(content)
    chosen = {k: v for k, v in mapping.items() if k in FIELDS and v}
    if any(v not in headers for v in chosen.values()):
        raise CsvError("A mapped column does not exist in the file.")
    if "date" not in chosen or not ({"amount", "debit", "credit"} & chosen.keys()):
        raise CsvError("Map a date column and either an amount or debit/credit columns.")
    seen = Counter(dup_key(t) for t in existing)
    in_file: set = set()
    valid, errors = [], []
    for number, row in enumerate(raw, start=2):
        def get(field_name):
            return (row.get(chosen.get(field_name, "")) or "").strip()
        try:
            when = parse_date(get("date"), day_first)
            if when > today:
                raise ValueError("date is in the future (add it under Scheduled instead)")
            debit, credit = get("debit"), get("credit")
            if debit or credit:
                out = abs(parse_amount(debit)) if debit not in ("", "-") else 0
                inc = abs(parse_amount(credit)) if credit not in ("", "-") else 0
                if bool(out) == bool(inc):
                    raise ValueError("exactly one of debit or credit must have a value")
                amount, kind = (inc, "income") if inc else (out, "expense")
            else:
                signed = parse_amount(get("amount"))
                word = get("type").lower().rstrip(".")
                if word in ("income", "credit", "cr", "in", "deposit", "sale"):
                    kind = "income"
                elif word in ("expense", "debit", "dr", "out", "withdrawal", "payment"):
                    kind = "expense"
                elif word:
                    raise ValueError(f"unknown type '{word[:20]}'")
                else:
                    kind = "expense" if signed < 0 else "income"
                amount = abs(signed)
            if not amount:
                raise ValueError("amount is zero")
            description = " ".join(get("description").lstrip("'").split())[:200]
            category = " ".join(get("category").split())[:40].title() or \
                ("Sales" if kind == "income" else "Other")
            item = {"row": number, "date": when.isoformat(), "type": kind, "amount": amount,
                    "category": category, "description": description}
            key = dup_key(item)
            if seen[key] > 0:
                item["duplicate"] = "Already recorded"
                seen[key] -= 1
            elif key in in_file:
                item["duplicate"] = "Repeated in file"
            else:
                item["duplicate"] = None
            in_file.add(key)
            valid.append(item)
        except ValueError as exc:
            errors.append({"row": number, "message": str(exc)})
    return {"rows": valid, "errors": errors}
