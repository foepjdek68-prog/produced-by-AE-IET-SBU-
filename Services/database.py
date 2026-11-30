# Services/database.py
import os
import sqlite3
import pandas as pd
from Services.etl import EXPECTED_COLS, NUMERIC_COLS, data_quality_check, normalize_datetime

DB_PATH = "Storage/GHG_Database.db"
TABLE_NAME = "ghg_data"
DEDUP_KEYS = ["Date", "Station"]

DEFAULT_AREA = {
    "Province": "General",
    "Station": "Main Station",
    "Lat": 13.7563,
    "Lon": 100.5018,
}


def get_connection() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return sqlite3.connect(DB_PATH, timeout=30)


def _normalize_schema(df: pd.DataFrame) -> pd.DataFrame:
    """เติมคอลัมน์ที่ขาดและค่าเริ่มต้นให้ข้อมูลเก่าโดยไม่ทำลายข้อมูลเดิม"""
    if df is None or df.empty:
        return pd.DataFrame(columns=EXPECTED_COLS)

    work = df.copy()
    all_cols = list(dict.fromkeys([*EXPECTED_COLS, *DEFAULT_AREA.keys()]))

    for col in all_cols:
        if col not in work.columns:
            work[col] = DEFAULT_AREA.get(col, pd.NA)

    for col, fallback_val in DEFAULT_AREA.items():
        if col in work.columns:
            work[col] = work[col].fillna(fallback_val)

    work["Province"] = work["Province"].astype(str).str.strip().replace("", DEFAULT_AREA["Province"])
    work["Station"] = work["Station"].astype(str).str.strip().replace("", DEFAULT_AREA["Station"])
    work["Lat"] = pd.to_numeric(work["Lat"], errors="coerce").fillna(DEFAULT_AREA["Lat"])
    work["Lon"] = pd.to_numeric(work["Lon"], errors="coerce").fillna(DEFAULT_AREA["Lon"])

    work["Date"] = normalize_datetime(work["Date"])
    work = work.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
    return work[all_cols]


def load_data() -> pd.DataFrame:
    conn = get_connection()
    try:
        df = pd.read_sql(f"SELECT * FROM {TABLE_NAME}", conn)
        if df.empty:
            return pd.DataFrame(columns=EXPECTED_COLS)
        return _normalize_schema(df)
    except Exception:
        return pd.DataFrame(columns=EXPECTED_COLS)
    finally:
        conn.close()


def save_data(df: pd.DataFrame) -> int:
    """อัปเดตและรวมข้อมูลใหม่เข้ากับข้อมูลเดิมใน SQLite โดยไม่ทิ้งของเก่า"""
    if df is None or df.empty:
        return len(load_data())

    ok, clean_df = data_quality_check(df)
    if not ok or clean_df.empty:
        return len(load_data())

    clean_norm = _normalize_schema(clean_df)
    existing_df = load_data()

    if not existing_df.empty:
        combined = pd.concat([existing_df, clean_norm], ignore_index=True)
    else:
        combined = clean_norm

    combined = _normalize_schema(combined)
    combined = (
        combined.sort_values("Date")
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
