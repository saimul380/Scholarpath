# Data guide: how a record is made

Every record in `data/programmes.json` and `data/scholarships.json` must have:

- `sources`: at least one official URL, with the date you read it (`retrieved`). University, government or
  scholarship-provider pages only. No blogs, forums or consultancy sites.
- `last_verified`: the date someone compared the record with the official page.
- `status`:
  - `verified`: checked against the official page for the intake in `intake`
  - `previous_cycle`: real data, but from an earlier intake (typical until the 2027 calls are published)
  - `needs_details`: we know it exists; conditions not collected yet
  - `draft`: collected, not yet checked by hand

## Rules

1. **Never fill a gap with a guess.** If a fee, minimum score or deadline is not on the page, use `null` and say why
   in the `note`. The tools turn `null` into "unknown" or "could not price".
2. **Numbers are copied, not interpreted.** Write the currency exactly as the page does (EUR, USD, CAD, AUD, NOK, DKK).
3. **CGPA** is stored on a 4.0 scale in `min_cgpa_4`. If the page uses another scale, put the original in `cgpa_note`.
4. **Programme ids** start with the country code: `IT-PI-01`, `DE-TUM-01`. Scholarship ids start with `SCH-`.
5. **Contact emails** must come from the official page (the email tool only sends to the address in the record).
6. After editing, run `uv run python scripts/validate_data.py` and `uv run pytest -q`.

## Batch plan

Collect in tiers (see proposal, section 8): first 3 deep programmes per country (24), then fill to 10 per country
with the core fields only. Each batch is spot-checked by hand: open the official page for at least 1 record in 5
and compare tuition, deadline and English requirement. Change `status` to `verified` only after that check.
