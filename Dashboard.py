# Dashboard.py
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from streamlit_autorefresh import st_autorefresh
from Services.api_loader import fetch_data
from Services.calculator import calculate_kpis, filter_by_period, normalize_series
from Services.database import load_data, save_data
from Services.etl import data_quality_check

# =====================================================
# PAGE CONFIG
# =====================================================
st.set_page_config(
    page_title="Dashboard Tracking GHGs Concentration",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# =====================================================
# AUTO REFRESH & DATA PIPELINE
# =====================================================
st_autorefresh(interval=60000, key="refresh_timer")


@st.cache_data(ttl=120)
def get_data() -> pd.DataFrame:
    df = load_data()
    if df.empty:
        fetched, _ = fetch_data()
        if fetched is not None and not fetched.empty:
            save_data(fetched)
            df = load_data()

    if df.empty:
        return pd.DataFrame()

    _, valid_df = data_quality_check(df)
    return valid_df


def sync_new_data(current_df: pd.DataFrame) -> tuple[bool, int, list[str]]:
    fetched, warnings = fetch_data()
    if fetched is None or fetched.empty:
        return False, 0, warnings

    if not current_df.empty and "Date" in current_df.columns:
        last_dt = pd.to_datetime(current_df["Date"]).max()
        new_rows = fetched[pd.to_datetime(fetched["Date"]) > last_dt]
    else:
        new_rows = fetched

    if new_rows.empty:
        return False, 0, warnings

    save_data(new_rows)
    get_data.clear()
    return True, len(new_rows), warnings


df = get_data()

if df.empty:
    st.error("No valid data found in SQL database. Please check API configuration or database connection.")
    st.stop()

latest = df.iloc[-1]
latest_str = latest["Date"].strftime("%d/%m/%Y %H:%M:%S")
active_source = str(latest.get("Source", "Unknown"))

# =====================================================
# SIDEBAR
# =====================================================
with st.sidebar:
    st.markdown(
        '<div style="background:rgba(255,255,255,0.05); padding:15px; border-radius:10px; margin-bottom:20px; text-align:center;">',
        unsafe_allow_html=True,
    )
    try:
        st.image("Assets/logo.png", width=250)
    except Exception:
        st.caption("Assets/logo.png")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("### 🔄 Data Ingestion & Sync")
    if st.button("Sync Now (API → ETL → SQL)", use_container_width=True):
        with st.spinner("Running Step 1–4 Pipeline..."):
            updated, count, sync_warnings = sync_new_data(df)
            df = get_data()
            latest = df.iloc[-1]
            latest_str = latest["Date"].strftime("%d/%m/%Y %H:%M:%S")
            active_source = str(latest.get("Source", "Unknown"))
        if updated:
            st.success(f"Synced {count} new record(s) into SQL.")
        else:
            st.info("Database is already up to date.")
        for w in sync_warnings:
            st.warning(w)

    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] > div:first-child { display:flex; flex-direction:column; height:90vh; }
        .sidebar-footer { border-top:1px solid #4B5563; padding-top:10px; margin-top:auto; font-size:0.75em; color:#9CA3AF; }
        </style>
        <div class="sidebar-footer">(C) Dept. Engineering SBU</div>
        """,
        unsafe_allow_html=True,
    )

# =====================================================
# HEADER
# =====================================================
st.markdown(
    f"""
<div style="background:linear-gradient(135deg,#0f172a,#1e293b); padding:20px; border-radius:12px; border:1px solid #334155; margin-bottom:20px;">
    <h1 style="margin:0; color:white;">🌍 Dashboard Tracking GHGs Concentration</h1>
    <p style="margin-top:8px; color:#cbd5e1;">🕒 Last Updated: {latest_str} &nbsp;|&nbsp; 📡 Source: {active_source}</p>
</div>
""",
    unsafe_allow_html=True,
)

# =====================================================
# CSS
# =====================================================
st.markdown(
    """
<style>
.stApp { background:#030712; }
[data-testid="stMetric"] { background:#0f172a !important; border:1px solid #60a5fa !important; border-radius:12px !important; padding:15px !important; text-align:center; }
[data-testid="stMetricLabel"] { color:#cbd5e1 !important; font-weight:600 !important; }
[data-testid="stMetricValue"] { color:white !important; font-weight:700 !important; }
</style>
""",
    unsafe_allow_html=True,
)

# =====================================================
# KPI SECTION
# =====================================================
alerts = []
if float(latest.get("CO2", 0) or 0) > 500:
    alerts.append("🔴 CO₂ level exceeds threshold")
if float(latest.get("PM25", 0) or 0) > 35:
    alerts.append("⚠ PM2.5 concentration warning")
if float(latest.get("Temp", 0) or 0) > 38:
    alerts.append("🌡 Temperature exceeds threshold (°C)")

kpi_data = calculate_kpis(df)
cols = st.columns(6)
metrics = [
    ("CO2", "CO₂", "ppm"),
    ("CH4", "CH₄", "ppb"),
    ("NO2", "NO₂", "ppb"),
    ("PM25", "PM2.5", "µg/m³"),
    ("Temp", "Temperature", "°C"),
    ("Humidity", "Humidity", "%"),
]

for i, (col, sym, name) in enumerate(metrics):
    info = kpi_data.get(col, {"value": 0.0, "delta_pct": 0.0})
    label = f"{sym} ({name})" if name else sym
    cols[i].metric(label, f"{info['value']:.2f}", f"{info['delta_pct']:+.1f}%")

if alerts:
    a_cols = st.columns(len(alerts))
    for i, a in enumerate(alerts):
        if "🔴" in a:
            a_cols[i].error(a)
        else:
            a_cols[i].warning(a)
else:
    st.success("🟢 Environment Status: Normal")

# =====================================================
# GRAPH SECTION
# =====================================================
period = st.selectbox("Select Time Range", ["Daily", "Weekly", "Monthly", "Yearly"])
df_plot = filter_by_period(df, period)

center, right = st.columns([4, 1.2])

with center:
    st.subheader("📈 Data Visualization")
    graph_mode = st.radio("Display Mode", ["Actual", "Comparison"], horizontal=True)

    options = {
        "CO₂ (Carbon Dioxide)": "CO2",
        "CH₄ (Methane)": "CH4",
        "NO₂ (Nitrogen Dioxide)": "NO2",
        "PM 2.5 (Particulate Matter)": "PM25",
        "Temperature": "Temp",
        "Humidity": "Humidity",
    }

    unit_map = {
        "CO2": "ppm",
        "CH4": "ppb",
        "NO2": "ppb",
        "PM25": "µg/m³",
        "Temp": "°C",
        "Humidity": "%",
    }

    plot_df = df_plot.copy()

    if graph_mode == "Actual":
        sel = st.selectbox("Select Parameter to Display", list(options.keys()))
        selected = [options[sel]]

        fig = px.line(plot_df, x="Date", y=selected, markers=True, template="plotly_dark")
        fig.update_layout(
            height=550,
            hovermode="x unified",
            paper_bgcolor="#030712",
            plot_bgcolor="#030712",
            yaxis_title=f"Unit: {unit_map[selected[0]]}",
        )

        with st.expander("⚙️ Advanced Y-Axis Settings"):
            auto_scale = st.checkbox("Auto Scale (Start from 0)", value=True, key="actual_auto")
            if not auto_scale:
                col_min, col_max = st.columns(2)
                y_min = col_min.number_input("Min Value", value=0.0, key="actual_min")
                y_max = col_max.number_input("Max Value", value=100.0, key="actual_max")
                fig.update_yaxes(range=[y_min, y_max])
            else:
                fig.update_yaxes(rangemode="tozero")

        st.plotly_chart(fig, use_container_width=True)

    else:
        sel = st.multiselect(
            "Select Parameters to Compare",
            list(options.keys()),
            default=[list(options.keys())[0], list(options.keys())[1]],
        )
        selected = [options[x] for x in sel]

        if len(selected) <= 1:
            st.warning("Please select at least 2 parameters to compare.")

        elif len(selected) == 2:
            var1, var2 = selected[0], selected[1]
            unit1, unit2 = unit_map[var1], unit_map[var2]

            fig = make_subplots(specs=[[{"secondary_y": True}]])
            fig.add_trace(
                go.Scatter(x=plot_df["Date"], y=plot_df[var1], name=sel[0], mode="lines+markers", line=dict(color="#60a5fa")),
                secondary_y=False,
            )
            fig.add_trace(
                go.Scatter(x=plot_df["Date"], y=plot_df[var2], name=sel[1], mode="lines+markers", line=dict(color="#f87171")),
                secondary_y=True,
            )

            fig.update_layout(
                height=550,
                hovermode="x unified",
                paper_bgcolor="#030712",
                plot_bgcolor="#030712",
                template="plotly_dark",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )

            with st.expander("⚙️ Advanced Y-Axis Settings"):
                auto_scale = st.checkbox("Auto Scale (Start from 0)", value=True, key="dual_auto")
                if not auto_scale:
                    st.caption(f"Left Axis: {var1} ({unit1})")
                    cl1, cl2 = st.columns(2)
                    y1_min = cl1.number_input("Left Min", value=0.0, key="dual_y1_min")
                    y1_max = cl2.number_input("Left Max", value=100.0, key="dual_y1_max")

                    st.caption(f"Right Axis: {var2} ({unit2})")
                    cr1, cr2 = st.columns(2)
                    y2_min = cr1.number_input("Right Min", value=0.0, key="dual_y2_min")
                    y2_max = cr2.number_input("Right Max", value=100.0, key="dual_y2_max")

                    fig.update_yaxes(title_text=f"{var1} ({unit1})", secondary_y=False, color="#60a5fa", range=[y1_min, y1_max])
                    fig.update_yaxes(title_text=f"{var2} ({unit2})", secondary_y=True, color="#f87171", range=[y2_min, y2_max])
                else:
                    fig.update_yaxes(title_text=f"{var1} ({unit1})", secondary_y=False, color="#60a5fa", rangemode="tozero")
                    fig.update_yaxes(title_text=f"{var2} ({unit2})", secondary_y=True, color="#f87171", rangemode="tozero")

            st.plotly_chart(fig, use_container_width=True)

        else:
            st.info("💡 Selecting more than 2 parameters applies a Normalized Scale (0-100%) for comparison.")
            for col in selected:
                plot_df[col] = normalize_series(plot_df[col])

            fig = px.line(plot_df, x="Date", y=selected, markers=True, template="plotly_dark")
            fig.update_layout(
                height=550,
                hovermode="x unified",
                paper_bgcolor="#030712",
                plot_bgcolor="#030712",
                yaxis_title="Unit: % (Normalized Scale)",
            )

            with st.expander("⚙️ Advanced Y-Axis Settings"):
                auto_scale = st.checkbox("Auto Scale (Start from 0)", value=True, key="norm_auto")
                if not auto_scale:
                    col_min, col_max = st.columns(2)
                    y_min = col_min.number_input("Min Value (%)", value=0.0, key="norm_min")
                    y_max = col_max.number_input("Max Value (%)", value=100.0, key="norm_max")
                    fig.update_yaxes(range=[y_min, y_max])
                else:
                    fig.update_yaxes(rangemode="tozero")

            st.plotly_chart(fig, use_container_width=True)

with right:
    st.subheader("📊 System Status")
    st.success("🟢 Online")
    st.metric("Total Records", len(df))
    st.metric("Last Update", latest["Date"].strftime("%H:%M:%S"))
