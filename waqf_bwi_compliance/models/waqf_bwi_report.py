# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WaqfBwiReport(models.Model):
    _name = "waqf.bwi.report"
    _description = "Laporan Berkala Nazhir ke Badan Wakaf Indonesia (BWI)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_to desc, id desc"

    name = fields.Char(
        string="Nomor Laporan BWI",
        required=True,
        copy=False,
        readonly=True,
        default="/",
        tracking=True,
    )
    period_type = fields.Selection(
        selection=[
            ("semester_1", "Semester I (Januari – Juni)"),
            ("semester_2", "Semester II (Juli – Desember)"),
            ("annual", "Laporan Tahunan"),
        ],
        string="Periode Pelaporan BWI",
        required=True,
        default="semester_1",
        tracking=True,
    )
    fiscal_year = fields.Integer(
        string="Tahun Buku",
        required=True,
        default=lambda self: fields.Date.today().year,
    )
    date_from = fields.Date(
        string="Tanggal Awal Periode",
        required=True,
        default=lambda self: fields.Date.today().replace(month=1, day=1),
    )
    date_to = fields.Date(
        string="Tanggal Akhir Periode",
        required=True,
        default=lambda self: fields.Date.today().replace(month=6, day=30),
    )
    nazhir_registration_id = fields.Many2one(
        comodel_name="waqf.nazhir.registration",
        string="Registrasi SK Nazhir BWI",
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Entitas Nazhir",
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        related="company_id.currency_id",
        string="Mata Uang",
        readonly=True,
    )

    # Ringkasan Penerimaan AIW
    pledge_count = fields.Integer(string="Jumlah AIW/APAIW Terbit (Periode)", readonly=True)
    new_pledge_value = fields.Monetary(string="Nilai Ikrar Wakaf Baru", currency_field="currency_id", readonly=True)
    wakif_count = fields.Integer(string="Jumlah Wakif Unik", readonly=True)

    # Ringkasan PSAK 412
    total_assets = fields.Monetary(string="Total Aset Wakaf (Neraca)", currency_field="currency_id", readonly=True)
    net_asset_permanent = fields.Monetary(string="Aset Neto Terikat Permanen", currency_field="currency_id", readonly=True)
    net_asset_temporary = fields.Monetary(string="Aset Neto Terikat Temporer", currency_field="currency_id", readonly=True)
    net_asset_unrestricted = fields.Monetary(string="Aset Neto Tidak Terikat (Surplus)", currency_field="currency_id", readonly=True)
    total_yield_revenue = fields.Monetary(string="Total Hasil Pengelolaan Periode", currency_field="currency_id", readonly=True)
    total_management_expense = fields.Monetary(string="Beban Pengelolaan Langsung", currency_field="currency_id", readonly=True)
    total_nazhir_share = fields.Monetary(string="Realisasi Hak Imbalan Nazhir", currency_field="currency_id", readonly=True)
    nazhir_share_ratio = fields.Float(string="Rasio Hak Nazhir (%)", readonly=True)
    is_nazhir_cap_compliant = fields.Boolean(string="Patuh Batas Maks 10% UU 41/2004", readonly=True)

    # Ringkasan Investasi & Wakaf Uang
    active_investment_count = fields.Integer(string="Portofolio Investasi Aktif", readonly=True)
    total_invested_principal = fields.Monetary(string="Total Pokok Ditempatkan", currency_field="currency_id", readonly=True)
    total_investment_yield = fields.Monetary(string="Realisasi Imbal Hasil Investasi", currency_field="currency_id", readonly=True)
    mdr_subsidized_total = fields.Monetary(string="Total Talangan Subsidi MDR (100% Utuh)", currency_field="currency_id", readonly=True)

    # Ringkasan Penyaluran Mauquf 'Alaih
    distribution_count = fields.Integer(string="Jumlah Transaksi Penyaluran", readonly=True)
    beneficiary_count = fields.Integer(string="Jumlah Mauquf 'Alaih Terlayani", readonly=True)
    total_distributed_amount = fields.Monetary(string="Total Manfaat Disalurkan", currency_field="currency_id", readonly=True)

    # Ringkasan Aset Fisik & BPN
    physical_asset_count = fields.Integer(string="Total Aset Fisik Terdaftar", readonly=True)
    certified_bpn_count = fields.Integer(string="Aset Bersertifikat BPN", readonly=True)
    disputed_asset_count = fields.Integer(string="Aset dalam Sengketa", readonly=True)
    total_appraised_value = fields.Monetary(string="Total Nilai Appraisal Aset Fisik", currency_field="currency_id", readonly=True)

    state = fields.Selection(
        selection=[
            ("draft", "Draf"),
            ("compiled", "Data Terkompilasi"),
            ("approved", "Disetujui Pimpinan Nazhir"),
            ("submitted", "Dilaporkan ke BWI"),
        ],
        string="Status Laporan",
        default="draft",
        required=True,
        tracking=True,
    )
    submission_date = fields.Date(string="Tanggal Pelaporan ke BWI")
    bwi_receipt_number = fields.Char(string="Nomor Tanda Terima e-Pelaporan BWI")
    notes = fields.Text(string="Catatan Evaluasi & Rencana Tindak Lanjut")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.bwi.report") or "/"
        return super().create(vals_list)

    @api.onchange("period_type", "fiscal_year")
    def _onchange_period_dates(self):
        year = self.fiscal_year or fields.Date.today().year
        if self.period_type == "semester_1":
            self.date_from = fields.Date.from_string(f"{year}-01-01")
            self.date_to = fields.Date.from_string(f"{year}-06-30")
        elif self.period_type == "semester_2":
            self.date_from = fields.Date.from_string(f"{year}-07-01")
            self.date_to = fields.Date.from_string(f"{year}-12-31")
        else:
            self.date_from = fields.Date.from_string(f"{year}-01-01")
            self.date_to = fields.Date.from_string(f"{year}-12-31")

    @api.constrains("date_from", "date_to")
    def _check_date_range(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_from > rec.date_to:
                raise ValidationError(_("Tanggal Awal Periode tidak boleh melebihi Tanggal Akhir Periode."))

    def action_compile_report(self):
        """Mengompilasi data akuntabilitas lintas modul untuk pelaporan resmi ke BWI."""
        Wizard = self.env["waqf.psak112.report.wizard"]
        for rec in self:
            if rec.state not in ("draft", "compiled"):
                raise UserError(_("Kompilasi ulang hanya dapat dilakukan pada status Draf atau Data Terkompilasi."))

            # 1. Core AIW Pledges
            pledges = self.env["waqf.pledge"].search([
                ("company_id", "=", rec.company_id.id),
                ("state", "=", "issued"),
                ("date_pledge", ">=", rec.date_from),
                ("date_pledge", "<=", rec.date_to),
            ])

            # 2. PSAK 412 Financial Statements
            wiz = Wizard.create({
                "report_type": "financial_position",
                "date_from": rec.date_from,
                "date_to": rec.date_to,
                "company_id": rec.company_id.id,
            })
            pos = wiz.get_report_data()["position"]
            act_wiz = Wizard.create({
                "report_type": "activity",
                "date_from": rec.date_from,
                "date_to": rec.date_to,
                "company_id": rec.company_id.id,
            })
            act = act_wiz.get_report_data()["activity"]
            net_yield = max(act["hasil_kelola"] - act["beban_kelola"], 0.0)
            nazhir_ratio = (act["hak_nazhir"] / net_yield * 100.0) if net_yield > 0 else 0.0

            # 3. Investment & Cash Waqf
            investments = self.env["waqf.investment"].search([
                ("company_id", "=", rec.company_id.id),
                ("state", "in", ("active", "matured")),
            ])
            yields = self.env["waqf.investment.yield"].search([
                ("company_id", "=", rec.company_id.id),
                ("state", "=", "posted"),
                ("date", ">=", rec.date_from),
                ("date", "<=", rec.date_to),
            ])
            receipts = self.env["waqf.cash.receipt"].search([
                ("company_id", "=", rec.company_id.id),
                ("state", "=", "posted"),
                ("date", ">=", rec.date_from),
                ("date", "<=", rec.date_to),
            ])

            # 4. Distribution
            distributions = self.env["waqf.distribution"].search([
                ("company_id", "=", rec.company_id.id),
                ("state", "=", "disbursed"),
                ("date", ">=", rec.date_from),
                ("date", "<=", rec.date_to),
            ])

            # 5. Physical Assets
            assets = self.env["waqf.asset"].search([
                ("company_id", "=", rec.company_id.id),
                ("active", "=", True),
            ])

            rec.write({
                "pledge_count": len(pledges),
                "new_pledge_value": sum(pledges.mapped("total_asset_value")),
                "wakif_count": len(pledges.mapped("partner_id")),
                "total_assets": pos["total_aset"],
                "net_asset_permanent": pos["neto_permanen"],
                "net_asset_temporary": pos["neto_temporer"],
                "net_asset_unrestricted": pos["neto_tidak_terikat"],
                "total_yield_revenue": act["hasil_kelola"],
                "total_management_expense": act["beban_kelola"],
                "total_nazhir_share": act["hak_nazhir"],
                "nazhir_share_ratio": round(nazhir_ratio, 2),
                "is_nazhir_cap_compliant": nazhir_ratio <= 10.0,
                "active_investment_count": len(investments),
                "total_invested_principal": sum(investments.mapped("principal_amount")),
                "total_investment_yield": sum(yields.mapped("gross_amount")),
                "mdr_subsidized_total": sum(receipts.mapped("mdr_subsidy_amount")),
                "distribution_count": len(distributions),
                "beneficiary_count": len(distributions.mapped("beneficiary_id")),
                "total_distributed_amount": sum(distributions.mapped("amount")),
                "physical_asset_count": len(assets),
                "certified_bpn_count": len(assets.filtered(lambda a: a.legal_status == "shm_waqf")),
                "disputed_asset_count": len(assets.filtered(lambda a: a.legal_status == "dispute")),
                "total_appraised_value": sum(assets.mapped("current_appraised_value")),
                "state": "compiled",
            })
            rec.message_post(body=_("Kompilasi data laporan berkala BWI berhasil diperbarui."))

    def action_approve(self):
        for rec in self:
            if rec.state != "compiled":
                raise UserError(_("Harap kompilasi data terlebih dahulu sebelum disetujui."))
            rec.write({"state": "approved"})
            rec.message_post(body=_("Laporan berkala BWI telah disetujui Pimpinan Nazhir."))

    def action_mark_submitted(self):
        for rec in self:
            if rec.state != "approved":
                raise UserError(_("Laporan harus disetujui Pimpinan Nazhir sebelum dilaporkan ke BWI."))
            rec.write({
                "state": "submitted",
                "submission_date": rec.submission_date or fields.Date.today(),
            })
            rec.message_post(body=_("Laporan berkala resmi tercatat telah disampaikan ke BWI."))

    def action_draft(self):
        for rec in self:
            if rec.state == "submitted":
                raise UserError(_("Laporan yang telah diserahkan ke BWI tidak dapat dikembalikan ke Draf."))
            rec.write({"state": "draft"})

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref("waqf_bwi_compliance.action_report_waqf_bwi_document").report_action(self)
