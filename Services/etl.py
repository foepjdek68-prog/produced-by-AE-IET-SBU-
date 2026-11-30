# Services/etl.py
import numpy as np
import pandas as pd
import pytz

TZ = pytz.timezone("Asia/Bangkok")
EXPECTED_COLS = [
    "Date",
    "Province",
    "Station",
    "Lat",
    "Lon",
    "CO2",
    "CH4",
    "NO2",
    "PM25",
    "Temp",
    "Humidity",
    "Source",
]
NUMERIC_COLS = ["CO2", "CH4", "NO2", "PM25", "Temp", "Humidity"]
COORD_COLS = ["Lat", "Lon"]

VALID_RANGES = {
    "CO2": (200.0, 5000.0),
    "CH4": (500.0, 10000.0),
    "NO2": (0.0, 2000.0),
    "PM25": (0.0, 1000.0),
    "Temp": (-20.0, 60.0),
    "Humidity": (0.0, 100.0),
    "Lat": (-90.0, 90.0),
    "Lon": (-180.0, 180.0),
}

COLUMN_ALIASES = {
    "timestamp": "Date",
    "datetime": "Date",
    "date": "Date",
    "time": "Date",
    "province": "Province",
    "areath": "Province",
    "area_th": "Province",
    "station": "Station",
    "station_name": "Station",
    "nameth": "Station",
    "name_th": "Station",
    "lat": "Lat",
    "latitude": "Lat",
    "lon": "Lon",
    "lng": "Lon",
    "long": "Lon",
    "longitude": "Lon",
    "co2": "CO2",
    "co2_ppm": "CO2",
    "ch4": "CH4",
    "ch4_ppb": "CH4",
    "no2": "NO2",
    "no2_ppb": "NO2",
    "pm25": "PM25",
    "pm2_5": "PM25",
    "pm_25": "PM25",
    "temp": "Temp",
    "temperature": "Temp",
    "humidity": "Humidity",
    "rh": "Humidity",
    "source": "Source",
}


def normalize_datetime(series: pd.Series) -> pd.Series:
    dt = pd.to_datetime(series, errors="coerce")
    if getattr(dt.dt, "tz", None) is not None:
        dt = dt.dt.tz_convert(TZ).dt.tz_localize(None)
    return dt


def cleanse_dataframe(df: pd.DataFrame, default_source: str = "Unknown") -> pd.DataFrame:
    """Step 2: ETL & Cleansing"""
    if df is None or df.empty:
        return pd.DataFrame(columns=EXPECTED_COLS)

    work = df.copy()
    rename_dict = {
        col: COLUMN_ALIASES[col.strip().lower()]
        for col in work.columns
        if col.strip().lower() in COLUMN_ALIASES
    }
    work = work.rename(columns=rename_dict)

    if "Source" not in work.columns:
        work["Source"] = default_source
    else:
        work["Source"] = work["Source"].fillna(default_source)

    for col in EXPECTED_COLS:
        if col not in work.columns:
            work[col] = np.nan

    work["Province"] = work["Province"].fillna("General").astype(str).str.strip().replace("", "General")
    work["Station"] = work["Station"].fillna("Main Station").astype(str).str.strip().replace("", "Main Station")

    work["Date"] = normalize_datetime(work["Date"])
    work = work.dropna(subset=["Date"])

    for col in NUMERIC_COLS + COORD_COLS:
        work[col] = pd.to_numeric(work[col], errors="coerce")
        low, high = VALID_RANGES[col]
        work.loc[(work[col] < low) | (work[col] > high), col] = np.nan

    work = (
        work.sort_values("Date")
        .drop_duplicates(subset=["Date", "Station", "Source"], keep="last")
        .reset_index(drop=True)
    )
    work[NUMERIC_COLS] = work[NUMERIC_COLS].interpolate(method="linear", limit=3, limit_direction="both")
    return work[EXPECTED_COLS]


def merge_multi_source(dfs: list[pd.DataFrame]) -> pd.DataFrame:
    """รวมข้อมูลจากหลายแหล่งตามเวลาและสถานี"""
    valid = [d for d in dfs if d is not None and not d.empty]
    if not valid:
        return pd.DataFrame(columns=EXPECTED_COLS)

    combined = pd.concat(valid, ignore_index=True)
    combined["Date"] = normalize_datetime(combined["Date"])
    combined["Province"] = combined["Province"].fillna("General").astype(str).str.strip().replace("", "General")
    combined["Station"] = combined["Station"].fillna("Main Station").astype(str).str.strip().replace("", "Main Station")
    combined = combined.dropna(subset=["Date"]).sort_values("Date")

    agg_map = {col: "mean" for col in NUMERIC_COLS}
    agg_map["Province"] = "first"
    agg_map["Lat"] = "first"
    agg_map["Lon"] = "first"
    agg_map["Source"] = lambda s: ", ".join(sorted(set(str(x).strip() for x in s.dropna() if str(x).strip())))

    merged = combined.groupby(["Date", "Station"], as_index=False).agg(agg_map)
    merged = merged.sort_values("Date").reset_index(drop=True)
    merged[NUMERIC_COLS] = merged[NUMERIC_COLS].interpolate(method="linear", limit=3, limit_direction="both")
    return merged[EXPECTED_COLS].round(2)


def data_quality_check(df: pd.DataFrame) -> tuple[bool, pd.DataFrame]:
    """Step 3: Data Quality Check"""
    if df is None or df.empty:
        return False, pd.DataFrame(columns=EXPECTED_COLS)

    valid_df = df.copy()
    for col in EXPECTED_COLS:
        if col not in valid_df.columns:
            valid_df[col] = np.nan

    valid_df["Province"] = valid_df["Province"].fillna("General").astype(str).str.strip().replace("", "General")
    valid_df["Station"] = valid_df["Station"].fillna("Main Station").astype(str).str.strip().replace("", "Main Station")

    valid_df["Date"] = normalize_datetime(valid_df["Date"])
    valid_df = valid_df.dropna(subset=["Date"])

    for col in NUMERIC_COLS + COORD_COLS:
        valid_df[col] = pd.to_numeric(valid_df[col], errors="coerce")
        low, high = VALID_RANGES[col]
        valid_df = valid_df[
            valid_df[col].isna() | ((valid_df[col] >= low) & (valid_df[col] <= high))
        ]

    valid_df = valid_df.dropna(subset=NUMERIC_COLS, how="all")
    valid_df = (
        valid_df.drop_duplicates(subset=["Date", "Station"], keep="last")
        .sort_values("Date")
        .reset_index(drop=True)
    )
    return (not valid_df.empty), valid_df[EXPECTED_COLS].round(2)


def run_etl_pipeline(raw_dfs: list[pd.DataFrame], max_cycles: int = 2) -> pd.DataFrame:
    """รัน Step 2 -> Step 3 ตามแผนผัง"""
    cleaned_list = [cleanse_dataframe(d) for d in raw_dfs if d is not None and not d.empty]
    current_df = merge_multi_source(cleaned_list)

    for _ in range(max_cycles):
        ok, checked_df = data_quality_check(current_df)
        if ok:
            return checked_df
        current_df = cleanse_dataframe(current_df)

    _, final_df = data_quality_check(current_df)
    return final_df
