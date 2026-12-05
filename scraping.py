# -*- coding: utf-8 -*-


import importlib.util
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote


# ============================================================
# 0. MEMASTIKAN LIBRARY TERSEDIA
# ============================================================
# Bagian ini memeriksa library sebelum import utama.
# Jika ada yang belum terpasang, program akan memasangnya ke
# interpreter Python yang sedang menjalankan file ini.

REQUIRED_PACKAGES = {
    "requests": "requests",
    "pandas": "pandas",
    "matplotlib": "matplotlib",
    "seaborn": "seaborn",
    "bs4": "beautifulsoup4",
}

missing_packages = [
    package_name
    for module_name, package_name in REQUIRED_PACKAGES.items()
    if importlib.util.find_spec(module_name) is None
]

if missing_packages:
    print("Library berikut belum tersedia:", ", ".join(missing_packages))
    print("Program sedang mencoba memasangnya ke Python yang aktif...")
    try:
        subprocess.check_call([
            sys.executable, "-m", "pip", "install", *missing_packages
        ])
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            "Instalasi library otomatis gagal. Pastikan koneksi internet aktif, "
            "lalu jalankan di terminal VS Code:\n"
            f'"{sys.executable}" -m pip install ' + " ".join(missing_packages)
        ) from error

import requests
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from bs4 import BeautifulSoup


# ============================================================
# 1. PENGATURAN AWAL
# ============================================================

URL = "https://en.wikipedia.org/wiki/Timeline_of_artificial_intelligence"
API_URL = "https://en.wikipedia.org/w/api.php"

HEADERS = {
    "User-Agent": (
        "StudentWikipediaScraper/1.0 "
        "(educational data analysis project)"
    )
}

# Semua file hasil akan disimpan dalam folder output di lokasi script ini.
BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

sns.set_theme(style="whitegrid")


def save_csv(dataframe, filename):
    """Simpan DataFrame ke folder output dengan encoding yang sesuai untuk Excel."""
    output_path = OUTPUT_DIR / filename
    dataframe.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"File tersimpan: {output_path}")


def show_preview(dataframe, title, rows=10):
    """Tampilkan cuplikan DataFrame di terminal VS Code."""
    print(f"\n{title}")
    if dataframe.empty:
        print("(Data kosong)")
    else:
        print(dataframe.head(rows).to_string(index=False))


# ============================================================
# 2. MENGAMBIL HALAMAN WIKIPEDIA
# ============================================================

print("=" * 60)
print("PROSES WEB SCRAPING WIKIPEDIA")
print("=" * 60)

try:
    response = requests.get(URL, headers=HEADERS, timeout=30)
    response.raise_for_status()
except requests.RequestException as error:
    raise SystemExit(
        f"Gagal mengambil halaman Wikipedia: {error}\n"
        "Periksa koneksi internet atau coba jalankan kembali."
    )

soup = BeautifulSoup(response.text, "html.parser")
page_title = (
    soup.title.get_text(" ", strip=True)
    if soup.title else "Tidak diketahui"
)

print("Judul halaman:", page_title)
print("HTTP status:", response.status_code)
print("Jumlah tabel wikitable:", len(soup.select("table.wikitable")))


# ============================================================
# 3. EKSTRAKSI BARIS DARI TABEL TIMELINE
# ============================================================

records = []

for table_index, table in enumerate(soup.select("table.wikitable")):
    for row in table.select("tr"):
        cells = row.find_all(["th", "td"], recursive=False)
        values = [cell.get_text(" ", strip=True) for cell in cells]
        values = [re.sub(r"\s+", " ", value).strip() for value in values]
        values = [value for value in values if value]

        # Lewati baris kosong dan baris yang seluruh selnya merupakan header.
        if len(values) < 2:
            continue
        if cells and all(cell.name == "th" for cell in cells):
            continue

        date_text = values[0]
        development = " | ".join(values[1:])

        if date_text.lower() in {"date", "year", "period"}:
            continue

        if development:
            records.append({
                "Date": date_text,
                "Development": development,
                "Source_Table": table_index + 1
            })

df_raw = pd.DataFrame(
    records,
    columns=["Date", "Development", "Source_Table"]
)

if df_raw.empty:
    raise SystemExit(
        "Tidak ada baris tabel yang berhasil diekstrak. "
        "Kemungkinan struktur halaman Wikipedia berubah. "
        "Periksa tabel pada halaman sumber."
    )

df_raw = df_raw.drop_duplicates(
    subset=["Date", "Development"]
).reset_index(drop=True)

print("\nJumlah baris hasil ekstraksi:", len(df_raw))
show_preview(df_raw, "Preview data mentah:")


# ============================================================
# 4. CLEANING DATA DAN EKSTRAKSI TAHUN
# ============================================================

def extract_year(value):
    """Ambil tahun empat digit dari teks tanggal jika tersedia."""
    match = re.search(
        r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)",
        str(value)
    )
    return int(match.group(1)) if match else pd.NA


df = df_raw.copy()
df["Date"] = df["Date"].astype("string").str.strip()
df["Development"] = (
    df["Development"]
    .astype("string")
    .str.replace(r"\s+", " ", regex=True)
    .str.strip()
)
df["Year"] = df["Date"].apply(extract_year).astype("Int64")

df = df.dropna(subset=["Development"]).copy()
df = df[df["Development"].str.len() > 0].copy()
df = df.drop_duplicates(
    subset=["Date", "Development"]
).reset_index(drop=True)

df["Decade"] = pd.Series(pd.NA, index=df.index, dtype="Int64")
df["Century"] = pd.Series(pd.NA, index=df.index, dtype="Int64")
mask_year = df["Year"].notna()

df.loc[mask_year, "Decade"] = (
    (df.loc[mask_year, "Year"].astype(int) // 10) * 10
).astype("Int64")

df.loc[mask_year, "Century"] = (
    ((df.loc[mask_year, "Year"].astype(int) - 1) // 100) + 1
).astype("Int64")

print("\nJumlah baris setelah cleaning:", len(df))
print("Baris dengan tahun berhasil diekstrak:", int(mask_year.sum()))
show_preview(df, "Preview data setelah cleaning:", rows=15)


# ============================================================
# 5. MENAMPILKAN PERKEMBANGAN AI ABAD KE-21
# ============================================================

df_21st_century = (
    df[df["Year"].notna() & (df["Year"] >= 2001)]
    .sort_values("Year")
    .reset_index(drop=True)
)

show_preview(
    df_21st_century[["Year", "Date", "Development"]],
    "Perkembangan AI sejak tahun 2001:",
    rows=20
)
print("Jumlah perkembangan sejak 2001:", len(df_21st_century))


# ============================================================
# 6. VISUALISASI JUMLAH MILESTONE PER DEKADE
# ============================================================

decade_counts = (
    df.dropna(subset=["Decade"])
    .groupby("Decade")
    .size()
    .rename("Count")
    .reset_index()
    .sort_values("Decade")
)

if decade_counts.empty:
    print("\nGrafik dekade tidak dibuat karena tidak ada tahun yang berhasil diekstrak.")
else:
    decade_counts["Decade_Label"] = (
        decade_counts["Decade"].astype(int).astype(str) + "s"
    )

    plt.figure(figsize=(12, 6))
    ax = sns.lineplot(
        data=decade_counts,
        x="Decade_Label",
        y="Count",
        marker="o",
        linewidth=2
    )

    for _, row in decade_counts.iterrows():
        ax.annotate(
            str(int(row["Count"])),
            (row["Decade_Label"], row["Count"]),
            xytext=(0, 8),
            textcoords="offset points",
            ha="center"
        )

    plt.title("Jumlah Milestone AI Berdasarkan Dekade")
    plt.xlabel("Dekade")
    plt.ylabel("Jumlah milestone")
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "grafik_milestone_per_dekade.png", dpi=300)
    plt.show()
    plt.close()

show_preview(decade_counts, "Jumlah milestone per dekade:")


# ============================================================
# 7. VISUALISASI JUMLAH MILESTONE PER ABAD
# ============================================================

century_counts = (
    df.dropna(subset=["Century"])
    .groupby("Century")
    .size()
    .sort_index()
)

if century_counts.empty:
    print("\nGrafik abad tidak dibuat karena tidak ada tahun yang berhasil diekstrak.")
else:
    century_labels = [
        f"Abad ke-{int(century)}"
        for century in century_counts.index
    ]

    plt.figure(figsize=(9, 5))
    bars = plt.bar(century_labels, century_counts.values)
    plt.title("Distribusi Milestone AI Berdasarkan Abad")
    plt.xlabel("Periode")
    plt.ylabel("Jumlah milestone")

    for bar, value in zip(bars, century_counts.values):
        plt.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            str(int(value)),
            ha="center",
            va="bottom"
        )

    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "grafik_milestone_per_abad.png", dpi=300)
    plt.show()
    plt.close()


# ============================================================
# 8. MENYIMPAN DATASET HASIL SCRAPING
# ============================================================

save_csv(df, "dataset_perkembangan_ai.csv")
print("Ukuran dataset:", df.shape)

if not df.empty:
    show_preview(
        df.sample(min(5, len(df)), random_state=42),
        "Contoh sampel data:"
    )


# ============================================================
# 9. MENGAMBIL INFORMASI LENGKAP ARTIKEL WIKIPEDIA VIA API
# ============================================================

params = {
    "action": "query",
    "format": "json",
    "titles": "Timeline of artificial intelligence",
    "prop": "extracts|categories|links|images|revisions",
    "exintro": 1,
    "explaintext": 1,
    "cllimit": "max",
    "pllimit": "max",
    "imlimit": "max",
    "rvprop": "timestamp",
    "rvlimit": 1
}

try:
    api_response = requests.get(
        API_URL,
        params=params,
        headers=HEADERS,
        timeout=30
    )
    api_response.raise_for_status()
    api_data = api_response.json()
except (requests.RequestException, ValueError) as error:
    raise SystemExit(f"Gagal mengambil metadata Wikipedia: {error}")

pages = api_data.get("query", {}).get("pages", {})
if not pages:
    raise SystemExit("Data artikel tidak ditemukan pada respons Wikipedia API.")

page_data = next(iter(pages.values()))

article_title = page_data.get("title", "Tidak diketahui")
article_summary = page_data.get("extract", "")

article_url = (
    "https://en.wikipedia.org/wiki/"
    + quote(article_title.replace(" ", "_"), safe="()_")
)

revision_list = page_data.get("revisions", [])
last_revision = (
    revision_list[0].get("timestamp")
    if revision_list else None
)

categories = [
    item["title"].replace("Category:", "")
    for item in page_data.get("categories", [])
]
internal_links = page_data.get("links", [])
image_titles = page_data.get("images", [])

df_artikel = pd.DataFrame([{
    "Title": article_title,
    "Summary": article_summary,
    "URL": article_url,
    "Last_Revision": last_revision
}])

df_metadata = pd.DataFrame([{
    "Title": article_title,
    "Categories": "; ".join(categories),
    "Category_Count": len(categories),
    "Internal_Link_Count": len(internal_links),
    "Image_Count": len(image_titles)
}])

show_preview(df_artikel, "Informasi artikel Wikipedia:")
show_preview(df_metadata, "Metadata artikel Wikipedia:")


# ============================================================
# 10. MENGAMBIL DATA JUMLAH KUNJUNGAN HALAMAN (PAGEVIEWS)
# ============================================================

end_date = datetime.now(timezone.utc).date() - timedelta(days=2)
start_date = end_date - timedelta(days=364)

start_text = start_date.strftime("%Y%m%d")
end_text = end_date.strftime("%Y%m%d")

article_for_api = quote(
    article_title.replace(" ", "_"),
    safe="()_"
)

pageviews_url = (
    "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
    f"en.wikipedia.org/all-access/user/{article_for_api}/daily/"
    f"{start_text}/{end_text}"
)

try:
    pv_response = requests.get(
        pageviews_url,
        headers=HEADERS,
        timeout=30
    )
    pv_response.raise_for_status()
    pv_data = pv_response.json()
    df_pageviews = pd.DataFrame(pv_data.get("items", []))
except (requests.RequestException, ValueError) as error:
    print(f"\nPeringatan: data pageviews tidak berhasil diambil: {error}")
    df_pageviews = pd.DataFrame(columns=["Article", "Date", "Views"])

if not df_pageviews.empty:
    df_pageviews = df_pageviews.rename(columns={
        "article": "Article",
        "timestamp": "Timestamp",
        "views": "Views"
    })

    df_pageviews["Date"] = pd.to_datetime(
        df_pageviews["Timestamp"].astype(str).str[:8],
        format="%Y%m%d",
        errors="coerce"
    )

    df_pageviews = df_pageviews[["Article", "Date", "Views"]]

show_preview(df_pageviews, "Preview data pageviews:")


# ============================================================
# 11. MENGGABUNGKAN DATA ARTIKEL DAN METADATA
# ============================================================

df_artikel_lengkap = df.copy()

df_artikel_lengkap["Article_Title"] = article_title
df_artikel_lengkap["Article_URL"] = article_url
df_artikel_lengkap["Last_Revision"] = last_revision
df_artikel_lengkap["Categories"] = "; ".join(categories)
df_artikel_lengkap["Category_Count"] = len(categories)
df_artikel_lengkap["Internal_Link_Count"] = len(internal_links)
df_artikel_lengkap["Image_Count"] = len(image_titles)

show_preview(
    df_artikel_lengkap,
    "Preview dataset lengkap:",
    rows=10
)


# ============================================================
# 12. MENYIMPAN SELURUH HASIL SCRAPING
# ============================================================

save_csv(df, "dataset_perkembangan_ai.csv")
save_csv(df_artikel, "data_artikel.csv")
save_csv(df_metadata, "data_metadata.csv")
save_csv(df_pageviews, "data_pageviews.csv")
save_csv(df_artikel_lengkap, "data_artikel_lengkap.csv")

print("\n" + "=" * 60)
print("PROSES SCRAPING SELESAI")
print(f"Seluruh file CSV dan grafik tersimpan di: {OUTPUT_DIR}")
print("=" * 60)
