# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestWaqfInvestment(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lks = cls.env.ref("waqf_investment.lks_pwu_bsi")
        cls.wakif = cls.env["res.partner"].create({"name": "Wakif CWLS", "is_wakif": True})
        cls.bank_journal = cls.env["account.journal"].search(
            [("type", "in", ("bank", "general")), ("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.lks.journal_id = cls.bank_journal

    def test_01_mdr_100_percent_and_subledger_hash(self):
        with self.assertRaises(ValidationError):
            self.env["waqf.cash.receipt"].create({
                "lks_pwu_id": self.lks.id,
                "partner_id": self.wakif.id,
                "gross_amount": 1000000.0,
                "mdr_fee_amount": 5000.0,
                "subsidize_mdr": False,
            })

        receipt = self.env["waqf.cash.receipt"].create({
            "lks_pwu_id": self.lks.id,
            "partner_id": self.wakif.id,
            "allotment_purpose": "Wakaf Uang Produktif",
            "gross_amount": 1000000.0,
            "mdr_fee_amount": 5000.0,
            "subsidize_mdr": True,
            "batch_reference": "BATCH-001",
        })
        self.assertEqual(len(receipt.subledger_hash), 64)
        receipt.action_identify()
        receipt.action_verify()
        receipt.action_post()
        self.assertEqual(receipt.state, "posted")
        self.assertAlmostEqual(sum(receipt.move_id.line_ids.mapped("debit")), 1005000.0, places=2)

    def test_02_investment_yield_and_redemption(self):
        inv = self.env["waqf.investment"].create({
            "title": "CWLS SWR-TEST",
            "instrument_type": "cwls",
            "lks_pwu_id": self.lks.id,
            "principal_amount": 50000000.0,
            "placement_date": fields.Date.today(),
            "cash_journal_id": self.bank_journal.id,
        })
        inv.action_approve()
        inv.action_activate()
        yld = self.env["waqf.investment.yield"].create({
            "investment_id": inv.id,
            "gross_amount": 500000.0,
            "journal_id": self.bank_journal.id,
        })
        yld.action_post()
        self.assertEqual(inv.total_yield_realized, 500000.0)
        inv.action_redeem()
        self.assertEqual(inv.state, "redeemed")
