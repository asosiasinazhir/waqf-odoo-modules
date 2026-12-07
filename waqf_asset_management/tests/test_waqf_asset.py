# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestWaqfAsset(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wakif = cls.env["res.partner"].create({"name": "Wakif Tanah", "is_wakif": True})
        cls.nazhir = cls.env["res.partner"].create({"name": "Nazhir Aset", "is_company": True})

    def test_01_auto_register_and_perpetual_protection(self):
        pledge = self.env["waqf.pledge"].create({
            "partner_id": self.wakif.id,
            "nazhir_id": self.nazhir.id,
            "waqf_type_id": self.env.ref("waqf_core.waqf_type_land").id,
            "waqf_nature": "perpetual",
            "estimated_value": 250000000.0,
            "land_area_m2": 500.0,
            "allotment_purpose": "Masjid & Sekolah",
            "document_number": "AIW/LAND/001",
            "auto_register_asset": True,
        })
        pledge.action_verify_legal()
        pledge.action_approve_nazhir()
        pledge.action_issue_aiw()
        self.assertEqual(pledge.asset_count, 1)

        asset = pledge.asset_ids[0]
        with self.assertRaises(ValidationError):
            asset.unlink()
        with self.assertRaises(ValidationError):
            asset.write({"active": False})

        insp = self.env["waqf.asset.inspection"].create({
            "asset_id": asset.id,
            "condition_observed": "fair",
            "findings": "Perlu pengecatan pagar",
        })
        self.assertEqual(asset.asset_condition, "fair")
        insp.action_mark_completed()
        self.assertEqual(insp.action_status, "completed")
