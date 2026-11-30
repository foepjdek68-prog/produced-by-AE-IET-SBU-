# Services/calculator.py
import pandas as pd
from Services.etl import NUMERIC_COLS


def calculate_kpis(df: pd.DataFrame) -> dict[str, dict[str, float]]:
    """คำนวณค่าล่าสุดและเปอร์เซ็นต์การเปลี่ยนแปลงเทียบกับข้อมูลก่อนหน้า"""
    if df is None or df.empty:
        return {col: {"value": 0.0, "delta_pct": 0.0} for col in NUMERIC_COLS}

    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else latest

    result: dict[str, dict[str, float]] = {}
    for col in NUMERIC_COLS:
        now_raw = latest.get(col, 0.0)
        old_raw = prev.get(col, 0.0)
        now_val = 0.0 if pd.isna(now_raw) else float(now_raw)
        old_val = 0.0 if pd.isna(old_raw) else float(old_raw)
        diff = now_val - old_val
        delta_pct = (diff / old_val * 100.0) if old_val != 0 else 0.0
        result[col] = {"value": now_val, "delta_pct": delta_pct}

    return result


def filter_by_period(df: pd.DataFrame, period: str) -> pd.DataFrame:
    """กรองข้อมูลตามช่วงเวลาจริงจากคอลัมน์ Date"""
    if df is None or df.empty or "Date" not in df.columns:
        return pd.DataFrame()

    work = df.copy()
    work["Date"] = pd.to_datetime(work["Date"], errors="coerce")
    work = work.dropna(subset=["Date"]).sort_values("Date")
    if work.empty:
        return pd.DataFrame()

    max_dt = work["Date"].max()
    delta_map = {
        "Daily": pd.Timedelta(days=1),
        "Weekly": pd.Timedelta(days=7),
        "Monthly": pd.Timedelta(days=30),
        "Yearly": pd.Timedelta(days=365),
    }
    delta = delta_map.get(period, pd.Timedelta(days=365))
    filtered = work[work["Date"] >= max_dt - delta]
    return filtered if not filtered.empty else work.tail(24)


def normalize_series(series: pd.Series) -> pd.Series:
    """แปลงข้อมูลเป็นสเกล 0-100% สำหรับเปรียบเทียบหลายตัวแปรพร้อมกัน"""
    s = pd.to_numeric(series, errors="coerce")
    span = s.max() - s.min()
    if pd.isna(span) or span == 0:
        return pd.Series(0.0, index=s.index)
    return ((s - s.min()) / span * 100.0).round(2)
