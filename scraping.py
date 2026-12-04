# -*- coding: utf-8 -*-
"""
Web Scraping Wikipedia - Negara-negara di Dunia
===============================================

Skrip tunggal untuk pipeline:
  Tugas 1 : Scraping data utama artikel (judul, ringkasan, URL, revisi)
  Tugas 3 : Preprocessing, analisis deskriptif, agregasi, dan visualisasi awal

Catatan: Tugas 2 (metadata tambahan, fakta, pageviews) dikerjakan terpisah.

Contoh penggunaan:
  python scraping.py --task 1
  python scraping.py --task 3
  python scraping.py --task all

Dependensi: requests, beautifulsoup4, pandas, numpy, matplotlib
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from threading import Lock
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")

SOURCE_PAGE = "https://en.wikipedia.org/wiki/List_of_sovereign_states"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"

HEADERS = {
    "User-Agent": "WikipediaCountryScraper/1.0 (educational data analysis project)"
}

BATCH_SIZE = 20
MAX_RETRIES = 6
SLEEP = 0.15


class RateLimiter:
    """Pembatas laju permintaan agar ramah terhadap server Wikimedia."""

    def __init__(self, min_interval: float) -> None:
        self.min_interval = min_interval
        self.lock = Lock()
        self.last_call = 0.0

    def wait(self) -> None:
        with self.lock:
            delay = self.min_interval - (time.monotonic() - self.last_call)
            if delay > 0:
                time.sleep(delay)
            self.last_call = time.monotonic()


REQUEST_LIMITER = RateLimiter(0.12)


def ensure_dirs() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)


def fetch(url: str, params: dict | None = None, not_found_ok: bool = False):
    """HTTP GET dengan pembatas laju, retry, dan penanganan 404."""
    for attempt in range(1, MAX_RETRIES + 1):
        REQUEST_LIMITER.wait()
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=45)
            if not_found_ok and response.status_code == 404:
                return response
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            if attempt == MAX_RETRIES:
                raise RuntimeError(f"Gagal mengambil {url}: {exc}") from exc
            if isinstance(exc, requests.HTTPError) and exc.response is not None:
                if exc.response.status_code == 429:
                    retry_after = exc.response.headers.get("Retry-After", "")
                    wait = int(retry_after) if retry_after.isdigit() else min(60, 10 * attempt)
                    print(f"  rate limit; menunggu {wait} detik...")
                    time.sleep(wait)
                    continue
            time.sleep(min(2 ** attempt, 15))


def fetch_json(url: str, params: dict | None = None, not_found_ok: bool = False) -> dict:
    return fetch(url, params, not_found_ok).json()


def normalize_space(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def article_url(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()_'")


def save_csv(df: pd.DataFrame, filename: str) -> str:
    path = os.path.join(DATA_DIR, filename)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def read_csv(filename: str) -> pd.DataFrame:
    return pd.read_csv(os.path.join(DATA_DIR, filename), dtype=str, keep_default_na=False)


def get_country_titles(limit: int | None = None) -> list[str]:
    """Ambil daftar negara dari halaman List of sovereign states."""
    soup = BeautifulSoup(fetch(SOURCE_PAGE).text, "html.parser")
    titles: list[str] = []
    seen: set[str] = set()

    for table in soup.select("table.wikitable"):
        for row in table.select("tr"):
            cells = row.find_all(["th", "td"], recursive=False)
            if not cells or all(cell.name == "th" for cell in cells):
                continue

            title = None
            for cell in cells[:2]:
                for anchor in cell.find_all("a", href=True):
                    href = anchor["href"]
                    candidate = normalize_space(anchor.get("title", ""))
                    if "/wiki/" not in href or len(candidate) < 2:
                        continue
                    if any(x in href for x in (
                        "File:", "Template:", "Category:", "Help:", "Portal:", "Special:"
                    )):
                        continue
                    title = candidate
                    break
                if title:
                    break

            if title and title not in seen:
                seen.add(title)
                titles.append(title)

    if limit is not None:
        titles = titles[:limit]
    return titles


def fetch_articles(titles: list[str]) -> pd.DataFrame:
    """Ambil judul, ringkasan, URL, dan revisi terakhir lewat MediaWiki API."""
    records: list[dict] = []

    for start in range(0, len(titles), BATCH_SIZE):
        batch = titles[start:start + BATCH_SIZE]
        params = {
            "action": "query",
            "format": "json",
            "formatversion": "2",
            "titles": "|".join(batch),
            "prop": "extracts|revisions|info",
            "exintro": 1,
            "explaintext": 1,
            "exlimit": "max",
            "rvprop": "timestamp",
            "inprop": "url",
        }
        data = fetch_json(WIKIPEDIA_API, params)

        for page in data.get("query", {}).get("pages", []):
            if "missing" in page:
                continue
            title = page.get("title", "")
            records.append({
                "Title": title,
                "Summary": normalize_space(page.get("extract", "")),
                "URL": page.get("fullurl") or article_url(title),
                "Last_Revision": (page.get("revisions") or [{}])[0].get("timestamp", ""),
                "Page_ID": page.get("pageid", ""),
            })

        print(f"  batch {start // BATCH_SIZE + 1}: {len(records)} artikel terkumpul")
        time.sleep(SLEEP)

    return pd.DataFrame(records)


def task1(limit: int | None = None, refresh: bool = False) -> pd.DataFrame:
    print("\n=== TUGAS 1: Scraping data utama artikel ===")
    target = os.path.join(DATA_DIR, "data_artikel.csv")
    if os.path.exists(target) and not refresh:
        print(f"Menggunakan dataset yang sudah ada: {target}")
        return read_csv("data_artikel.csv")

    titles = get_country_titles(limit)
    if not titles:
        raise ValueError("Tidak ada judul negara yang berhasil diambil.")
    print(f"Ditemukan {len(titles)} halaman negara dari Wikipedia.")

    df = fetch_articles(titles)
    if df.empty:
        raise ValueError("Tidak ada artikel yang berhasil diekstrak.")

    df = df.drop_duplicates(subset=["Title"]).reset_index(drop=True)
    path = save_csv(df, "data_artikel.csv")
    print(f"Tersimpan: {path} ({len(df)} baris)")
    return df


def preprocess(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Bersihkan, validasi, dan transformasi dataset hasil scraping."""
    initial_rows = len(df)
    duplicate_rows = int(df.duplicated(subset=["Title"]).sum())
    df = df.drop_duplicates(subset=["Title"], keep="first").copy()

    text_columns = [
        "Title", "Summary", "URL", "Last_Revision", "Categories",
        "Continent", "Capital", "Wikidata_ID",
    ]
    for column in text_columns:
        if column in df.columns:
            df[column] = (
                df[column].astype("string").str.strip().replace({"": pd.NA, "nan": pd.NA})
            )

    df = df.dropna(subset=["Title", "Summary"]).reset_index(drop=True)

    for column in (
        "Category_Count", "Internal_Link_Count", "Image_Count",
        "Area_KM2", "Population", "PV_Total", "PV_Avg", "PV_Max", "PV_Months",
    ):
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    if "Population_Year" in df.columns:
        df["Population_Year"] = pd.to_numeric(df["Population_Year"], errors="coerce").astype("Int64")

    df["Revision_Date"] = pd.to_datetime(df["Last_Revision"], errors="coerce", utc=True)
    df["Revision_Year"] = df["Revision_Date"].dt.year.astype("Int64")

    df["Continent"] = df["Continent"].fillna("Unknown")
    df["Summary_Length"] = df["Summary"].str.len().astype("Int64")
    df["Population_Density"] = np.where(
        df["Area_KM2"] > 0, df["Population"] / df["Area_KM2"], np.nan
    )
    df["Log_Population"] = np.log10(df["Population"].where(df["Population"] > 0))
    df["Log_Area"] = np.log10(df["Area_KM2"].where(df["Area_KM2"] > 0))

    missing = df.isna().sum().rename("Missing_Count").reset_index()
    missing.columns = ["Column", "Missing_Count"]
    missing["Missing_Percent"] = (missing["Missing_Count"] / max(len(df), 1) * 100).round(2)
    missing.loc[len(missing)] = ["INFO: baris awal", initial_rows, np.nan]
    missing.loc[len(missing)] = ["INFO: duplikat dihapus", duplicate_rows, np.nan]
    missing.loc[len(missing)] = ["INFO: baris akhir", len(df), np.nan]

    print(f"Baris awal: {initial_rows}, duplikat dihapus: {duplicate_rows}, baris akhir: {len(df)}")
    print("Missing values (kolom terpilih):")
    print(missing.head(12).to_string(index=False))
    return df, missing


def make_visualizations(df: pd.DataFrame) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    paths: list[str] = []
    plt.rcParams.update({"figure.figsize": (10, 6), "axes.grid": True, "grid.alpha": 0.3})

    def save(figure, filename: str) -> None:
        path = os.path.join(OUTPUT_DIR, filename)
        figure.tight_layout()
        figure.savefig(path, dpi=150)
        plt.close(figure)
        paths.append(path)

    continent_counts = df["Continent"].value_counts().sort_values()
    if not continent_counts.empty:
        fig, ax = plt.subplots()
        ax.bar(continent_counts.index.astype(str), continent_counts.values, color="#4c72b0")
        ax.set_title("Jumlah Negara per Benua")
        ax.set_xlabel("Benua")
        ax.set_ylabel("Jumlah negara")
        plt.xticks(rotation=30, ha="right")
        save(fig, "01_jumlah_negara_per_benua.png")

    for column, title, filename in (
        ("Population", "10 Negara dengan Populasi Terbesar", "02_top10_populasi.png"),
        ("PV_Total", "10 Artikel dengan Pageviews Terbanyak", "03_top10_pageviews.png"),
    ):
        top = df.dropna(subset=[column]).nlargest(10, column).sort_values(column)
        if top.empty:
            continue
        fig, ax = plt.subplots()
        ax.barh(top["Title"], top[column], color="#55a868")
        ax.set_title(title)
        ax.set_xlabel(column)
        save(fig, filename)

    scatter = df.dropna(subset=["Area_KM2", "Population"])
    scatter = scatter[(scatter["Area_KM2"] > 0) & (scatter["Population"] > 0)]
    if not scatter.empty:
        fig, ax = plt.subplots()
        for continent, group in scatter.groupby("Continent"):
            ax.scatter(group["Area_KM2"], group["Population"], label=str(continent), alpha=0.75, s=28)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_title("Luas Wilayah vs Populasi (skala log)")
        ax.set_xlabel("Luas (km²)")
        ax.set_ylabel("Populasi")
        ax.legend(fontsize=8, loc="best")
        save(fig, "04_area_vs_populasi.png")

    return paths


def task3(refresh: bool = False) -> None:
    print("\n=== TUGAS 3: Preprocessing dan analisis ===")
    target = os.path.join(DATA_DIR, "dataset_final.csv")
    if os.path.exists(target) and not refresh:
        print(f"Menggunakan dataset final yang sudah ada: {target}")
        return

    source = os.path.join(DATA_DIR, "data_artikel_lengkap.csv")
    if not os.path.exists(source):
        raise FileNotFoundError("Dataset gabungan (data_artikel_lengkap.csv) belum tersedia.")

    raw = read_csv("data_artikel_lengkap.csv")
    if raw.empty:
        raise ValueError("Dataset hasil scraping kosong.")

    df, quality = preprocess(raw)

    numeric_columns = [
        "Category_Count", "Internal_Link_Count", "Image_Count", "Area_KM2",
        "Population", "Population_Density", "Summary_Length", "PV_Total",
        "PV_Avg", "PV_Max",
    ]
    stats = df[numeric_columns].describe().T.round(2).reset_index()
    stats = stats.rename(columns={"index": "Column"})

    aggregation = (
        df.groupby("Continent")
        .agg(
            Country_Count=("Title", "size"),
            Total_Population=("Population", "sum"),
            Avg_Population=("Population", "mean"),
            Total_Area_KM2=("Area_KM2", "sum"),
            Avg_Area_KM2=("Area_KM2", "mean"),
            Total_PV=("PV_Total", "sum"),
            Avg_PV=("PV_Total", "mean"),
        )
        .round(2)
        .sort_values("Country_Count", ascending=False)
        .reset_index()
    )

    top_population = (
        df.nlargest(10, "Population")[["Title", "Continent", "Capital", "Population", "Population_Year"]]
        .reset_index(drop=True)
    )
    top_pageviews = (
        df.nlargest(10, "PV_Total")[["Title", "Continent", "PV_Total", "PV_Avg", "PV_Max"]]
        .reset_index(drop=True)
    )

    outputs = (
        ("dataset_final.csv", df),
        ("laporan_kualitas.csv", quality),
        ("statistik_deskriptif.csv", stats),
        ("agregat_kontinental.csv", aggregation),
        ("top_populasi.csv", top_population),
        ("top_pageviews.csv", top_pageviews),
    )
    for name, frame in outputs:
        print(f"Tersimpan: {save_csv(frame, name)} ({len(frame)} baris)")

    for path in make_visualizations(df):
        print(f"Visualisasi: {path}")

    print("\nRingkasan agregasi per benua:")
    print(aggregation.to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", default="all", help="1, 3, atau all")
    parser.add_argument("--limit", type=int, default=None, help="Batasi jumlah negara")
    parser.add_argument("--refresh", action="store_true", help="Scrape ulang dataset")
    args = parser.parse_args()

    ensure_dirs()

    if args.task.lower() == "all":
        tasks = [1, 3]
    elif args.task.isdigit():
        chosen = int(args.task)
        if chosen not in (1, 3):
            parser.error("Pilihan tugas harus 1, 3, atau all.")
        tasks = [chosen]
    else:
        parser.error("Pilihan --task tidak dikenali.")

    if 1 in tasks:
        task1(args.limit, args.refresh)
    if 3 in tasks:
        task3(args.refresh)


if __name__ == "__main__":
    main()
