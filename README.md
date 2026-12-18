# LedgerLens
**Code Olympics Winter Championship 2026 · Precision**

A customer pays 107.00. One bill is 100.00 and two others are 40.00 and 60.00. Which bills can you mark paid? If there is a fourth bill for 7.00, only that bill appears in every explanation. LedgerLens shows the evidence before anyone edits the books.

## Run offline
Python 3.10+ with its standard library. From the repository root in a POSIX shell:

```sh
python3 ledger.py < demo.json
python3 -m unittest -v
```

The downloadable build runs as `python3 LedgerLens.pyz < demo.json`. Rebuild with `python3 build.py`. The input stays local. The program never updates a ledger.

## Contract
Pass one UTF-8 JSON object through standard input, at most 32,768 bytes, without a byte order mark. Use the three fields in this example.

```json
{"currency":"MXN","deposit":"107.00","invoices":{"setup":"7.00","A":"40.00","B":"60.00","C":"100.00","D":"300.00"}}
```

Use MXN, USD or EUR. One currency per run. Give 1–32 unique IDs, each starting with an ASCII letter or digit, followed by up to 39 ASCII letters, digits, dots, underscores or hyphens. IDs are case sensitive. Each amount is a positive string with exactly two decimals, through 999999999999.99, without redundant leading zeros. Duplicate fields and invalid input return a JSON error on stderr and exit code 2.

A valid request exits 0. Each invoice can be used at most once. Only whole invoices count. No refunds, partial payments, fees or exchange conversions. The model assumes the invoice list is complete and a payment corresponds to a nonempty subset of it. Real payments can violate these assumptions.

* **unique** gives the one matching set.
* **ambiguous** gives the exact count and two distinct examples. The required, possible_only and excluded lists summarize **all** matches. In the demo, setup is required, A/B/C are optional, and D is excluded.
* **unmatched** gives the nearest achievable lower and higher nonempty totals. A missing side is null. A near match never counts as payment.

## Why this works
1. Convert money strings directly to integer cents. Sort IDs once so reordering the input cannot change which examples appear.
2. Split the invoices into halves. Give each a bit in an integer. For each half start with the empty set, then add one invoice to a snapshot of every existing group. The old groups omit the new invoice and the new groups include it, so every subset is visited exactly once before compression.
3. Each subtotal stores a count, the intersection and union of its subsets, and up to two example masks. Combining alternatives adds counts, ANDs intersections and ORs unions. A group of millions of matches only needs two examples.
4. For every left subtotal, look up its complement on the right. Every pair of matching groups forms a Cartesian product on disjoint IDs. Multiply counts and OR the two halves' required bits. Merge all these products as alternatives. A bit in the union but outside the intersection can occur but is never mandatory.
5. If nothing matches, binary search in the sorted right totals for each complement. Only the neighbors can improve the global bounds. Zero is excluded from the lower bound.

For each half at most 65,536 subsets exist. With n invoices and m = 2^ceil(n/2), time is O(n m) with expected constant-time dictionary lookups and space is O(m). The cap prevents unbounded search.

## Verification
The tests use an independent exhaustive combinations oracle on all ordered price lists of length 1–4 with prices of 1–4 cents and every positive target through one cent above the total. They also check 500 seeded cases, reordered input, fractional amounts, non-reuse, maximum values, invalid encodings, duplicate IDs, malformed inputs and the CLI error channel. Two 32-invoice cases exercise 601,080,390 exact matches and all distinct subset sums.

## AI disclosure
OpenAI ChatGPT with Codex designed and generated the implementation, tests, build and documentation and ran the checks under the entrant's direction. All sample data is synthetic.
