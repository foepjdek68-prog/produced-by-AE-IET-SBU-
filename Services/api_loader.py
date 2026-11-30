# Services/api_loader.py
from datetime import datetime
import numpy as np
import pandas as pd
import pytz
import requests
import streamlit as st
from Services.etl import cleanse_dataframe, run_etl_pipeline

TZ = pytz.timezone("Asia/Bangkok")


def _get_secret(section: str) -> dict:
    try:
        if section in st.secrets:
            return dict(st.secrets[section])
    except Exception:
        pass
    return {}


def fetch_air4thai() -> pd.DataFrame:
    cfg = _get_secret("air4thai")
    url = cfg.get("url", "").strip()
    if not url:
        return pd.DataFrame()

    params = {}
    if cfg.get("station_id"):
        params["stationID"] = cfg["station_id"]

    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    payload = resp.json()

    records = []
    if isinstance(payload, dict):
        stations = payload.get("stations") or payload.get("data") or []
        for stn in stations:
            aq = stn.get("AQILast", stn)
            date_str = f"{aq.get('date', '')} {aq.get('time', '')}".strip()
            records.append({
                "Date": date_str or stn.get("Date"),
                "Province": stn.get("areaTH", "General"),
                "Station": stn.get("nameTH") or stn.get("stationID", "Main Station"),
                "Lat": pd.to_numeric(stn.get("lat"), errors="coerce"),
                "Lon": pd.to_numeric(stn.get("long"), errors="coerce"),
                "PM25": aq.get("PM25", {}).get("value") if isinstance(aq.get("PM25"), dict) else aq.get("PM25"),
                "NO2": aq.get("NO2", {}).get("value") if isinstance(aq.get("NO2"), dict) else aq.get("NO2"),
                "CO2": aq.get("CO2", {}).get("value") if isinstance(aq.get("CO2"), dict) else aq.get("CO2"),
                "Temp": aq.get("TEMP", {}).get("value") if isinstance(aq.get("TEMP"), dict) else aq.get("Temp"),
                "Humidity": aq.get("RH", {}).get("value") if isinstance(aq.get("RH"), dict) else aq.get("Humidity"),
            })
    elif isinstance(payload, list):
        records = payload

    return cleanse_dataframe(pd.DataFrame(records), default_source="Air4Thai")


def fetch_tmd() -> pd.DataFrame:
    cfg = _get_secret("tmd")
    url = cfg.get("url", "").strip()
    if not url:
        return pd.DataFrame()

    headers = {"Authorization": f"Bearer {cfg['api_key']}"} if cfg.get("api_key") else {}
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    rows = payload.get("data", payload) if isinstance(payload, dict) else payload
    return cleanse_dataframe(pd.DataFrame(rows), default_source="TMD API")


def fetch_sentinel5p() -> pd.DataFrame:
    cfg = _get_secret("sentinel5p")
    url = cfg.get("url", "").strip()
    if not url:
        return pd.DataFrame()

    headers = {"Authorization": f"Bearer {cfg['api_key']}"} if cfg.get("api_key") else {}
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()
    payload = resp.json()
    rows = payload.get("data", payload) if isinstance(payload, dict) else payload
    return cleanse_dataframe(pd.DataFrame(rows), default_source="Sentinel-5P")


def fetch_openaq() -> pd.DataFrame:
    cfg = _get_secret("openaq")
    url = cfg.get("url", "").strip()
    if not url:
        return pd.DataFrame()

    headers = {"X-API-Key": cfg["api_key"]} if cfg.get("api_key") else {}
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    results = payload.get("results", payload) if isinstance(payload, dict) else payload

    records = []
    if isinstance(results, list):
        for item in results:
            dt_val = None
            if isinstance(item.get("period"), dict):
                dt_val = item["period"].get("datetimeTo", {}).get("utc") or item["period"].get("datetimeFrom", {}).get("utc")
            if not dt_val:
                dt_val = item.get("date", {}).get("utc") if isinstance(item.get("date"), dict) else item.get("datetime")

            coords = item.get("coordinates") if isinstance(item.get("coordinates"), dict) else {}
            param_name = (
                str(item["parameter"].get("name", "")).lower()
                if isinstance(item.get("parameter"), dict)
                else str(item.get("parameter", "")).lower()
            )
            val = item.get("value")
            row = {
                "Date": dt_val,
                "Province": item.get("province") or item.get("country") or "General",
                "Station": item.get("location") or item.get("station") or "OpenAQ Station",
                "Lat": pd.to_numeric(coords.get("latitude"), errors="coerce"),
                "Lon": pd.to_numeric(coords.get("longitude"), errors="coerce"),
            }
            if "pm25" in param_name or "pm2.5" in param_name:
                row["PM25"] = val
            elif "no2" in param_name:
                row["NO2"] = val
            elif "co2" in param_name:
                row["CO2"] = val
            elif "ch4" in param_name:
                row["CH4"] = val
            elif "temp" in param_name:
                row["Temp"] = val
            elif "humidity" in param_name or "relativehumidity" in param_name:
                row["Humidity"] = val
            records.append(row)

    return cleanse_dataframe(pd.DataFrame(records), default_source="OpenAQ")


def generate_fallback_data(days: int = 365) -> pd.DataFrame:
    """ข้อมูลสำรองชั่วคราวเมื่อแหล่งข้อมูลภายนอกยังไม่ได้ตั้งค่าหรือเชื่อมต่อไม่ได้"""
    now = datetime.now(TZ).replace(minute=0, second=0, microsecond=0)
    dates = pd.date_range(start=now - pd.Timedelta(days=days), end=now, freq="1h")
    n = len(dates)

    rng = np.random.default_rng(42)
    raw = pd.DataFrame({
        "Date": dates,
        "Province": "Bangkok",
        "Station": "Main Station",
        "Lat": 13.7563,
        "Lon": 100.5018,
        "CO2": rng.normal(430, 8, n),
        "CH4": rng.normal(1860, 15, n),
        "NO2": rng.normal(42, 3, n),
        "PM25": rng.normal(25, 5, n),
        "Temp": rng.normal(33, 2, n),
        "Humidity": rng.normal(60, 4, n),
        "Source": "Fallback/Simulated",
    })
    return run_etl_pipeline([raw])


def fetch_data() -> tuple[pd.DataFrame, list[str]]:
    """Step 1 -> Step 2 -> Step 3: ดึงจาก 4 แหล่ง แล้วคลีนและตรวจสอบคุณภาพก่อนคืนค่า"""
    collected = []
    warnings = []

    for fetcher in (fetch_air4thai, fetch_tmd, fetch_sentinel5p, fetch_openaq):
        try:
            df_src = fetcher()
            if df_src is not None and not df_src.empty:
                collected.append(df_src)
        except Exception as e:
            warnings.append(f"{fetcher.__name__}: {e}")

    if not collected:
        return generate_fallback_data(days=365), warnings

    return run_etl_pipeline(collected), warnings
