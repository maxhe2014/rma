# Copyright 2026 metaodoo.com
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase


class TestRmaOperationMerge(TransactionCase):
    def test_repair_operation_merged(self):
        old = self.env.ref("rma.rma_operation_return")
        self.assertEqual(old.name, "Repair and return to customer")
        self.assertEqual(old.with_context(lang="zh_CN").name, "维修后退回客户")
        self.assertEqual(old.action_create_repair, "automatic_on_confirm")
        self.assertFalse(
            self.env.ref(
                "rma_repair.rma_operation_repair_return_customer",
                raise_if_not_found=False,
            )
        )
