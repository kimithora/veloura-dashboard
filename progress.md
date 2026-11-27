# Progress VELOURA Dashboard

**Pembaruan:** 20 November 2026  
**Status keseluruhan:** alur POS dan pembayaran end-to-end, workflow custom order lengkap, dan Fase 6 (analytics, notifikasi in-app, dokumen, pencarian global, laporan) sudah berfungsi dengan **160 test otomatis**. Database sedang dikosongkan untuk demo.  
**Catatan:** status fase mengacu pada kode yang diperiksa, bukan rencana awal. Temuan rinci dan urutan debugging ada di [audit.md](./audit.md); skema database ada di [ERD.md](./ERD.md).

## Ringkasan fase

| Fase | Status | Ringkasan |
|---|---|---|
| 0. Persiapan proyek | Selesai untuk pengembangan lokal | Project Django, app modular, SQLite, routing, template dasar tersedia. Deployment dan setup lintas mesin belum diverifikasi. |
| 1. Fondasi sistem | Selesai | Custom user, role, login, dashboard, dan pembatasan akses backend tersedia. **13 test** role, login, dan routing dashboard. |
| 2. Katalog dan inventori | Sebagian selesai | Model katalog, varian, customer, supplier, material, serta ledger tersedia. Sebagian perubahan stok via form tidak membuat ledger; concurrency sebagian sudah pakai row lock. |
| 3. POS dan transaksi | Selesai (end-to-end) | Checkout menyimpan pembayaran dari modal POS, cart tervalidasi, pembatalan tersambung dari UI, stok dipotong saat konfirmasi dan dikembalikan saat void/cancel. **29 test** cart, barcode, checkout, cancel, invoice. |
| 4. Pembayaran dan invoice | Selesai (POS + custom order) | Record/konfirmasi/void/refund transaksi POS plus invoice PDF. Modul `OrderPayment` untuk DP/cicilan/lunas custom order dengan sinkronisasi `dp_amount` otomatis. **25 test** POS payment + order payment. |
| 5. Custom order, desain, produksi | Selesai | Order → measurement → design (versi) → production → material request/usage → fitting → QC berjalan; klaim order/production unassigned; pembatasan milik designer konsisten; tombol Add disembunyikan untuk designer. **68 test** workflow designer end-to-end. |
| 6. Analytics dan fitur pendukung | Selesai (25 test lolos) | Analytics + laporan penjualan (CSV), notifikasi in-app dengan bell badge, dokumen terpadu, dan pencarian global aktif. Placeholder sudah diganti. |

## Fase 0 — Persiapan proyek

### Sudah tersedia
- Project Django dengan app modular dan konfigurasi database SQLite untuk pengembangan.
- Routing utama, template dasar, serta asset frontend.

### Masih perlu
- Manifest dependency (`requirements.txt`) — **selesai** (20 Nov 2026): `requirements.txt` berisi Django, Pillow, python-barcode, dan ReportLab (plus catatan `mysqlclient` opsional).
- Konfigurasi deployment dengan secret, `DEBUG`, dan host production yang eksplisit.

## Fase 1 — Fondasi sistem

### Sudah tersedia
- Custom user dan role ADMIN, CASHIER, DESIGNER.
- Login/logout serta dashboard berbasis role.
- Pembatasan role backend pada semua view bisnis (`RoleRequiredMixin` / cek `has_role`).

### Masih perlu
- Test otomatis untuk role yang diizinkan/ditolak — **selesai** (lihat bagian "Pengujian otomatis").

## Fase 2 — Katalog dan inventori

### Sudah tersedia
- Produk, varian, barcode, customer, supplier, material, dan stock movement.
- Fulfill material request dan material usage sudah mengurangi stok + mencatat ledger dengan row lock.

### Masih perlu
- Form create/edit Material dan stok awal varian tidak membuat ledger (hanya perubahan lewat endpoint adjust/usage/fulfill yang tercatat).
- Sinkronkan perubahan barcode varian dengan registry barcode secara konsisten.

## Fase 3 — POS dan transaksi

### Sudah tersedia
- Scanner/lookup barcode, session cart, checkout transaksi pending, detail transaksi, dan invoice PDF.
- Checkout menyimpan pembayaran yang dipilih pada modal POS (method, tipe, jumlah).
- Pembatalan transaksi tersambung dari UI (`Cancel Transaction` saat PENDING) dan mengembalikan stok via ledger RETURN.

### Masih perlu
- Tes alur sukses, pembayaran parsial, stok tidak cukup, pembatalan, dan request duplikat — **selesai** (29 test di `sales/tests.py`; skenario request duplikat masih memakai smoke test manual).

## Fase 4 — Pembayaran dan invoice

### Sudah tersedia
- Model dan form pencatatan pembayaran POS, endpoint konfirmasi/refund, UI konfirmasi/void, invoice PDF.
- Refund mengembalikan stok dan menyelaraskan status transaksi, termasuk skenario multi-pembayaran.
- **OrderPayment (baru):** pembayaran custom order (DP/cicilan/lunas) dengan record/confirm/void, list `/payments/orders/` berfilter, section Payments di detail order, dan sinkronisasi otomatis `order.dp_amount` + `remaining_balance`. Hanya ADMIN/CASHIER.

### Masih perlu
- Test untuk status pembayaran dan pembayaran parsial — **selesai** (25 test di `payments/tests.py`).
- Uji concurrency (dua kasir mengonfirmasi pembayaran bersamaan) belum dibuat.

## Fase 5 — Custom order, desain, dan produksi

### Sudah tersedia
- Order create/edit/status + history; designer dapat membuat order (auto-assign) dan mengklaim order unassigned.
- Measurement (dengan preselect `?order=`), Design + version snapshot (approve → status order naik), Production + progress, MaterialRequest approve/reject/fulfill (stok berkurang), MaterialUsage (stok berkurang), Fitting, QC (checklist wajib lolos sebelum PASSED).
- Dropdown `designer` difilter hanya role DESIGNER; `created_by`/`updated_by` terisi di semua create/update.
- Designer hanya melihat/mengelola record miliknya atau unassigned (queryset `Q(designer=user) | Q(designer__isnull=True)`); milik designer lain → 403.
- Tombol Add di semua list page disembunyikan untuk designer; designer melanjutkan tahapan via panel "Langkah Selanjutnya" di detail order.
- Tabel Customer Orders (`/customers/orders/`) dengan progress bar produksi.
- Pembuatan customer kini **khusus ADMIN/CASHIER** (designer tidak bisa menambah customer).

### Masih perlu
- Test otomatis untuk alur designer end-to-end — **selesai** (68 test di `orders/`, `designs/`, `production/`).
- Edit form biasa pada order/design tidak menulis history/snapshot (hanya endpoint AJAX).

## Fase 6 — Analytics dan fitur pendukung

### Sudah tersedia
- **Analytics** (`/analytics/`, ADMIN): ringkasan revenue 30 hari, total order, produk terlaris, stok menipis; tren penjualan harian sebagai SVG inline (tanpa library chart eksternal); top produk; metode pembayaran (POS + custom order); distribusi status order; bahan & produk di bawah minimum; riwayat stock movement.
- **Laporan penjualan** (`/analytics/report/`, ADMIN/CASHIER): filter rentang tanggal, rekap harian, detail transaksi, ekspor CSV.
- **Notifikasi in-app** (`/notifications/`): model `Notification` (recipient/role, title, message, url, is_read) + migration; list, tandai per-item & semua dibaca; context processor `unread_notifications` yang mengisi bell badge di topbar.
  - Event yang memicu notifikasi: order baru (designer + admin), pembayaran POS menunggu konfirmasi (admin), material request baru (admin), hasil approve/reject/fulfill material request (peminta).
- **Dokumen** (`/documents/`, semua role): daftar terpadu invoice POS (link ke PDF), bukti pembayaran POS, dan bukti DP/order dengan pencarian + proteksi path traversal.
- **Pencarian global** (`/search/`, semua role login): produk, varian (SKU/barcode), pelanggan, order, dan transaksi — hasil dikategorikan dan difilter per role (transaksi hanya ADMIN/CASHIER).
- Sidebar admin/cashier/designer sudah menautkan Analytics, Laporan, Dokumen, dan Notifikasi (placeholder "Coming Soon" dihapus).

### Masih perlu
- Test integrasi untuk hook notifikasi pada alur POS/designer yang lebih panjang.
- Notifikasi event lain (QC pending, jatuh tempo cicilan) belum dipicu.

## Pengujian otomatis (20 November 2026)

`python manage.py test` → **160 test lolos**.

| Aplikasi | Test | Cakupan |
|---|---|---|
| `accounts` | 13 | Login/logout, register stub, routing dashboard per role, 403 untuk role yang salah, user tanpa role, health check. |
| `sales` | 29 | Akses POS per role, session cart (tambah/akumulasi/hapus/batas stok), barcode lookup, checkout (diskon % & nominal, customer, tanpa pembayaran), cancel transaksi, invoice PDF. |
| `payments` | 25 | Record/confirm/void/refund pembayaran POS (lunas & parsial), stok dipotong hanya saat lunas, ledger SALES/RETURN, double-confirm ditolak, stok kurang saat konfirmasi; `OrderPayment` DP/cicilan + sinkronisasi `dp_amount`, akses ADMIN/CASHIER. |
| `orders` | 18 | Buat order (cashier tanpa designer, designer auto-assign), cakupan queryset designer, klaim order unassigned, 404 untuk order designer lain, status + history, tombol Add tersembunyi, notifikasi order baru. |
| `designs` | 15 | Buat design via `?order=` (milik sendiri/unassigned), 403 untuk order designer lain, snapshot versi, approve → status order naik + history, klaim design unassigned. |
| `production` | 35 | Progress & validasi 0-100, klaim production, material request approve/fulfill/reject + ledger & stok, material usage (stok kurang → tidak tersimpan), QC wajib centang penuh sebelum PASSED, fitting `?order=`, pembatasan role & kepemilikan. |
| `analytics`, `notifications`, `documents` | 25 | Fase 6: akses role, render halaman, ekspor CSV, isolasi notifikasi, proteksi path traversal, pencarian global. |
| **Total** | **160** | |

### Bug yang ditemukan suite dan sudah diperbaiki

| ID | Temuan | File | Perbaikan |
|----|--------|------|-----------|
| T-1 | Halaman `/payments/transaction/<pk>/` error 500 karena template memanggil method dengan argumen (`{% if transaction.payments.filter(status='PENDING').exists %}` — tidak sah di bahasa template Django). | `templates/payments/transaction_payments.html`, `payments/views.py` | View menghitung `has_pending_payment` di Python; template kini `{% if has_pending_payment %}`. |
| T-2 | `dispatch` pada view create dengan `?order=`/`?production=` memanggil `request.user.has_role()` **sebelum** cek login → request anonim bisa `AttributeError`/500. | `designs/views.py`, `production/views.py` (6 view) | Ditambahkan guard `request.user.is_authenticated and ...` sebelum pengecekan role. |

## Kondisi database (19 November 2026)

- Seluruh data transaksional **dihapus untuk keperluan presentasi demo**: customer, produk, varian, barcode, brand, category, supplier, material, stock movement, transaksi POS + item, pembayaran, order + history, design + version, production, material request/usage, fitting, QC, sesi login, dan admin log.
- **Tersisa hanya:** 3 user (`admin`, `cashier`, `designer`) + 3 role (ADMIN, CASHIER, DESIGNER) + tabel framework Django (migrations, content types, permissions).
- Backup sebelum pembersihan: `db_backup_20261119_035957.sqlite3`.
- `django_session` ikut dikosongkan → semua sesi lama logout.

## Pemeriksaan terakhir

- Django system check: **lolos (0 issues)**.
- `makemigrations --check`: **tidak ada perubahan tertunda**.
- Django test runner: **160 test lolos** (`accounts`, `sales`, `payments`, `orders`, `designs`, `production`, `analytics`, `notifications`, `documents`).
- Verifikasi pasca-pembersihan DB: login ketiga user tetap dikenali, `Role` tetap ada.

## Prioritas kerja berikutnya

1. Uji concurrency (dua kasir mengonfirmasi pembayaran / dua designer mengklaim order bersamaan).
2. Perbarui konfigurasi deployment (secret, DEBUG, host) sebelum dipakai di luar lokal.
3. Isi ulang data contoh bila diperlukan setelah presentasi (atau restore backup).
4. Perluas event notifikasi (QC pending, jatuh tempo cicilan) dan notifikasi email bila diperlukan.
5. Fase 2: buat ledger untuk form create/edit Material dan perubahan stok awal varian, serta sinkronkan registry barcode.
