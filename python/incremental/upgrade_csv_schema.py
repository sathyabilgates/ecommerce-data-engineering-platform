import os as portfolio_os
from pathlib import Path as PortfolioPath
import pandas as pd
from pathlib import Path

base = PortfolioPath(__file__).resolve().parents[1]

valid_dir = base / "output" / "valid"
mapping_dir = base / "incremental" / "key_mapping"
output_dir = base / "incremental" / "upgraded"

output_dir.mkdir(parents=True, exist_ok=True)

configs = [
    ("order_items", ["order_id", "product_id"],
     "order_item_id", 19843),

    ("payments", ["order_id"],
     "payment_id", 10000),

    ("delivery", ["order_id"],
     "delivery_id", 10000)
]

for table, keys, id_col, expected in configs:

    source = pd.read_csv(
        valid_dir / f"{table}_valid.csv",
        dtype=str,
        keep_default_na=False
    )

    mapping = pd.read_csv(
        mapping_dir / f"{table}_key_mapping.csv",
        dtype=str,
        keep_default_na=False
    )

    result = source.merge(
        mapping,
        on=keys,
        how="outer",
        validate="one_to_one",
        indicator=True
    )

    if not result["_merge"].eq("both").all():
        raise ValueError(f"{table}: Key mapping mismatch")

    result = result.drop(columns=["_merge"])

    if len(result) != expected:
        raise ValueError(f"{table}: Record count mismatch")

    if result[id_col].isna().any():
        raise ValueError(f"{table}: NULL source IDs")

    if result[id_col].str.strip().eq("").any():
        raise ValueError(f"{table}: Empty source IDs")

    if result[id_col].duplicated().any():
        raise ValueError(f"{table}: Duplicate source IDs")

    result.to_csv(
        output_dir / f"{table}_valid.csv",
        index=False
    )

    print(f"{table.upper()}:")
    print(f"  Records: {len(result)}")
    print(f"  Columns: {len(result.columns)}")
    print("  Validation: PASS")

print("\nCSV schema upgrade completed!")
