# -*- coding: utf-8 -*-
"""
Web Scraping Wikipedia - Negara-negara di Dunia
===============================================

Skrip tunggal untuk pipeline:
  Tugas 1 : Scraping data utama artikel (judul, ringkasan, URL, revisi)
  Tugas 2 : Scraping metadata tambahan (kategori, tautan, gambar, fakta, pageviews)
  Tugas 3 : Preprocessing, analisis deskriptif, agregasi, dan visualisasi awal

Contoh penggunaan:
  python scraping.py --task 1
  python scraping.py --task 2 --limit 10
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
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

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
PAGEVIEWS_API = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"

HEADERS = {
    "User-Agent": "WikipediaCountryScraper/1.0 (educational data analysis project)"
}

BATCH_SIZE = 20
MAX_RETRIES = 4
SLEEP = 0.15


def ensure_dirs() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)


def fetch(url: str, params: dict | None = None):
    """HTTP GET dengan retry sederhana."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=45)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            if attempt == MAX_RETRIES:
                raise RuntimeError(f"Gagal mengambil {url}: {exc}") from exc
            time.sleep(2 ** attempt)


def fetch_json(url: str, params: dict | None = None) -> dict:
    return fetch(url, params).json()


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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", default="1", help="1, 2, 3, atau all")
    parser.add_argument("--limit", type=int, default=None, help="Batasi jumlah negara")
    parser.add_argument("--refresh", action="store_true", help="Scrape ulang dataset")
    args = parser.parse_args()

    ensure_dirs()

    tasks = [1]
    if args.task.lower() == "all":
        tasks = [1]
    elif args.task.isdigit():
        chosen = int(args.task)
        if chosen != 1:
            parser.error("Tugas 2 dan 3 belum tersedia.")
        tasks = [chosen]
    else:
        parser.error("Pilihan --task tidak dikenali.")

    if 1 in tasks:
        task1(args.limit, args.refresh)


if __name__ == "__main__":
    main()
