# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WaqfInvestmentYield(models.Model):
    _name = "waqf.investment.yield"
    _description = "Pengakuan Imbal Hasil / Kupon / Bagi Hasil Wakaf Produktif"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Nomor Referensi Hasil",
        required=True,
        copy=False,
        readonly=True,
        default="/",
        tracking=True,
    )
    investment_id = fields.Many2one(
        comodel_name="waqf.investment",
        string="Portofolio Investasi",
        required=True,
        tracking=True,
    )
    date = fields.Date(
        string="Tanggal Penerimaan Hasil",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    yield_type = fields.Selection(
        selection=[
            ("coupon_cwls", "Kupon / Imbalan CWLS & Sukuk"),
            ("nisbah_deposito", "Bagi Hasil Deposito Syariah"),
            ("dividend_syariah", "Dividen Saham / Reksadana Syariah"),
            ("rent_revenue", "Pendapatan Sewa / Ijarah Properti Wakaf"),
            ("mudharabah_profit", "Bagi Hasil Usaha Produktif (Mudharabah/Musyarakah)"),
        ],
        string="Jenis Imbal Hasil",
        required=True,
        default="coupon_cwls",
        tracking=True,
    )
    gross_amount = fields.Monetary(
        string="Hasil Pengelolaan Kotor",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    tax_or_admin_fee = fields.Monetary(
        string="Pajak / Biaya Administrasi Langsung",
        currency_field="currency_id",
        default=0.0,
    )
    net_amount = fields.Monetary(
        string="Dana Bersih Diterima",
        currency_field="currency_id",
        compute="_compute_net_amount",
        store=True,
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Penerimaan Kas/Bank",
        domain="[('type', 'in', ('bank', 'cash', 'general'))]",
    )
    revenue_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Hasil Pengelolaan Wakaf (420100)",
        domain="[('psak112_category', '=', 'revenue_yield')]",
    )
    expense_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Beban Langsung / Pajak (520100)",
        domain="[('psak112_category', '=', 'expense_management')]",
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Entri Jurnal PSAK 412",
        readonly=True,
        copy=False,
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
            ("draft", "Draf"),
            ("posted", "Tercatat & Dijurnal"),
            ("cancel", "Dibatalkan"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    notes = fields.Text(string="Catatan Bukti Penerimaan")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.investment.yield") or "/"
        return super().create(vals_list)

    @api.depends("gross_amount", "tax_or_admin_fee")
    def _compute_net_amount(self):
        for rec in self:
            rec.net_amount = rec.gross_amount - rec.tax_or_admin_fee

    @api.constrains("gross_amount", "tax_or_admin_fee")
    def _check_amounts(self):
        for rec in self:
            if rec.gross_amount <= 0:
                raise ValidationError(_("Hasil pengelolaan kotor harus lebih besar dari Rp 0."))
            if rec.tax_or_admin_fee < 0:
                raise ValidationError(_("Pajak atau biaya administrasi tidak boleh bernilai negatif."))
            if rec.tax_or_admin_fee >= rec.gross_amount:
                raise ValidationError(_("Pajak/biaya administrasi harus lebih kecil dari hasil kotor."))

    def action_post(self):
        """Membukukan pengakuan hasil pengelolaan ke akun 420100 (Aset Neto Tidak Terikat)."""
        Account = self.env["account.account"]
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya pengakuan imbal hasil berstatus Draf yang dapat diposting."))
            if rec.investment_id.state not in ("active", "matured"):
                raise UserError(_("Imbal hasil hanya dapat diposting untuk investasi yang Aktif atau Jatuh Tempo."))
            if rec.move_id:
                raise UserError(_("Entri jurnal imbal hasil sudah pernah diterbitkan."))

            journal = rec.journal_id or rec.investment_id.cash_journal_id or rec.investment_id.lks_pwu_id.journal_id
            cash_acc = (
                (journal.default_account_id if journal and journal.default_account_id else False)
                or rec.investment_id.lks_pwu_id.principal_account_id
                or Account.search([("psak112_category", "=", "asset_cash_waqf"), ("company_ids", "in", [rec.company_id.id])], limit=1)
            )
            rev_acc = rec.revenue_account_id or Account.search(
                [("psak112_category", "=", "revenue_yield"), ("company_ids", "in", [rec.company_id.id])], limit=1
            )
            exp_acc = rec.expense_account_id or Account.search(
                [("psak112_category", "=", "expense_management"), ("company_ids", "in", [rec.company_id.id])], limit=1
            )

            if not journal or not cash_acc or not rev_acc:
                raise UserError(_("Konfigurasi Jurnal Kas, Akun Kas, atau Akun Hasil Pengelolaan (420100) belum lengkap."))

            lines = [
                (0, 0, {
                    "name": _("Penerimaan Hasil Pengelolaan: %s (%s)") % (rec.investment_id.title, rec.name),
                    "account_id": cash_acc.id,
                    "debit": rec.net_amount,
                    "credit": 0.0,
                    "company_id": rec.company_id.id,
                }),
                (0, 0, {
                    "name": _("Pendapatan Hasil Pengelolaan Wakaf - %s") % rec.name,
                    "account_id": rev_acc.id,
                    "debit": 0.0,
                    "credit": rec.gross_amount,
                    "company_id": rec.company_id.id,
                }),
            ]
            if rec.tax_or_admin_fee > 0:
                if not exp_acc:
                    raise UserError(_("Akun Beban Langsung (520100) wajib diisi jika ada pajak/biaya admin."))
                lines.append((0, 0, {
                    "name": _("Pajak / Biaya Admin Investasi - %s") % rec.name,
                    "account_id": exp_acc.id,
                    "debit": rec.tax_or_admin_fee,
                    "credit": 0.0,
                    "company_id": rec.company_id.id,
                }))

            move = self.env["account.move"].create({
                "journal_id": journal.id,
                "date": rec.date,
                "ref": _("Imbal Hasil Wakaf: %s - %s") % (rec.investment_id.name, rec.name),
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "line_ids": lines,
            })
            move.action_post()
            rec.write({
                "journal_id": journal.id,
                "revenue_account_id": rev_acc.id,
                "move_id": move.id,
                "state": "posted",
            })
            rec.message_post(body=_("Hasil pengelolaan wakaf diposting ke PSAK 412 (%s).") % move.name)

    def action_cancel(self):
        for rec in self:
            if rec.state == "posted":
                raise UserError(_("Pengakuan imbal hasil yang sudah dijurnal tidak dapat dibatalkan."))
            rec.write({"state": "cancel"})

    def action_view_move(self):
        self.ensure_one()
        return {
            "name": _("Entri Jurnal Imbal Hasil"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
            "target": "current",
        }
