# Dashboard Perkembangan Artificial Intelligence

Project kelompok 1: mengambil (scraping) data milestone AI dari halaman Wikipedia
[Timeline of artificial intelligence](https://en.wikipedia.org/wiki/Timeline_of_artificial_intelligence),
lalu menampilkannya di dashboard Streamlit.

## Isi project

| File | Fungsi |
|---|---|
| `scraping.py` | Mengambil dan membersihkan data, menyimpan CSV dan grafik ke folder `data/` |
| `app.py` | Dashboard Streamlit |
| `helpers.py` | Fungsi bersama (pembersihan teks, pembacaan tahun, pengelompokan periode) |
| `requirements.txt` | Daftar library |
| `.streamlit/config.toml` | Tema tampilan dashboard |
| `data/` | Hasil scraping (CSV dan grafik PNG) |

## Cara menjalankan

1. Pasang library:

   ```powershell
   python -m pip install -r requirements.txt
   ```

2. Buat file `.streamlit/secrets.toml` (salin dari `secrets.toml.example`) dan isi username serta password:

   ```toml
   DASHBOARD_USERNAME = "admin"
   DASHBOARD_PASSWORD = "GANTI_DENGAN_PASSWORD_KUAT"
   ```

   Alternatifnya, atur environment variable `DASHBOARD_USERNAME` dan `DASHBOARD_PASSWORD`.

3. Jalankan dashboard:

   ```powershell
   python -m streamlit run app.py
   ```

4. Untuk mengambil data terbaru, klik **Perbarui data dari Wikipedia** di sidebar.
   Data dimuat ulang otomatis setelah selesai. Butuh koneksi internet.

Scraping juga bisa dijalankan dari terminal: `python scraping.py`
(tambahkan `--show-plots` jika ingin jendela grafik ikut muncul).

## Isi dashboard

- **Ringkasan**: jumlah milestone per dekade atau per abad, dan pertumbuhan jumlah milestone sejak 1900.
- **Linimasa**: daftar peristiwa per periode, bisa dicari dan diurutkan.
- **Popularitas artikel**: kunjungan harian artikel Wikipedia selama 365 hari terakhir.
- **Data**: tabel hasil scraping dengan tombol unduh CSV.

Filter di sidebar: kata kunci dan rentang periode.

## Data yang dihasilkan (`data/`)

- `dataset_final.csv` dan `dataset_perkembangan_ai.csv`: milestone AI (Date, Development, Source_Table, Year, Decade, Century)
- `data_artikel.csv` dan `data_metadata.csv`: ringkasan dan metadata artikel
- `data_pageviews.csv`: kunjungan harian artikel
- `data_artikel_lengkap.csv`: milestone digabung dengan info artikel
- `grafik_milestone_per_dekade.png` dan `grafik_milestone_per_abad.png`

## Catatan

- Jika scraping gagal, data lama tidak diubah. Detail error bisa dilihat di **Lihat log scraping** pada sidebar.
- Teks Wikipedia memuat huruf non-Latin (misalnya "Banū Mūsā"). `scraping.py` memaksa output UTF-8 agar tidak error di Windows.
- Jangan unggah `.streamlit/secrets.toml` dan folder `.venv/` ke Git.

Note:
Goods :)
