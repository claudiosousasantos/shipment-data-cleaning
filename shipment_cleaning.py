import io
import numpy as np
import pandas as pd

shipments_csv = '''tracking_no,carrier,origin,destination,ship_date,delivery_date,status,weight,weight_unit,declared_value,postal_code,units_declared
 us1001 ,DHL,Chicago,Boston,2024-01-05,,In Transit,12.5,kg,"$1,200.50",2134,5
US1002,dhl express,Chicago,New York,05 Jan 2024,2024-01-08,DLVD,30,lb,$850.00,10001,3
US1003,FedEx,Dallas,Miami,2024/01/06,TBD,In Transit,8000,g,$300,33101,2
US1004,Fed Ex,Dallas,Atlanta,2024-01-07,2024-01-06,delivered,15,KG,"$1,000.00",30301,4
US1005,UPS,Seattle,,2024-01-07,,Pending,22,lbs,$450.00,98101,1
US1006,u.p.s.,Seattle,Denver,"Jan 8, 2024",2024-01-12,Delivered,-5,kg,$700.00,80201,2
US1001,DHL,Chicago,Boston,2024-01-05,2024-01-09,Delivered,12.5,kg,"$1,200.50",02134,5
US1007,DHL,Houston,Phoenix,2024-01-09,2024-01-13,Delivered,0,kg,$120.00,85001,1
US1008,FedEx,Boston,Chicago,2024-01-10,,Delivered,5,kg,$90.00,60601,1
US1009,UPS,Miami,Dallas,2024-01-10,2024-01-11,In Transit,9,kg,$150.00,75201,2
US1010,DHL,Denver,Seattle,2024-01-11,2024-01-15,Delivered,20,lb,"$2,000.00",98101,6
US1011,FedEx,Los Angeles,San Francisco,2024-01-12,2024-01-14,Delivered,3,kg,$60.00,94105,1
'''

manifest_csv = '''tracking_no,sku,qty
US1001,SKU-A,3
US1001,SKU-B,2
US1002,SKU-A,3
US1003,SKU-C,1
US1004,SKU-B,4
US1006,SKU-D,2
us1007,SKU-A,1
US1008,SKU-E,1
US1009,SKU-C,2
US1010,SKU-A,3
US1010,SKU-F,3
US1011,SKU-B,1
US1099,SKU-A,2
'''

# ---------- 1. Load everything as text ----------
raw = pd.read_csv(io.StringIO(shipments_csv), dtype=str)
df = raw.copy()
rows_received = len(df)

# ---------- 2. Whitespace and placeholders ----------
for col in df.columns:
    df[col] = df[col].str.strip()

placeholders = ["TBD", "N/A", "n/a", "NA", "-", "?"]
df = df.replace(placeholders, np.nan)

# ---------- 3. Standardize text ----------
df["tracking_no"] = df["tracking_no"].str.upper()

carrier_key = df["carrier"].str.lower().str.replace(r"[^a-z0-9]", "", regex=True)
carrier_map = {"dhl": "DHL", "dhlexpress": "DHL", "fedex": "FedEx", "ups": "UPS"}
df["carrier"] = carrier_key.map(carrier_map)

status_map = {"delivered": "Delivered", "dlvd": "Delivered", "in transit": "In Transit", "pending": "Pending"}
df["status"] = df["status"].str.lower().map(status_map)

# ---------- 4. Numbers and units ----------
df["weight"] = pd.to_numeric(df["weight"], errors="coerce")
unit_factor = {"kg": 1.0, "kgs": 1.0, "lb": 0.45359237, "lbs": 0.45359237, "g": 0.001}
factor = df["weight_unit"].str.lower().map(unit_factor)
df["weight_kg"] = (df["weight"] * factor).round(2)
df.loc[df["weight_kg"] <= 0, "weight_kg"] = np.nan

df["declared_value"] = pd.to_numeric(df["declared_value"].str.replace(r"[$,]", "", regex=True), errors="coerce")
df["units_declared"] = pd.to_numeric(df["units_declared"], errors="coerce")

# ---------- 5. Dates and postal codes ----------
for col in ["ship_date", "delivery_date"]:
    df[col] = pd.to_datetime(df[col], format="mixed", errors="coerce")

df["postal_code"] = df["postal_code"].str.zfill(5)

# ---------- 6. Duplicates: keep the most complete record ----------
df["completeness"] = df.notnull().sum(axis=1)
df = df.sort_values("completeness", ascending=False)
df = df.drop_duplicates(subset="tracking_no", keep="first")
df = df.drop(columns=["completeness"]).sort_values("tracking_no").reset_index(drop=True)
duplicates_removed = rows_received - len(df)

# ---------- 7. Logic checks ----------
df["transit_days"] = (df["delivery_date"] - df["ship_date"]).dt.days

issues = pd.DataFrame(index=df.index)
issues["delivery_before_ship"] = df["transit_days"] < 0
issues["delivered_no_date"] = (df["status"] == "Delivered") & df["delivery_date"].isnull()
issues["date_but_not_delivered"] = (df["status"] != "Delivered") & df["delivery_date"].notnull()
issues["missing_destination"] = df["destination"].isnull()
issues["bad_weight"] = df["weight_kg"].isnull()
issues["unknown_carrier"] = df["carrier"].isnull()

df["issue_count"] = issues.sum(axis=1)
df.loc[df["transit_days"] < 0, "transit_days"] = np.nan

print(f"Rows received: {rows_received} | duplicates removed: {duplicates_removed} | clean rows: {len(df)}")
print("\nISSUES FOUND")
print(issues.sum())

print("\nSHIPMENTS NEEDING REVIEW")
for idx in df[df["issue_count"] > 0].index:
    problems = issues.loc[idx][issues.loc[idx]].index.tolist()
    print(f"  {df.loc[idx, 'tracking_no']}: {', '.join(problems)}")

# ---------- 8. Check against the manifest ----------
manifest = pd.read_csv(io.StringIO(manifest_csv))
manifest["tracking_no"] = manifest["tracking_no"].str.strip().str.upper()

manifest_totals = manifest.groupby("tracking_no").agg(
    manifest_lines=("sku", "count"),
    manifest_units=("qty", "sum"),
).reset_index()

check = pd.merge(df[["tracking_no", "units_declared"]], manifest_totals,
                 on="tracking_no", how="outer", indicator=True)


def manifest_status(row):
    if row["_merge"] == "left_only":
        return "NO MANIFEST"
    elif row["_merge"] == "right_only":
        return "ORPHAN MANIFEST"
    elif row["units_declared"] != row["manifest_units"]:
        return "UNITS MISMATCH"
    else:
        return "OK"


check["manifest_check"] = check.apply(manifest_status, axis=1)

print("\nMANIFEST CHECK")
print(check["manifest_check"].value_counts())
print(check[check["manifest_check"] != "OK"][["tracking_no", "units_declared", "manifest_units", "manifest_check"]])

# ---------- 9. Quality report and export ----------
print("\nMISSING VALUES (%)")
print((df.isnull().mean() * 100).round(1)[lambda s: s > 0])

df.to_csv("shipments_clean.csv", index=False)
df[df["issue_count"] > 0].to_csv("shipments_exceptions.csv", index=False)
check[check["manifest_check"] != "OK"].to_csv("manifest_exceptions.csv", index=False)