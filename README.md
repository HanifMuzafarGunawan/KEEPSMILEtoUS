# pico-vault

BadUSB keyboard untuk Raspberry Pi Pico (RP2040). Satu fitur saja:
**enkripsi/dekripsi satu folder dengan AES-256**, di mana kunci disimpan di
drive Pico (Pico = kunci fisik).

> **Lab use only.** Gunakan hanya di komputer milik Anda sendiri atau yang Anda
> punya izin tertulis untuk diuji.

## Peta jumper

| Kondisi saat boot | Aksi | Payload |
|---|---|---|
| Tanpa jumper | **LOCK** (enkripsi folder target) | `payload.dd` |
| GP4 → GND | **UNLOCK** (dekripsi folder target) | `vault_unlock.dd` |
| GP0 → GND | Programming mode, auto-run dilewati | — |
| GP15 → GND | Drive USB disembunyikan (vault tidak bisa jalan) | — |

Tombol GP22 (onboard/USER) menjalankan ulang payload yang sedang terpilih.

> **Tanpa jumper = auto-run LOCK.** Pastikan GP0 benar-benar tidak terhubung
> ke GND. Kalau GP0 tertahan LOW, semua auto-run dilewati (mode programming),
> meskipun tidak ada jumper lain.

## File yang harus ada

### Di root drive Pico

| File | Ekstensi | Wajib? | Fungsi |
|---|---|---|---|
| `boot.py` | `.py` | ya | atur drive USB terlihat / GP15 |
| `code.py` | `.py` | ya | entry point, LED, auto-run payload |
| `duckyinpython.py` | `.py` | ya | interpreter DuckyScript |
| `pins.py` | `.py` | ya | pin tombol & jumper GP4/GP0 |
| `payload.dd` | `.dd` | ya | payload LOCK |
| `vault_unlock.dd` | `.dd` | ya | payload UNLOCK |
| `vault.ps1` | `.ps1` | ya | helper enkripsi di Windows |
| `vault.key` atau `.enkripini` | — (tanpa ekstensi / `.key`) | ya | kunci AES-256 (32 byte base64) |
| `lib/` | `.mpy` | ya | `adafruit_hid`, `adafruit_debouncer`, `adafruit_ticks`, `asyncio` |
| `popup.jpg` / `.png` / `.jpeg` / `.bmp` | gambar | opsional | gambar popup saat LOCK |
| `vault_log.txt` | `.txt` | otomatis | log LOCK/UNLOCK |
| `set_vault_path.py` | `.py` | opsional | ubah `$TARGET`/`$MARKER` di kedua payload |

**Penting:** kunci yang sekarang dipakai adalah `vault.key`. Isinya 32 byte
acak dalam base64. Jangan hilang/tertimpa — tanpa file ini folder `.enc`
tidak bisa dibuka.

### Di folder target (laptop Windows)

| File | Ekstensi | Fungsi |
|---|---|---|
| `.pico-vault` | tanpa ekstensi (marker kosong) | penanda folder boleh dienkripsi (nama bisa diganti via `$MARKER`) |
| `namafile.enc` | `.enc` | hasil enkripsi (header `PGV1` + IV + SHA-256 + ciphertext) |

Folder target harus bernama `PicoVault` (marker dibuat otomatis), atau folder
apa pun yang berisi file kosong `.pico-vault`.

## Mengatur folder target dan marker

`$TARGET` dan `$MARKER` harus sama di `payload.dd` dan `vault_unlock.dd`. Cara termudah,
jalankan dari laptop (boleh saat drive Pico ter-mount):

```bash
cd /run/media/hmg/CIRCUITPY   # sesuaikan dengan path mount drive Pico Anda
python3 set_vault_path.py "%USERPROFILE%\PicoVault"
```

Nilai saat ini: `%USERPROFILE%\Pictures\Screenshots` (sesuai `payload.dd` / `vault_unlock.dd`).

Aturan path: absolut Windows (`C:\...`, `\\server\share\...`) atau path
environment (`%USERPROFILE%\...`, `%PUBLIC%\...`); tidak boleh ada `'`, `"`,
atau `$`. Folder `PicoVault` dibuat otomatis saat LOCK pertama.

### Kenapa payload dijalankan dua langkah?

Dialog **Run** (Win+R) Windows hanya menerima sekitar **259 karakter**, sedangkan
perintah vault lengkap lebih panjang. Karena itu payload:

1. membuka Run lalu menjalankan PowerShell interaktif (baris pendek),
2. menunggu PowerShell siap, baru mengetik perintah vault ke jendelanya.

Jendela PowerShell sengaja **tidak diminimize** supaya pesan error (mis. marker
belum ada atau folder tidak ditemukan) bisa dibaca. Payload juga menunggu
`DELAY 3000` sebelum mengetik agar Windows selesai mengenali Pico dan tidak
mengirim ketikan ke jendela lain (mis. VS Code).

### Mengubah nama marker sendiri

Marker adalah file kosong di dalam folder target yang menandakan "folder ini
boleh dienkripsi". Namanya diatur oleh satu baris di `payload.dd` dan
`vault_unlock.dd`:

```duckyscript
VAR $MARKER = .pico-vault
```

Ganti `.pico-vault` dengan nama favorit Anda (huruf, angka, titik, `-`, `_`;
tanpa `\ / : * ? " < > |`), lalu buat file kosong dengan nama yang sama di
folder target. Contoh lewat helper:

```bash
python3 set_vault_path.py --marker .vault-rahasia
```

Kalau nama foldernya `PicoVault`, marker dibuat otomatis saat LOCK pertama.
Kalau nama folder lain, marker harus sudah ada sebelum LOCK.

> `vault.ps1` menerima nama marker lewat parameter `-Marker`; payload LOCK
> dan UNLOCK mengirim nilai `$MARKER` secara otomatis.

## Uji yang disarankan

1. Di Windows, siapkan folder target (mis. `C:\Users\Public\PicoVault`) berisi
   2–3 file kecil **bukan file penting**.
2. Pastikan `$TARGET` dan `$MARKER` di `payload.dd` dan `vault_unlock.dd` sama.
3. Colok Pico **tanpa jumper** → file jadi `namafile.enc`, file asli hilang,
   popup terkunci muncul.
4. Cabut, lalu colok lagi dengan **GP4 → GND** → file asli kembali, popup
   menutup.
5. Setelah yakin, baru pakai folder data sungguhan.

Windows harus bisa melihat drive Pico dengan label **DUCKY** atau
**CIRCUITPY** (payload mencari salah satu label itu).

## Batas pengaman `vault.ps1`

- Menolak drive root, `C:\Windows`, `Program Files`, `ProgramData`, dan folder
  profil user.
- Menolak folder tanpa marker `.pico-vault`, kecuali namanya `PicoVault`.
- Menolak junction/symlink di dalam folder.
- Maksimal **5000 file** dan **2 GB** per folder.
- Setiap file diverifikasi (didekripsi ulang + SHA-256 cocok) sebelum file
  asli dihapus.
- Popup WPF tidak bisa ditutup selama masih ada file `.enc`; setelah UNLOCK
  popup menutup sendiri.

## Layout keyboard

Default **US** (`adafruit_hid.keyboard_layout_us`). Kalau laptop target
memakai layout lain, karakter seperti `@ " # | \` bisa tertukar. Payload vault
hanya butuh huruf, angka, dan `\ / : . % _ -`, jadi layout US aman untuk
mayoritas kasus.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `Pico drive not found` | Label drive bukan `DUCKY`/`CIRCUITPY`, atau drive disembunyikan (GP15) |
| Teks payload masuk ke VS Code/jendela lain | Host belum siap; naikkan `DELAY 3000` di payload atau cabut-colok ulang setelah Windows siap |
| Perintah vault terpotong | Jangan gabungkan PowerShell dan perintah vault dalam satu baris Run; payload sudah memakai dua langkah |
| `.enkripini not found` | Pakai Pico yang sama dengan saat LOCK; jangan hapus `vault.key` |
| `not marked as a vault` | Rename folder jadi `PicoVault`, atau buat file kosong bernama `$MARKER` (saat ini `.KEEPSMILE`) di dalamnya |
| `Target folder not found` | Perbaiki `$TARGET` di kedua payload |
| `not marked as a vault` (saat UNLOCK) | Samakan `$MARKER` di `payload.dd` dan `vault_unlock.dd` |
| Popup tidak muncul | WPF tidak tersedia; folder tetap terkunci, jalankan UNLOCK |
| Windows minta scan drive | Selalu **Safely Eject** Pico sebelum dicabut |

## Catatan

Fitur filegrab, uji HID, pembuka folder, dan web UI WiFi sudah dihapus untuk
menghemat storage. Simpan salinan cadangan proyek ini di komputer Anda sebelum
melakukan perubahan besar.
