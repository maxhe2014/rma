# Copyright 2026 Maxhe2014 <286522352@qq.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase


class TestRmaFinish(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "RMA finish customer"})
        cls.product = cls.env["product.product"].create(
            {"name": "RMA finish product", "type": "product"}
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        # Receipt + refund, but no "return to customer" step: ``can_be_returned``
        # is always False for this operation.
        cls.operation = cls.env["rma.operation"].create(
            {
                "name": "Receipt and refund without return",
                "action_create_receipt": "automatic_on_confirm",
                "action_create_delivery": False,
                "action_create_refund": "manual_after_receipt",
            }
        )

    def _create_rma(self, receive=True):
        rma = self.env["rma"].create(
            {
                "partner_id": self.partner.id,
                "product_id": self.product.id,
                "product_uom_qty": 1.0,
                "product_uom": self.product.uom_id.id,
                "operation_id": self.operation.id,
                "location_id": self.warehouse.rma_loc_id.id,
                "company_id": self.env.company.id,
            }
        )
        rma.action_confirm()
        if receive:
            rma.reception_move_id.quantity = rma.product_uom_qty
            rma.reception_move_id.picking_id.button_validate()
        return rma

    def test_finish_without_return_option(self):
        """An operation without a return step must still be finishable."""
        rma = self._create_rma()
        self.assertFalse(rma.can_be_returned)
        self.assertTrue(rma.manual_finish_allowed)

        action = rma.action_finish()

        self.assertEqual(action["res_model"], "rma.finalization.wizard")

    def test_finish_requires_reception(self):
        """The reception guard is kept."""
        rma = self._create_rma(receive=False)

        with self.assertRaisesRegex(
            ValidationError, "The reception must be done before finishing this rma"
        ):
            rma.action_finish()

    def test_finalization_wizard_finishes_rma(self):
        rma = self._create_rma()
        reason = self.env["rma.finalization"].create({"name": "Test void reason"})
        wizard = (
            self.env["rma.finalization.wizard"]
            .with_context(active_id=rma.id, active_ids=rma.ids)
            .create({"finalization_id": reason.id})
        )

        wizard.action_finish()

        self.assertEqual(rma.state, "finished")
        self.assertEqual(rma.finalization_id, reason)
