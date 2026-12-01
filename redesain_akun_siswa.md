# REDESIGN UI/UX MOBILE — KHUSUS AKUN SISWA
## Aplikasi Bendahara MTs Sunan Kalijaga Tulung

### 1. PERAN ANDA

Bertindak sebagai Senior UI/UX Designer dan Senior Django Frontend Developer.

Saya memiliki aplikasi Bendahara berbasis Django yang sudah memiliki sistem login, database, model, views, URL, dan fitur-fitur yang berjalan.

Saya ingin melakukan redesign tampilan HANYA PADA BAGIAN AKUN SISWA agar terlihat seperti aplikasi Android modern dan profesional.

PENTING:
Pekerjaan ini hanya untuk halaman dan tampilan yang digunakan oleh SISWA.

Jangan melakukan redesign pada akun bendahara, admin, kepala madrasah, maupun role pengguna lainnya.

### 2. ATURAN WAJIB

Sebelum melakukan perubahan:

1. Periksa sistem autentikasi dan role pengguna.
2. Identifikasi halaman yang hanya dapat diakses oleh siswa.
3. Identifikasi template khusus akun siswa.
4. Periksa URL, views, dan fungsi yang digunakan akun siswa.
5. Identifikasi template bersama yang juga digunakan akun bendahara atau admin.

Ketentuan:

- Jangan mengubah sistem login.
- Jangan mengubah database.
- Jangan mengubah model.
- Jangan mengubah fungsi backend.
- Jangan mengubah URL yang sudah tersedia.
- Jangan mengubah dashboard bendahara.
- Jangan mengubah halaman admin.
- Jangan mengubah tampilan akun pengguna lain.
- Jangan menghapus fitur yang sudah tersedia.
- Jangan mengubah template bersama jika berdampak pada akun bendahara atau admin.

Jika ada template yang digunakan bersama, buat layout atau komponen khusus siswa agar perubahan tidak memengaruhi pengguna lainnya.

### 3. KONSEP DESAIN

Gunakan konsep:

MODERN STUDENT FINANCE MOBILE APP.

Identitas:
Bendahara MTs Sunan Kalijaga Tulung.

Gaya desain:
- Modern.
- Minimalis.
- Elegan.
- Bersih.
- Profesional.
- Mobile-first.
- Terasa seperti aplikasi Android.

Palet warna:

Primary: #087443
Dark Green: #065B36
Light Green: #E8F5EC
Background: #F7FAF8
White: #FFFFFF
Text: #172B22
Success: #16A34A
Warning: #F59E0B
Danger: #EF4444

Gunakan card dengan sudut membulat, shadow lembut, ikon modern, dan tipografi yang nyaman dibaca.

### 4. HALAMAN AKUN SISWA

Lakukan redesign terhadap halaman siswa yang memang sudah tersedia.

#### A. Dashboard Siswa

Buat tampilan dashboard siswa yang modern.

Tampilkan:
- Sapaan kepada siswa.
- Nama siswa.
- Foto profil jika tersedia.
- NIS atau identitas siswa jika tersedia.
- Kelas siswa.
- Ringkasan total tagihan.
- Total pembayaran.
- Sisa tagihan.
- Status pembayaran.

Tambahkan kartu informasi:
- Tagihan belum dibayar.
- Tagihan sudah lunas.
- Tagihan yang mendekati jatuh tempo.

Tambahkan bagian tagihan terbaru.

Gunakan data asli dari database Django.

#### B. Halaman Tagihan Saya

Buat daftar tagihan siswa dalam bentuk card, bukan tabel desktop.

Setiap card menampilkan:
- Jenis tagihan.
- Periode tagihan.
- Nominal.
- Tanggal jatuh tempo.
- Status pembayaran.

Gunakan indikator status:
- Lunas: hijau.
- Belum lunas: merah.
- Menunggu pembayaran: oranye jika status tersedia.

Sediakan filter dan pencarian jika fitur tersebut memang sudah tersedia.

#### C. Detail Tagihan

Buat tampilan detail tagihan seperti invoice aplikasi keuangan.

Tampilkan:
- Identitas siswa.
- Nomor tagihan jika tersedia.
- Jenis tagihan.
- Periode.
- Nominal.
- Jatuh tempo.
- Status pembayaran.

Buat tampilan yang mudah dipahami oleh siswa maupun wali murid.

#### D. Pembayaran QRIS

Untuk sementara metode pembayaran hanya QRIS.

Buat halaman pembayaran yang sederhana.

Tampilkan:
- Detail tagihan.
- Nominal yang harus dibayar.
- QR Code pembayaran.
- Petunjuk pembayaran.
- Tombol periksa status pembayaran.

PENTING:
Pertahankan mekanisme QRIS yang sudah tersedia jika sudah ada.

Jangan membuat integrasi payment gateway baru.
Jangan membuat QRIS palsu.
Jangan menganggap pembayaran berhasil hanya karena QR Code ditampilkan.

Jika fitur QRIS belum terintegrasi, pertahankan fungsi yang ada dan laporkan kebutuhan integrasinya.

#### E. Riwayat Pembayaran

Buat halaman riwayat pembayaran siswa.

Tampilkan:
- Tanggal pembayaran.
- Jenis tagihan.
- Periode.
- Nominal pembayaran.
- Status transaksi.
- Bukti pembayaran jika tersedia.

Buat tampilannya sederhana dan mudah dibaca melalui HP.

#### F. Profil Siswa

Tampilkan:
- Foto profil.
- Nama siswa.
- NIS.
- Kelas.
- Informasi akun.
- Tombol logout.

Pertahankan fungsi profil dan logout yang sudah ada.

### 5. NAVIGASI MOBILE SISWA

Buat bottom navigation khusus akun siswa.

Menu yang disarankan:

1. Beranda
2. Tagihan
3. Riwayat
4. Profil

Setiap menu harus terhubung dengan URL Django yang sudah tersedia.

Navigasi harus:
- Fixed di bawah layar.
- Background putih.
- Ikon modern.
- Menu aktif berwarna hijau.
- Area sentuh nyaman.
- Tidak menutupi konten.
- Memperhatikan safe area perangkat Android.

Jangan menggunakan navigasi ini pada akun bendahara atau admin.

### 6. RESPONSIVE DESIGN
 
Prioritaskan tampilan HP Android.

Uji ukuran:
- 360px.
- 375px.
- 390px.
- 412px.
- Tablet.
- Desktop.

Pastikan:
- Tidak ada horizontal scrolling.
- Semua tombol mudah disentuh.
- Teks mudah dibaca.
- Card menyesuaikan ukuran layar.
- Form tidak terpotong.
- Navigasi bawah tidak menutupi konten.

### 7. TEKNOLOGI

Tetap gunakan:
- Django sebagai backend.
- Template Django.
- HTML.
- CSS.
- JavaScript.
- Tailwind CSS jika sudah digunakan atau sesuai dengan struktur proyek.

Jangan mengganti teknologi yang sudah berjalan.

Siapkan tampilan agar nantinya mudah dikembangkan menjadi PWA.

### 8. STRATEGI PENGERJAAN

Kerjakan secara bertahap:

TAHAP 1:
Audit seluruh halaman khusus siswa.

TAHAP 2:
Buat layout dan design system khusus siswa.

TAHAP 3:
Redesign dashboard siswa.

TAHAP 4:
Redesign tagihan dan detail tagihan.

TAHAP 5:
Redesign pembayaran QRIS.

TAHAP 6:
Redesign riwayat pembayaran dan profil.

TAHAP 7:
Uji seluruh halaman siswa di HP dan desktop.

TAHAP 8:
Pastikan akun bendahara dan admin tidak mengalami perubahan.

Jangan langsung mengubah semua file sekaligus.

Selesaikan satu tahap dan laporkan hasilnya sebelum melanjutkan.

### 9. PENGUJIAN WAJIB

Setelah redesign:

1. Login sebagai siswa.
2. Pastikan dashboard siswa berfungsi.
3. Pastikan tagihan siswa tampil sesuai database.
4. Pastikan detail tagihan dapat dibuka.
5. Pastikan QRIS tetap berfungsi sesuai mekanisme yang tersedia.
6. Pastikan riwayat pembayaran tampil.
7. Pastikan profil dan logout berfungsi.
8. Login sebagai bendahara dan pastikan tampilannya tidak berubah.
9. Login sebagai admin dan pastikan tampilannya tidak berubah.

### 10. TARGET AKHIR

Saya ingin akun siswa memiliki tampilan seperti aplikasi Android modern.

Ketika siswa membuka aplikasi melalui Chrome Android, tampilannya harus terasa seperti menggunakan aplikasi mobile profesional.

Fokus utama adalah:
- Kemudahan melihat tagihan.
- Kemudahan mengetahui status pembayaran.
- Kemudahan melakukan pembayaran QRIS.
- Kemudahan melihat riwayat pembayaran.

SEKALI LAGI:

HANYA REDESIGN AKUN SISWA.

JANGAN MENGUBAH TAMPILAN DAN FUNGSI AKUN BENDAHARA, ADMIN, ATAU ROLE LAIN