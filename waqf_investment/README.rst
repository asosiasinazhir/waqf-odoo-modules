==================================================================
Investasi & Pengelolaan Wakaf Uang (LKS-PWU, CWLS & Sukuk)
==================================================================

Modul ini mengimplementasikan pengelolaan Wakaf Uang end-to-end sesuai UU No. 41 Tahun 2004, Peraturan BWI, standar PSAK 412 (112), serta solusi 4 friksi operasional wakaf uang nasional Asosiasi Nazhir Indonesia (ANI).

Fitur Utama
===========
* Master LKS-PWU (Lembaga Keuangan Syariah Penerima Wakaf Uang) dengan pemisahan akun akad wakaf abadi vs kas operasional.
* Penerimaan Wakaf Uang & Rekonsiliasi (Unidentified Deposit -> Identified -> Verified -> Posted) dengan proteksi talangan MDR Fee agar pokok wakaf tetap 100% utuh, serta Sub-ledger SHA-256 Hash Batching.
* Cetak Sertifikat Wakaf Uang (SWU) & Bukti Rekonsiliasi MDR (QWeb PDF).
* Portofolio Investasi Produktif (CWLS, Sukuk Negara, Sukuk Korporasi, Deposito Syariah, Reksadana/Saham Syariah) lengkap dengan jurnal penempatan, pencairan pokok, dan pengakuan imbal hasil (`420100`).
* Manajemen Jatuh Tempo Wakaf Berjangka / Temporer (pengembalian pokok kepada Wakif/ahli waris atau konversi/rollover menjadi Wakaf Abadi) beserta pengingat cron otomatis.
