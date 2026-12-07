# Copyright 2026 Forum Wakaf Produktif (FWP / fwp.or.id)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AccountMove(models.Model):
    _inherit = "account.move"

    waqf_pledge_id = fields.Many2one(
        comodel_name="waqf.pledge",
        string="Rujukan AIW / APAIW",
        help="Akta Ikrar Wakaf terkait transaksi keuangan ini.",
        copy=False,
    )
    is_waqf_transaction = fields.Boolean(
        string="Transaksi Wakaf",
        compute="_compute_is_waqf_transaction",
        store=True,
    )

    @api.depends("line_ids.account_id.is_waqf_account", "waqf_pledge_id")
    def _compute_is_waqf_transaction(self):
        for move in self:
            move.is_waqf_transaction = bool(
                move.waqf_pledge_id or any(line.account_id.is_waqf_account for line in move.line_ids)
            )

    @api.constrains("state", "line_ids")
    def _check_psak112_syariah_rules(self):
        """
        Validasi Kepatuhan Syariah & Standar PSAK 412 (112):
        1. Dana Pokok Wakaf Permanen (Aset Neto Terikat Permanen) HARAM berkurang
           atau dijadikan sumber beban penyaluran/operasional kecuali reklasifikasi sah.
        2. Aset Tetap Wakaf Permanen (Tanah/Bangunan) HARAM dialihkan/dikreditkan tanpa izin Istibdal.
        3. Penerimaan Wakaf Permanen tidak boleh dibebani langsung dengan pengeluaran/penyaluran.
        """
        allow_reclass = bool(self.env.context.get("allow_waqf_principal_reclass"))
        allow_istibdal = bool(self.env.context.get("allow_waqf_istibdal"))

        for move in self:
            if move.state != "posted" or move.reversed_entry_id:
                continue

            # 1. Permanent Net Asset Principal Lock (310100 / equity permanent)
            if not allow_reclass:
                debit_perm_equity = move.line_ids.filtered(
                    lambda l: l.debit > 0 and (
                        l.account_id.psak112_category == "net_asset_permanent"
                        or (l.account_id.account_type == "equity" and l.account_id.waqf_net_asset_type == "permanent")
                    )
                )
                if debit_perm_equity:
                    raise ValidationError(
                        _(
                            "[PELANGGARAN PRINSIP SYARIAH & PSAK 412]\n\n"
                            "Dana Pokok Wakaf Permanen (Aset Neto Terikat Permanen) HARAM berkurang "
                            "atau dijadikan sumber beban penyaluran/operasional!\n\n"
                            "Ayat Hukum & Standar:\n"
                            "- UU No. 41 Tahun 2004 Pasal 40: Harta benda wakaf yang sudah diwakafkan dilarang dijaminkan, disita, dihibahkan, dijual, diwariskan, dialihkan, atau diubah peruntukannya selain yang diikrarkan.\n"
                            "- PSAK 412 (112) Paragraf 26-28: Pokok wakaf permanen diakui sebagai Aset Neto Terikat Permanen dan tidak boleh tergerus beban penyaluran.\n\n"
                            "Penyaluran manfaat kepada Mauquf 'Alaih HANYA boleh dibiayai dari "
                            "Aset Neto Tidak Terikat (Surplus Bersih Hasil Pengelolaan & Pengembangan)."
                        )
                    )

            # 2. Permanent Fixed Asset Istibdal Lock (130100 / 130200 credit)
            if not allow_istibdal:
                credit_perm_asset = move.line_ids.filtered(
                    lambda l: l.credit > 0
                    and l.account_id.psak112_category in ("asset_land", "asset_building")
                    and l.account_id.waqf_net_asset_type == "permanent"
                )
                if credit_perm_asset:
                    raise ValidationError(
                        _(
                            "[PELANGGARAN UU NO. 41/2004 PASAL 40-41 - ISTIBDAL]\n\n"
                            "Aset Tetap Wakaf Permanen (Tanah/Bangunan) dilarang keras dijual, dialihkan, "
                            "atau dikreditkan dari pembukuan tanpa mekanisme Istibdal resmi seizin Menteri Agama & BWI."
                        )
                    )

            # 3. Permanent Receipt Expense Block
            debit_perm_receipt = move.line_ids.filtered(
                lambda l: l.debit > 0
                and l.account_id.psak112_category in ("receipt_waqf_cash_permanent", "receipt_waqf_noncash")
            )
            if debit_perm_receipt:
                expense_lines = move.line_ids.filtered(
                    lambda l: l.debit > 0 and (
                        l.account_id.psak112_category in (
                            "expense_distribution",
                            "expense_management",
                            "expense_nazhir_share",
                        )
                        or l.account_id.account_type in ("expense", "expense_direct_cost", "expense_depreciation")
                    )
                )
                if expense_lines:
                    raise ValidationError(
                        _(
                            "[PELANGGARAN PRINSIP SYARIAH & PSAK 412]\n\n"
                            "Penerimaan Pokok Wakaf Permanen tidak boleh dibebani langsung oleh biaya "
                            "operasional maupun beban penyaluran Mauquf 'Alaih."
                        )
                    )

    @api.model
    def _get_unrestricted_surplus_balance(self, company, date_to=None):
        """
        Menghitung saldo Aset Neto Tidak Terikat (Surplus Bersih Pengelolaan) yang tersedia
        untuk penyaluran dan hak nazhir hingga tanggal tertentu.
        """
        domain = [
            ("company_id", "=", company.id),
            ("move_id.state", "=", "posted"),
            ("account_id.psak112_category", "in", (
                "net_asset_unrestricted",
                "revenue_yield",
                "expense_nazhir_share",
                "expense_management",
                "expense_distribution",
            )),
        ]
        if date_to:
            domain.append(("date", "<=", date_to))

        lines = self.env["account.move.line"].search(domain)
        balance = 0.0
        for line in lines:
            cat = line.account_id.psak112_category
            if cat in ("net_asset_unrestricted", "revenue_yield"):
                balance += line.credit - line.debit
            else:
                balance -= line.debit - line.credit
        return balance


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    waqf_net_asset_type = fields.Selection(
        related="account_id.waqf_net_asset_type",
        string="Klasifikasi Aset Neto",
        store=True,
        readonly=True,
    )
    psak112_category = fields.Selection(
        related="account_id.psak112_category",
        string="Kategori PSAK 112",
        store=True,
        readonly=True,
    )
