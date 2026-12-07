# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class WaqfPledge(models.Model):
    _inherit = "waqf.pledge"

    auto_register_asset = fields.Boolean(
        string="Otomatis Daftarkan Aset Fisik",
        default=True,
        help="Jika aktif, aset fisik wakaf (tanah/bangunan/kendaraan) otomatis dibuat di modul Penjagaan Aset saat AIW terbit.",
    )
    asset_ids = fields.One2many(
        comodel_name="waqf.asset",
        inverse_name="pledge_id",
        string="Aset Fisik Terdaftar",
    )
    asset_count = fields.Integer(
        string="Jumlah Aset Fisik",
        compute="_compute_asset_count",
    )

    @api.depends("asset_ids")
    def _compute_asset_count(self):
        for rec in self:
            rec.asset_count = len(rec.asset_ids)

    def _map_asset_type(self):
        code = self.waqf_type_id.code or ""
        mapping = {
            "WQF-LAND": "land",
            "WQF-BLD": "building",
            "WQF-VEH": "vehicle",
        }
        return mapping.get(code, "other")

    def action_register_physical_asset(self):
        """Mendaftarkan aset fisik wakaf ke inventaris Penjagaan Aset BPN dari AIW/APAIW."""
        self.ensure_one()
        if self.state != "issued":
            raise UserError(_("Aset fisik hanya dapat didaftarkan setelah AIW/APAIW berstatus Terbit."))
        if self.waqf_category == "movable_cash":
            raise UserError(_("Ikrar bertipe Wakaf Uang tidak didaftarkan sebagai aset fisik."))
        if self.asset_ids:
            raise UserError(_("Aset fisik untuk AIW/APAIW %s sudah terdaftar.") % self.name)

        asset_vals = {
            "name": f"{self.waqf_type_id.name} - {self.partner_id.name} ({self.document_number or self.name})",
            "asset_type": self._map_asset_type(),
            "waqf_nature": self.waqf_nature,
            "pledge_id": self.id,
            "partner_id": self.partner_id.id,
            "land_area": self.land_area_m2,
            "building_area": self.building_area_m2,
            "acquisition_value": self.estimated_value,
            "current_appraised_value": self.estimated_value,
            "street": self.asset_location,
            "legal_status": "aiw_in_process",
            "company_id": self.company_id.id,
            "currency_id": self.currency_id.id,
        }
        asset = self.env["waqf.asset"].create(asset_vals)
        self.message_post(body=_("Aset fisik wakaf otomatis terdaftar pada Inventaris Aset: %s (%s).") % (asset.name, asset.code))
        return asset

    def action_issue_aiw(self):
        res = super().action_issue_aiw()
        for rec in self:
            if rec.waqf_category != "movable_cash" and rec.auto_register_asset and not rec.asset_ids:
                rec.action_register_physical_asset()
        return res

    def action_view_assets(self):
        self.ensure_one()
        return {
            "name": _("Aset Fisik Wakaf: %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "waqf.asset",
            "view_mode": "list,form",
            "domain": [("pledge_id", "=", self.id)],
            "context": {"default_pledge_id": self.id},
        }
