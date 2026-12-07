# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WaqfInvestment(models.Model):
    _name = "waqf.investment"
    _description = "Portofolio Investasi Wakaf Produktif (CWLS / Sukuk / Syariah)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "placement_date desc, id desc"

    name = fields.Char(
        string="Nomor Portofolio",
        required=True,
        copy=False,
        readonly=True,
        default="/",
        tracking=True,
    )
    title = fields.Char(
        string="Nama Instrumen Investasi",
        required=True,
        tracking=True,
        help="Contoh: Cash Waqf Linked Sukuk Seri SWR005, Deposito Mudharabah BSI 12 Bulan.",
    )
    instrument_type = fields.Selection(
        selection=[
            ("cwls", "Cash Waqf Linked Sukuk (CWLS / SWR)"),
            ("sukuk_negara", "Sukuk Negara (SBSN)"),
            ("sukuk_korporasi", "Sukuk Korporasi Syariah"),
            ("deposito_syariah", "Deposito Syariah (Mudharabah)"),
            ("reksadana_syariah", "Reksadana Syariah"),
            ("saham_syariah", "Saham Syariah (DES / ISSI)"),
            ("productive_business", "Penyertaan Usaha Sektor Riil Produktif"),
        ],
        string="Jenis Instrumen Syariah",
        required=True,
        default="cwls",
        tracking=True,
    )
    lks_pwu_id = fields.Many2one(
        comodel_name="waqf.lks.pwu",
        string="LKS-PWU / Bank Kustodian",
        required=True,
        tracking=True,
    )
    issuer_name = fields.Char(
        string="Penerbit / Mitra Pengelola",
        help="Contoh: Kementerian Keuangan RI, Bank Syariah Indonesia, PT ...",
    )
    isin_series_code = fields.Char(
        string="Kode Seri / ISIN / Bilyet",
        tracking=True,
    )
    shariah_compliance_status = fields.Selection(
        selection=[
            ("dsn_mui", "Opini Syariah DSN-MUI"),
            ("des_ojk", "Daftar Efek Syariah (DES OJK)"),
            ("internal_dps", "Persetujuan DPS Lembaga Nazhir"),
        ],
        string="Dasar Kepatuhan Syariah",
        required=True,
        default="dsn_mui",
        tracking=True,
    )
    waqf_nature = fields.Selection(
        selection=[
            ("perpetual", "Sumber Dana Pokok Wakaf Abadi (Permanen)"),
            ("temporary", "Sumber Dana Pokok Wakaf Berjangka (Temporer)"),
        ],
        string="Sumber Dana Pokok",
        required=True,
        default="perpetual",
        tracking=True,
    )
    pledge_ids = fields.Many2many(
        comodel_name="waqf.pledge",
        string="Rujukan AIW Sumber Dana",
    )
    principal_amount = fields.Monetary(
        string="Nominal Pokok Investasi",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    expected_yield_rate = fields.Float(
        string="Indikasi Imbal Hasil / Kupon (% p.a.)",
        digits=(5, 2),
    )
    placement_date = fields.Date(
        string="Tanggal Penempatan",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    maturity_date = fields.Date(
        string="Tanggal Jatuh Tempo",
        tracking=True,
    )
    is_insured_lps = fields.Boolean(
        string="Dijamin Pemerintah / LPS / Asuransi Syariah",
        default=True,
        help="Kepatuhan mitigasi risiko penurunan nilai pokok wakaf sesuai Peraturan BWI.",
    )
    cash_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Kas/Bank Wakaf",
        domain="[('type', 'in', ('bank', 'cash', 'general'))]",
    )
    investment_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Portofolio Investasi (120100)",
        domain="[('is_waqf_account', '=', True), ('psak112_category', '=', 'asset_investment')]",
    )
    placement_move_id = fields.Many2one(
        comodel_name="account.move",
        string="Jurnal Penempatan Pokok",
        readonly=True,
        copy=False,
    )
    redemption_move_id = fields.Many2one(
        comodel_name="account.move",
        string="Jurnal Pencairan Pokok",
        readonly=True,
        copy=False,
    )
    yield_ids = fields.One2many(
        comodel_name="waqf.investment.yield",
        inverse_name="investment_id",
        string="Riwayat Bagi Hasil / Kupon",
    )
    yield_count = fields.Integer(
        string="Jumlah Realisasi Imbal Hasil",
        compute="_compute_yield_stats",
        store=True,
    )
    total_yield_realized = fields.Monetary(
        string="Total Imbal Hasil Terealisasi",
        currency_field="currency_id",
        compute="_compute_yield_stats",
        store=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Mata Uang",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Entitas Nazhir",
        required=True,
        default=lambda self: self.env.company,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draf Usulan"),
            ("approved", "Disetujui Komite Investasi"),
            ("active", "Aktif Ditempatkan"),
            ("matured", "Jatuh Tempo"),
            ("redeemed", "Pokok Dicairkan Kembali"),
            ("cancel", "Dibatalkan"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    notes = fields.Text(string="Kajian Risiko & Catatan DPS")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.investment") or "/"
        return super().create(vals_list)

    @api.depends("yield_ids", "yield_ids.state", "yield_ids.gross_amount")
    def _compute_yield_stats(self):
        for rec in self:
            posted_yields = rec.yield_ids.filtered(lambda y: y.state == "posted")
            rec.yield_count = len(posted_yields)
            rec.total_yield_realized = sum(posted_yields.mapped("gross_amount"))

    @api.constrains("principal_amount", "expected_yield_rate", "placement_date", "maturity_date")
    def _check_investment_rules(self):
        for rec in self:
            if rec.principal_amount <= 0:
                raise ValidationError(_("Nominal pokok investasi wakaf harus lebih besar dari Rp 0."))
            if rec.expected_yield_rate < 0:
                raise ValidationError(_("Indikasi imbal hasil tidak boleh bernilai negatif."))
            if rec.maturity_date and rec.placement_date and rec.maturity_date <= rec.placement_date:
                raise ValidationError(_("Tanggal jatuh tempo harus lebih besar dari tanggal penempatan."))

    def _resolve_investment_accounts(self):
        self.ensure_one()
        Account = self.env["account.account"]
        Journal = self.env["account.journal"]
        journal = (
            self.cash_journal_id
            or self.lks_pwu_id.journal_id
            or Journal.search([("type", "in", ("bank", "general")), ("company_id", "=", self.company_id.id)], limit=1)
        )
        inv_acc = self.investment_account_id or Account.search(
            [("psak112_category", "=", "asset_investment"), ("company_ids", "in", [self.company_id.id])],
            limit=1,
        )
        cash_acc = self.lks_pwu_id.principal_account_id or Account.search(
            [("psak112_category", "=", "asset_cash_waqf"), ("company_ids", "in", [self.company_id.id])],
            limit=1,
        )
        return journal, inv_acc, cash_acc

    def action_approve(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya usulan investasi berstatus Draf yang dapat disetujui."))
            rec.write({"state": "approved"})
            rec.message_post(body=_("Usulan penempatan investasi syariah telah disetujui Komite Investasi."))

    def action_activate(self):
        """Mencatat penempatan investasi (Dr 120100 Investasi / Cr 110100 Kas Wakaf)."""
        for rec in self:
            if rec.state != "approved":
                raise UserError(_("Penempatan hanya dapat dilakukan setelah usulan disetujui."))
            if rec.placement_move_id:
                raise UserError(_("Jurnal penempatan investasi sudah dibuat."))

            journal, inv_acc, cash_acc = rec._resolve_investment_accounts()
            if not journal or not inv_acc or not cash_acc:
                raise UserError(_("Lengkapi konfigurasi Jurnal, Akun Investasi (120100), dan Akun Kas Wakaf (110100)."))

            move = self.env["account.move"].create({
                "journal_id": journal.id,
                "date": rec.placement_date,
                "ref": _("Penempatan Investasi Wakaf: %s (%s)") % (rec.name, rec.title),
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "line_ids": [
                    (0, 0, {
                        "name": _("Penempatan %s - %s") % (rec.title, rec.name),
                        "account_id": inv_acc.id,
                        "debit": rec.principal_amount,
                        "credit": 0.0,
                        "company_id": rec.company_id.id,
                    }),
                    (0, 0, {
                        "name": _("Pengeluaran Kas Wakaf LKS-PWU untuk Investasi - %s") % rec.name,
                        "account_id": cash_acc.id,
                        "debit": 0.0,
                        "credit": rec.principal_amount,
                        "company_id": rec.company_id.id,
                    }),
                ],
            })
            move.action_post()
            rec.write({
                "cash_journal_id": journal.id,
                "investment_account_id": inv_acc.id,
                "placement_move_id": move.id,
                "state": "active",
            })
            rec.message_post(body=_("Investasi wakaf aktif ditempatkan. Jurnal PSAK 412: %s") % move.name)

    def action_mark_matured(self):
        for rec in self:
            if rec.state != "active":
                raise UserError(_("Hanya investasi aktif yang dapat ditandai Jatuh Tempo."))
            rec.write({"state": "matured"})
            rec.message_post(body=_("Instrumen investasi telah mencapai tanggal jatuh tempo."))

    def action_redeem(self):
        """Mencatat pencairan pokok kembali ke LKS-PWU (Dr 110100 Kas Wakaf / Cr 120100 Investasi)."""
        for rec in self:
            if rec.state not in ("active", "matured"):
                raise UserError(_("Pencairan pokok hanya dapat dilakukan untuk investasi Aktif atau Jatuh Tempo."))
            if rec.redemption_move_id:
                raise UserError(_("Jurnal pencairan pokok investasi sudah pernah diterbitkan."))

            journal, inv_acc, cash_acc = rec._resolve_investment_accounts()
            if not journal or not inv_acc or not cash_acc:
                raise UserError(_("Konfigurasi akun investasi atau kas wakaf belum lengkap."))

            move = self.env["account.move"].create({
                "journal_id": journal.id,
                "date": rec.maturity_date or fields.Date.today(),
                "ref": _("Pencairan Pokok Investasi Wakaf: %s") % rec.name,
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "line_ids": [
                    (0, 0, {
                        "name": _("Pencairan Pokok Kembali ke LKS-PWU - %s") % rec.name,
                        "account_id": cash_acc.id,
                        "debit": rec.principal_amount,
                        "credit": 0.0,
                        "company_id": rec.company_id.id,
                    }),
                    (0, 0, {
                        "name": _("Pengembalian Portofolio Investasi - %s") % rec.title,
                        "account_id": inv_acc.id,
                        "debit": 0.0,
                        "credit": rec.principal_amount,
                        "company_id": rec.company_id.id,
                    }),
                ],
            })
            move.action_post()
            rec.write({"redemption_move_id": move.id, "state": "redeemed"})
            rec.message_post(body=_("Pokok investasi dicairkan utuh kembali ke LKS-PWU. Jurnal: %s") % move.name)

    def action_cancel(self):
        for rec in self:
            if rec.state in ("active", "matured", "redeemed"):
                raise UserError(_("Investasi yang sudah memiliki penempatan jurnal tidak dapat dibatalkan."))
            rec.write({"state": "cancel"})

    def action_view_yields(self):
        self.ensure_one()
        return {
            "name": _("Imbal Hasil: %s") % self.title,
            "type": "ir.actions.act_window",
            "res_model": "waqf.investment.yield",
            "view_mode": "list,form",
            "domain": [("investment_id", "=", self.id)],
            "context": {"default_investment_id": self.id},
        }

    @api.model
    def _cron_check_maturing_investments(self):
        """Membuat pengingat aktivitas untuk investasi yang jatuh tempo dalam 30 hari."""
        today = fields.Date.today()
        horizon = today + timedelta(days=30)
        expiring = self.search([
            ("state", "=", "active"),
            ("maturity_date", "!=", False),
            ("maturity_date", "<=", horizon),
        ])
        for inv in expiring:
            inv.activity_schedule(
                "mail.mail_activity_data_todo",
                summary=_("Investasi Wakaf Mendekati Jatuh Tempo: %s") % inv.name,
                note=_("Instrumen %s jatuh tempo pada %s. Segera siapkan pencairan atau penempatan ulang.")
                % (inv.title, inv.maturity_date),
                date_deadline=inv.maturity_date,
            )
