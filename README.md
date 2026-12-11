# Shipment Data Cleaning and Validation

A Python script that cleans a messy shipment export, checks the records for logic errors, and reconciles them against a packing manifest.

## How it works
1. **Load everything as text** (`dtype=str`), so pandas doesn't guess types and drop details like the leading zero in a postal code
2. **Trim whitespace and turn placeholders** (`TBD`, `N/A`, `-`) into real missing values
3. **Standardize text:** tracking numbers to upper case, carrier names (`dhl express`, `Fed Ex`, `u.p.s.`) to DHL, FedEx, or UPS by stripping punctuation and mapping, and status codes (`DLVD`, `delivered`) to Delivered, In Transit, or Pending
4. **Fix numbers and units:** weights in kg, lb, lbs, or g are converted to kg, zero and negative weights become missing, and currency strings like `$1,200.50` become numbers
5. **Parse dates** in mixed formats and pad postal codes to 5 digits
6. **Remove duplicate tracking numbers,** keeping the most complete record
7. **Logic checks:** delivery before shipping, delivered with no delivery date, a delivery date but not delivered, missing destination, bad weight, and unknown carrier. Transit days are calculated and blanked if negative
8. **Manifest check:** compares the units declared on each shipment with the total quantity on the manifest (OK, UNITS MISMATCH, NO MANIFEST, or ORPHAN MANIFEST for a manifest with no matching shipment)
9. **Quality report and exports:** the clean shipments, the shipments needing review, and the manifest exceptions

## Example results (sample data)

12 rows received, 1 duplicate removed, 11 shipments left.

| Cleaning example | Before | After |
|------------------|--------|-------|
| Tracking number | ` us1001 ` | US1001 |
| Carrier | `dhl express`, `u.p.s.` | DHL, UPS |
| Status | `DLVD` | Delivered |
| Weight | 30 lb, 8000 g | 13.61 kg, 8.00 kg |
| Declared value | `$1,200.50` | 1200.5 |
| Postal code | `2134` | 02134 |
| Date | `05 Jan 2024` | 2024-01-05 |

**Shipments needing review (6 of 11):**

| Tracking no. | Problem |
|--------------|---------|
| US1004 | Delivery date is before the ship date |
| US1005 | Missing destination |
| US1006 | Bad weight (-5 kg) |
| US1007 | Bad weight (0 kg) |
| US1008 | Marked delivered, but no delivery date |
| US1009 | Has a delivery date, but still "In Transit" |

**Manifest check:** 9 OK, 1 units mismatch (US1003 declares 2 units but the manifest has 1), 1 shipment with no manifest (US1005), and 1 manifest with no shipment (US1099).

The duplicate was US1001, which appeared twice: once "In Transit" with no delivery date, and once "Delivered" on 2024-01-09. The more complete record was kept.

## How to run
```bash
python shipment_cleaning.py
```
This creates `shipments_clean.csv`, `shipments_exceptions.csv`, and `manifest_exceptions.csv` in the same folder when run.

## What I learned
- Loading with `dtype=str` and converting each column deliberately
- Normalizing messy categories: lower case, strip punctuation with a regular expression, then map with a dictionary
- Converting units with a lookup dictionary and vectorized multiplication
- Cleaning currency text with a regular expression and `pd.to_numeric(errors="coerce")`
- Parsing mixed date formats with `format="mixed"`, and padding codes with `zfill()`
- Cleaning *before* removing duplicates, so records that only differ in formatting match
- Choosing which duplicate to keep with a completeness score (`notnull().sum(axis=1)`)
- Building a table of True/False issue flags (one column per rule), summing it into an issue count, and listing each row's problems
- Calculating flags *before* blanking invalid values, so the problem is recorded
- Reconciling against a second source with an outer merge and `indicator=True`

## Limitations
- **Sample data only.** All shipments are fictional.
- The duplicate rule keeps the *most complete* record, which isn't always the most recent one.
- A carrier or status that isn't in the mapping becomes missing. Unknown carriers are flagged, but an unknown status on its own is not.
- `bad_weight` covers missing, zero, negative, and unknown-unit weights together.
- Dates written as numbers (like 05/01/2024) are read month-first.
- Padding postal codes to 5 digits assumes US ZIP codes.
- The manifest check compares total units only, not individual SKUs.

## Dependencies
Requires pandas and NumPy:
```bash
pip install pandas numpy
```
