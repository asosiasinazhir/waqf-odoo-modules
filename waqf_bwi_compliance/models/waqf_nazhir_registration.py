# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


SKKNI_SCHEMES = [
    ("SS.001", "SS.001 - Tata Kelola & Perencanaan Wakaf"),
    ("SS.002", "SS.002 - Penerimaan & Pencatatan Harta Benda Wakaf"),
    ("SS.003", "SS.003 - Pengelolaan & Pengembangan Aset Wakaf"),
    ("SS.004", "SS.004 - Pengelolaan Wakaf Uang & LKS-PWU"),
    ("SS.005", "SS.005 - Penyaluran Manfaat kepada Mauquf 'Alaih"),
    ("SS.006", "SS.006 - Akuntansi Syariah Wakaf (PSAK 412/112)"),
    ("SS.007", "SS.007 - Pengamanan Legalitas & Sertifikasi BPN"),
    ("SS.008", "SS.008 - Manajemen Risiko & Investasi Wakaf"),
    ("SS.009", "SS.009 - Audit Kepatuhan Syariah Internal Nazhir"),
    ("SS.010", "SS.010 - Pelaporan Publik, BWI & Pengukuran Dampak"),
    ("SS.011", "SS.011 - Transformasi Digital & Sistem Informasi Wakaf"),
    ("SS.012", "SS.012 - Advokasi & Penyelesaian Sengketa Wakaf"),
    ("SS.013", "SS.013 - Tata Kelola Ekosistem & Kemitraan Nazhir"),
]


class WaqfNazhirRegistration(models.Model):
    _name = "waqf.nazhir.registration"
    _description = "Registrasi SK Nazhir BWI"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "expiry_date desc, id desc"

    name = fields.Char(
        string="Nama Lembaga / Nazhir Terdaftar",
        required=True,
        tracking=True,
    )
    sk_bwi_number = fields.Char(
        string="Nomor SK / Tanda Bukti Pendaftaran BWI",
        required=True,
        tracking=True,
    )
    nazhir_type = fields.Selection(
        selection=[
            ("individual", "Nazhir Perorangan"),
            ("organization", "Nazhir Organisasi"),
            ("legal_entity", "Nazhir Badan Hukum (Yayasan/Perkumpulan/Koperasi)"),
        ],
        string="Bentuk Nazhir (UU 41/2004 Ps. 9)",
        required=True,
        default="legal_entity",
        tracking=True,
    )
    waqf_scope = fields.Selection(
        selection=[
            ("immovable", "Harta Benda Tidak Bergerak"),
            ("cash", "Wakaf Uang"),
            ("both", "Wakaf Uang & Harta Benda Tidak Bergerak"),
        ],
        string="Ruang Lingkup Amanah",
        required=True,
        default="both",
        tracking=True,
    )
    issue_date = fields.Date(
        string="Tanggal Terbit SK BWI",
        required=True,
        tracking=True,
    )
    expiry_date = fields.Date(
        string="Tanggal Masa Berlaku Berakhir",
        required=True,
        tracking=True,
    )
    days_to_expiry = fields.Integer(
        string="Sisa Masa Berlaku (Hari)",
        compute="_compute_status",
    )
    status = fields.Selection(
        selection=[
            ("active", "Aktif / Sah"),
            ("expiring_soon", "Segera Perpanjang (≤ 90 Hari)"),
            ("expired", "Kadaluarsa (Wajib Pembaruan BWI)"),
        ],
        string="Status Registrasi BWI",
        compute="_compute_status",
    )
    bwi_province = fields.Char(string="Perwakilan BWI Wilayah / Pusat")
    notary_deed_number = fields.Char(string="Nomor Akta Notaris Pendirian")
    kemenkumham_sk = fields.Char(string="Nomor SK Kemenkumham")
    dps_advisor_name = fields.Char(string="Ketua Dewan Pengawas Syariah (DPS)")
    competency_ids = fields.One2many(
        comodel_name="waqf.nazhir.competency",
        inverse_name="registration_id",
        string="SDM Nazhir Bersertifikat (CWC / BNSP)",
    )
    certified_staff_count = fields.Integer(
        string="Jumlah Nazhir Kompeten",
        compute="_compute_certified_staff_count",
        store=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Entitas Nazhir",
        required=True,
        default=lambda self: self.env.company,
    )
    active = fields.Boolean(string="Aktif", default=True)

    @api.depends("expiry_date")
    def _compute_status(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if not rec.expiry_date:
                rec.days_to_expiry = 0
                rec.status = "active"
                continue
            delta = (rec.expiry_date - today).days
            rec.days_to_expiry = delta
            if delta < 0:
                rec.status = "expired"
            elif delta <= 90:
                rec.status = "expiring_soon"
            else:
                rec.status = "active"

    @api.depends("competency_ids", "competency_ids.state")
    def _compute_certified_staff_count(self):
        for rec in self:
            rec.certified_staff_count = len(
                rec.competency_ids.filtered(lambda c: c.state in ("active", "expiring_soon"))
            )

    @api.constrains("issue_date", "expiry_date")
    def _check_dates(self):
        for rec in self:
            if rec.issue_date and rec.expiry_date and rec.expiry_date <= rec.issue_date:
                raise ValidationError(_("Tanggal berakhir SK BWI harus lebih besar dari tanggal terbit."))

    @api.model
    def _cron_check_nazhir_sk_expiry(self):
        """Membuat pengingat perpanjangan SK Nazhir BWI dan sertifikasi BNSP/CWC <= 90 hari."""
        for rec in self.search([("active", "=", True)]):
            if rec.status in ("expiring_soon", "expired"):
                rec.activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=_("Pembaruan SK Nazhir BWI: %s") % rec.sk_bwi_number,
                    note=_("SK Nazhir BWI %s (%s) berstatus '%s' (berakhir: %s). Segera ajukan perpanjangan ke BWI.")
                    % (rec.sk_bwi_number, rec.name, rec.status, rec.expiry_date),
                    date_deadline=rec.expiry_date,
                )


class WaqfNazhirCompetency(models.Model):
    _name = "waqf.nazhir.competency"
    _description = "Sertifikasi Kompetensi Nazhir (SKKNI LSP BWI / BNSP / CWC)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "expiry_date desc, name asc"

    registration_id = fields.Many2one(
        comodel_name="waqf.nazhir.registration",
        string="Lembaga Nazhir (SK BWI)",
        required=True,
        ondelete="cascade",
    )
    name = fields.Char(
        string="Nama Nazhir / Pengelola",
        required=True,
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Kontak SDM Terkait",
    )
    cwc_number = fields.Char(
        string="Nomor Gelar CWC™ (ANI)",
        tracking=True,
        help="Certified Waqf Competent (CWC) terdaftar pada direktori Asosiasi Nazhir Indonesia.",
    )
    bnsp_certificate_number = fields.Char(
        string="Nomor Sertifikat BNSP / LSP BWI",
        required=True,
        tracking=True,
    )
    skkni_scheme = fields.Selection(
        selection=SKKNI_SCHEMES,
        string="Skema Kompetensi SKKNI 47/2021",
        required=True,
        default="SS.001",
        tracking=True,
    )
    issue_date = fields.Date(
        string="Tanggal Terbit Sertifikat",
        required=True,
        default=fields.Date.context_today,
    )
    expiry_date = fields.Date(
        string="Masa Berlaku Sertifikat",
        required=True,
    )
    state = fields.Selection(
        selection=[
            ("active", "Kompeten Aktif"),
            ("expiring_soon", "Segera Resertifikasi (≤ 90 Hari)"),
            ("expired", "Kadaluarsa"),
        ],
        string="Status Kompetensi",
        compute="_compute_state",
        store=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        related="registration_id.company_id",
        string="Entitas Nazhir",
        store=True,
        readonly=True,
    )

    @api.depends("expiry_date")
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if not rec.expiry_date:
                rec.state = "active"
                continue
            delta = (rec.expiry_date - today).days
            if delta < 0:
                rec.state = "expired"
            elif delta <= 90:
                rec.state = "expiring_soon"
            else:
                rec.state = "active"

    @api.constrains("issue_date", "expiry_date")
    def _check_dates(self):
        for rec in self:
            if rec.issue_date and rec.expiry_date and rec.expiry_date <= rec.issue_date:
                raise ValidationError(_("Masa berlaku sertifikat BNSP harus lebih besar dari tanggal terbit."))
