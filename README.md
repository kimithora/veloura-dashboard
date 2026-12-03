# VELOURA — Fashion Management System

An integrated fashion business management system built with **Python Django** (Backend) and **HTML5/CSS3/JavaScript** (Frontend, Bootstrap 5). Designed for Windows local development with SQLite (architecture prepared for MariaDB/MySQL).

## Business Areas Covered
- Couture Services (custom orders)
- Own Products (Veloura originals)
- Third-Party Products (purchased & consignment)

## User Roles & Access Control
- **ADMIN** — full system access (users, products, inventory, suppliers, customers, analytics, reports)
- **CASHIER** — retail operations (POS, sales, customers, products, inventory, payments)
- **DESIGNER** — fashion design & production (designs, custom orders, measurements, production). Designer **cannot create customers** (ADMIN/CASHIER only) and sees no "Add" buttons on list pages — they continue custom order stages from the order detail page.

Role authorization is enforced **on the backend**, not only hidden in the frontend.

## Technology Stack
- Backend: Django 6.0.10 (Python 3.14)
- Database: SQLite (`db.sqlite3`) — `.env` variables prepare migration to MariaDB/MySQL
- UI: Bootstrap 5 + custom Veloura stylesheet
- Icons: Lucide
- Barcode: python-barcode + Pillow (Code 128)
- PDF: ReportLab

## Quick Start (Windows)

### 1. Prerequisites
```powershell
python --version   # Python 3.14
pip --version
```

### 2. Install dependencies
```powershell
pip install -r requirements.txt
```
(Equivalent: `pip install django==6.0.10 pillow python-barcode reportlab`)

### 3. Apply migrations
```powershell
python manage.py migrate
```

### 4. Create roles and default users (one-time seed)
The system ships with no hardcoded permanent sample data, but for first-time local setup you can create roles and users:

```powershell
$seed = @'
from accounts.models import Role, User

for code, name in [('ADMIN','Admin'),('CASHIER','Cashier'),('DESIGNER','Designer')]:
    Role.objects.get_or_create(code=code, defaults={'name':name})

if not User.objects.filter(username='admin').exists():
    User.objects.create_superuser('admin','admin@veloura.com','admin123', role=Role.objects.get(code='ADMIN'), first_name='Veloura', last_name='Admin')
if not User.objects.filter(username='cashier').exists():
    User.objects.create_user('cashier','cashier@veloura.com','cashier123', role=Role.objects.get(code='CASHIER'), first_name='Sarah', last_name='Cashier')
if not User.objects.filter(username='designer').exists():
    User.objects.create_user('designer','designer@veloura.com','designer123', role=Role.objects.get(code='DESIGNER'), first_name='Elena', last_name='Designer')
'@
python manage.py shell -c $seed
```

Default credentials:
- `admin` / `admin123` (Admin)
- `cashier` / `cashier123` (Cashier)
- `designer` / `designer123` (Designer)

### 5. Run the development server
```powershell
python manage.py runserver 127.0.0.1:8000
```
Open http://127.0.0.1:8000/ and log in. You are redirected to your role's dashboard.

### 6. Django Admin
Users/roles can also be managed at http://127.0.0.1:8000/admin/ (superuser only).

## What Is Implemented (Working & Tested)

### Phase 1 — Foundation
- Django project, 14 modular apps, settings
- Custom user model + 3 roles with backend authorization
- Login / logout, session handling
- Role-based dashboards: Admin, Cashier, Designer
- Sidebar navigation, top bar, notifications area, profile dropdown
- SQLite database; `.env` variables (`DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`) prepare migration to MariaDB/MySQL

### Phase 2 — Catalogue & Inventory
- Brands, Categories, Products (SKU, source: Veloura Original / Third-Party Purchased / Third-Party Consignment, supplier, prices, stock, image, status)
- Product Variants (size, color, unique barcode, stock)
- Barcode registry (Code 128, unique, admin-only regeneration)
- Customers (profile, purchase history link)
- Suppliers (direct purchase & consignment types)
- Materials (raw & supporting), stock adjustments
- **Stock movement ledger** (purchase, sales, production usage/output, return, adjustment, damage/loss) with previous/new stock, reference, user, timestamp

### Phase 3 — Point of Sale, Barcode & Transactions
- Barcode scanner API (camera/USB keyboard-emulation or manual input)
- Identifies product/variant; shows name, image, price, size, color, stock; validates active/available
- Session-based shopping cart (add, change quantity, remove, clear)
- Checkout creates a **PENDING / UNPAID** transaction (stock is NOT deducted yet) and can record the payment chosen in the POS modal
- Payment methods: Cash, Bank Transfer, QRIS; payment proof upload
- Payment confirmation → transaction **COMPLETED / PAID** → **stock deducted** only then
- `select_for_update()` row locking + stock availability check → prevents overselling
- Every stock change recorded in StockMovement ledger
- `stock_deducted` flag → prevents duplicate stock deduction on resubmission
- Cancelled transactions restore stock via RETURN movements; cancel button is wired from the UI
- Barcode label download in **PNG** and **PDF** (printable, with product name/SKU/barcode)

### Phase 4 — Payments & Invoices
- Payment records (pending/confirmed/failed/refunded), independently tracked from order status
- Partial payments supported (DP / installment); transaction marked PAID only when confirmed total covers grand total
- Void/refund recalculates transaction status and returns stock when the transaction is no longer covered
- Sales invoice PDF (Veloura branding, itemised table, totals)
- **Custom order payments** (`OrderPayment`): DP / installment / full payment on custom orders, with confirm/void, automatic `dp_amount` sync on the order, and a filterable list page at `/payments/orders/`

### Phase 5 — Custom Order, Design & Production (Implemented)
- Custom orders with status workflow (RECEIVED → … → DELIVERED), status history, and edit/claim logic
- Designer assignment: designer sees own **and unassigned** records and can claim them; records for other designers return 403
- Customer measurements (linked to order, with `?order=` preselect)
- Design management with version snapshots on each status update; approving a design advances the order status
- Production records with progress updates, material requests (approve/reject/fulfill → stock ledger), material usage (row-locked stock deduction)
- Fitting sessions and quality-control checklist (all items must pass before PASSED)
- "Next steps" panel on order detail: create Design / Production / QC / Fitting / Measurement with `?order=` preselect
- Customer Orders table (`/customers/orders/`) showing each customer's orders and production progress

### Phase 6 — Analytics & Support Features (Implemented)
- Analytics dashboard (`/analytics/`, ADMIN): 30-day revenue/orders, daily sales trend (inline SVG — no external chart lib), top products, payment-method breakdown (POS + custom order), order status distribution, critical stock alerts, recent stock movements
- Sales report (`/analytics/report/`, ADMIN/CASHIER): date-range filter, daily recap, transaction detail, CSV export
- In-app notifications (`/notifications/`): `Notification` model + migration, list / mark-read / mark-all-read, unread count in topbar bell via context processor
  - Triggered events: new custom order, POS payment awaiting confirmation, new material request, material request approved/rejected/fulfilled
- Documents hub (`/documents/`): unified list of POS invoices (PDF), payment proofs, and order DP proofs with search and path-traversal protection
- Global search (`/search/`): products, variants (SKU/barcode), customers, orders, transactions — results categorized and role-filtered
- Sidebars (admin/cashier/designer) now link Analytics, Reports, Documents, Notifications

## Automated Tests

```powershell
python manage.py test          # all apps
python manage.py test sales    # single app
```

**160 tests, all passing** (Django system check: 0 issues, no pending migrations).

| App | Tests | Coverage |
|---|---|---|
| `accounts` | 13 | Login/logout, role-based dashboard routing, 403 for wrong role, role-less user, health check |
| `sales` | 29 | POS access control, session cart (add/accumulate/remove/stock limits), barcode lookup, checkout (percentage & nominal discount, customer, no-payment), cancel transaction, invoice PDF |
| `payments` | 25 | POS payment record/confirm/void/refund (full & partial), stock deducted only when fully paid, SALES/RETURN ledger, double-confirm rejected, insufficient stock at confirm; `OrderPayment` DP/installment with `dp_amount` sync and ADMIN/CASHIER access |
| `orders` | 18 | Order creation (cashier without designer, designer auto-assign), designer queryset scoping, claiming unassigned orders, 404 for another designer's order, status + history, hidden Add button, new-order notifications |
| `designs` | 15 | Design creation via `?order=` (own/unassigned), 403 for another designer's order, version snapshots, approve → order status advances + history, claiming unassigned designs |
| `production` | 35 | Progress validation & claiming, material request approve/fulfill/reject with ledger & stock, material usage (insufficient stock → not saved), QC checklist must be complete before PASSED, fitting `?order=`, role/ownership restrictions |
| `analytics`, `notifications`, `documents` | 25 | Role access, page rendering, CSV export, notification isolation, path-traversal protection, global search |

Bugs found and fixed by the test suite are logged in [progress.md](./progress.md#pengujian-otomatis-20-november-2026).

## Project Structure

Tabel ini merangkum direktori, file utamanya, dan tanggung jawabnya. Daftar per-file yang lebih rinci untuk MVT, routing, form, migration, test, dan aset tersedia pada bagian setelah tabel.

| Direktori | File utama | Tanggung jawab |
|---|---|---|
| `config/` | `settings.py`, `urls.py`, `asgi.py`, `wsgi.py` | Konfigurasi Django, routing utama, dan entry point server. |
| `accounts/` | `models.py`, `views.py`, `urls.py`, `admin.py`, `tests.py`, `migrations/` | Akun, role, login/logout, serta stub registrasi yang dinonaktifkan. |
| `analytics/` | `views.py`, `urls.py`, `tests.py` | Dashboard dan laporan yang membaca data dari aplikasi bisnis lain; tidak memiliki model bisnis sendiri. |
| `catalog/` | `models.py`, `views.py`, `urls.py`, `forms.py`, `templatetags/`, `tests.py`, `migrations/` | Brand, kategori, produk, varian, barcode, dan label produk. |
| `core/` | `models.py`, `views.py`, `urls.py`, `middleware.py`, `mixins.py`, `context_processors.py`, `tests.py` | Dashboard, pencarian global, health check, akses berbasis role, dan context bersama. |
| `customers/` | `models.py`, `views.py`, `urls.py`, `forms.py`, `tests.py`, `migrations/` | Data customer, measurement, dan daftar order per customer. |
| `suppliers/` | `models.py`, `views.py`, `urls.py`, `forms.py`, `tests.py`, `migrations/` | Data supplier dan jenis kerja sama pembelian/konsinyasi. |
| `inventory/` | `models.py`, `views.py`, `urls.py`, `forms.py`, `tests.py`, `migrations/` | Material, penyesuaian stok, dan stock movement ledger. |
| `sales/` | `models.py`, `views.py`, `urls.py`, `service.py`, `invoice.py`, `tests.py`, `migrations/` | POS, cart, transaksi, pemrosesan stok, dan invoice PDF. |
| `payments/` | `models.py`, `views.py`, `urls.py`, `forms.py`, `tests.py`, `migrations/` | Pembayaran transaksi POS dan pembayaran custom order (`OrderPayment`). |
| `orders/` | `models.py`, `views.py`, `urls.py`, `forms.py`, `tests.py`, `migrations/` | Custom order, alur status, riwayat status, dan assignment designer. |
| `designs/` | `models.py`, `views.py`, `urls.py`, `forms.py`, `tests.py`, `migrations/` | Design custom order dan snapshot versi design. |
| `production/` | `models.py`, `views.py`, `urls.py`, `forms.py`, `tests.py`, `migrations/` | Produksi, permintaan/pemakaian material, fitting, dan quality control. |
| `documents/` | `views.py`, `urls.py`, `tests.py` | Hub untuk invoice dan bukti pembayaran; dokumen dikumpulkan dari data/file yang sudah ada. |
| `notifications/` | `models.py`, `views.py`, `urls.py`, `context_processors.py`, `tests.py`, `migrations/` | Notifikasi in-app, aksi baca, dan jumlah notifikasi pada topbar. |
| `templates/` | `base.html` dan template per fitur | HTML halaman login, dashboard, katalog, transaksi, order, dan fitur lainnya. |
| `static/` | `css/`, `js/`, `vendor/` | Styling dan JavaScript Veloura serta library Bootstrap, Lucide, dan HTML5 QR/barcode. |
| Root proyek | `manage.py`, `requirements.txt`, `run_final.py`, `run_member_smoke.py`, `_write_production_*.py` | Perintah Django, dependency, smoke test manual, dan skrip bantu pengembangan. |
| Dokumentasi root | `README.md`, `progress.md`, `audit.md`, `ERD.md`, `relasi.md`, `*.mmd` | Panduan proyek, catatan progres/audit, serta diagram alur dan database. |
| Database lokal | `db.sqlite3`, `db_backup_20261119_035957.sqlite3` | Database development dan backup sebelum reset demo; bukan file kode MVT. |

## Inventaris Folder dan Jumlah File

Hitungan berikut adalah snapshot filesystem per **22 November 2026**. Ada **53 folder** di dalam root proyek (17 folder tingkat atas dan 36 folder di dalamnya) serta **199 file**. Jumlah file menghitung setiap file tepat satu kali pada folder tempat file tersebut berada. Folder kosong tetap dihitung; `.git/`, `__pycache__/`, dan file `*.pyc` tidak dihitung. Database lokal dan backup tetap termasuk dalam total.

| Folder | File langsung di folder |
|---|---:|
| `accounts/` | 7 |
| `accounts/migrations/` | 2 |
| `analytics/` | 7 |
| `analytics/migrations/` | 1 |
| `catalog/` | 8 |
| `catalog/migrations/` | 2 |
| `catalog/templatetags/` | 2 |
| `config/` | 5 |
| `core/` | 10 |
| `core/migrations/` | 1 |
| `customers/` | 8 |
| `customers/migrations/` | 4 |
| `designs/` | 8 |
| `designs/migrations/` | 2 |
| `documents/` | 7 |
| `documents/migrations/` | 1 |
| `inventory/` | 8 |
| `inventory/migrations/` | 2 |
| `notifications/` | 8 |
| `notifications/migrations/` | 2 |
| `orders/` | 8 |
| `orders/migrations/` | 2 |
| `payments/` | 8 |
| `payments/migrations/` | 4 |
| `production/` | 8 |
| `production/migrations/` | 2 |
| `sales/` | 9 |
| `sales/migrations/` | 2 |
| `static/` | 0 |
| `static/css/` | 1 |
| `static/images/` | 0 |
| `static/js/` | 1 |
| `static/vendor/` | 0 |
| `static/vendor/bootstrap/` | 0 |
| `static/vendor/bootstrap/css/` | 1 |
| `static/vendor/bootstrap/js/` | 1 |
| `static/vendor/html5-qrcode/` | 1 |
| `static/vendor/lucide/` | 1 |
| `suppliers/` | 8 |
| `suppliers/migrations/` | 2 |
| `templates/` | 1 |
| `templates/accounts/` | 1 |
| `templates/analytics/` | 2 |
| `templates/catalog/` | 7 |
| `templates/core/` | 5 |
| `templates/customers/` | 1 |
| `templates/designs/` | 1 |
| `templates/documents/` | 1 |
| `templates/notifications/` | 1 |
| `templates/orders/` | 1 |
| `templates/payments/` | 4 |
| `templates/production/` | 1 |
| `templates/sales/` | 2 |
| **Jumlah file di seluruh folder** | **182** |

File lain yang berada langsung di root proyek:

| File root | Kegunaan |
|---|---|
| `.gitignore` | Aturan file yang diabaikan Git. |
| `_write_production_models.py` | Skrip bantu untuk menulis model production. |
| `_write_production_views.py` | Skrip bantu untuk menulis view production. |
| `audit.md` | Catatan audit, debugging, dan perbaikan. |
| `database_erd.mmd` | Diagram ERD Mermaid. |
| `db.sqlite3` | Database SQLite untuk development saat ini. |
| `db_backup_20261119_035957.sqlite3` | Backup database sebelum data demo direset. |
| `ERD.md` | Dokumentasi entitas, field, dan relasi database. |
| `manage.py` | Entry point perintah administrasi Django. |
| `progress.md` | Status fase, pengujian, dan catatan pekerjaan proyek. |
| `README.md` | Dokumentasi utama proyek dan panduan menjalankan aplikasi. |
| `relasi.md` | Ringkasan relasi dan cardinality entitas. |
| `requirements.txt` | Daftar dependency Python. |
| `run_final.py` | Skrip smoke test manual. |
| `run_member_smoke.py` | Skrip smoke test skenario member. |
| `sistemflow.mmd` | Diagram Mermaid alur sistem lengkap. |
| `sistemsimple.mmd` | Diagram Mermaid alur sistem versi ringkas. |
| **Jumlah file langsung di root** | **17** |

**Total keseluruhan: 182 file di dalam folder + 17 file langsung di root = 199 file.**

## Pemetaan File dengan Arsitektur MVT

MVT (Model–View–Template) adalah pola yang dipakai Django: **Model** mengelola struktur dan akses data, **View** memproses request serta menentukan respons, dan **Template** menyajikan halaman. Agar peran setiap bagian lebih mudah dibaca, file Model, View, dan Template dirinci pada tabel yang terpisah. Tabel pendukung setelahnya mencakup routing, validasi form, dan helper; tabel terakhir mencatat file proyek lain.

Path di bawah ditulis relatif terhadap root repository. Daftar ini mencakup semua file sumber/proyek yang ada saat dokumentasi dibuat; file sementara yang dibuat otomatis seperti `.git/`, `__pycache__/`, dan `*.pyc` tidak dicantumkan.

Alur request halaman umumnya: browser → `config/urls.py` → URL aplikasi → `views.py` → model/ORM bila perlu membaca atau mengubah data → template HTML. Form memvalidasi input sebelum penyimpanan. View yang menghasilkan PDF, CSV, atau respons endpoint dapat mengembalikan respons tersebut tanpa merender template.

### Model (M)

Model mendefinisikan data dan relasi. Django ORM menggunakan definisi ini untuk membaca atau menyimpan data pada database.

| File | Data/tanggung jawab | Cara kerja |
|---|---|---|
| `accounts/models.py` | User dan role. | ORM menyimpan akun dan peran yang digunakan untuk autentikasi/otorisasi. |
| `analytics/models.py` | Modul model analytics. | Tidak mendefinisikan model bisnis; view analytics membaca data dari model aplikasi lain. |
| `catalog/models.py` | Brand, kategori, produk, varian, dan barcode. | ORM menyimpan data katalog dan relasi antardata. |
| `core/models.py` | Model dasar dan audit bersama. | Model/mixin dipakai ulang oleh model aplikasi lain. |
| `customers/models.py` | Customer dan measurement. | ORM menyimpan profil customer dan ukuran terkait. |
| `designs/models.py` | Design dan riwayat versi design. | ORM menyimpan design beserta snapshot versinya. |
| `documents/models.py` | Modul model dokumen. | Tidak mendefinisikan model bisnis; dokumen dikumpulkan dari data transaksi dan file yang ada. |
| `inventory/models.py` | Material dan stock movement. | ORM menyimpan stok serta jejak perubahannya. |
| `notifications/models.py` | Notifikasi aplikasi. | ORM menyimpan pesan dan status baca penerima. |
| `orders/models.py` | Custom order dan riwayat status. | ORM menyimpan pesanan, status, dan histori transisi. |
| `payments/models.py` | Pembayaran transaksi dan custom order. | ORM menyimpan pembayaran, konfirmasi, dan statusnya. |
| `production/models.py` | Produksi, permintaan/pemakaian material, fitting, dan QC. | ORM menghubungkan aktivitas produksi dengan order/material. |
| `sales/models.py` | Transaksi POS dan item transaksi. | ORM menyimpan transaksi beserta item yang dijual. |
| `suppliers/models.py` | Supplier dan tipe kerja samanya. | ORM menyimpan supplier serta atribut pembelian/konsinyasi. |

### View (V)

View menerima request dari URL, memeriksa akses dan input, berinteraksi dengan model, lalu mengembalikan halaman atau respons lain.

| File | Tanggung jawab | Cara kerja |
|---|---|---|
| `accounts/views.py` | Login, logout, dan stub registrasi nonaktif. | Memproses autentikasi; endpoint registrasi hanya memberi pesan bahwa akun dibuat oleh admin. |
| `analytics/views.py` | Dashboard analytics dan laporan penjualan. | Mengambil agregasi dari model, lalu menyusun context atau CSV untuk response. |
| `catalog/views.py` | CRUD katalog, barcode, dan label. | Memproses request katalog, memvalidasi akses, lalu merender template atau mengirim file. |
| `core/views.py` | Dashboard per role, health check, dan pencarian global. | Memilih data/halaman berdasarkan request dan hak akses pengguna. |
| `customers/views.py` | Customer, measurement, dan tabel order customer. | Mengambil atau mengubah data melalui ORM, lalu mengirim context ke template. |
| `designs/views.py` | Daftar, pembuatan, detail, dan status design. | Memproses perubahan design dan meneruskan pembaruan status ke order. |
| `documents/views.py` | Daftar dokumen dan penyajian file. | Menyusun daftar dokumen atau memvalidasi path sebelum mengirim file. |
| `inventory/views.py` | Material, penyesuaian stok, dan ledger. | Memproses perubahan stok dan menampilkan catatan stock movement. |
| `notifications/views.py` | Daftar notifikasi dan aksi baca. | Mengambil notifikasi milik pengguna dan memperbarui status baca. |
| `orders/views.py` | Daftar, pembuatan, detail, dan status custom order. | Mengelola request order dengan pembatasan role/kepemilikan. |
| `payments/views.py` | Pembayaran POS dan pembayaran custom order. | Mencatat, mengonfirmasi, membatalkan, dan menyinkronkan pembayaran. |
| `production/views.py` | Produksi, request material, pemakaian, fitting, dan QC. | Memproses alur produksi serta memvalidasi status dan stok. |
| `sales/views.py` | POS, cart, barcode, checkout, dan transaksi. | Mengelola session cart dan meneruskan proses transaksi ke service/model. |
| `suppliers/views.py` | Daftar dan pengelolaan supplier. | Memproses operasi supplier lalu merender halaman terkait. |

### Template (T)

Template membentuk HTML yang dikirim ke browser. View memasok data melalui context, dan halaman aplikasi umumnya mewarisi layout bersama `base.html`.

| File | Isi halaman/komponen | Cara kerja |
|---|---|---|
| `templates/base.html` | Kerangka layout bersama. | Menyediakan struktur dan navigasi; template halaman mewarisinya. |
| `templates/accounts/login.html` | Form login. | Mengirim kredensial ke endpoint autentikasi. |
| `templates/analytics/index.html` | Dashboard analytics. | Merender metrik dan grafik dari context view analytics. |
| `templates/analytics/report.html` | Laporan penjualan. | Menampilkan hasil filter dan rekap dari view report. |
| `templates/catalog/confirm_archive.html` | Konfirmasi arsip produk. | Meminta konfirmasi sebelum aksi arsip diproses. |
| `templates/catalog/confirm_delete.html` | Konfirmasi penghapusan data katalog. | Meminta konfirmasi sebelum view menghapus data. |
| `templates/catalog/custom_barcode_form.html` | Form barcode kustom. | Mengirim input barcode ke view catalog. |
| `templates/catalog/form.html` | Form create/update katalog. | Merender form yang disediakan view catalog. |
| `templates/catalog/list.html` | Daftar data katalog. | Menampilkan objek dan aksi dari context view. |
| `templates/catalog/pagination.html` | Kontrol pagination katalog. | Merender navigasi halaman berdasarkan paginator view. |
| `templates/catalog/product_detail.html` | Detail produk dan varian. | Menampilkan data produk dari context view detail. |
| `templates/core/403.html` | Halaman akses ditolak. | Ditampilkan saat request tidak diizinkan. |
| `templates/core/admin_dashboard.html` | Dashboard admin. | Merender ringkasan admin dari context dashboard. |
| `templates/core/cashier_dashboard.html` | Dashboard cashier. | Merender ringkasan cashier dari context dashboard. |
| `templates/core/designer_dashboard.html` | Dashboard designer. | Merender ringkasan designer dari context dashboard. |
| `templates/core/search.html` | Hasil pencarian global. | Menampilkan hasil yang sudah difilter oleh view core. |
| `templates/customers/customer_orders.html` | Order dan progres produksi customer. | Merender daftar order customer dari context view. |
| `templates/designs/design_detail.html` | Detail dan progres design. | Menampilkan design beserta aksi yang diizinkan view. |
| `templates/documents/index.html` | Hub dokumen. | Menampilkan dokumen yang dikumpulkan view documents. |
| `templates/notifications/list.html` | Daftar notifikasi. | Merender notifikasi pengguna dan aksi baca. |
| `templates/orders/order_detail.html` | Detail custom order dan langkah berikutnya. | Menampilkan status/order dan tautan proses terkait. |
| `templates/payments/order_payment_list.html` | Daftar pembayaran custom order. | Merender data pembayaran order dari view payments. |
| `templates/payments/payment_detail.html` | Detail pembayaran. | Menampilkan informasi pembayaran dan aksi yang diizinkan. |
| `templates/payments/payment_list.html` | Daftar pembayaran. | Merender daftar pembayaran dari context view. |
| `templates/payments/transaction_payments.html` | Pembayaran suatu transaksi. | Menampilkan pembayaran transaksi dan form aksi terkait. |
| `templates/production/production_detail.html` | Detail dan progres produksi. | Merender data produksi, material, fitting, dan QC dari view. |
| `templates/sales/pos.html` | Antarmuka POS. | Mengirim aksi scan/cart/checkout ke endpoint sales. |
| `templates/sales/transaction_detail.html` | Detail transaksi. | Menampilkan transaksi/item dan aksi terkait dari view sales. |

### File Penghubung dan Pendukung MVT

URL menghubungkan alamat halaman ke view. Form memvalidasi input sebelum diproses, sementara helper menyediakan logika reusable untuk view atau template.

| File | Peran | Cara kerja |
|---|---|---|
| `config/urls.py` | Routing utama proyek. | Meneruskan URL tingkat proyek ke URL aplikasi atau endpoint admin. |
| `accounts/urls.py` | URL autentikasi. | Memetakan path login/logout/register ke view accounts; register saat ini nonaktif. |
| `analytics/urls.py` | URL dashboard dan laporan analytics. | Memetakan path analytics ke view yang sesuai. |
| `catalog/urls.py` | URL katalog dan barcode. | Menghubungkan path produk/varian/barcode dengan view catalog. |
| `core/urls.py` | URL dashboard, pencarian, dan health check. | Menghubungkan endpoint umum ke view core. |
| `customers/urls.py` | URL customer dan measurement. | Memetakan path customer ke view customers. |
| `designs/urls.py` | URL design. | Menghubungkan path design dan aksi status ke view designs. |
| `documents/urls.py` | URL hub dan file dokumen. | Memetakan permintaan dokumen ke view documents. |
| `inventory/urls.py` | URL material dan stock movement. | Memetakan path inventory ke view inventory. |
| `notifications/urls.py` | URL notifikasi. | Menghubungkan daftar dan aksi baca notifikasi ke view. |
| `orders/urls.py` | URL custom order. | Memetakan path order dan perubahan status ke view orders. |
| `payments/urls.py` | URL pembayaran. | Mengarahkan path pembayaran POS/order ke view payments. |
| `production/urls.py` | URL alur produksi. | Mengarahkan path produksi, material, fitting, dan QC ke view production. |
| `sales/urls.py` | URL POS dan transaksi. | Memetakan endpoint cart/checkout/transaksi ke view sales. |
| `suppliers/urls.py` | URL supplier. | Memetakan path supplier ke view suppliers. |
| `catalog/forms.py` | Validasi brand, kategori, produk, varian, dan barcode. | Memeriksa input sebelum view menyimpan data. |
| `customers/forms.py` | Validasi customer dan measurement. | Mengubah input request menjadi data tervalidasi untuk view/model. |
| `designs/forms.py` | Validasi input design. | ModelForm memeriksa field design sebelum diproses view. |
| `inventory/forms.py` | Validasi material dan penyesuaian stok. | Memvalidasi nilai stok/material sebelum perubahan diproses. |
| `orders/forms.py` | Validasi custom order. | ModelForm memeriksa field order sebelum disimpan. |
| `payments/forms.py` | Validasi pembayaran transaksi dan order. | Memvalidasi data pembayaran sebelum view mencatatnya. |
| `production/forms.py` | Validasi produksi, request material, dan QC. | Memeriksa input aktivitas produksi sebelum disimpan. |
| `suppliers/forms.py` | Validasi supplier. | ModelForm memvalidasi input sebelum view menyimpan data. |
| `sales/service.py` | Logika transaksi dan stok POS. | View memanggil service untuk menjalankan operasi transaksi secara konsisten. |
| `sales/invoice.py` | Pembuatan invoice PDF. | View mengambil data transaksi dan menghasilkan response PDF. |
| `core/mixins.py` | Pembatasan akses reusable. | View mewarisi mixin untuk memeriksa login, role, atau status staff. |
| `core/middleware.py` | Pemeriksaan/pengalihan request berdasarkan role. | Memeriksa request sebelum diteruskan ke routing/view. |
| `core/context_processors.py` | Context global untuk template. | Menambahkan nilai bersama ke context saat template dirender. |
| `notifications/context_processors.py` | Jumlah notifikasi belum dibaca. | Menghitung notifikasi pengguna dan memasukkan jumlahnya ke context template. |
| `catalog/templatetags/catalog_tags.py` | Tag/filter template katalog. | Template memanggil tag terdaftar untuk memformat atau mengambil nilai. |

### File Proyek di Luar MVT Langsung

File pada tabel ini tetap penting untuk menjalankan, menguji, atau mendokumentasikan proyek, tetapi bukan Model, View, atau Template yang langsung menangani alur halaman.

| No. | File | MVT kategori | Kegunaan | Cara kerja |
|---:|---|---|---|---|
| 1 | `accounts/admin.py` | Di luar MVT (admin) | Registrasi user dan role di Django Admin. | Mengatur model yang tampil serta konfigurasi admin. |
| 2 | `analytics/admin.py` | Di luar MVT (admin) | Modul admin analytics. | Tidak mendaftarkan model bisnis analytics saat ini. |
| 3 | `catalog/admin.py` | Di luar MVT (admin) | Pengelolaan katalog melalui Django Admin. | Mendaftarkan model katalog beserta konfigurasi admin. |
| 4 | `core/admin.py` | Di luar MVT (admin) | Modul admin core. | Menjadi lokasi konfigurasi admin untuk model core. |
| 5 | `customers/admin.py` | Di luar MVT (admin) | Pengelolaan customer melalui Django Admin. | Mendaftarkan model customer/measurement ke admin. |
| 6 | `designs/admin.py` | Di luar MVT (admin) | Pengelolaan design melalui Django Admin. | Mendaftarkan model design dan versinya ke admin. |
| 7 | `documents/admin.py` | Di luar MVT (admin) | Modul admin documents. | Menjadi lokasi konfigurasi admin untuk model documents. |
| 8 | `inventory/admin.py` | Di luar MVT (admin) | Pengelolaan inventory melalui Django Admin. | Mendaftarkan material dan stock movement ke admin. |
| 9 | `notifications/admin.py` | Di luar MVT (admin) | Pengelolaan notifikasi melalui Django Admin. | Mendaftarkan model Notification ke admin. |
| 10 | `orders/admin.py` | Di luar MVT (admin) | Pengelolaan order melalui Django Admin. | Mendaftarkan order dan riwayat status ke admin. |
| 11 | `payments/admin.py` | Di luar MVT (admin) | Pengelolaan pembayaran melalui Django Admin. | Mendaftarkan model pembayaran ke admin. |
| 12 | `production/admin.py` | Di luar MVT (admin) | Pengelolaan data produksi melalui Django Admin. | Mendaftarkan model produksi ke admin. |
| 13 | `sales/admin.py` | Di luar MVT (admin) | Pengelolaan transaksi melalui Django Admin. | Menjadi lokasi konfigurasi admin untuk model sales. |
| 14 | `suppliers/admin.py` | Di luar MVT (admin) | Pengelolaan supplier melalui Django Admin. | Mendaftarkan model supplier ke admin. |
| 15 | `accounts/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi accounts. | Django memuat konfigurasi app saat startup. |
| 16 | `analytics/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi analytics. | Django memuat konfigurasi app saat startup. |
| 17 | `catalog/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi catalog. | Django memuat konfigurasi app saat startup. |
| 18 | `core/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi core. | Django memuat konfigurasi app saat startup. |
| 19 | `customers/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi customers. | Django memuat konfigurasi app saat startup. |
| 20 | `designs/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi designs. | Django memuat konfigurasi app saat startup. |
| 21 | `documents/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi documents. | Django memuat konfigurasi app saat startup. |
| 22 | `inventory/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi inventory. | Django memuat konfigurasi app saat startup. |
| 23 | `notifications/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi notifications. | Django memuat konfigurasi app saat startup. |
| 24 | `orders/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi orders. | Django memuat konfigurasi app saat startup. |
| 25 | `payments/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi payments. | Django memuat konfigurasi app saat startup. |
| 26 | `production/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi production. | Django memuat konfigurasi app saat startup. |
| 27 | `sales/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi sales. | Django memuat konfigurasi app saat startup. |
| 28 | `suppliers/apps.py` | Di luar MVT (konfigurasi app) | Konfigurasi aplikasi suppliers. | Django memuat konfigurasi app saat startup. |
| 29 | `accounts/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 30 | `analytics/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 31 | `catalog/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 32 | `core/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 33 | `customers/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 34 | `designs/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 35 | `documents/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 36 | `inventory/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 37 | `notifications/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 38 | `orders/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 39 | `payments/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 40 | `production/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 41 | `sales/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 42 | `suppliers/migrations/__init__.py` | Di luar MVT (penanda paket migration) | Menandai direktori migration sebagai paket Python. | Memungkinkan Django menemukan migration aplikasi. |
| 43 | `accounts/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal accounts. | Django menerapkan operasi migration untuk membuat tabel awal. |
| 44 | `catalog/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal katalog. | Django menerapkan operasi migration untuk membuat tabel katalog. |
| 45 | `customers/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal customers. | Django menerapkan operasi migration untuk membuat tabel awal. |
| 46 | `customers/migrations/0002_measurement.py` | Di luar MVT (migration database) | Menambahkan skema measurement. | Django menerapkan perubahan skema secara berurutan. |
| 47 | `customers/migrations/0003_measurement_order_measurement_updated_by_and_more.py` | Di luar MVT (migration database) | Perubahan lanjutan measurement dan relasinya. | Django menerapkan perubahan skema yang tercatat pada migration. |
| 48 | `designs/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal designs. | Django membuat tabel design sesuai definisi migration. |
| 49 | `inventory/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal inventory. | Django membuat tabel material dan stock movement. |
| 50 | `notifications/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal notifications. | Django membuat tabel notifikasi. |
| 51 | `orders/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal orders. | Django membuat tabel order dan riwayat status. |
| 52 | `payments/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal payments. | Django membuat tabel pembayaran awal. |
| 53 | `payments/migrations/0002_payment_due_date_payment_payment_type_and_more.py` | Di luar MVT (migration database) | Perubahan field pembayaran. | Django menerapkan perubahan skema pembayaran. |
| 54 | `payments/migrations/0003_orderpayment.py` | Di luar MVT (migration database) | Menambahkan skema pembayaran custom order. | Django membuat tabel OrderPayment dan relasinya. |
| 55 | `production/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal production. | Django membuat tabel proses produksi. |
| 56 | `sales/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal sales. | Django membuat tabel transaksi dan item. |
| 57 | `suppliers/migrations/0001_initial.py` | Di luar MVT (migration database) | Skema awal suppliers. | Django membuat tabel supplier. |
| 58 | `accounts/__init__.py` | Di luar MVT (penanda paket) | Menandai accounts sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 59 | `analytics/__init__.py` | Di luar MVT (penanda paket) | Menandai analytics sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 60 | `catalog/__init__.py` | Di luar MVT (penanda paket) | Menandai catalog sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 61 | `core/__init__.py` | Di luar MVT (penanda paket) | Menandai core sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 62 | `customers/__init__.py` | Di luar MVT (penanda paket) | Menandai customers sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 63 | `designs/__init__.py` | Di luar MVT (penanda paket) | Menandai designs sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 64 | `documents/__init__.py` | Di luar MVT (penanda paket) | Menandai documents sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 65 | `inventory/__init__.py` | Di luar MVT (penanda paket) | Menandai inventory sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 66 | `notifications/__init__.py` | Di luar MVT (penanda paket) | Menandai notifications sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 67 | `orders/__init__.py` | Di luar MVT (penanda paket) | Menandai orders sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 68 | `payments/__init__.py` | Di luar MVT (penanda paket) | Menandai payments sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 69 | `production/__init__.py` | Di luar MVT (penanda paket) | Menandai production sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 70 | `sales/__init__.py` | Di luar MVT (penanda paket) | Menandai sales sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 71 | `suppliers/__init__.py` | Di luar MVT (penanda paket) | Menandai suppliers sebagai paket Python. | Memungkinkan Python mengimpor modul aplikasi. |
| 72 | `config/__init__.py` | Di luar MVT (penanda paket) | Menandai config sebagai paket Python. | Memungkinkan Python mengimpor konfigurasi proyek. |
| 73 | `catalog/templatetags/__init__.py` | Di luar MVT (penanda paket) | Menandai templatetags sebagai paket Django. | Memungkinkan Django menemukan tag template kustom. |
| 74 | `accounts/tests.py` | Di luar MVT (pengujian) | Menguji autentikasi dan pembatasan role. | Django TestCase menjalankan request uji dan memeriksa hasilnya. |
| 75 | `analytics/tests.py` | Di luar MVT (pengujian) | Menguji halaman dan akses analytics. | Django TestCase memverifikasi response dan izin. |
| 76 | `catalog/tests.py` | Di luar MVT (pengujian) | Menguji fungsi katalog. | Django TestCase memeriksa behavior endpoint katalog. |
| 77 | `core/tests.py` | Di luar MVT (pengujian) | Menguji fungsi umum core. | Django TestCase memverifikasi hasil request dan akses. |
| 78 | `customers/tests.py` | Di luar MVT (pengujian) | Menguji customer dan measurement. | Django TestCase menguji operasi dan response customer. |
| 79 | `designs/tests.py` | Di luar MVT (pengujian) | Menguji design, akses, dan status. | Django TestCase memeriksa alur design beserta batas aksesnya. |
| 80 | `documents/tests.py` | Di luar MVT (pengujian) | Menguji dokumen dan pencarian global. | Django TestCase memeriksa response serta validasi path. |
| 81 | `inventory/tests.py` | Di luar MVT (pengujian) | Menguji material dan stock movement. | Django TestCase memeriksa perubahan data inventory. |
| 82 | `notifications/tests.py` | Di luar MVT (pengujian) | Menguji notifikasi dan status baca. | Django TestCase memverifikasi model dan endpoint notifikasi. |
| 83 | `orders/tests.py` | Di luar MVT (pengujian) | Menguji pembuatan dan alur order. | Django TestCase memeriksa status, kepemilikan, dan akses. |
| 84 | `payments/tests.py` | Di luar MVT (pengujian) | Menguji pembayaran POS dan order. | Django TestCase memeriksa konfirmasi, void, dan dampaknya. |
| 85 | `production/tests.py` | Di luar MVT (pengujian) | Menguji progres produksi, material, fitting, dan QC. | Django TestCase memeriksa aturan validasi dan stok. |
| 86 | `sales/tests.py` | Di luar MVT (pengujian) | Menguji POS, cart, transaksi, dan invoice. | Django TestCase menjalankan alur transaksi dan memeriksa hasilnya. |
| 87 | `suppliers/tests.py` | Di luar MVT (pengujian) | Menguji pengelolaan supplier. | Django TestCase memeriksa operasi dan response supplier. |
| 88 | `manage.py` | Di luar MVT (entry point) | Menjalankan perintah administrasi Django. | Meneruskan argumen CLI ke command runner Django. |
| 89 | `config/settings.py` | Di luar MVT (konfigurasi proyek) | Mengatur aplikasi, database, middleware, template, dan static files. | Django membaca konfigurasi ini saat startup. |
| 90 | `config/asgi.py` | Di luar MVT (server) | Entry point deployment ASGI. | Membuat application callable untuk server ASGI. |
| 91 | `config/wsgi.py` | Di luar MVT (server) | Entry point deployment WSGI. | Membuat application callable untuk server WSGI. |
| 92 | `_write_production_models.py` | Di luar MVT (skrip bantu) | Skrip bantu penulisan model production. | Skrip dijalankan manual; bukan bagian request aplikasi. |
| 93 | `_write_production_views.py` | Di luar MVT (skrip bantu) | Skrip bantu penulisan view production. | Skrip dijalankan manual; bukan bagian request aplikasi. |
| 94 | `run_final.py` | Di luar MVT (smoke test) | Skrip pemeriksaan alur aplikasi. | Menjalankan pemeriksaan manual dari luar request Django. |
| 95 | `run_member_smoke.py` | Di luar MVT (smoke test) | Skrip smoke test skenario member. | Menjalankan skenario pemeriksaan manual. |
| 96 | `requirements.txt` | Di luar MVT (dependensi) | Daftar package Python proyek. | Package manager menginstal dependensi yang dicantumkan. |
| 97 | `.gitignore` | Di luar MVT (konfigurasi Git) | Mengabaikan file lokal/generated dari Git. | Git tidak memasukkan path yang cocok ke perubahan yang dilacak. |
| 98 | `README.md` | Di luar MVT (dokumentasi) | Panduan setup, fitur, dan pemetaan file MVT. | Dibaca sebagai dokumentasi; tidak dieksekusi aplikasi. |
| 99 | `ERD.md` | Di luar MVT (dokumentasi) | Dokumentasi entity-relationship. | Menjelaskan entitas dan relasi secara tertulis. |
| 100 | `audit.md` | Di luar MVT (dokumentasi) | Catatan audit/debug dan perbaikan. | Menjadi referensi dokumentasi pengembangan. |
| 101 | `progress.md` | Di luar MVT (dokumentasi) | Ringkasan status pengerjaan. | Menjadi catatan progres proyek. |
| 102 | `relasi.md` | Di luar MVT (dokumentasi) | Ringkasan relasi/cardinality. | Menjelaskan hubungan antar entitas secara tertulis. |
| 103 | `database_erd.mmd` | Di luar MVT (diagram) | Diagram ERD Mermaid. | Dirender sebagai diagram oleh viewer Mermaid. |
| 104 | `sistemflow.mmd` | Di luar MVT (diagram) | Diagram alur sistem. | Mermaid merender alur proses sistem. |
| 105 | `sistemsimple.mmd` | Di luar MVT (diagram) | Diagram ringkas alur sistem. | Mermaid merender ringkasan alur proses. |
| 106 | `db.sqlite3` | Di luar MVT (database runtime) | Database SQLite development saat ini. | Django membaca/menulis data melalui backend SQLite; file ini bukan kode MVT. |
| 107 | `db_backup_20261119_035957.sqlite3` | Di luar MVT (backup database) | Salinan database sebelum reset demo. | Dapat dipakai untuk pemulihan data, bukan dijalankan sebagai kode aplikasi. |
| 108 | `static/css/veloura.css` | Di luar MVT (aset frontend) | Styling khusus Veloura. | Browser memuat CSS yang dirujuk template. |
| 109 | `static/js/veloura.js` | Di luar MVT (aset frontend) | Interaksi frontend. | Browser menjalankan JavaScript yang dirujuk template. |
| 110 | `static/vendor/bootstrap/css/bootstrap.min.css` | Di luar MVT (library frontend) | CSS Bootstrap vendor. | Browser menerapkan style Bootstrap. |
| 111 | `static/vendor/bootstrap/js/bootstrap.bundle.min.js` | Di luar MVT (library frontend) | JavaScript Bootstrap vendor. | Browser menjalankan komponen interaktif Bootstrap. |
| 112 | `static/vendor/html5-qrcode/html5-qrcode.min.js` | Di luar MVT (library frontend) | Library pemindaian QR/barcode. | Browser menjalankan library untuk membaca kode dari kamera. |
| 113 | `static/vendor/lucide/lucide.min.js` | Di luar MVT (library frontend) | Library ikon Lucide. | Browser menampilkan ikon yang dipanggil dari template. |

## Database State (Demo Reset — 19 Nov 2026)
The database was **wiped for demo presentation**: all business data (customers, products, transactions, orders, designs, production, payments, stock ledger, sessions) was deleted. **Only users and roles remain:**

| Username | Role | Password |
|---|---|---|
| `admin` | ADMIN | `admin123` |
| `cashier` | CASHIER | `cashier123` |
| `designer` | DESIGNER | `designer123` |

A pre-wipe backup exists as `db_backup_20261119_035957.sqlite3` (untracked). Restore it by copying over `db.sqlite3` if the old data is needed.

## Database Migration to MariaDB/MySQL
Set environment variables and the engine will switch from SQLite:
```powershell
$env:DB_ENGINE='django.db.backends.mysql'
$env:DB_NAME='veloura'
$env:DB_USER='veloura'
$env:DB_PASSWORD='yourpassword'
$env:DB_HOST='localhost'
$env:DB_PORT='3306'
python manage.py migrate
```
(Install `mysqlclient` Python package for MySQL/MariaDB support.)

## Notes
- The shipped database contains only the three demo users/roles (see "Database State" above); all business records are created at runtime.
- Monetary values use Django `DecimalField` (never floats).
- Historical transactions are preserved when products/customers are archived.
- Automated test suite: **160 tests** (`python manage.py test`) covering authentication, POS, payments, and the full custom-order/designer workflow. Manual smoke scripts (`run_member_smoke.py`, `run_final.py`) are still available for end-to-end checks against the development database.

```python -m venv .venv
django-admin startproject config .
python manage,py startapp account
python manage.py makemigrations
python manage.py migrate
python manage.py runserver 8000