# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WaqfPledge(models.Model):
    _inherit = "waqf.pledge"

    auto_post_journal = fields.Boolean(
        string="Otomatis Jurnal PSAK 412 saat Terbit",
        default=True,
        help="Jika aktif, sistem otomatis menerbitkan jurnal penerimaan wakaf PSAK 412 saat AIW/APAIW diterbitkan.",
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Penerimaan Wakaf",
        domain="[('type', 'in', ('general', 'bank', 'cash'))]",
        help="Jurnal akuntansi untuk mencatat pengakuan awal penerimaan harta benda wakaf.",
    )
    debit_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Debit Aset Wakaf",
        domain="[('is_waqf_account', '=', True)]",
        help="Akun Aset Wakaf (Kas LKS-PWU, Tanah, atau Bangunan).",
    )
    credit_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Kredit Aset Neto / Liabilitas",
        domain="[('is_waqf_account', '=', True)]",
        help="Akun Penerimaan Wakaf (Permanen/Non-Uang) atau Liabilitas Wakaf Berjangka sesuai PSAK 412.",
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Entri Jurnal Penerimaan",
        readonly=True,
        copy=False,
    )

    def _find_waqf_account(self, psak_category):
        return self.env["account.account"].search(
            [
                ("psak112_category", "=", psak_category),
                ("company_ids", "in", [self.company_id.id]),
            ],
            limit=1,
        )

    def _resolve_psak112_accounts(self):
        """Menentukan akun debit, kredit, dan jurnal default sesuai PSAK 412."""
        self.ensure_one()
        debit_acc = self.debit_account_id
        credit_acc = self.credit_account_id

        if self.waqf_category == "movable_cash":
            if not debit_acc:
                debit_acc = self._find_waqf_account("asset_cash_waqf")
            if not credit_acc:
                if self.waqf_nature == "temporary":
                    # PSAK 412 Par. 29: Wakaf uang temporer diakui sebagai liabilitas pengembalian
                    credit_acc = self._find_waqf_account("liability_temporary_due")
                else:
                    credit_acc = self._find_waqf_account("receipt_waqf_cash_permanent")
        else:
            if not debit_acc:
                if self.waqf_type_id.code == "WQF-LAND":
                    debit_acc = self._find_waqf_account("asset_land")
                else:
                    debit_acc = self._find_waqf_account("asset_building")
            if not credit_acc:
                credit_acc = self._find_waqf_account("receipt_waqf_noncash")

        journal = self.journal_id
        if not journal:
            journal = self.env["account.journal"].search(
                [("type", "=", "general"), ("company_id", "=", self.company_id.id)],
                limit=1,
            )
        return journal, debit_acc, credit_acc

    def action_create_waqf_journal(self):
        """Menerbitkan jurnal penerimaan awal wakaf standar PSAK 412."""
        self.ensure_one()
        if self.state != "issued":
            raise UserError(_("Jurnal penerimaan wakaf hanya dapat dibuat setelah AIW/APAIW berstatus Terbit."))
        if self.move_id:
            raise UserError(_("Entri jurnal penerimaan wakaf sudah dibuat (%s).") % self.move_id.name)
        if self.total_asset_value <= 0:
            raise ValidationError(_("Total nilai harta wakaf harus lebih besar dari 0 untuk membuat entri jurnal."))

        journal, debit_acc, credit_acc = self._resolve_psak112_accounts()
        if not journal or not debit_acc or not credit_acc:
            raise UserError(
                _(
                    "Konfigurasi Jurnal atau Bagan Akun PSAK 412 belum lengkap untuk perusahaan '%s'. "
                    "Pastikan Jurnal Umum dan akun standar (110100/130100/130200/220100/410100/410300) tersedia."
                ) % self.company_id.name
            )

        move_vals = {
            "journal_id": journal.id,
            "date": self.issued_date or self.date_pledge or fields.Date.today(),
            "ref": _("Penerimaan Wakaf AIW %s (%s)") % (self.document_number or self.name, self.partner_id.name),
            "move_type": "entry",
            "company_id": self.company_id.id,
            "waqf_pledge_id": self.id,
            "line_ids": [
                (0, 0, {
                    "name": _("Pengakuan Harta Wakaf: %s") % (self.waqf_type_id.name or self.name),
                    "account_id": debit_acc.id,
                    "partner_id": self.partner_id.id,
                    "debit": self.total_asset_value,
                    "credit": 0.0,
                    "company_id": self.company_id.id,
                }),
                (0, 0, {
                    "name": _("Penerimaan / Amanah Wakaf (%s): %s") % (
                        dict(self._fields["waqf_nature"].selection).get(self.waqf_nature, self.waqf_nature),
                        self.name,
                    ),
                    "account_id": credit_acc.id,
                    "partner_id": self.partner_id.id,
                    "debit": 0.0,
                    "credit": self.total_asset_value,
                    "company_id": self.company_id.id,
                }),
            ],
        }
        move = self.env["account.move"].create(move_vals)
        move.action_post()
        self.write({
            "journal_id": journal.id,
            "debit_account_id": debit_acc.id,
            "credit_account_id": credit_acc.id,
            "move_id": move.id,
        })
        self.message_post(body=_("Entri jurnal penerimaan wakaf PSAK 412 berhasil diterbitkan: %s") % move.name)
        return move

    def action_issue_aiw(self):
        res = super().action_issue_aiw()
        for rec in self:
            if rec.auto_post_journal and rec.total_asset_value > 0 and not rec.move_id:
                journal, debit_acc, credit_acc = rec._resolve_psak112_accounts()
                if journal and debit_acc and credit_acc:
                    rec.action_create_waqf_journal()
        return res

    def action_view_move(self):
        self.ensure_one()
        return {
            "name": _("Entri Jurnal Penerimaan Wakaf"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
            "target": "current",
        }
