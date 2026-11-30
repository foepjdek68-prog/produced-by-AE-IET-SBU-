# pages/Station_Map.py
import pandas as pd
import plotly.express as px
import streamlit as st
from Services.database import load_data

st.set_page_config(page_title="Station & Area Map", page_icon="🗺️", layout="wide")

st.markdown(
    """
<style>
.stApp { background:#030712; }
</style>
""",
    unsafe_allow_html=True,
)

st.title("🗺️ Station & Area Monitoring Map")

df = load_data()
if df.empty:
    st.warning("No records available in the database. Please run Sync Now on the main Dashboard.")
    st.stop()

if not {"Lat", "Lon", "Station"}.issubset(df.columns):
    st.info("ยังไม่มีคอลัมน์พิกัดสถานี (`Lat`, `Lon`, `Station`) ในฐานข้อมูล กรุณากด Sync Now")
    st.stop()

map_df = df.copy()
map_df["Lat"] = pd.to_numeric(map_df["Lat"], errors="coerce")
map_df["Lon"] = pd.to_numeric(map_df["Lon"], errors="coerce")
map_df["Date"] = pd.to_datetime(map_df["Date"], errors="coerce")
map_df = map_df.dropna(subset=["Date", "Lat", "Lon"])

# กรองเฉพาะพิกัดที่อยู่ในช่วงสมเหตุสมผล
map_df = map_df[
    map_df["Lat"].between(-90, 90)
    & map_df["Lon"].between(-180, 180)
    & ~((map_df["Lat"] == 0) & (map_df["Lon"] == 0))
]

if map_df.empty:
    st.warning("ไม่มีข้อมูลพิกัดสถานี (`Lat`, `Lon`) ที่พร้อมแสดงบนแผนที่")
    st.stop()

latest_stn = (
    map_df.sort_values("Date")
    .drop_duplicates(subset=["Station"], keep="last")
    .copy()
)

latest_time_str = latest_stn["Date"].max().strftime("%d/%m/%Y %H:%M:%S")
st.caption(f"🕒 ข้อมูลล่าสุด ณ วันที่ {latest_time_str} | จำนวนสถานีที่มีพิกัด: {len(latest_stn)}")

col1, col2, col3 = st.columns(3)
param_map = {
    "PM2.5 (µg/m³)": "PM25",
    "CO₂ (ppm)": "CO2",
    "NO₂ (ppb)": "NO2",
    "CH₄ (ppb)": "CH4",
    "Temperature (°C)": "Temp",
    "Humidity (%)": "Humidity",
}
selected_label = col1.selectbox("Parameter", list(param_map.keys()))
metric_col = param_map[selected_label]

provinces = ["All"] + sorted(
    [str(p) for p in latest_stn["Province"].dropna().unique() if str(p).strip()]
)
selected_prov = col2.selectbox("Province", provinces)
if selected_prov != "All":
    latest_stn = latest_stn[latest_stn["Province"] == selected_prov]

stations = ["All"] + sorted(
    [str(s) for s in latest_stn["Station"].dropna().unique() if str(s).strip()]
)
selected_stn = col3.selectbox("Station", stations)
if selected_stn != "All":
    latest_stn = latest_stn[latest_stn["Station"] == selected_stn]

if latest_stn.empty:
    st.info("ไม่พบข้อมูลสถานีตามตัวกรองที่เลือก")
    st.stop()

plot_map = latest_stn.copy()
metric_series = pd.to_numeric(plot_map[metric_col], errors="coerce")
plot_map[metric_col] = metric_series
plot_map["_size"] = metric_series.fillna(10.0).abs().clip(lower=6.0, upper=50.0)

hover_cols = [
    c
    for c in ["Province", "CO2", "CH4", "NO2", "PM25", "Temp", "Humidity", "Source", "Date"]
    if c in plot_map.columns
]

center_lat = float(plot_map["Lat"].mean())
center_lon = float(plot_map["Lon"].mean())

scatter_fn = getattr(px, "scatter_map", None) or getattr(px, "scatter_mapbox")
style_key = "map_style" if hasattr(px, "scatter_map") else "mapbox_style"

fig = scatter_fn(
    plot_map,
    lat="Lat",
    lon="Lon",
    color=metric_col,
    size="_size",
    hover_name="Station",
    hover_data=hover_cols,
    color_continuous_scale="Turbo",
    size_max=22,
    zoom=5.5 if len(plot_map) > 1 else 10,
    center={"lat": center_lat, "lon": center_lon},
    **{style_key: "open-street-map"},
    height=600,
)
fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), paper_bgcolor="#030712")
st.plotly_chart(fig, use_container_width=True)

st.subheader("📋 ข้อมูลล่าสุดรายสถานี")
display_cols = [
    c
    for c in ["Date", "Province", "Station", "Lat", "Lon", "PM25", "CO2", "NO2", "CH4", "Temp", "Humidity", "Source"]
    if c in latest_stn.columns
]
st.dataframe(latest_stn[display_cols].sort_values(["Province", "Station"]), use_container_width=True)
