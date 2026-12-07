# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestPsak112(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.journal = cls.env["account.journal"].search(
            [("type", "=", "general"), ("company_id", "=", cls.company.id)],
            limit=1,
        )
        cls.acc_cash = cls.env.ref("l10n_id_waqf_psak112.account_1101_cash_waqf")
        cls.acc_land = cls.env.ref("l10n_id_waqf_psak112.account_1301_land_waqf")
        cls.acc_perm_net = cls.env.ref("l10n_id_waqf_psak112.account_3101_net_asset_permanent")
        cls.acc_yield = cls.env.ref("l10n_id_waqf_psak112.account_4201_revenue_yield")
        cls.acc_nazhir_exp = cls.env.ref("l10n_id_waqf_psak112.account_5101_nazhir_share")
        cls.acc_nazhir_pay = cls.env.ref("l10n_id_waqf_psak112.account_2102_nazhir_payable")
        cls.wakif = cls.env["res.partner"].create({"name": "Wakif Uji", "is_wakif": True})
        cls.nazhir = cls.env["res.partner"].create({"name": "Nazhir Uji", "is_company": True})

    def test_01_shariah_principal_and_istibdal_locks(self):
        # Debit Pokok Permanen harus diblokir
        move = self.env["account.move"].create({
            "journal_id": self.journal.id,
            "date": fields.Date.today(),
            "line_ids": [
                (0, 0, {"account_id": self.acc_perm_net.id, "name": "Debit Pokok", "debit": 1000000.0, "credit": 0.0}),
                (0, 0, {"account_id": self.acc_cash.id, "name": "Kredit Kas", "debit": 0.0, "credit": 1000000.0}),
            ],
        })
        with self.assertRaises(ValidationError):
            move.action_post()

        # Kredit Tanah Wakaf tanpa izin Istibdal harus diblokir
        move_land_out = self.env["account.move"].create({
            "journal_id": self.journal.id,
            "date": fields.Date.today(),
            "line_ids": [
                (0, 0, {"account_id": self.acc_cash.id, "name": "Kas", "debit": 1000000.0, "credit": 0.0}),
                (0, 0, {"account_id": self.acc_land.id, "name": "Jual Tanah", "debit": 0.0, "credit": 1000000.0}),
            ],
        })
        with self.assertRaises(ValidationError):
            move_land_out.action_post()

    def test_02_auto_journal_pledge_and_balance_sheet(self):
        pledge = self.env["waqf.pledge"].create({
            "partner_id": self.wakif.id,
            "nazhir_id": self.nazhir.id,
            "waqf_type_id": self.env.ref("waqf_core.waqf_type_cash").id,
            "waqf_nature": "perpetual",
            "amount_nominal": 10000000.0,
            "allotment_purpose": "Ekonomi Umat",
            "document_number": "AIW/PSAK/001",
            "auto_post_journal": True,
        })
        pledge.action_verify_legal()
        pledge.action_approve_nazhir()
        pledge.action_issue_aiw()
        self.assertTrue(pledge.move_id)
        self.assertEqual(pledge.move_id.state, "posted")

        wiz = self.env["waqf.psak112.report.wizard"].create({"report_type": "financial_position"})
        pos = wiz.get_report_data()["position"]
        self.assertAlmostEqual(pos["total_aset"], pos["total_liab_neto"], places=2)

    def test_03_nazhir_10_percent_cap(self):
        share = self.env["waqf.nazhir.share"].create({
            "gross_yield": 10000000.0,
            "direct_expenses": 2000000.0,
            "actual_nazhir_share": 800000.0,
            "journal_id": self.journal.id,
            "nazhir_expense_account_id": self.acc_nazhir_exp.id,
            "nazhir_payable_account_id": self.acc_nazhir_pay.id,
        })
        with self.assertRaises(ValidationError):
            share.write({"actual_nazhir_share": 900000.0})
        share.action_fetch_financial_data()
        share.write({"gross_yield": 10000000.0, "direct_expenses": 2000000.0, "actual_nazhir_share": 800000.0})
        share.action_verify()
        share.action_post_journal()
        self.assertEqual(share.state, "posted")
