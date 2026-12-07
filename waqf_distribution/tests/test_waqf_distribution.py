# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestWaqfDistribution(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.program = cls.env.ref("waqf_distribution.program_education_scholarship")
        cls.beneficiary = cls.env["waqf.beneficiary"].create({
            "name": "Mustahiq Uji",
            "beneficiary_type": "individual",
            "identity_number": "3201234567890002",
        })
        cls.journal = cls.env["account.journal"].search(
            [("type", "in", ("bank", "cash")), ("company_id", "=", cls.company.id)],
            limit=1,
        )
        cls.exp_acc = cls.env.ref("l10n_id_waqf_psak112.account_5301_expense_distribution")
        cls.rev_acc = cls.env.ref("l10n_id_waqf_psak112.account_4201_revenue_yield")
        cls.cash_acc = cls.env.ref("l10n_id_waqf_psak112.account_1101_cash_waqf")

    def test_01_eligibility_and_surplus_guard(self):
        dist = self.env["waqf.distribution"].create({
            "program_id": self.program.id,
            "beneficiary_id": self.beneficiary.id,
            "amount": 1000000.0,
            "expense_account_id": self.exp_acc.id,
            "journal_id": self.journal.id,
            "disbursement_purpose": "Beasiswa Santri",
        })
        dist.action_review()
        with self.assertRaises(ValidationError):
            dist.action_approve()

        self.beneficiary.action_set_eligible()
        dist.action_approve()
        # Saldo surplus masih 0 -> harus ditolak
        with self.assertRaises(ValidationError):
            dist.action_disburse()

        # Tambah hasil pengelolaan wakaf 2.000.000
        gen_journal = self.env["account.journal"].search([("type", "=", "general"), ("company_id", "=", self.company.id)], limit=1)
        rev_move = self.env["account.move"].create({
            "journal_id": gen_journal.id,
            "date": fields.Date.today(),
            "line_ids": [
                (0, 0, {"account_id": self.cash_acc.id, "name": "Kas Hasil", "debit": 2000000.0, "credit": 0.0}),
                (0, 0, {"account_id": self.rev_acc.id, "name": "Hasil Kelola", "debit": 0.0, "credit": 2000000.0}),
            ],
        })
        rev_move.action_post()

        dist.action_disburse()
        self.assertEqual(dist.state, "disbursed")
        self.assertEqual(self.beneficiary.action_view_distributions()["res_model"], "waqf.distribution")
