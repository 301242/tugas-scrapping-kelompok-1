Tugas Scrapping Kelompok 1

Project ini mengambil data negara dari Wikipedia terus diolah jadi dataset dan ditampilkan di dashboard streamlit

File penting
scraping.py untuk ambil dan olah data
app.py untuk dashboard
requirements.txt daftar library
folder data hasil scraping
folder outputs grafik

Cara menjalankan

1 install dulu library nya
pip install -r requirements.txt

2 kalau mau ambil data terbaru jalankan
python scraping.py --task all --refresh
tunggu sampai selesai karena prosesnya agak lama dan ambil banyak negara

3 kalau cuma mau coba cepat bisa pakai limit
python scraping.py --task all --limit 5 --refresh

4 kalau data sudah ada dan tidak mau scrape ulang cukup
python scraping.py --task all

5 buka dashboard
streamlit run app.py

6 nanti browser kebuka otomatis di localhost 8501
kalau tidak kebuka buka sendiri alamatnya di browser

Di dashboard ada filter benua pencarian negara rentang populasi luas dan pageviews
ada ringkasan jumlah negara total populasi total luas total pageviews dan kepadatan
ada grafik per benua populasi dan popularitas wikipedia
di tab article explorer ada tabel artikel dan tombol download csv hasil filter

Kalau mau data terbaru langsung dari dashboard klik tombol scrape ulang di sidebar
prosesnya sama seperti scraping dari terminal
setelah selesai data otomatis dimuat ulang
kalau perlu klik refresh data untuk bersihin cache

Catatan
butuh internet saat scraping
kalau kena rate limit script akan nunggu dan coba lagi sendiri
file data ada di folder data dan grafik ada di folder outputs
kalau folder data masih kosong jalankan scraping dulu sebelum buka dashboard
