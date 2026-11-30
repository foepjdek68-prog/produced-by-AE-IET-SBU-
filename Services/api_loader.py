# Services/api_loader.py (ตัวอย่างโครงสร้างเชื่อม REST API จริง)
from datetime import datetime
import pandas as pd
import pytz
import requests
import streamlit as st

TZ = pytz.timezone("Asia/Bangkok")
EXPECTED_COLS = ["Date", "CO2", "CH4", "NO2", "PM25", "Temp", "Humidity"]


def fetch_data(start_time: datetime | None = None) -> pd.DataFrame:
    url = st.secrets["api"]["url"]
    headers = {}
    if "api_key" in st.secrets["api"] and st.secrets["api"]["api_key"]:
        headers["Authorization"] = f"Bearer {st.secrets['api']['api_key']}"

    params = {}
    if start_time is not None:
        params["from"] = start_time.isoformat()

    resp = requests.get(url, headers=headers, params=params, timeout=15)
    resp.raise_for_status()
    payload = resp.json()

    rows = payload.get("data", payload) if isinstance(payload, dict) else payload
    if not rows:
        return pd.DataFrame(columns=EXPECTED_COLS)

    df = pd.DataFrame(rows)

    # ปรับชื่อคอลัมน์ให้ตรงกับระบบ Dashboard (แก้ชื่อด้านซ้ายตาม JSON จริงของ API)
    rename_map = {
        "timestamp": "Date",
        "date": "Date",
        "co2": "CO2",
        "ch4": "CH4",
        "no2": "NO2",
        "pm25": "PM25",
        "temp": "Temp",
        "temperature": "Temp",
        "humidity": "Humidity",
    }
    df = df.rename(columns=rename_map)

    for col in EXPECTED_COLS:
        if col not in df.columns:
            df[col] = pd.NA

    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    for col in ["CO2", "CH4", "NO2", "PM25", "Temp", "Humidity"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df[EXPECTED_COLS].dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
    return df.round(2)
