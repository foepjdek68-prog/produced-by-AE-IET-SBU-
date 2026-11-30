# pages/Download.py
import streamlit as st
from Services.database import load_data

st.set_page_config(page_title="Download GHG Data", page_icon="📥", layout="wide")

st.title("📥 Export & Download GHGs Dataset")

df = load_data()
if df.empty:
    st.warning("No records available in the database.")
    st.stop()

min_dt = df["Date"].min().date()
max_dt = df["Date"].max().date()

col1, col2 = st.columns(2)
start_date = col1.date_input("Start Date", value=min_dt, min_value=min_dt, max_value=max_dt)
end_date = col2.date_input("End Date", value=max_dt, min_value=min_dt, max_value=max_dt)

filtered = df[(df["Date"].dt.date >= start_date) & (df["Date"].dt.date <= end_date)].copy()

st.caption(f"Showing {len(filtered):,} record(s)")
st.dataframe(filtered, use_container_width=True)

csv_bytes = filtered.to_csv(index=False).encode("utf-8-sig")
st.download_button(
    label="⬇️ Download Filtered CSV",
    data=csv_bytes,
    file_name=f"ghg_data_{start_date}_{end_date}.csv",
    mime="text/csv",
)
