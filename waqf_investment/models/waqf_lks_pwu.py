# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class WaqfLksPwu(models.Model):
    _name = "waqf.lks.pwu"
    _description = "Lembaga Keuangan Syariah Penerima Wakaf Uang (LKS-PWU)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "name asc"

    name = fields.Char(
        string="Nama LKS-PWU / Bank Syariah",
        required=True,
        tracking=True,
        help="Contoh: Bank Syariah Indonesia (BSI), Bank Muamalat, Bank Mega Syariah.",
    )
    code = fields.Char(
        string="Kode LKS-PWU",
        required=True,
        copy=False,
    )
    bank_id = fields.Many2one(
        comodel_name="res.bank",
        string="Master Bank",
    )
    kemenag_sk_number = fields.Char(
        string="Nomor SK Penunjukan Kemenag",
        tracking=True,
        help="Nomor Keputusan Menteri Agama tentang penetapan sebagai LKS-PWU resmi.",
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Kontak PIC LKS-PWU",
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Rekening Wakaf (LKS-PWU)",
        domain="[('type', '=', 'bank')]",
        help="Jurnal bank syariah khusus menampung pokok wakaf uang (terpisah dari infak/operasional).",
    )
    principal_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Kas Pokok Wakaf (110100)",
        domain="[('is_waqf_account', '=', True), ('psak112_category', '=', 'asset_cash_waqf')]",
        help="Akun Kas & Setara Kas Wakaf (LKS-PWU) yang terpisah dari akun operasional/infak.",
    )
    operational_subsidy_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Kas Operasional / Talangan MDR",
        domain="[('type', 'in', ('bank', 'cash'))]",
        help="Jurnal dana operasional/infak untuk menalangi selisih biaya admin/MDR payment gateway.",
    )
    operational_cash_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Kas Talangan MDR (110300)",
        domain="[('account_type', '=', 'asset_cash')]",
        help="Akun kas infak operasional sumber talangan MDR agar pokok wakaf tetap 100% utuh.",
    )
    mdr_subsidy_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Beban Subsidi MDR (520200)",
        domain="[('psak112_category', '=', 'expense_management')]",
        help="Akun beban pengelolaan untuk mencatat subsidi biaya MDR payment gateway.",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Entitas Nazhir",
        required=True,
        default=lambda self: self.env.company,
    )
    active = fields.Boolean(
        string="Aktif",
        default=True,
    )

    @api.constrains("principal_account_id")
    def _check_akad_account_segregation(self):
        """
        Solusi Friksi ANI #4 (Salah Rekening Akad):
        Akun penampungan pokok wakaf uang di LKS-PWU wajib bertipe Kas Wakaf PSAK 412.
        """
        for rec in self:
            if rec.principal_account_id and (
                not rec.principal_account_id.is_waqf_account
                or rec.principal_account_id.psak112_category != "asset_cash_waqf"
            ):
                raise ValidationError(
                    _(
                        "[SOLUSI FRIKSI #4 ANI - PEMISAHAN REKENING AKAD]\n"
                        "Akun Kas Pokok Wakaf pada LKS-PWU '%s' harus merupakan Akun Wakaf dengan "
                        "Kategori PSAK 412 'Kas & Setara Kas Wakaf (asset_cash_waqf)' agar tidak tercampur "
                        "dengan dana infak/sedekah/operasional."
                    )
                    % rec.name
                )
