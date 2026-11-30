# pages/Station_Map.py
import pandas as pd
import plotly.express as px
import streamlit as st
from Services.database import load_data

st.set_page_config(page_title="Station & Area Map", page_icon="🗺️", layout="wide")

st.markdown("""
<style>
.stApp { background:#030712; }
</style>
""", unsafe_allow_html=True)

st.title("🗺️ Station & Area Monitoring Map")

df = load_data()
if df.empty:
    st.warning("No records available in the database.")
    st.stop()

if not {"Lat", "Lon", "Station"}.issubset(df.columns):
    st.info("ยังไม่มีคอลัมน์พิกัดสถานี (`Lat`, `Lon`, `Station`) ในฐานข้อมูล กรุณาอัปเดต Services และกด Sync Now")
    st.stop()

map_df = df.dropna(subset=["Lat", "Lon"]).copy()
if map_df.empty:
    st.warning("ไม่มีข้อมูลพิกัดสถานีสำหรับแสดงบนแผนที่")
    st.stop()

# ดึงข้อมูลล่าสุดของแต่ละสถานี
latest_stn = map_df.sort_values("Date").drop_duplicates(subset=["Station"], keep="last")
latest_time_str = latest_stn["Date"].max().strftime("%d/%m/%Y %H:%M:%S")
st.caption(f"🕒 ข้อมูลล่าสุด ณ วันที่ {latest_time_str}")

# ตัวกรองด้านบน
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

provinces = ["All"] + sorted([str(p) for p in latest_stn["Province"].dropna().unique() if str(p).strip()])
selected_prov = col2.selectbox("Province", provinces)
if selected_prov != "All":
    latest_stn = latest_stn[latest_stn["Province"] == selected_prov]

stations = ["All"] + sorted([str(s) for s in latest_stn["Station"].dropna().unique() if str(s).strip()])
selected_stn = col3.selectbox("Station", stations)
if selected_stn != "All":
    latest_stn = latest_stn[latest_stn["Station"] == selected_stn]

# เตรียมขนาดจุดให้พล็อตได้แม้มีค่าว่าง
plot_map = latest_stn.copy()
plot_map["_size"] = pd.to_numeric(plot_map[metric_col], errors="coerce").fillna(10).clip(lower=5)

hover_cols = [c for c in ["Province", "CO2", "CH4", "NO2", "PM25", "Temp", "Humidity", "Source", "Date"] if c in plot_map.columns]

fig = px.scatter_mapbox(
    plot_map,
    lat="Lat",
    lon="Lon",
    color=metric_col,
    size="_size",
    hover_name="Station",
    hover_data=hover_cols,
    color_continuous_scale="Turbo",
    size_max=20,
    zoom=5.2,
    center={"lat": 13.7563, "lon": 100.5018},
    mapbox_style="carto-positron",
    height=600,
)
fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), paper_bgcolor="#030712")
st.plotly_chart(fig, use_container_width=True)

st.subheader("📋 ข้อมูลล่าสุดรายสถานี")
display_cols = [c for c in ["Date", "Province", "Station", "PM25", "CO2", "NO2", "CH4", "Temp", "Humidity", "Source"] if c in latest_stn.columns]
st.dataframe(latest_stn[display_cols].sort_values(["Province", "Station"]), use_container_width=True)
