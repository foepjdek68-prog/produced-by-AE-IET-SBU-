# Services/database.py
import os
import sqlite3
import pandas as pd

DB_PATH = "Storage/GHG_Database.db"
TABLE_NAME = "ghg_data"


def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return sqlite3.connect(DB_PATH, timeout=30)


def load_data() -> pd.DataFrame:
    conn = get_connection()
    try:
        df = pd.read_sql(f"SELECT * FROM {TABLE_NAME}", conn)
        if not df.empty and "Date" in df.columns:
            df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
            df = df.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
        return df
    except Exception:
        return pd.DataFrame()
    finally:
        conn.close()


def save_data(df: pd.DataFrame) -> None:
    if df is None or df.empty:
        return

    new_df = df.copy()
    new_df["Date"] = pd.to_datetime(new_df["Date"], errors="coerce")
    new_df = new_df.dropna(subset=["Date"])

    existing_df = load_data()
    if not existing_df.empty:
        combined = pd.concat([existing_df, new_df], ignore_index=True)
    else:
        combined = new_df

    combined = (
        combined.sort_values("Date")
        .drop_duplicates(subset=["Date"], keep="last")
        .reset_index(drop=True)
    )
    # แปลง Date เป็น string รูปแบบ ISO ก่อนเก็บลง SQLite เพื่อไม่ให้ type เพี้ยน
    combined["Date"] = combined["Date"].dt.strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()
    try:
        combined.to_sql(TABLE_NAME, conn, if_exists="replace", index=False)
    finally:
        conn.close()
