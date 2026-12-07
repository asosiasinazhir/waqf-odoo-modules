# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

import hashlib
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


def compute_waqf_subledger_hash(name, date_str, partner_id, gross_amount, waqf_nature, batch_ref=""):
    """Menghitung hash SHA-256 deterministik untuk sub-ledger batching transaksi wakaf uang."""
    payload = f"{name or ''}|{date_str or ''}|{partner_id or 0}|{gross_amount:.2f}|{waqf_nature or ''}|{batch_ref or ''}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class WaqfCashReceipt(models.Model):
    _name = "waqf.cash.receipt"
    _description = "Penerimaan & Rekonsiliasi Wakaf Uang (LKS-PWU)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Nomor SWU / Referensi",
        required=True,
        copy=False,
        readonly=True,
        default="/",
        tracking=True,
    )
    date = fields.Date(
        string="Tanggal Transaksi",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    lks_pwu_id = fields.Many2one(
        comodel_name="waqf.lks.pwu",
        string="LKS-PWU Penerima",
        required=True,
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Wakif (Pemberi Wakaf)",
        domain="[('is_wakif', '=', True)]",
        tracking=True,
        help="Wajib diidentifikasi sebelum penerimaan diakui sebagai wakaf sah (mitigasi unidentified deposit).",
    )
    pledge_id = fields.Many2one(
        comodel_name="waqf.pledge",
        string="Rujukan AIW / Ikrar",
        tracking=True,
    )
    waqf_nature = fields.Selection(
        selection=[
            ("perpetual", "Abadi / Muabbad (Permanen)"),
            ("temporary", "Berjangka / Muaqqat (Temporer)"),
        ],
        string="Sifat Wakaf",
        required=True,
        default="perpetual",
        tracking=True,
    )
    allotment_purpose = fields.Text(
        string="Ikrar Peruntukan (Mauquf 'Alaih)",
        help="Metadata ikrar peruntukan wakaf yang wajib terisi sebelum pengakuan akuntansi.",
    )
    gross_amount = fields.Monetary(
        string="Nominal Ikrar Pokok Wakaf (100%)",
        currency_field="currency_id",
        required=True,
        tracking=True,
        help="Nilai penuh ikrar wakaf dari Wakif yang wajib dijaga 100% utuh.",
    )
    mdr_fee_amount = fields.Monetary(
        string="Potongan Biaya Gateway / Transfer (MDR)",
        currency_field="currency_id",
        default=0.0,
        tracking=True,
        help="Biaya administrasi / MDR payment gateway yang akan ditalangi dari dana infak operasional.",
    )
    net_received_amount = fields.Monetary(
        string="Dana Bersih Masuk Rekening",
        currency_field="currency_id",
        compute="_compute_net_and_subsidy",
        store=True,
    )
    subsidize_mdr = fields.Boolean(
        string="Talangi MDR dari Infak Operasional (Pokok Utuh 100%)",
        default=True,
        tracking=True,
        help="Memastikan pokok wakaf diakui 100% penuh dan selisih MDR dibebankan ke kas operasional.",
    )
    mdr_subsidy_amount = fields.Monetary(
        string="Nominal Talangan Subsidi MDR",
        currency_field="currency_id",
        compute="_compute_net_and_subsidy",
        store=True,
    )
    batch_reference = fields.Char(
        string="Referensi Batch Settlement Bank",
        tracking=True,
        help="Kode referensi mutasi agregasi harian (batch settlement) LKS-PWU / Payment Gateway.",
    )
    subledger_hash = fields.Char(
        string="Hash Sub-Ledger (SHA-256)",
        compute="_compute_subledger_hash",
        store=True,
        readonly=True,
        help="Sidik jari kriptografis transaksi untuk rekonsiliasi batch settlement lintas lembaga.",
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
            ("unidentified", "Mutasi Belum Teridentifikasi"),
            ("identified", "Teridentifikasi (Metadata Ikrar Lengkap)"),
            ("verified", "Terverifikasi LKS-PWU & Syariah"),
            ("posted", "SWU Terbit & Dijurnal"),
            ("cancel", "Dibatalkan"),
        ],
        string="Status Rekonsiliasi",
        default="unidentified",
        required=True,
        tracking=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.cash.receipt") or "/"
        return super().create(vals_list)

    @api.depends("gross_amount", "mdr_fee_amount", "subsidize_mdr")
    def _compute_net_and_subsidy(self):
        for rec in self:
            rec.net_received_amount = rec.gross_amount - rec.mdr_fee_amount
            rec.mdr_subsidy_amount = rec.mdr_fee_amount if rec.subsidize_mdr else 0.0

    @api.depends("name", "date", "partner_id", "gross_amount", "waqf_nature", "batch_reference")
    def _compute_subledger_hash(self):
        for rec in self:
            rec.subledger_hash = compute_waqf_subledger_hash(
                rec.name,
                str(rec.date or ""),
                rec.partner_id.id,
                rec.gross_amount or 0.0,
                rec.waqf_nature,
                rec.batch_reference or "",
            )

    @api.constrains("gross_amount", "mdr_fee_amount", "subsidize_mdr")
    def _check_mdr_and_principal_integrity(self):
        for rec in self:
            if rec.gross_amount <= 0:
                raise ValidationError(_("Nominal ikrar pokok wakaf uang harus lebih besar dari Rp 0."))
            if rec.mdr_fee_amount < 0:
                raise ValidationError(_("Potongan biaya MDR tidak boleh bernilai negatif."))
            if rec.mdr_fee_amount >= rec.gross_amount:
                raise ValidationError(_("Potongan biaya MDR tidak boleh melebihi atau sama dengan nominal wakaf."))
            if rec.mdr_fee_amount > 0 and not rec.subsidize_mdr:
                raise ValidationError(
                    _(
                        "[SOLUSI FRIKSI #2 ANI - KEUTUHAN POKOK WAKAF 100%]\n"
                        "Pokok wakaf uang HARAM terpotong biaya payment gateway (MDR Fee)! "
                        "Aktifkan talangan subsidi MDR dari dana infak operasional agar pokok wakaf utuh 100%."
                    )
                )

    def action_identify(self):
        """Melengkapi identifikasi Wakif & metadata ikrar (Solusi Friksi #1 Unidentified Deposit)."""
        for rec in self:
            if rec.state != "unidentified":
                raise UserError(_("Hanya mutasi berstatus Belum Teridentifikasi yang dapat diidentifikasi."))
            if not rec.partner_id or not rec.allotment_purpose:
                raise ValidationError(
                    _(
                        "[SOLUSI FRIKSI #1 ANI - UNIDENTIFIED DEPOSIT]\n"
                        "Identitas Wakif dan Ikrar Peruntukan wajib dilengkapi sebelum mutasi diakui sebagai wakaf sah."
                    )
                )
            rec.write({"state": "identified"})
            rec.message_post(body=_("Metadata ikrar wakif telah teridentifikasi lengkap."))

    def action_verify(self):
        for rec in self:
            if rec.state != "identified":
                raise UserError(_("Verifikasi hanya dapat dilakukan setelah mutasi teridentifikasi."))
            rec.write({"state": "verified"})
            rec.message_post(body=_("Mutasi wakaf uang telah diverifikasi sesuai LKS-PWU dan ketentuan syariah."))

    def _resolve_accounts(self):
        self.ensure_one()
        lks = self.lks_pwu_id
        Account = self.env["account.account"]
        Journal = self.env["account.journal"]

        journal = lks.journal_id or Journal.search(
            [("type", "in", ("bank", "general")), ("company_id", "=", self.company_id.id)],
            limit=1,
        )
        principal_acc = lks.principal_account_id or Account.search(
            [("psak112_category", "=", "asset_cash_waqf"), ("company_ids", "in", [self.company_id.id])],
            limit=1,
        )
        if self.waqf_nature == "temporary":
            credit_cat = "liability_temporary_due"
        else:
            credit_cat = "receipt_waqf_cash_permanent"
        credit_acc = Account.search(
            [("psak112_category", "=", credit_cat), ("company_ids", "in", [self.company_id.id])],
            limit=1,
        )
        mdr_exp_acc = lks.mdr_subsidy_account_id or Account.search(
            [("code", "=", "520200"), ("company_ids", "in", [self.company_id.id])],
            limit=1,
        ) or Account.search(
            [("psak112_category", "=", "expense_management"), ("company_ids", "in", [self.company_id.id])],
            limit=1,
        )
        op_cash_acc = lks.operational_cash_account_id or Account.search(
            [("code", "=", "110300"), ("company_ids", "in", [self.company_id.id])],
            limit=1,
        )
        return journal, principal_acc, credit_acc, mdr_exp_acc, op_cash_acc

    def action_post(self):
        """Membukukan 100% pokok wakaf + talangan MDR jika ada ke jurnal PSAK 412."""
        for rec in self:
            if rec.state != "verified":
                raise UserError(_("Hanya mutasi yang sudah diverifikasi yang dapat dijurnal dan diterbitkan SWU-nya."))
            if rec.move_id:
                raise UserError(_("Jurnal PSAK 412 sudah pernah dibuat (%s).") % rec.move_id.name)
            rec._check_mdr_and_principal_integrity()

            journal, principal_acc, credit_acc, mdr_exp_acc, op_cash_acc = rec._resolve_accounts()
            if not journal or not principal_acc or not credit_acc:
                raise UserError(
                    _("Konfigurasi Jurnal atau Akun Kas/Penerimaan Wakaf pada LKS-PWU '%s' belum lengkap.")
                    % rec.lks_pwu_id.name
                )

            lines = [
                (0, 0, {
                    "name": _("Pokok Wakaf Uang 100%% Utuh - %s") % rec.name,
                    "account_id": principal_acc.id,
                    "partner_id": rec.partner_id.id,
                    "debit": rec.gross_amount,
                    "credit": 0.0,
                    "company_id": rec.company_id.id,
                }),
                (0, 0, {
                    "name": _("Pengakuan Wakaf Uang (%s) - %s") % (rec.waqf_nature, rec.name),
                    "account_id": credit_acc.id,
                    "partner_id": rec.partner_id.id,
                    "debit": 0.0,
                    "credit": rec.gross_amount,
                    "company_id": rec.company_id.id,
                }),
            ]

            if rec.mdr_fee_amount > 0:
                if not mdr_exp_acc or not op_cash_acc:
                    raise UserError(
                        _(
                            "Transaksi memiliki potongan MDR Fee (%s), namun Akun Beban Subsidi MDR atau "
                            "Akun Kas Infak Operasional pada LKS-PWU '%s' belum dikonfigurasi."
                        )
                        % (rec.currency_id.format(rec.mdr_fee_amount), rec.lks_pwu_id.name)
                    )
                lines.extend([
                    (0, 0, {
                        "name": _("Subsidi MDR Payment Gateway - %s") % rec.name,
                        "account_id": mdr_exp_acc.id,
                        "debit": rec.mdr_fee_amount,
                        "credit": 0.0,
                        "company_id": rec.company_id.id,
                    }),
                    (0, 0, {
                        "name": _("Talangan Kas Infak Operasional untuk MDR - %s") % rec.name,
                        "account_id": op_cash_acc.id,
                        "debit": 0.0,
                        "credit": rec.mdr_fee_amount,
                        "company_id": rec.company_id.id,
                    }),
                ])

            move_vals = {
                "journal_id": journal.id,
                "date": rec.date,
                "ref": _("SWU %s (%s)") % (rec.name, rec.partner_id.name),
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "waqf_pledge_id": rec.pledge_id.id if rec.pledge_id else False,
                "line_ids": lines,
            }
            move = self.env["account.move"].create(move_vals)
            move.action_post()
            rec.write({"move_id": move.id, "state": "posted"})
            rec.message_post(
                body=_("Sertifikat Wakaf Uang diterbitkan & jurnal PSAK 412 diposting (%s). Sub-ledger hash: %s")
                % (move.name, rec.subledger_hash)
            )

    def action_cancel(self):
        for rec in self:
            if rec.state == "posted":
                raise UserError(_("Penerimaan wakaf uang yang sudah dijurnal tidak dapat dibatalkan."))
            rec.write({"state": "cancel"})

    def action_reset_unidentified(self):
        for rec in self:
            if rec.state != "cancel":
                raise UserError(_("Hanya transaksi yang dibatalkan yang dapat dikembalikan."))
            rec.write({"state": "unidentified"})

    @api.ondelete(at_uninstall=False)
    def _unlink_except_posted(self):
        for rec in self:
            if rec.state == "posted":
                raise UserError(_("Sertifikat Wakaf Uang (%s) yang sudah dijurnal tidak dapat dihapus.") % rec.name)

    def action_view_move(self):
        self.ensure_one()
        return {
            "name": _("Entri Jurnal SWU"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
            "target": "current",
        }
