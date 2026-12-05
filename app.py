import os
import subprocess
import sys
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
FINAL_CSV = os.path.join(DATA_DIR, "dataset_final.csv")
SCRAPER = os.path.join(BASE_DIR, "scraping.py")

NUMERIC_COLUMNS = [
    "Population",
    "Area_KM2",
    "Population_Density",
    "PV_Total",
    "PV_Avg",
    "PV_Max",
    "Category_Count",
    "Internal_Link_Count",
    "Image_Count",
    "Summary_Length",
    "Log_Population",
    "Log_Area",
]

st.set_page_config(page_title="Dashboard Negara Wikipedia", layout="wide")


@st.cache_data(show_spinner="Memuat dataset...")
def load_data(path: str, modified_at: float) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8-sig")
    for column in NUMERIC_COLUMNS:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")
    if "Continent" in df.columns:
        df["Continent"] = df["Continent"].fillna("Unknown")
    return df


def run_scraper() -> tuple[bool, str]:
    process = subprocess.run(
        [sys.executable, SCRAPER, "--task", "all", "--refresh"],
        cwd=BASE_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (process.stdout or "") + "\n" + (process.stderr or "")
    return process.returncode == 0, output[-4000:]


def scaled_range(label: str, series: pd.Series, scale: float, step: float):
    values = pd.to_numeric(series, errors="coerce").dropna() / scale
    if values.empty:
        return None
    top = float(np.ceil(values.max()))
    if top <= 0:
        return None
    low, high = st.sidebar.slider(label, 0.0, top, (0.0, top), step=step)
    return low * scale, high * scale


def apply_range(frame: pd.DataFrame, column: str, bounds) -> pd.DataFrame:
    if bounds is None or column not in frame.columns:
        return frame
    low, high = bounds
    mask = frame[column].between(low, high)
    if low == 0:
        mask = mask | frame[column].isna()
    return frame[mask]


def bar_chart(series: pd.Series, title: str, axis_label: str, horizontal: bool = False, color: str = "#4c72b0"):
    if series is None or series.empty:
        st.info("Tidak ada data untuk ditampilkan.")
        return
    series = series.sort_values()
    figure, axis = plt.subplots(figsize=(7, 4))
    if horizontal:
        axis.barh(series.index.astype(str), series.values, color=color)
        axis.set_xlabel(axis_label)
    else:
        axis.bar(series.index.astype(str), series.values, color=color)
        axis.set_ylabel(axis_label)
        plt.setp(axis.get_xticklabels(), rotation=30, ha="right")
    axis.set_title(title)
    st.pyplot(figure, width="stretch")
    plt.close(figure)


def pie_chart(series: pd.Series, title: str):
    if series is None or series.empty:
        st.info("Tidak ada data untuk ditampilkan.")
        return
    figure, axis = plt.subplots(figsize=(6, 4))
    axis.pie(series.values, labels=series.index.astype(str), autopct="%1.0f%%", startangle=90)
    axis.set_title(title)
    st.pyplot(figure, width="stretch")
    plt.close(figure)


def scatter_chart(frame: pd.DataFrame, x: str, y: str, title: str, xlabel: str, ylabel: str, log: bool = True):
    data = frame.dropna(subset=[x, y])
    data = data[(data[x] > 0) & (data[y] > 0)]
    if data.empty:
        st.info("Tidak ada data untuk ditampilkan.")
        return
    figure, axis = plt.subplots(figsize=(7, 4))
    for continent, group in data.groupby("Continent"):
        axis.scatter(group[x], group[y], s=22, alpha=0.75, label=str(continent))
    if log:
        axis.set_xscale("log")
        axis.set_yscale("log")
    axis.set_title(title)
    axis.set_xlabel(xlabel)
    axis.set_ylabel(ylabel)
    axis.legend(fontsize=7, loc="best")
    st.pyplot(figure, width="stretch")
    plt.close(figure)


def format_number(value: float) -> str:
    if pd.isna(value):
        return "-"
    return f"{value:,.0f}"


st.title("Dashboard Negara dari Wikipedia")
st.caption(
    "Sumber: Wikipedia (MediaWiki API & Wikidata) dan pageviews 60 hari terakhir. "
    "Dashboard hanya menampilkan data hasil scraping yang tersimpan di data/dataset_final.csv."
)

if "flash_success" in st.session_state:
    st.success(st.session_state.pop("flash_success"))
if "flash_error" in st.session_state:
    st.error("Scraping gagal. Periksa detail berikut.")
    st.code(st.session_state.pop("flash_error"))

st.sidebar.header("Data")
refresh_clicked = st.sidebar.button("Refresh data (clear cache)")
scrape_clicked = st.sidebar.button("Scrape ulang (data terbaru)")

if scrape_clicked:
    with st.spinner("Scraping ulang dari Wikipedia. Proses ini bisa memakan waktu beberapa menit..."):
        success, output = run_scraper()
    st.cache_data.clear()
    if success:
        st.session_state["flash_success"] = "Scraping selesai. Data terbaru sudah dimuat."
    else:
        st.session_state["flash_error"] = output
    st.rerun()

if refresh_clicked:
    st.cache_data.clear()
    st.rerun()

if not os.path.exists(FINAL_CSV):
    st.warning(
        "Dataset belum tersedia. Klik 'Scrape ulang (data terbaru)' di sidebar "
        "atau jalankan `python scraping.py --task all` dari terminal."
    )
    st.stop()

modified_at = os.path.getmtime(FINAL_CSV)
df = load_data(FINAL_CSV, modified_at)

st.sidebar.caption(f"Terakhir di-scrape: {datetime.fromtimestamp(modified_at):%d %b %Y %H:%M}")
st.sidebar.caption(f"Jumlah baris: {len(df):,}")

st.sidebar.divider()
st.sidebar.header("Filter")

search = st.sidebar.text_input("Cari judul negara", "")
continent_options = sorted(df["Continent"].dropna().unique())
selected_continents = st.sidebar.multiselect(
    "Benua", continent_options, default=continent_options
)
population_range = scaled_range("Populasi (juta jiwa)", df["Population"], 1_000_000, 1.0)
area_range = scaled_range("Luas (ribu km²)", df["Area_KM2"], 1_000, 10.0)
pageview_range = scaled_range("Pageviews (ribu)", df["PV_Total"], 1_000, 10.0)

filtered = df.copy()
if search:
    filtered = filtered[filtered["Title"].str.contains(search, case=False, na=False)]
if selected_continents:
    filtered = filtered[filtered["Continent"].isin(selected_continents)]
else:
    filtered = filtered.iloc[0:0]

filtered = apply_range(filtered, "Population", population_range)
filtered = apply_range(filtered, "Area_KM2", area_range)
filtered = apply_range(filtered, "PV_Total", pageview_range)

st.sidebar.caption(f"Negara setelah filter: {len(filtered):,}")

st.subheader("Ringkasan")
kpi_columns = st.columns(5)
kpi_columns[0].metric("Jumlah Negara", format_number(len(filtered)))
kpi_columns[1].metric("Total Populasi", format_number(filtered["Population"].sum()))
kpi_columns[2].metric("Total Luas (km²)", format_number(filtered["Area_KM2"].sum()))
kpi_columns[3].metric("Total Pageviews (60 hari)", format_number(filtered["PV_Total"].sum()))
kpi_columns[4].metric("Rata-rata Kepadatan", format_number(filtered["Population_Density"].mean()))

tab_overview, tab_geo, tab_population, tab_popularity, tab_explorer = st.tabs(
    ["Overview", "Analisis Geografis", "Populasi", "Popularitas Wikipedia", "Article Explorer"]
)

with tab_overview:
    counts = filtered["Continent"].value_counts()
    left, right = st.columns([3, 2])
    with left:
        bar_chart(counts, "Jumlah Negara per Benua", "Jumlah negara")
    with right:
        pie_chart(counts, "Proporsi Negara per Benua")

    st.subheader("10 Negara dengan Populasi Terbesar")
    top_population = (
        filtered.dropna(subset=["Population"])
        .nlargest(10, "Population")
        .set_index("Title")["Population"]
    )
    bar_chart(top_population, "Top 10 Populasi", "Populasi", horizontal=True, color="#dd8452")

with tab_geo:
    if filtered.empty:
        st.info("Tidak ada data untuk filter saat ini.")
    else:
        aggregation = (
            filtered.groupby("Continent")
            .agg(
                Jumlah_Negara=("Title", "size"),
                Total_Populasi=("Population", "sum"),
                Rata_Rata_Luas=("Area_KM2", "mean"),
                Total_Pageviews=("PV_Total", "sum"),
            )
            .sort_values("Jumlah_Negara", ascending=False)
            .reset_index()
        )
        st.dataframe(
            aggregation,
            hide_index=True,
            width="stretch",
            column_config={
                "Total_Populasi": st.column_config.NumberColumn(format="%d"),
                "Rata_Rata_Luas": st.column_config.NumberColumn(format="%.0f"),
                "Total_Pageviews": st.column_config.NumberColumn(format="%d"),
            },
        )
        left, right = st.columns(2)
        with left:
            bar_chart(
                aggregation.set_index("Continent")["Jumlah_Negara"],
                "Jumlah Negara per Benua",
                "Jumlah negara",
            )
        with right:
            bar_chart(
                aggregation.set_index("Continent")["Total_Populasi"],
                "Total Populasi per Benua",
                "Populasi",
                horizontal=True,
                color="#55a868",
            )

with tab_population:
    left, right = st.columns(2)
    with left:
        largest = (
            filtered.dropna(subset=["Population"])
            .nlargest(10, "Population")
            .set_index("Title")["Population"]
        )
        bar_chart(largest, "10 Populasi Terbesar", "Populasi", horizontal=True, color="#dd8452")
    with right:
        densest = (
            filtered.dropna(subset=["Population_Density"])
            .nlargest(10, "Population_Density")
            .set_index("Title")["Population_Density"]
        )
        bar_chart(densest, "10 Kepadatan Penduduk Tertinggi", "Jiwa per km²", horizontal=True, color="#c44e52")

    st.subheader("Hubungan Luas Wilayah dan Populasi")
    scatter_chart(
        filtered,
        "Area_KM2",
        "Population",
        "Luas Wilayah vs Populasi (skala log)",
        "Luas (km²)",
        "Populasi",
    )

with tab_popularity:
    left, right = st.columns(2)
    with left:
        popular = (
            filtered.dropna(subset=["PV_Total"])
            .nlargest(10, "PV_Total")
            .set_index("Title")["PV_Total"]
        )
        bar_chart(popular, "10 Pageviews Terbanyak", "Pageviews (60 hari)", horizontal=True, color="#8172b3")
    with right:
        values = filtered["PV_Total"].dropna()
        if values.empty:
            st.info("Tidak ada data pageviews.")
        else:
            figure, axis = plt.subplots(figsize=(7, 4))
            axis.hist(values, bins=20, color="#8172b3", alpha=0.85)
            axis.set_title("Distribusi Pageviews")
            axis.set_xlabel("Pageviews (60 hari)")
            axis.set_ylabel("Jumlah negara")
            st.pyplot(figure, width="stretch")
            plt.close(figure)

    st.subheader("Populasi vs Pageviews")
    scatter_chart(
        filtered,
        "Population",
        "PV_Total",
        "Populasi vs Pageviews (skala log)",
        "Populasi",
        "Pageviews (60 hari)",
    )

with tab_explorer:
    st.subheader("Tabel Artikel")
    table = filtered[
        [
            "Title",
            "Continent",
            "Capital",
            "Population",
            "Area_KM2",
            "PV_Total",
            "URL",
        ]
    ].sort_values("Title")

    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={
            "Title": st.column_config.TextColumn("Negara"),
            "Continent": st.column_config.TextColumn("Benua"),
            "Capital": st.column_config.TextColumn("Ibu Kota"),
            "Population": st.column_config.NumberColumn("Populasi", format="%d"),
            "Area_KM2": st.column_config.NumberColumn("Luas (km²)", format="%.0f"),
            "PV_Total": st.column_config.NumberColumn("Pageviews (60 hari)", format="%d"),
            "URL": st.column_config.LinkColumn("Wikipedia", display_text="Buka artikel"),
        },
    )

    st.download_button(
        "Download CSV hasil filter",
        data=filtered.to_csv(index=False).encode("utf-8-sig"),
        file_name="hasil_filter_negara.csv",
        mime="text/csv",
    )

    if not table.empty:
        st.subheader("Detail Artikel")
        selected = st.selectbox("Pilih negara", table["Title"].tolist())
        row = filtered[filtered["Title"] == selected].iloc[0]
        st.markdown(f"**{row['Title']}** - {row.get('Capital', '-')}, {row.get('Continent', '-')}")
        st.write(row.get("Summary", "Ringkasan tidak tersedia."))
        if pd.notna(row.get("URL")):
            st.markdown(f"[Buka artikel Wikipedia]({row['URL']})")
    else:
        st.info("Tidak ada artikel yang cocok dengan filter.")
