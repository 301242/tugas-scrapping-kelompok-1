# -*- coding: utf-8 -*-
"""Dashboard Perkembangan Artificial Intelligence (Streamlit).

Menampilkan milestone AI hasil scraping halaman Wikipedia
"Timeline of artificial intelligence", ditambah statistik kunjungan artikel.

Jalankan:  streamlit run app.py
"""

import hmac
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from helpers import (
    NO_YEAR,
    PRE_1900,
    PRE_CENTURY_13,
    century_label,
    clean_text,
    decade_label,
    extract_year,
)

# ---------------------------------------------------------------------------
# Konfigurasi
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
SCRAPER_PATH = BASE_DIR / "scraping.py"
TIMELINE_CANDIDATES = [
    BASE_DIR / "data" / "dataset_final.csv",
    BASE_DIR / "output" / "dataset_final.csv",
    BASE_DIR / "data" / "dataset_perkembangan_ai.csv",
    BASE_DIR / "output" / "dataset_perkembangan_ai.csv",
]
PAGEVIEWS_CSV = BASE_DIR / "data" / "data_pageviews.csv"
ARTICLE_CSV = BASE_DIR / "data" / "data_artikel.csv"
METADATA_CSV = BASE_DIR / "data" / "data_metadata.csv"

BLUE = "#1F5FA6"
BLUE_LIGHT = "#9DB8DA"
AMBER = "#E08A1E"
INK = "#1C2733"
MUTED = "#6B7788"
GRID = "#E3E8EF"

MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
          "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

st.set_page_config(
    page_title="Dashboard Perkembangan AI",
    page_icon="🤖",
    layout="wide",
)

st.markdown(
    """
    <style>
      .block-container {padding-top: 2.2rem; max-width: 1200px;}
      h1 {font-weight: 700; letter-spacing: -0.01em;}
      [data-testid="stMetricValue"] {font-size: 1.9rem;}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Fungsi kecil
# ---------------------------------------------------------------------------
def fmt_int(value) -> str:
    """12345 -> '12.345' (pemisah ribuan gaya Indonesia)."""
    return f"{round(float(value)):,}".replace(",", ".")


def fmt_date(value) -> str:
    value = pd.Timestamp(value)
    return f"{value.day} {MONTHS[value.month]} {value.year}"


def md_escape(text: str) -> str:
    """Hindari karakter markdown/LaTeX (mis. $ atau ~) merusak tampilan teks."""
    return re.sub(r"([\\`*_{}\[\]<>~$|#])", r"\\\1", text)


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------
def get_credentials():
    username = password = ""
    try:
        username = str(st.secrets.get("DASHBOARD_USERNAME", ""))
        password = str(st.secrets.get("DASHBOARD_PASSWORD", ""))
    except Exception:  # file secrets.toml belum dibuat
        pass
    return (
        username or os.getenv("DASHBOARD_USERNAME", "admin"),
        password or os.getenv("DASHBOARD_PASSWORD", ""),
    )


def check_login():
    expected_user, expected_password = get_credentials()

    if not expected_password:
        st.error("Password dashboard belum dikonfigurasi.")
        st.write(
            "Buat file `.streamlit/secrets.toml` lalu isi:\n"
            "```toml\nDASHBOARD_USERNAME = \"admin\"\n"
            "DASHBOARD_PASSWORD = \"password-anda\"\n```"
        )
        st.stop()

    if st.session_state.get("authenticated"):
        return

    _, middle, _ = st.columns([1, 1.2, 1])
    with middle:
        st.title("Masuk")
        st.caption("Masukkan akun untuk membuka dashboard.")
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Masuk", type="primary", width="stretch")

        if submitted:
            user_ok = hmac.compare_digest(username.encode(), expected_user.encode())
            pass_ok = hmac.compare_digest(password.encode(), expected_password.encode())
            if user_ok and pass_ok:
                st.session_state["authenticated"] = True
                st.rerun()
            st.error("Username atau password salah.")
    st.stop()


check_login()


# ---------------------------------------------------------------------------
# Memuat data
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_timeline(csv_path: str, modified_at: float) -> pd.DataFrame:
    """Baca CSV timeline dan turunkan kolom Tahun, Periode, dan Abad."""
    data = pd.read_csv(csv_path, encoding="utf-8-sig")
    data["Date"] = data["Date"].fillna("").map(clean_text)
    data["Development"] = data["Development"].fillna("").map(clean_text)
    data = data[data["Development"] != ""].reset_index(drop=True)

    years = data["Date"].map(extract_year)
    data["Year"] = pd.to_numeric(years, errors="coerce").astype("Int64")
    data["Periode"] = [decade_label(y, d) for y, d in zip(data["Year"], data["Date"])]
    data["Abad"] = [century_label(y, d) for y, d in zip(data["Year"], data["Date"])]
    return data


@st.cache_data(show_spinner=False)
def load_pageviews(csv_path: str, modified_at: float) -> pd.DataFrame:
    data = pd.read_csv(csv_path, encoding="utf-8-sig")
    data["Date"] = pd.to_datetime(data["Date"], errors="coerce")
    data["Views"] = pd.to_numeric(data["Views"], errors="coerce")
    return data.dropna(subset=["Date", "Views"]).sort_values("Date").reset_index(drop=True)


@st.cache_data(show_spinner=False)
def load_article(article_path: str, metadata_path: str, modified_at: float) -> dict:
    info = {}
    for path in (article_path, metadata_path):
        if Path(path).is_file():
            frame = pd.read_csv(path, encoding="utf-8-sig")
            if not frame.empty:
                info.update(frame.iloc[0].to_dict())
    return info


def decade_order(labels) -> list:
    """Urutan kronologis dekade, tanpa celah (dekade kosong tetap muncul)."""
    labels = set(labels)
    decades = sorted(int(x[:4]) for x in labels if x.endswith("-an"))
    order = [PRE_1900] if PRE_1900 in labels else []
    if decades:
        order += [f"{d}-an" for d in range(decades[0], decades[-1] + 10, 10)]
    return order + ([NO_YEAR] if NO_YEAR in labels else [])


def century_order(labels) -> list:
    labels = set(labels)
    centuries = sorted(int(x.split("-")[-1]) for x in labels if x.startswith("Abad ke-"))
    order = [PRE_CENTURY_13] if PRE_CENTURY_13 in labels else []
    if centuries:
        order += [f"Abad ke-{c}" for c in range(centuries[0], centuries[-1] + 1)]
    return order + ([NO_YEAR] if NO_YEAR in labels else [])


# ---------------------------------------------------------------------------
# Scraping dari dashboard
# ---------------------------------------------------------------------------
def explain_failure(log: str) -> str:
    if re.search(r"429|Too Many Requests", log):
        return "Wikipedia sedang membatasi permintaan (terlalu sering). Tunggu 5-10 menit lalu coba lagi."
    if re.search(r"Gagal mengambil|ConnectionError|Max retries|NameResolution", log):
        return "Tidak dapat terhubung ke Wikipedia. Periksa koneksi internet, lalu coba lagi."
    if re.search(r"belum terpasang|ModuleNotFoundError|ImportError", log):
        return "Ada library yang belum terpasang. Jalankan: pip install -r requirements.txt"
    if "batas waktu" in log:
        return "Proses terlalu lama. Coba lagi, atau jalankan python scraping.py dari terminal."
    return "Scraping berhenti karena error. Buka log di bawah untuk detailnya."


def run_scraper() -> None:
    """Jalankan scraping.py sebagai proses terpisah dan simpan hasilnya."""
    started = time.time()
    if not SCRAPER_PATH.is_file():
        ok, log = False, f"File scraping.py tidak ditemukan di: {SCRAPER_PATH}"
    else:
        env = os.environ.copy()
        env["MPLBACKEND"] = "Agg"
        # Penting di Windows: tanpa ini output proses anak memakai cp1252 dan
        # crash saat menemui huruf seperti "ū" pada teks Wikipedia.
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            result = subprocess.run(
                [sys.executable, str(SCRAPER_PATH)],
                cwd=str(BASE_DIR),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=600,
                env=env,
            )
            ok = result.returncode == 0
            log = result.stdout or ""
            if result.stderr:
                log += "\n--- STDERR ---\n" + result.stderr
        except subprocess.TimeoutExpired:
            ok, log = False, "Proses scraping melewati batas waktu 10 menit."
        except OSError as error:
            ok, log = False, f"Scraper tidak dapat dijalankan: {error}"

    st.session_state["scrape"] = {
        "ok": ok,
        "log": log,
        "finished": datetime.now(),
        "seconds": time.time() - started,
    }
    if ok:
        st.cache_data.clear()


# ---------------------------------------------------------------------------
# Sidebar: kerangka (diisi bertahap agar urutan tampilan tetap rapi)
# ---------------------------------------------------------------------------
st.sidebar.title("Dashboard AI")
filter_box = st.sidebar.container()
data_box = st.sidebar.container()
account_box = st.sidebar.container()

with account_box:
    st.divider()
    if st.button("Keluar", width="stretch"):
        st.session_state.pop("authenticated", None)
        st.rerun()

with data_box:
    st.divider()
    st.markdown("**Data**")
    if st.button("Perbarui data dari Wikipedia", type="primary", width="stretch"):
        with st.spinner("Mengambil data dari Wikipedia. Mohon tunggu..."):
            run_scraper()

    outcome = st.session_state.get("scrape")
    if outcome:
        when = outcome["finished"].strftime("%H:%M")
        if outcome["ok"]:
            st.success(f"Data diperbarui pukul {when} ({outcome['seconds']:.0f} detik).")
        else:
            st.error(explain_failure(outcome["log"]))
        with st.expander("Lihat log scraping"):
            st.code(outcome["log"] or "(log kosong)", language="text")

# ---------------------------------------------------------------------------
# Muat data
# ---------------------------------------------------------------------------
timeline_csv = next((p for p in TIMELINE_CANDIDATES if p.is_file()), None)
if timeline_csv is None:
    st.title("Dashboard Perkembangan AI")
    st.info(
        "Data belum tersedia. Klik **Perbarui data dari Wikipedia** di sidebar "
        "untuk mengambilnya, atau jalankan `python scraping.py` dari terminal."
    )
    st.stop()

mtime = timeline_csv.stat().st_mtime
try:
    df = load_timeline(str(timeline_csv), mtime)
except (KeyError, ValueError, pd.errors.ParserError) as error:
    st.error(f"File {timeline_csv.name} tidak sesuai format yang diharapkan: {error}")
    st.caption("Kolom yang dibutuhkan: Date dan Development. Jalankan scraping ulang.")
    st.stop()

if df.empty:
    st.warning("File data kosong. Jalankan scraping ulang.")
    st.stop()

with data_box:
    updated_at = datetime.fromtimestamp(mtime)
    st.caption(
        f"Terakhir diperbarui: {fmt_date(updated_at)}, {updated_at:%H:%M} "
        f"({fmt_int(len(df))} baris)"
    )

# ---------------------------------------------------------------------------
# Filter
# ---------------------------------------------------------------------------
all_periods = decade_order(df["Periode"])
with filter_box:
    st.markdown("**Filter**")
    keyword = st.text_input("Cari kata kunci", placeholder="mis. chess, neural, GPT")
    if len(all_periods) >= 2:
        first, last = st.select_slider(
            "Rentang periode",
            options=all_periods,
            value=(all_periods[0], all_periods[-1]),
        )
        selected = all_periods[all_periods.index(first): all_periods.index(last) + 1]
    else:
        selected = all_periods

filtered = df[df["Periode"].isin(selected)]
keyword = keyword.strip()
if keyword:
    filtered = filtered[
        filtered["Development"].str.contains(keyword, case=False, regex=False)
        | filtered["Date"].str.contains(keyword, case=False, regex=False)
    ]

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("Perkembangan Artificial Intelligence")
st.markdown(
    "Milestone AI dari zaman kuno sampai sekarang, diambil dari halaman Wikipedia "
    "[Timeline of artificial intelligence]"
    "(https://en.wikipedia.org/wiki/Timeline_of_artificial_intelligence)."
)

if filtered.empty:
    st.info("Tidak ada milestone yang cocok dengan filter. Ubah kata kunci atau rentang periode.")
    st.stop()

# ---------------------------------------------------------------------------
# Ringkasan angka
# ---------------------------------------------------------------------------
decade_counts = filtered["Periode"].value_counts()
decade_only = decade_counts[decade_counts.index.str.endswith("-an")]
if decade_only.empty:
    busiest_value, busiest_note = "-", ""
else:
    top = decade_only[decade_only == decade_only.max()].index.tolist()
    busiest_value = " & ".join(sorted(top)[:2])
    busiest_note = f"{int(decade_only.max())} milestone"

dated = filtered["Year"].dropna()
year_span = f"{int(dated.min())}–{int(dated.max())}" if not dated.empty else "-"

pageviews = None
if PAGEVIEWS_CSV.is_file():
    try:
        pageviews = load_pageviews(str(PAGEVIEWS_CSV), PAGEVIEWS_CSV.stat().st_mtime)
    except (KeyError, ValueError, pd.errors.ParserError):
        pageviews = None  # format tidak sesuai: bagian popularitas dilewati
    if pageviews is not None and pageviews.empty:
        pageviews = None

kpis = st.columns(4)
with kpis[0].container(border=True):
    st.metric("Total milestone", fmt_int(len(filtered)))
with kpis[1].container(border=True):
    st.metric("Rentang tahun", year_span)
with kpis[2].container(border=True):
    st.metric("Dekade paling aktif", busiest_value)
    if busiest_note:
        st.caption(busiest_note)
with kpis[3].container(border=True):
    st.metric(
        "Kunjungan artikel per hari",
        fmt_int(pageviews["Views"].mean()) if pageviews is not None else "-",
    )
    st.caption("Rata-rata 365 hari terakhir" if pageviews is not None else "Data belum ada")

st.write("")
tab_overview, tab_timeline, tab_popularity, tab_data = st.tabs(
    ["Ringkasan", "Linimasa", "Popularitas artikel", "Data"]
)


# ---------------------------------------------------------------------------
# Grafik
# ---------------------------------------------------------------------------
def style_chart(chart: alt.Chart) -> alt.Chart:
    return (
        chart.configure_view(stroke=None)
        .configure_axis(
            gridColor=GRID, domainColor=GRID, tickColor=GRID,
            labelColor=MUTED, titleColor=MUTED, labelFontSize=12, titleFontSize=12,
        )
        .configure_legend(labelColor=INK, titleColor=MUTED, orient="top", title=None)
    )


def bar_chart(counts: pd.DataFrame, order: list, highlight: list) -> alt.Chart:
    base = alt.Chart(counts).encode(
        x=alt.X("Periode:N", sort=order, title=None, axis=alt.Axis(labelAngle=-35)),
        y=alt.Y("Jumlah:Q", title="Jumlah milestone", axis=alt.Axis(tickMinStep=1)),
    )
    bars = base.mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        color=alt.condition(
            alt.FieldOneOfPredicate(field="Periode", oneOf=highlight or [""]),
            alt.value(AMBER),
            alt.value(BLUE),
        ),
        tooltip=[alt.Tooltip("Periode:N", title="Periode"),
                 alt.Tooltip("Jumlah:Q", title="Milestone")],
    )
    labels = (
        base.mark_text(dy=-8, fontSize=12, color=INK)
        .encode(text="Jumlah:Q")
        .transform_filter(alt.datum.Jumlah > 0)
    )
    return style_chart((bars + labels).properties(height=340))


def growth_chart(frame: pd.DataFrame, base_count: int):
    """Akumulasi milestone per tahun sejak 1900."""
    recent = frame[frame["Year"].notna() & (frame["Year"] >= 1900)]
    if recent.empty:
        return None
    years = pd.RangeIndex(1900, int(recent["Year"].max()) + 1)
    per_year = recent["Year"].astype(int).value_counts().reindex(years, fill_value=0).sort_index()
    growth = pd.DataFrame({
        "Tahun": years,
        "Milestone tahun ini": per_year.values,
        "Total": per_year.cumsum().values + base_count,
    })
    base = alt.Chart(growth).encode(
        x=alt.X("Tahun:Q", title=None, scale=alt.Scale(zero=False), axis=alt.Axis(format="d")),
        y=alt.Y("Total:Q", title="Total milestone (akumulasi)"),
    )
    line = base.mark_line(interpolate="step-after", color=BLUE, strokeWidth=2.5)
    points = (
        base.mark_circle(color=BLUE, size=45)
        .encode(tooltip=[
            alt.Tooltip("Tahun:Q", title="Tahun", format="d"),
            alt.Tooltip("Milestone tahun ini:Q", title="Milestone tahun ini"),
            alt.Tooltip("Total:Q", title="Total sampai tahun ini"),
        ])
        .transform_filter(alt.datum["Milestone tahun ini"] > 0)
    )
    return style_chart((line + points).properties(height=260))


def views_chart(frame: pd.DataFrame) -> alt.Chart:
    wide = frame[["Date", "Views"]].rename(columns={"Date": "Tanggal", "Views": "Harian"}).copy()
    wide["Rata-rata 7 hari"] = wide["Harian"].rolling(7, min_periods=1).mean().round(0)
    long = wide.melt("Tanggal", var_name="Seri", value_name="Kunjungan")

    lines = alt.Chart(long).mark_line().encode(
        x=alt.X("Tanggal:T", title=None, axis=alt.Axis(format="%b %Y")),
        y=alt.Y("Kunjungan:Q", title="Kunjungan per hari"),
        color=alt.Color(
            "Seri:N",
            scale=alt.Scale(domain=["Harian", "Rata-rata 7 hari"], range=[BLUE_LIGHT, BLUE]),
        ),
        strokeWidth=alt.StrokeWidth(
            "Seri:N",
            scale=alt.Scale(domain=["Harian", "Rata-rata 7 hari"], range=[1.2, 2.8]),
            legend=None,
        ),
    )
    nearest = alt.selection_point(
        fields=["Tanggal"], nearest=True, on="mouseover", empty=False, clear="mouseout"
    )
    hover = (
        alt.Chart(wide).mark_rule(color=MUTED)
        .encode(
            x="Tanggal:T",
            opacity=alt.condition(nearest, alt.value(0.6), alt.value(0)),
            tooltip=[
                alt.Tooltip("Tanggal:T", title="Tanggal", format="%d %b %Y"),
                alt.Tooltip("Harian:Q", title="Kunjungan"),
                alt.Tooltip("Rata-rata 7 hari:Q", title="Rata-rata 7 hari", format=".0f"),
            ],
        )
        .add_params(nearest)
    )
    return style_chart((lines + hover).properties(height=320))


# ---------------------------------------------------------------------------
# Tab: Ringkasan
# ---------------------------------------------------------------------------
with tab_overview:
    st.subheader("Kapan AI paling banyak berkembang?")
    view = st.radio("Kelompokkan", ["Per dekade", "Per abad"], horizontal=True,
                    label_visibility="collapsed")

    if view == "Per dekade":
        column, order, skip = "Periode", decade_order(selected), PRE_1900
    else:
        column, order, skip = "Abad", century_order(filtered["Abad"]), PRE_CENTURY_13

    counts_raw = filtered[column].value_counts()
    counts = pd.DataFrame({"Periode": order, "Jumlah": [int(counts_raw.get(o, 0)) for o in order]})

    comparable = counts[counts["Periode"] != skip]
    peak = []
    if not comparable.empty and comparable["Jumlah"].max() > 0:
        peak = comparable.loc[comparable["Jumlah"] == comparable["Jumlah"].max(), "Periode"].tolist()
        st.caption(
            f"Paling ramai: {' dan '.join(peak)} dengan {int(comparable['Jumlah'].max())} milestone "
            "(ditandai warna oranye)."
        )
    st.altair_chart(bar_chart(counts, order, peak), width="stretch")
    if skip in set(counts["Periode"]):
        st.caption(f"“{skip}” menggabungkan semua peristiwa lebih awal, termasuk zaman kuno.")

    st.subheader("Pertumbuhan jumlah milestone")
    growth = growth_chart(filtered, int((filtered["Periode"] == PRE_1900).sum()))
    if growth is None:
        st.info("Belum ada milestone bertahun 1900 atau setelahnya pada filter ini.")
    else:
        st.caption("Garis menghitung seluruh milestone yang sudah terjadi sampai tahun tersebut.")
        st.altair_chart(growth, width="stretch")

# ---------------------------------------------------------------------------
# Tab: Linimasa
# ---------------------------------------------------------------------------
with tab_timeline:
    st.subheader("Peristiwa penting AI")
    newest_first = st.toggle("Tampilkan yang terbaru lebih dulu", value=False)

    groups = [p for p in decade_order(filtered["Periode"]) if p in set(filtered["Periode"])]
    if newest_first:
        groups.reverse()
    expand_all = bool(keyword) or len(groups) <= 2

    for index, group in enumerate(groups):
        rows = filtered[filtered["Periode"] == group].copy()
        rows["_sort"] = rows["Year"].fillna(-9999)
        rows = rows.sort_values("_sort", ascending=not newest_first, kind="stable")
        with st.expander(f"{group} ({len(rows)} peristiwa)", expanded=expand_all or index == 0):
            for _, row in rows.iterrows():
                st.markdown(f"**{md_escape(row['Date'])}**  \n{md_escape(row['Development'])}")

# ---------------------------------------------------------------------------
# Tab: Popularitas artikel
# ---------------------------------------------------------------------------
with tab_popularity:
    st.subheader("Seberapa sering artikel ini dibaca?")
    if pageviews is None:
        st.info("Data kunjungan belum tersedia. Klik **Perbarui data dari Wikipedia** di sidebar.")
    else:
        peak_row = pageviews.loc[pageviews["Views"].idxmax()]
        c1, c2, c3 = st.columns(3)
        with c1.container(border=True):
            st.metric("Total kunjungan", fmt_int(pageviews["Views"].sum()))
            st.caption(
                f"{fmt_date(pageviews['Date'].min())} – {fmt_date(pageviews['Date'].max())}"
            )
        with c2.container(border=True):
            st.metric("Rata-rata per hari", fmt_int(pageviews["Views"].mean()))
        with c3.container(border=True):
            st.metric("Hari tersibuk", fmt_int(peak_row["Views"]))
            st.caption(fmt_date(peak_row["Date"]))

        st.altair_chart(views_chart(pageviews), width="stretch")

    article = load_article(
        str(ARTICLE_CSV), str(METADATA_CSV),
        max((p.stat().st_mtime for p in (ARTICLE_CSV, METADATA_CSV) if p.is_file()), default=0.0),
    )
    if article:
        st.subheader("Tentang artikel")
        st.markdown(f"**{article.get('Title', 'Timeline of artificial intelligence')}**")
        if article.get("Summary") and isinstance(article["Summary"], str):
            st.write(article["Summary"])
        meta = st.columns(4)
        if article.get("Last_Revision"):
            meta[0].metric("Revisi terakhir", fmt_date(str(article["Last_Revision"])[:10]))
        if "Category_Count" in article:
            meta[1].metric("Kategori", fmt_int(article["Category_Count"]))
        if "Internal_Link_Count" in article:
            meta[2].metric("Tautan internal", fmt_int(article["Internal_Link_Count"]))
        if "Image_Count" in article:
            meta[3].metric("Gambar", fmt_int(article["Image_Count"]))
        if isinstance(article.get("URL"), str):
            st.link_button("Buka artikel di Wikipedia", article["URL"])

# ---------------------------------------------------------------------------
# Tab: Data
# ---------------------------------------------------------------------------
with tab_data:
    st.subheader("Tabel data hasil scraping")
    st.caption(f"{fmt_int(len(filtered))} baris sesuai filter. Klik judul kolom untuk mengurutkan.")
    table = filtered.sort_values("Year", na_position="first", kind="stable")[
        ["Year", "Date", "Periode", "Development"]
    ].rename(columns={
        "Year": "Tahun", "Date": "Tanggal asli", "Development": "Perkembangan",
    })
    st.dataframe(
        table,
        width="stretch",
        hide_index=True,
        column_config={
            "Tahun": st.column_config.NumberColumn("Tahun", format="%d", width="small"),
            "Tanggal asli": st.column_config.TextColumn("Tanggal asli", width="small"),
            "Periode": st.column_config.TextColumn("Periode", width="small"),
            "Perkembangan": st.column_config.TextColumn("Perkembangan", width="large"),
        },
    )
    st.download_button(
        "Unduh CSV (sesuai filter)",
        data=table.to_csv(index=False).encode("utf-8-sig"),
        file_name="perkembangan_ai_terfilter.csv",
        mime="text/csv",
    )

st.divider()
st.caption(f"Sumber: Wikipedia, Timeline of artificial intelligence. Berkas data: {timeline_csv.name}.")
