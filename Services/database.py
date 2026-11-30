# Services/database.py
import os
import sqlite3
import pandas as pd
from Services.etl import EXPECTED_COLS, NUMERIC_COLS, data_quality_check, normalize_datetime

DB_PATH = "Storage/GHG_Database.db"
TABLE_NAME = "ghg_data"
DEDUP_KEYS = ["Date", "Station"]


def get_connection() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return sqlite3.connect(DB_PATH, timeout=30)


def load_data() -> pd.DataFrame:
    conn = get_connection()
    try:
        df = pd.read_sql(f"SELECT * FROM {TABLE_NAME}", conn)
        if df.empty:
            return pd.DataFrame(columns=EXPECTED_COLS)

        for col in EXPECTED_COLS:
            if col not in df.columns:
                df[col] = pd.NA

        df["Date"] = normalize_datetime(df["Date"])
        df = df.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
        return df[EXPECTED_COLS]
    except Exception:
        return pd.DataFrame(columns=EXPECTED_COLS)
    finally:
        conn.close()


def save_data(df: pd.DataFrame) -> int:
    """บันทึกข้อมูลที่ผ่าน Step 3 ลง SQLite โดยรวมกับของเดิมและตัดแถวซ้ำตาม Date และ Station"""
    if df is None or df.empty:
        return len(load_data())

    ok, clean_df = data_quality_check(df)
    if not ok or clean_df.empty:
        return len(load_data())

    existing_df = load_data()
    combined = pd.concat([existing_df, clean_df], ignore_index=True) if not existing_df.empty else clean_df

    combined["Date"] = normalize_datetime(combined["Date"])
    if "Station" not in combined.columns:
        combined["Station"] = "Main Station"
    else:
        combined["Station"] = combined["Station"].fillna("Main Station").astype(str)

    combined = (
        combined.dropna(subset=["Date"])
        .sort_values("Date")
        .drop_duplicates(subset=DEDUP_KEYS, keep="last")
        .reset_index(drop=True)
    )

    to_store = combined[EXPECTED_COLS].copy()
    to_store["Date"] = to_store["Date"].dt.strftime("%Y-%m-%d %H:%M:%S")
    for col in NUMERIC_COLS:
        if col in to_store.columns:
            to_store[col] = pd.to_numeric(to_store[col], errors="coerce").round(2)

    conn = get_connection()
    try:
        to_store.to_sql(TABLE_NAME, conn, if_exists="replace", index=False)
    finally:
        conn.close()

    return len(to_store)
