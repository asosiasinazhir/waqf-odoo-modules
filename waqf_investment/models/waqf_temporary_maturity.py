# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WaqfTemporaryMaturity(models.Model):
    _name = "waqf.temporary.maturity"
    _description = "Penyelesaian Jatuh Tempo Wakaf Berjangka / Temporer"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "return_date asc, id desc"

    name = fields.Char(
        string="Nomor Penyelesaian",
        required=True,
        copy=False,
        readonly=True,
        default="/",
        tracking=True,
    )
    pledge_id = fields.Many2one(
        comodel_name="waqf.pledge",
        string="AIW Wakaf Berjangka (Temporer)",
        required=True,
        domain="[('waqf_nature', '=', 'temporary'), ('state', '=', 'issued')]",
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        related="pledge_id.partner_id",
        string="Wakif Asal",
        store=True,
        readonly=True,
    )
    recipient_type = fields.Selection(
        selection=[
            ("wakif", "Wakif Sendiri"),
            ("heir", "Ahli Waris Sah Wakif"),
        ],
        string="Penerima Pengembalian Pokok",
        required=True,
        default="wakif",
        tracking=True,
    )
    recipient_name = fields.Char(
        string="Nama Penerima Pengembalian",
        tracking=True,
    )
    heir_legal_doc = fields.Char(
        string="Nomor Surat Keterangan Ahli Waris",
        help="Wajib diisi apabila pengembalian diserahkan kepada ahli waris wakif.",
    )
    return_date = fields.Date(
        string="Tanggal Jatuh Tempo / Pengembalian",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    principal_amount = fields.Monetary(
        string="Nominal Pokok Wakaf Temporer",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Kas/Bank LKS-PWU",
        domain="[('type', 'in', ('bank', 'cash', 'general'))]",
    )
    liability_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Liabilitas Wakaf Berjangka (220100)",
        domain="[('psak112_category', '=', 'liability_temporary_due')]",
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Entri Jurnal Penyelesaian",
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
            ("verified", "Terverifikasi Jatuh Tempo"),
            ("returned", "Pokok Dikembalikan ke Wakif/Ahli Waris"),
            ("rolled_over", "Dikonversi Menjadi Wakaf Abadi"),
            ("cancel", "Dibatalkan"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    notes = fields.Text(string="Catatan BAST Pengembalian / Ikrar Baru")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.temporary.maturity") or "/"
        return super().create(vals_list)

    @api.onchange("pledge_id")
    def _onchange_pledge_id(self):
        if self.pledge_id:
            self.principal_amount = self.pledge_id.total_asset_value
            self.return_date = self.pledge_id.return_date or fields.Date.context_today(self)
            self.recipient_type = self.pledge_id.beneficiary_reversion or "wakif"
            self.recipient_name = self.pledge_id.partner_id.name

    @api.constrains("pledge_id", "principal_amount")
    def _check_temporary_maturity(self):
        for rec in self:
            if rec.pledge_id and rec.pledge_id.waqf_nature != "temporary":
                raise ValidationError(_("Penyelesaian jatuh tempo hanya berlaku untuk AIW Wakaf Berjangka (Temporer)."))
            if rec.principal_amount <= 0:
                raise ValidationError(_("Nominal pokok wakaf temporer harus lebih besar dari Rp 0."))

    def action_verify(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya dokumen berstatus Draf yang dapat diverifikasi."))
            if rec.recipient_type == "heir" and not rec.heir_legal_doc:
                raise ValidationError(_("Nomor Surat Keterangan Ahli Waris wajib diisi jika penerima adalah ahli waris."))
            rec.write({"state": "verified"})

    def _get_accounts_and_journal(self):
        self.ensure_one()
        Account = self.env["account.account"]
        Journal = self.env["account.journal"]
        journal = self.journal_id or Journal.search(
            [("type", "in", ("bank", "general")), ("company_id", "=", self.company_id.id)], limit=1
        )
        liab_acc = self.liability_account_id or Account.search(
            [("psak112_category", "=", "liability_temporary_due"), ("company_ids", "in", [self.company_id.id])], limit=1
        )
        cash_acc = Account.search(
            [("psak112_category", "=", "asset_cash_waqf"), ("company_ids", "in", [self.company_id.id])], limit=1
        )
        perm_acc = Account.search(
            [("psak112_category", "=", "net_asset_permanent"), ("company_ids", "in", [self.company_id.id])], limit=1
        )
        return journal, liab_acc, cash_acc, perm_acc

    def action_return_principal(self):
        """Mengembalikan pokok wakaf temporer (Dr 220100 Liabilitas Temporer / Cr 110100 Kas Wakaf)."""
        for rec in self:
            if rec.state != "verified":
                raise UserError(_("Harap verifikasi dokumen jatuh tempo terlebih dahulu."))
            if rec.move_id:
                raise UserError(_("Entri jurnal penyelesaian sudah pernah diterbitkan."))

            journal, liab_acc, cash_acc, _perm = rec._get_accounts_and_journal()
            if not journal or not liab_acc or not cash_acc:
                raise UserError(_("Konfigurasi Jurnal, Akun Liabilitas Temporer (220100), atau Kas Wakaf belum lengkap."))

            move = self.env["account.move"].create({
                "journal_id": journal.id,
                "date": rec.return_date,
                "ref": _("Pengembalian Pokok Wakaf Temporer: %s") % rec.name,
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "waqf_pledge_id": rec.pledge_id.id,
                "line_ids": [
                    (0, 0, {
                        "name": _("Pelunasan Liabilitas Wakaf Temporer - %s") % rec.pledge_id.name,
                        "account_id": liab_acc.id,
                        "partner_id": rec.partner_id.id,
                        "debit": rec.principal_amount,
                        "credit": 0.0,
                        "company_id": rec.company_id.id,
                    }),
                    (0, 0, {
                        "name": _("Pengembalian Dana Pokok ke %s") % (rec.recipient_name or rec.partner_id.name),
                        "account_id": cash_acc.id,
                        "partner_id": rec.partner_id.id,
                        "debit": 0.0,
                        "credit": rec.principal_amount,
                        "company_id": rec.company_id.id,
                    }),
                ],
            })
            move.action_post()
            rec.write({"journal_id": journal.id, "liability_account_id": liab_acc.id, "move_id": move.id, "state": "returned"})
            rec.message_post(body=_("Pokok wakaf temporer dikembalikan. Jurnal PSAK 412: %s") % move.name)

    def action_rollover_perpetual(self):
        """Mengonversi wakaf temporer jatuh tempo menjadi Wakaf Abadi (Dr 220100 / Cr 310100)."""
        for rec in self:
            if rec.state != "verified":
                raise UserError(_("Harap verifikasi dokumen jatuh tempo terlebih dahulu."))
            if rec.move_id:
                raise UserError(_("Entri jurnal penyelesaian sudah pernah diterbitkan."))

            journal, liab_acc, _cash, perm_acc = rec._get_accounts_and_journal()
            if not journal or not liab_acc or not perm_acc:
                raise UserError(_("Konfigurasi Jurnal, Akun Liabilitas Temporer (220100), atau Aset Neto Permanen (310100) belum lengkap."))

            move = self.env["account.move"].with_context(allow_waqf_principal_reclass=True).create({
                "journal_id": journal.id,
                "date": rec.return_date,
                "ref": _("Konversi Wakaf Temporer menjadi Abadi: %s") % rec.name,
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "waqf_pledge_id": rec.pledge_id.id,
                "line_ids": [
                    (0, 0, {
                        "name": _("Reklasifikasi Wakaf Temporer Jatuh Tempo - %s") % rec.pledge_id.name,
                        "account_id": liab_acc.id,
                        "partner_id": rec.partner_id.id,
                        "debit": rec.principal_amount,
                        "credit": 0.0,
                        "company_id": rec.company_id.id,
                    }),
                    (0, 0, {
                        "name": _("Penambahan Aset Neto Terikat Permanen (Rollover) - %s") % rec.name,
                        "account_id": perm_acc.id,
                        "partner_id": rec.partner_id.id,
                        "debit": 0.0,
                        "credit": rec.principal_amount,
                        "company_id": rec.company_id.id,
                    }),
                ],
            })
            move.with_context(allow_waqf_principal_reclass=True).action_post()
            rec.write({"journal_id": journal.id, "liability_account_id": liab_acc.id, "move_id": move.id, "state": "rolled_over"})
            rec.message_post(body=_("Wakaf temporer dikonversi menjadi Wakaf Abadi (Permanen). Jurnal: %s") % move.name)

    def action_cancel(self):
        for rec in self:
            if rec.state in ("returned", "rolled_over"):
                raise UserError(_("Penyelesaian yang sudah dijurnal tidak dapat dibatalkan."))
            rec.write({"state": "cancel"})

    def action_view_move(self):
        self.ensure_one()
        return {
            "name": _("Entri Jurnal Penyelesaian Wakaf Temporer"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.model
    def _cron_notify_temporary_maturity(self):
        """Membuat pengingat otomatis untuk AIW Wakaf Temporer yang akan jatuh tempo dalam 60 hari."""
        today = fields.Date.today()
        horizon = today + timedelta(days=60)
        pledges = self.env["waqf.pledge"].search([
            ("waqf_nature", "=", "temporary"),
            ("state", "=", "issued"),
            ("return_date", "!=", False),
            ("return_date", "<=", horizon),
        ])
        for pledge in pledges:
            existing = self.search([("pledge_id", "=", pledge.id), ("state", "!=", "cancel")], limit=1)
            if not existing:
                rec = self.create({
                    "pledge_id": pledge.id,
                    "recipient_type": pledge.beneficiary_reversion or "wakif",
                    "recipient_name": pledge.partner_id.name,
                    "return_date": pledge.return_date,
                    "principal_amount": pledge.total_asset_value or 1.0,
                    "company_id": pledge.company_id.id,
                    "currency_id": pledge.currency_id.id,
                })
                rec.activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=_("Jatuh Tempo Wakaf Berjangka: %s") % pledge.name,
                    note=_("AIW Wakaf Berjangka %s akan jatuh tempo pada %s. Hubungi Wakif untuk pengembalian atau perpanjangan.")
                    % (pledge.name, pledge.return_date),
                    date_deadline=pledge.return_date,
                )
