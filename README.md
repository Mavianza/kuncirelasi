# KunciRelasi

KunciRelasi membantu mahasiswa memeriksa normalisasi satu skema relasi. Masukkan atribut dan dependensi fungsional, lalu telusuri alasan skema memenuhi atau melanggar 3NF dan BCNF. Antarmuka berjalan di browser dengan Python dan SQLite lokal.

## Instalasi dan cara mencoba

Siapkan **Python 3.10 atau lebih baru** dan browser modern. Aplikasi memakai pustaka standar Python dan tidak memerlukan `pip install`, database server terpisah, atau akses internet.

- **Windows** — ekstrak ZIP lalu buka `mulai.cmd`. Jika browser tidak terbuka otomatis, buka alamat yang muncul di jendela konsol. Perintah setaranya adalah `py -3 app.py`.
- **Linux atau macOS** — jalankan `python3 app.py` dari folder proyek. Buka `http://127.0.0.1:8765` jika browser belum terbuka.

Klik **Muat contoh** untuk menganalisis skema penempatan tutor. Pilih kunci yang muncul, lalu klik **Hitung penutupan** untuk mengikuti langkah perhitungannya. Isi nama dan klik **Simpan ke arsip** untuk menyimpan salinan. Klik **Unduh Markdown** untuk membawa hasil ke catatan atau laporan.

![Tampilan KunciRelasi dengan dua kunci kandidat dan satu pelanggaran BCNF pada data sintetis](docs/hasil.webp)

## Contoh masukan dan hasil

Pada skenario fiktif ini, pasangan siswa dan modul menentukan tutor. Setiap tutor hanya menangani satu modul.

| Kolom | Isi |
| --- | --- |
| Nama skema | Penempatan tutor |
| Atribut | `SISWA, MODUL, TUTOR` |
| Aturan pertama | `SISWA, MODUL → TUTOR` |
| Aturan kedua | `TUTOR → MODUL` |

Hasilnya dua kunci kandidat, yaitu `{MODUL, SISWA}` dan `{SISWA, TUTOR}`. Skema memenuhi **3NF**. Aturan `TUTOR → MODUL` melanggar **BCNF** karena penutupan `{TUTOR}` hanya mencakup `{MODUL, TUTOR}`. `MODUL` termasuk atribut prima karena menjadi bagian dari salah satu kunci kandidat, sehingga aturan tersebut masih memenuhi 3NF.

Nama atribut diawali huruf ASCII dan boleh dilanjutkan huruf, angka, atau garis bawah hingga 16 karakter. Huruf besar dan kecil diperlakukan sama. Pisahkan atribut dengan koma atau spasi. Tulis satu aturan per baris menggunakan `->` atau `→`. Sisi kanan boleh memuat beberapa atribut. Gunakan `∅` di sisi kiri untuk menyatakan bahwa atribut di sisi kanan bernilai tetap. Editor mendukung hingga **12 atribut** dan **80 baris dependensi**. Daftar dependensi boleh kosong.

## Fitur

- Temukan seluruh **kunci kandidat** dan atribut prima dari skema yang diberikan.
- Periksa **3NF dan BCNF**. Untuk setiap pelanggaran BCNF, lihat penutupan sisi kiri, atribut yang belum tercakup, serta dampaknya pada 3NF.
- Hitung **penutupan atribut** langkah demi langkah. Biarkan atribut awal kosong untuk memeriksa penutupan himpunan kosong.
- Simpan, buka, atau hapus salinan skema di **arsip SQLite**, lalu unduh hasil perhitungan saat ini sebagai **Markdown**.

## Keputusan teknis dan jaminan

Parser menyatukan aturan duplikat, mengabaikan dependensi trivial, dan membagi sisi kanan menjadi atribut tunggal untuk perhitungan. Mesin memakai bitmask untuk menambah atribut sampai penutupannya tidak berubah. Algoritme mencoba subset dalam urutan ukuran yang naik. Atribut yang tidak pernah dihasilkan oleh aturan nontrivial wajib masuk ke kunci. Setelah sebuah kunci ditemukan, semua supersetnya dapat dilewati.

**Aplikasi menampilkan seluruh kunci kandidat tanpa memasukkan superkey yang mempunyai subset kunci.** Urutan masukan dan duplikasi aturan tidak mengubah hasil selama himpunan aturan hasil parsing sama. Tes memakai implementasi rujukan dengan operasi himpunan dan enumerasi semua subset untuk memeriksa kunci, atribut prima, 3NF, dan BCNF pada 72 skema sintetis. Mesin juga diuji pada batas 12 atribut dan skema dengan kunci kosong.

Status 3NF dan BCNF dihitung terhadap dependensi yang dimasukkan. Aplikasi mengevaluasi aturan nontrivial beratribut tunggal di sisi kanan. Jika sebuah himpunan bukan superkey, penutupannya tidak dapat memicu aturan dengan superkey di sisi kiri. Karena itu, aturan yang dapat dilanggar terlihat dari himpunan aturan masukan tanpa membangkitkan semua dependensi turunan. Definisi mengikuti materi basis data dari Silberschatz, Korth, dan Sudarshan serta catatan CS186. [Bab 7 *Database System Concepts*](https://db-book.com/slides-dir/PDF-dir/ch7.pdf#page=25) · [Catatan normalisasi CS186, UC Berkeley](https://dsf.berkeley.edu/jmh/cs186/s03/section/normalization_notes.pdf)

Arsip menyimpan maksimal 50 salinan di `~/.kuncirelasi/arsip.sqlite3`. Perubahan di editor baru masuk arsip setelah **Simpan ke arsip** berhasil. Nama arsip unik tanpa membedakan huruf besar dan kecil. SQLite menyimpan satu salinan dalam satu transaksi. Jika dua permintaan serentak memakai nama yang sama, hanya satu yang berhasil. Nama yang ditolak atau skema yang tidak valid tidak mengubah salinan sebelumnya.

Gunakan dependensi yang benar-benar berlaku pada domain yang dirancang. Aplikasi memeriksa skema yang diberikan dan belum melakukan dekomposisi atau memeriksa data baris. Server hanya mendengarkan di `127.0.0.1`. Tutup dengan **Ctrl+C** di konsol. Gunakan `--port 0` jika perlu port kosong otomatis, `--no-open` untuk menonaktifkan pembukaan browser otomatis, dan `--database` untuk memilih lokasi arsip.

## Struktur kode

| Bagian | Tanggung jawab |
| --- | --- |
| `app.py` | Server HTTP loopback, aset lokal, validasi permintaan, dan API JSON |
| `kunci/model.py` | Parser atribut, dependensi, dan atribut awal |
| `kunci/analysis.py` | Penutupan, enumerasi kunci kandidat, dan pemeriksaan bentuk normal |
| `kunci/storage.py` | Arsip dan transaksi SQLite |
| `web/` | Editor, hasil analisis, penutupan, dialog arsip, dan ekspor |
| `tests/` | Tes mesin, API dan penyimpanan, serta alur Chromium |

## Pengujian

Jalankan dari folder proyek. Gunakan `python` atau `py -3` jika `python3` tidak tersedia.

```sh
python3 -B -m unittest discover -s tests -p "test_*.py" -v
node --check web/app.js

python3 -m pip install -r requirements-test.txt
python3 -m playwright install chromium
python3 -B -m tests.browser
```

Pada 9 Desember 2026, **14 tes mesin dan HTTP/SQLite** serta **3 tes alur Chromium di Linux** lulus. Pengujian browser mencakup contoh, penelusuran penutupan, ekspor Markdown, penyimpanan dan pembukaan kembali, nama ganda, penghapusan salinan, dan penolakan dependensi yang tidak valid. Tata letak diperiksa pada desktop 1366 × 768 dan lebar ponsel 390 serta 320 piksel. Pengujian browser mengamati permintaan HTTP hanya ke server loopback.
