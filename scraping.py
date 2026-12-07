# -*- coding: utf-8 -*-
"""Scraper Wikipedia: Timeline of artificial intelligence.

Menghasilkan beberapa file CSV dan dua grafik PNG di folder ``data/``.

Cara pakai:
    python scraping.py                # ambil data dan simpan grafik
    python scraping.py --show-plots   # tampilkan juga jendela grafik

Script ini juga dipanggil oleh tombol "Perbarui data" di dashboard (app.py).
"""

import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

# Di Windows, output yang di-pipe (misalnya saat dipanggil dari Streamlit)
# memakai cp1252 sehingga huruf seperti "ū" atau "Č" menyebabkan
# UnicodeEncodeError. Paksa UTF-8 supaya script tidak crash.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

try:
    import matplotlib

    if "--show-plots" not in sys.argv:
        matplotlib.use("Agg")  # simpan grafik ke file tanpa membuka jendela

    import matplotlib.pyplot as plt
    import pandas as pd
    import requests
    import seaborn as sns
    from bs4 import BeautifulSoup
except ImportError as error:
    sys.exit(
        f"Library '{error.name}' belum terpasang.\n"
        "Jalankan perintah berikut lalu coba lagi:\n"
        f'"{sys.executable}" -m pip install -r requirements.txt'
    )

from helpers import clean_text, extract_year

URL = "https://en.wikipedia.org/wiki/Timeline_of_artificial_intelligence"
API_URL = "https://en.wikipedia.org/w/api.php"

# Wikimedia menyarankan User-Agent berisi kontak. Opsional: atur environment
# variable WIKI_CONTACT (mis. email kelompok) agar permintaan lebih "dipercaya".
_CONTACT = os.getenv("WIKI_CONTACT", "").strip()
HEADERS = {
    "User-Agent": (
        "StudentWikipediaScraper/1.0 "
        f"(educational data analysis project{'; ' + _CONTACT if _CONTACT else ''}; python-requests)"
    )
}

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "data"
OUTPUT_DIR.mkdir(exist_ok=True)

sns.set_theme(style="whitegrid")


# ---------------------------------------------------------------------------
# Fungsi bantu
# ---------------------------------------------------------------------------
def save_csv(dataframe, filename):
    """Simpan DataFrame ke CSV (UTF-8 dengan BOM agar nyaman dibuka di Excel).

    File ditulis ke berkas sementara lalu diganti sekaligus, sehingga dashboard
    tidak pernah membaca file yang baru setengah tertulis.
    """
    output_path = OUTPUT_DIR / filename
    temp_path = output_path.with_name(output_path.name + ".tmp")
    dataframe.to_csv(temp_path, index=False, encoding="utf-8-sig")
    temp_path.replace(output_path)
    print(f"File tersimpan: {output_path}")


def show_preview(dataframe, title, rows=5):
    """Cetak cuplikan DataFrame ke log (teks panjang dipotong)."""
    print(f"\n{title}")
    if dataframe.empty:
        print("(Data kosong)")
    else:
        print(dataframe.head(rows).to_string(index=False, max_colwidth=70))


def http_get(url, **kwargs):
    """GET dengan 3 kali percobaan; saat kena rate limit (429) menunggu sesuai
    header Retry-After (atau jeda bertahap jika header tidak ada)."""
    last_error = None
    for attempt in range(1, 4):
        try:
            response = requests.get(url, headers=HEADERS, timeout=30, **kwargs)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                retry_after = str(response.headers.get("Retry-After", ""))
                wait = int(retry_after) if retry_after.isdigit() else 5 * attempt
                print(f"Server membalas {response.status_code}; menunggu {min(wait, 30)} detik...")
                time.sleep(min(wait, 30))
                continue
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            last_error = error
            if attempt < 3:
                time.sleep(2 * attempt)
    raise last_error


# ---------------------------------------------------------------------------
# Langkah 1: tabel timeline
# ---------------------------------------------------------------------------
def scrape_timeline():
    """Ambil seluruh baris tabel wikitable dari halaman timeline."""
    try:
        response = http_get(URL)
    except requests.RequestException as error:
        sys.exit(
            f"Gagal mengambil halaman Wikipedia: {error}\n"
            "Periksa koneksi internet atau coba jalankan kembali."
        )

    soup = BeautifulSoup(response.text, "html.parser")
    page_title = (
        soup.title.get_text(" ", strip=True) if soup.title else "Tidak diketahui"
    )
    tables = soup.select("table.wikitable")
    print("Judul halaman:", page_title)
    print("HTTP status:", response.status_code)
    print("Jumlah tabel wikitable:", len(tables))

    records = []
    for table_index, table in enumerate(tables):
        for row in table.select("tr"):
            cells = row.find_all(["th", "td"], recursive=False)
            values = [cell.get_text(" ", strip=True) for cell in cells]
            values = [" ".join(value.split()) for value in values]
            values = [value for value in values if value]

            # Lewati baris kosong dan baris yang seluruh selnya header.
            if len(values) < 2:
                continue
            if cells and all(cell.name == "th" for cell in cells):
                continue

            date_text = values[0]
            if date_text.lower() in {"date", "year", "period"}:
                continue

            records.append({
                "Date": date_text,
                "Development": " | ".join(values[1:]),
                "Source_Table": table_index + 1,
            })

    df_raw = pd.DataFrame(records, columns=["Date", "Development", "Source_Table"])
    if df_raw.empty:
        sys.exit(
            "Tidak ada baris tabel yang berhasil diekstrak. "
            "Kemungkinan struktur halaman Wikipedia berubah. "
            "Periksa tabel pada halaman sumber."
        )

    df_raw = df_raw.drop_duplicates(subset=["Date", "Development"]).reset_index(drop=True)
    print("Jumlah baris hasil ekstraksi:", len(df_raw))
    return df_raw


# ---------------------------------------------------------------------------
# Langkah 2: pembersihan
# ---------------------------------------------------------------------------
def clean_timeline(df_raw):
    """Bersihkan teks dan tambahkan kolom Year, Decade, dan Century."""
    df = df_raw.copy()
    df["Date"] = df["Date"].map(clean_text)
    df["Development"] = df["Development"].map(clean_text)
    df = df[df["Development"].str.len() > 0]
    df = df.drop_duplicates(subset=["Date", "Development"]).reset_index(drop=True)

    df["Year"] = pd.to_numeric(df["Date"].map(extract_year), errors="coerce").astype("Int64")
    df["Decade"] = (df["Year"] // 10) * 10
    df["Century"] = (df["Year"] - 1) // 100 + 1

    print("Jumlah baris setelah cleaning:", len(df))
    print("Baris dengan tahun berhasil diekstrak:", int(df["Year"].notna().sum()))
    show_preview(df, "Preview data setelah cleaning:")
    return df


# ---------------------------------------------------------------------------
# Langkah 3: grafik
# ---------------------------------------------------------------------------
def save_charts(df, show=False):
    """Simpan grafik milestone per dekade dan per abad ke folder data/."""
    decade_counts = (
        df.dropna(subset=["Decade"])
        .groupby("Decade")
        .size()
        .rename("Count")
        .reset_index()
        .sort_values("Decade")
    )

    if decade_counts.empty:
        print("Grafik tidak dibuat karena tidak ada tahun yang berhasil diekstrak.")
        return

    decade_counts["Decade_Label"] = decade_counts["Decade"].astype(int).astype(str) + "s"
    plt.figure(figsize=(12, 6))
    ax = sns.lineplot(
        data=decade_counts, x="Decade_Label", y="Count", marker="o", linewidth=2
    )
    for _, row in decade_counts.iterrows():
        ax.annotate(
            str(int(row["Count"])),
            (row["Decade_Label"], row["Count"]),
            xytext=(0, 8),
            textcoords="offset points",
            ha="center",
        )
    plt.title("Jumlah Milestone AI Berdasarkan Dekade")
    plt.xlabel("Dekade")
    plt.ylabel("Jumlah milestone")
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "grafik_milestone_per_dekade.png", dpi=300)
    if show:
        plt.show()
    plt.close()

    century_counts = df.dropna(subset=["Century"]).groupby("Century").size().sort_index()
    plt.figure(figsize=(9, 5))
    bars = plt.bar(
        [f"Abad ke-{int(century)}" for century in century_counts.index],
        century_counts.values,
    )
    plt.title("Distribusi Milestone AI Berdasarkan Abad")
    plt.xlabel("Periode")
    plt.ylabel("Jumlah milestone")
    for bar, value in zip(bars, century_counts.values):
        plt.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            str(int(value)),
            ha="center",
            va="bottom",
        )
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "grafik_milestone_per_abad.png", dpi=300)
    if show:
        plt.show()
    plt.close()
    print("Grafik tersimpan di folder data/")


# ---------------------------------------------------------------------------
# Langkah 4: metadata artikel (Wikipedia API)
# ---------------------------------------------------------------------------
def fetch_article_info():
    """Ambil ringkasan, revisi terakhir, kategori, tautan, dan gambar artikel.

    Dibagi dua permintaan karena sifat paginasinya berbeda:
    1. ringkasan + revisi terakhir: cukup SATU respons. Jangan ikuti ``continue``
       di sini; ``rvlimit=1`` selalu menyertakannya karena masih ada revisi lain,
       dan mengikutinya membuat Wikipedia membalas 429 (Too Many Requests).
    2. kategori, tautan, gambar: dibatasi 500 item per respons, jadi diikuti
       sampai habis (dengan jeda singkat antar halaman).
    """
    title_param = "Timeline of artificial intelligence"
    title, summary, last_revision = title_param, "", None
    categories, links, images = set(), set(), set()

    try:
        data = http_get(API_URL, params={
            "action": "query", "format": "json", "titles": title_param,
            "prop": "extracts|revisions", "exintro": 1, "explaintext": 1,
            "rvprop": "timestamp", "rvlimit": 1,
        }).json()
        pages = data.get("query", {}).get("pages", {})
        if not pages:
            raise ValueError("Data artikel tidak ditemukan pada respons Wikipedia API.")
        page = next(iter(pages.values()))
        title = page.get("title", title)
        summary = page.get("extract") or ""
        if page.get("revisions"):
            last_revision = page["revisions"][0].get("timestamp")

        params = {
            "action": "query", "format": "json", "titles": title_param,
            "prop": "categories|links|images",
            "cllimit": "max", "pllimit": "max", "imlimit": "max",
        }
        continuation = {}
        for _ in range(15):  # batas pengaman
            data = http_get(API_URL, params={**params, **continuation}).json()
            pages = data.get("query", {}).get("pages", {})
            for page in pages.values():
                categories |= {c["title"].replace("Category:", "") for c in page.get("categories", [])}
                links |= {item["title"] for item in page.get("links", [])}
                images |= {item["title"] for item in page.get("images", [])}
            if "continue" not in data:
                break
            continuation = data["continue"]
            time.sleep(0.5)
    except (requests.RequestException, ValueError) as error:
        sys.exit(f"Gagal mengambil metadata Wikipedia: {error}")

    article_url = "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()_")
    df_artikel = pd.DataFrame([{
        "Title": title,
        "Summary": summary.strip(),
        "URL": article_url,
        "Last_Revision": last_revision,
    }])
    df_metadata = pd.DataFrame([{
        "Title": title,
        "Categories": "; ".join(sorted(categories)),
        "Category_Count": len(categories),
        "Internal_Link_Count": len(links),
        "Image_Count": len(images),
    }])
    show_preview(df_artikel, "Informasi artikel Wikipedia:", rows=1)
    show_preview(df_metadata, "Metadata artikel Wikipedia:", rows=1)
    return title, article_url, last_revision, sorted(categories), len(links), len(images), df_artikel, df_metadata


# ---------------------------------------------------------------------------
# Langkah 5: pageviews 365 hari terakhir (Wikimedia API)
# ---------------------------------------------------------------------------
def fetch_pageviews(title):
    """Ambil jumlah kunjungan harian artikel. Kosong jika gagal (bukan fatal)."""
    end_date = datetime.now(timezone.utc).date() - timedelta(days=2)
    start_date = end_date - timedelta(days=364)
    article = quote(title.replace(" ", "_"), safe="()_")
    url = (
        "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
        f"en.wikipedia.org/all-access/user/{article}/daily/"
        f"{start_date:%Y%m%d}/{end_date:%Y%m%d}"
    )

    try:
        items = http_get(url).json().get("items", [])
    except (requests.RequestException, ValueError) as error:
        print(f"Peringatan: data pageviews tidak berhasil diambil: {error}")
        return pd.DataFrame(columns=["Article", "Date", "Views"])

    df_pageviews = pd.DataFrame(items)
    if df_pageviews.empty:
        return pd.DataFrame(columns=["Article", "Date", "Views"])

    df_pageviews = df_pageviews.rename(
        columns={"article": "Article", "timestamp": "Timestamp", "views": "Views"}
    )
    df_pageviews["Date"] = pd.to_datetime(
        df_pageviews["Timestamp"].astype(str).str[:8], format="%Y%m%d", errors="coerce"
    )
    return df_pageviews[["Article", "Date", "Views"]]


# ---------------------------------------------------------------------------
# Program utama
# ---------------------------------------------------------------------------
def main():
    show_plots = "--show-plots" in sys.argv

    print("=" * 60)
    print("PROSES WEB SCRAPING WIKIPEDIA")
    print("=" * 60)

    print("\n[1/5] Mengambil tabel timeline...")
    df_raw = scrape_timeline()

    print("\n[2/5] Membersihkan data...")
    df = clean_timeline(df_raw)

    print("\n[3/5] Membuat grafik...")
    save_charts(df, show=show_plots)

    print("\n[4/5] Mengambil metadata artikel...")
    (title, article_url, last_revision, categories,
     link_count, image_count, df_artikel, df_metadata) = fetch_article_info()

    print("\n[5/5] Mengambil data pageviews...")
    df_pageviews = fetch_pageviews(title)
    show_preview(df_pageviews, "Preview data pageviews:")

    df_artikel_lengkap = df.copy()
    df_artikel_lengkap["Article_Title"] = title
    df_artikel_lengkap["Article_URL"] = article_url
    df_artikel_lengkap["Last_Revision"] = last_revision
    df_artikel_lengkap["Categories"] = "; ".join(categories)
    df_artikel_lengkap["Category_Count"] = len(categories)
    df_artikel_lengkap["Internal_Link_Count"] = link_count
    df_artikel_lengkap["Image_Count"] = image_count

    print()
    save_csv(df, "dataset_perkembangan_ai.csv")
    save_csv(df, "dataset_final.csv")
    save_csv(df_artikel, "data_artikel.csv")
    save_csv(df_metadata, "data_metadata.csv")
    if df_pageviews.empty:
        print("data_pageviews.csv tidak diperbarui (pageviews kosong); file lama dipertahankan.")
    else:
        save_csv(df_pageviews, "data_pageviews.csv")
    save_csv(df_artikel_lengkap, "data_artikel_lengkap.csv")

    print("\n" + "=" * 60)
    print("PROSES SCRAPING SELESAI")
    print(f"Ukuran dataset: {df.shape[0]} baris x {df.shape[1]} kolom")
    print(f"Seluruh file CSV dan grafik tersimpan di: {OUTPUT_DIR}")
    print("=" * 60)


if __name__ == "__main__":
    main()
