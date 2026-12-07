# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestWaqfCore(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wakif = cls.env["res.partner"].create({
            "name": "H. Ahmad Wakif",
            "is_wakif": True,
            "wakif_type": "individual",
            "nik": "3171234567890001",
        })
        cls.nazhir = cls.env["res.partner"].create({
            "name": "Nazhir Amal Produktif",
            "is_company": True,
        })
        cls.cash_type = cls.env.ref("waqf_core.waqf_type_cash")

    def test_01_wakif_nik_and_currency(self):
        self.assertTrue(self.wakif.waqf_currency_id)
        with self.assertRaises(ValidationError):
            self.env["res.partner"].create({
                "name": "Invalid NIK Wakif",
                "is_wakif": True,
                "wakif_type": "individual",
                "nik": "12345",
            })

    def test_02_pledge_state_guards_and_unlink(self):
        pledge = self.env["waqf.pledge"].create({
            "partner_id": self.wakif.id,
            "nazhir_id": self.nazhir.id,
            "waqf_type_id": self.cash_type.id,
            "waqf_nature": "perpetual",
            "amount_nominal": 5000000.0,
            "allotment_purpose": "Beasiswa Tahfidz",
            "document_number": "AIW/TEST/001",
        })
        with self.assertRaises(ValidationError):
            pledge.action_approve_nazhir()
        pledge.action_verify_legal()
        pledge.action_approve_nazhir()
        pledge.action_issue_aiw()
        self.assertEqual(pledge.state, "issued")
        with self.assertRaises(ValidationError):
            pledge.action_cancel()
        with self.assertRaises(ValidationError):
            pledge.unlink()
