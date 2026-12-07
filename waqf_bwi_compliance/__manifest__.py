# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

{
    "name": "Kepatuhan BWI, Kompetensi SKKNI & Portal Verifikasi Wakif",
    "summary": "Registrasi SK Nazhir BWI, Kompetensi CWC/BNSP SS.001-SS.013, Laporan Berkala BWI, Verifikasi QR Sertifikat Wakaf & Portal Wakif",
    "version": "20.0.1.0.0",
    "category": "Accounting/Localizations",
    "author": "Amal Produktif, Forum Wakaf Produktif (FWP), Asosiasi Nazhir Indonesia (ANI), Odoo Community Association (OCA)",
    "website": "https://amalproduktif.or.id, https://fwp.or.id, https://ani.or.id",
    "license": "LGPL-3",
    "application": True,
    "installable": True,
    "auto_install": False,
    "depends": [
        "base",
        "mail",
        "portal",
        "account",
        "waqf_core",
        "l10n_id_waqf_psak112",
        "waqf_distribution",
        "waqf_asset_management",
        "waqf_investment",
    ],
    "data": [
        "security/waqf_bwi_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/ir_cron_data.xml",
        "views/waqf_nazhir_registration_views.xml",
        "views/waqf_bwi_report_views.xml",
        "views/waqf_pledge_views.xml",
        "views/waqf_portal_templates.xml",
        "views/waqf_bwi_menus.xml",
        "report/waqf_bwi_report.xml",
        "report/waqf_bwi_report_template.xml",
        "report/waqf_certificate_qr_inherit.xml",
    ],
    "images": [
        "static/description/icon.png",
    ],
}
