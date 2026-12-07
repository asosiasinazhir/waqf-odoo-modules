# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WaqfAssetInspection(models.Model):
    _name = "waqf.asset.inspection"
    _description = "Log Inspeksi & Pemeliharaan Aset Fisik Wakaf"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Nomor Inspeksi",
        required=True,
        copy=False,
        readonly=True,
        default="/",
        tracking=True,
    )
    asset_id = fields.Many2one(
        comodel_name="waqf.asset",
        string="Aset Fisik Wakaf",
        required=True,
        tracking=True,
    )
    date = fields.Date(
        string="Tanggal Inspeksi",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    inspector_id = fields.Many2one(
        comodel_name="res.users",
        string="Petugas Pemeriksa",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    inspection_type = fields.Selection(
        selection=[
            ("routine", "Inspeksi Rutin Berkala"),
            ("boundary_check", "Pemeriksaan Patok & Tapal Batas"),
            ("incident", "Insidental / Pasca Bencana"),
            ("pre_renovation", "Pemeriksaan Pra-Renovasi / Pemeliharaan"),
        ],
        string="Tipe Inspeksi",
        default="routine",
        required=True,
        tracking=True,
    )
    condition_observed = fields.Selection(
        selection=[
            ("excellent", "Sangat Baik & Terawat"),
            ("good", "Baik / Berfungsi Normal"),
            ("fair", "Cukup / Perlu Perawatan Ringan"),
            ("damaged", "Rusak / Butuh Renovasi Berat"),
        ],
        string="Kondisi Fisik Teramati",
        default="good",
        required=True,
        tracking=True,
    )
    boundary_status = fields.Selection(
        selection=[
            ("safe", "Patok Batas Aman & Sesuai Sertifikat BPN"),
            ("threatened", "Indikasi Pergeseran Patok / Penyerobotan"),
            ("disputed", "Terjadi Sengketa / Klaim Tapal Batas"),
        ],
        string="Keamanan Tapal Batas",
        default="safe",
        required=True,
        tracking=True,
    )
    findings = fields.Text(
        string="Temuan Lapangan & Kondisi Fisik",
        required=True,
        help="Uraikan kondisi visual, kerusakan fisik, utilitas, atau interaksi dengan masyarakat sekitar.",
    )
    recommended_action = fields.Text(
        string="Rekomendasi Tindak Lanjut",
        help="Langkah pemeliharaan fisik, pemagaran, pengecatan, atau advokasi hukum batas tanah.",
    )
    action_status = fields.Selection(
        selection=[
            ("no_action_needed", "Aman / Tidak Butuh Tindakan"),
            ("pending", "Menunggu Rencana Pemeliharaan"),
            ("in_progress", "Dalam Proses Perbaikan / Advokasi"),
            ("completed", "Selesai Ditindaklanjuti"),
        ],
        string="Status Tindak Lanjut",
        default="no_action_needed",
        required=True,
        tracking=True,
    )
    estimated_cost = fields.Monetary(
        string="Estimasi Biaya Perbaikan",
        currency_field="currency_id",
    )
    realized_cost = fields.Monetary(
        string="Realisasi Biaya Perbaikan",
        currency_field="currency_id",
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Kas / Bank Pemeliharaan",
        domain="[('type', 'in', ('bank', 'cash'))]",
    )
    expense_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Beban Pemeliharaan (PSAK 412)",
        domain="[('psak112_category', '=', 'expense_management')]",
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Entri Jurnal Pemeliharaan",
        readonly=True,
        copy=False,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Mata Uang",
        default=lambda self: self.env.company.currency_id,
        required=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Entitas Nazhir",
        default=lambda self: self.env.company,
        required=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("waqf.asset.inspection") or "/"
                )
        records = super().create(vals_list)
        for rec in records:
            # Otomatis mutakhirkan kondisi aset induk
            if rec.asset_id and rec.condition_observed:
                rec.asset_id.write({"asset_condition": rec.condition_observed})
        return records

    @api.constrains("estimated_cost", "realized_cost")
    def _check_maintenance_costs(self):
        for record in self:
            if record.estimated_cost < 0 or record.realized_cost < 0:
                raise ValidationError(_("Estimasi dan realisasi biaya pemeliharaan tidak boleh bernilai negatif."))

    def action_mark_in_progress(self):
        for record in self:
            record.write({"action_status": "in_progress"})
            record.message_post(body="Tindak lanjut pemeliharaan/pengamanan sedang diproses.")

    def action_mark_completed(self):
        for record in self:
            record.write({"action_status": "completed"})
            record.message_post(body="Tindak lanjut pemeliharaan fisik aset wakaf telah selesai.")

    def action_post_maintenance_expense(self):
        """Membukukan biaya pemeliharaan aset fisik ke akun Beban Pengelolaan (520100)."""
        self.ensure_one()
        if self.action_status != "completed":
            raise UserError(_("Biaya pemeliharaan hanya dapat dijurnal setelah tindak lanjut selesai (Completed)."))
        if self.move_id:
            raise UserError(_("Entri jurnal biaya pemeliharaan sudah dibuat (%s).") % self.move_id.name)
        if self.realized_cost <= 0:
            raise ValidationError(_("Realisasi biaya perbaikan harus lebih besar dari 0 untuk dijurnal."))
        if not self.journal_id or not self.journal_id.default_account_id:
            raise UserError(_("Silakan pilih Jurnal Kas/Bank yang memiliki Akun Default terlebih dahulu."))

        expense_acc = self.expense_account_id
        if not expense_acc:
            expense_acc = self.env["account.account"].search(
                [
                    ("psak112_category", "=", "expense_management"),
                    ("company_ids", "in", [self.company_id.id]),
                ],
                limit=1,
            )
        if not expense_acc:
            raise UserError(_("Akun Beban Pengelolaan & Pemeliharaan (PSAK 412) tidak ditemukan."))

        move_vals = {
            "journal_id": self.journal_id.id,
            "date": self.date,
            "ref": _("Pemeliharaan Aset Wakaf: %s (%s)") % (self.asset_id.name, self.name),
            "move_type": "entry",
            "company_id": self.company_id.id,
            "waqf_pledge_id": self.asset_id.pledge_id.id if self.asset_id.pledge_id else False,
            "line_ids": [
                (0, 0, {
                    "name": _("Beban Pemeliharaan %s - %s") % (self.asset_id.name, self.name),
                    "account_id": expense_acc.id,
                    "debit": self.realized_cost,
                    "credit": 0.0,
                    "company_id": self.company_id.id,
                }),
                (0, 0, {
                    "name": _("Pengeluaran Kas Pemeliharaan - %s") % self.name,
                    "account_id": self.journal_id.default_account_id.id,
                    "debit": 0.0,
                    "credit": self.realized_cost,
                    "company_id": self.company_id.id,
                }),
            ],
        }
        move = self.env["account.move"].create(move_vals)
        move.action_post()
        self.write({
            "expense_account_id": expense_acc.id,
            "move_id": move.id,
        })
        self.message_post(body=_("Jurnal biaya pemeliharaan PSAK 412 diposting: %s") % move.name)
        return move

    def action_view_move(self):
        self.ensure_one()
        return {
            "name": _("Entri Jurnal Pemeliharaan Aset"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
            "target": "current",
        }
