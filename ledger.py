"""Exact invoice matching for one deposit and up to 32 open invoices."""
from bisect import bisect_left
from dataclasses import dataclass
import json
import re
import sys

LIMIT = 32768


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated JSON field")
        result[key] = value
    return result


def cents(value):
    if not isinstance(value, str) or not re.fullmatch(r"(0|[1-9][0-9]{0,11})\.[0-9]{2}", value):
        raise ValueError('Amounts must be positive strings like "10.05" with up to 12 whole digits')
    number = int(value.replace(".", ""))
    if number == 0:
        raise ValueError("Zero amount")
    return number


def parse(raw):
    if len(raw) > LIMIT:
        raise ValueError("Input exceeds 32768 bytes")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("Expected a UTF-8 JSON document without a BOM") from error
    if type(data) is not dict or data.keys() != {"deposit", "invoices", "currency"}:
        raise ValueError("Expected exactly currency, deposit and invoices")
    if data["currency"] not in ("MXN", "USD", "EUR"):
        raise ValueError("Choose one currency from MXN, USD or EUR")
    invoices = data["invoices"]
    if type(invoices) is not dict or not 1 <= len(invoices) <= 32:
        raise ValueError("Provide an object with 1 to 32 invoices")
    if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}", key) for key in invoices):
        raise ValueError("Use short ASCII invoice IDs starting with a letter or digit")
    return data["currency"], cents(data["deposit"]), {k: cents(invoices[k]) for k in sorted(invoices)}


@dataclass
class Group:
    count: int
    always: int
    ever: int
    examples: tuple

    def merge(self, other):
        self.count += other.count
        self.always &= other.always
        self.ever |= other.ever
        if len(self.examples) < 2:
            self.examples += other.examples[:2 - len(self.examples)]


def groups(items):
    # One bit per invoice. Equal prices still represent distinct choices.
    table = {0: Group(1, 0, 0, (0,))}
    for index, value in items:
        bit = 1 << index
        # Snapshot derived states first so no invoice can be spent twice.
        extra = {s + value: Group(g.count, g.always | bit, g.ever | bit,
                                  tuple(m | bit for m in g.examples))
                 for s, g in table.items()}
        for amount, group in extra.items():
            if amount in table:
                table[amount].merge(group)
            else:
                table[amount] = group
    return table


def money(n):
    return f"{n // 100}.{n % 100:02d}"


def reconcile(raw):
    currency, target, ledger = parse(raw)
    items = list(enumerate(ledger.values()))
    mid = len(items) // 2
    left, right = groups(items[:mid]), groups(items[mid:])
    keys = sorted(right)
    result = Group(0, (1 << len(items)) - 1, 0, ())
    below, above = 0, None
    for total, a in left.items():
        need = target - total
        if need in right:
            b = right[need]
            witnesses = tuple(x | y for x in a.examples for y in b.examples)[:2]
            result.merge(Group(a.count * b.count, a.always | b.always, a.ever | b.ever, witnesses))
        elif not result.count:
            pos = bisect_left(keys, need)
            if pos:
                below = max(below, total + keys[pos - 1])
            if pos < len(keys):
                candidate = total + keys[pos]
                if above is None or candidate < above:
                    above = candidate

    def names(mask):
        return [key for i, key in enumerate(ledger) if mask & (1 << i)]

    out = dict(currency=currency, deposit=money(target), matches=result.count)
    if not result.count:
        return dict(out, status="unmatched", nearest_lower=money(below) if below else None,
                    nearest_higher=money(above) if above else None)
    return dict(out, status="unique" if result.count == 1 else "ambiguous",
                required=names(result.always), possible_only=names(result.ever ^ result.always),
                excluded=names(~result.ever), examples=[names(m) for m in result.examples])


def main():
    try:
        print(json.dumps(reconcile(sys.stdin.buffer.read(LIMIT + 1)), indent=2))
    except (ValueError, OSError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
