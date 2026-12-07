# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from datetime import timedelta
from odoo import fields
from odoo.tests.common import TransactionCase
from ..models.waqf_pledge import mask_wakif_name


class TestWaqfBwiCompliance(TransactionCase):
    def test_01_masking_and_registration_status(self):
        self.assertEqual(mask_wakif_name("H. Ahmad Ridlo"), "H. A**** R****")
        today = fields.Date.today()
        reg = self.env["waqf.nazhir.registration"].create({
            "name": "Yayasan Amal Produktif",
            "sk_bwi_number": "BWI/TEST/001",
            "issue_date": today - timedelta(days=30),
            "expiry_date": today + timedelta(days=30),
        })
        self.assertEqual(reg.status, "expiring_soon")

        comp = self.env["waqf.nazhir.competency"].create({
            "registration_id": reg.id,
            "name": "Nazhir Utama",
            "cwc_number": "CWC-2026-001",
            "bnsp_certificate_number": "BNSP-001",
            "skkni_scheme": "SS.006",
            "issue_date": today - timedelta(days=10),
            "expiry_date": today + timedelta(days=365),
        })
        self.assertEqual(comp.state, "active")

    def test_02_bwi_report_compilation_and_qr_token(self):
        wakif = self.env["res.partner"].create({"name": "Wakif Portal", "is_wakif": True})
        nazhir = self.env["res.partner"].create({"name": "Nazhir Portal", "is_company": True})
        pledge = self.env["waqf.pledge"].create({
            "partner_id": wakif.id,
            "nazhir_id": nazhir.id,
            "waqf_type_id": self.env.ref("waqf_core.waqf_type_cash").id,
            "waqf_nature": "perpetual",
            "amount_nominal": 2500000.0,
            "allotment_purpose": "Kemaslahatan Umat",
            "document_number": "AIW/BWI/001",
        })
        self.assertTrue(pledge.verification_token.startswith("WQF-"))
        self.assertEqual(len(pledge.verification_hash), 64)

        rpt = self.env["waqf.bwi.report"].create({"period_type": "annual"})
        rpt.action_compile_report()
        self.assertEqual(rpt.state, "compiled")
        rpt.action_approve()
        rpt.action_mark_submitted()
        self.assertEqual(rpt.state, "submitted")
