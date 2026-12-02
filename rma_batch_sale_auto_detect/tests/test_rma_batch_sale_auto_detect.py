# Copyright 2025 ACSONE SA/NV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import Form, tagged

from odoo.addons.rma_sale_auto_detect.tests.common import TestRmaSaleAutoDetectBase


@tagged("-at_install", "post_install")
class TestRmaBatchSaleAutoDetect(TestRmaSaleAutoDetectBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.batch = cls.env["rma.batch"].create({"partner_id": cls.partner.id})

    def _create_rma(self, partner, product, qty, operation):
        rma = super()._create_rma(partner, product, qty, operation)
        rma.batch_id = self.batch
        return rma

    def test_0(self):
        sale_order = self._create_and_confirm_sale_order(
            self.partner, [(self.product, 5)], 30
        )
        self._process_picking(sale_order.picking_ids, self.product, 5)
        rma = self._create_rma(self.partner, self.product, 5, self.operation)
        sale_order2 = self._create_and_confirm_sale_order(
            self.partner, [(self.product2, 5)], 60
        )
        self._process_picking(sale_order2.picking_ids, self.product2, 5)
        rma2 = self._create_rma(self.partner, self.product2, 5, self.operation)
        self.batch.action_ready()
        self.assertEqual(self.batch.state, "manual")
        self.assertTrue(rma.sale_line_id)
        self.assertFalse(rma2.sale_line_id)
        rma2.move_id = sale_order2.order_line.move_ids
        self.batch.action_ready()
        self.assertEqual(self.batch.state, "ready")

    def test_1(self):
        sale_order = self._create_and_confirm_sale_order(
            self.partner, [(self.product, 5)], 30
        )
        self._process_picking(sale_order.picking_ids, self.product, 5)
        rma = self._create_rma(self.partner, self.product, 5, self.operation)
        sale_order2 = self._create_and_confirm_sale_order(
            self.partner, [(self.product2, 5)], 30
        )
        self._process_picking(sale_order2.picking_ids, self.product2, 5)
        rma2 = self._create_rma(self.partner, self.product2, 5, self.operation)
        self.batch.action_ready()
        self.assertEqual(self.batch.state, "ready")
        self.assertTrue(rma.sale_line_id)
        self.assertTrue(rma2.sale_line_id)

    def test_onchange_order_id(self):
        """Changing the sale order must clear the product outside the batch view,
        but keep it when the ignore_onchange_order_id context is set (batch view)."""
        sale_order = self._create_and_confirm_sale_order(
            self.partner, [(self.product, 2)], 0
        )
        form = Form(self.env["rma"])
        form.partner_id = self.partner
        form.product_id = self.product
        form.order_id = sale_order
        self.assertFalse(form.product_id)
        form = Form(self.env["rma"].with_context(ignore_onchange_order_id=True))
        form.partner_id = self.partner
        form.product_id = self.product
        form.order_id = sale_order
        self.assertEqual(form.product_id, self.product)

    def test_mixed_operations(self):
        """A batch can contain RMAs with different operations: the auto detect
        must sort each RMA with its own operation instead of crashing."""
        other_operation = self.env["rma.operation"].create(
            {
                "name": "Recent first",
                "return_eligibility_days": 30,
                "return_eligibility_order": "recent_first",
            }
        )
        sale_order = self._create_and_confirm_sale_order(
            self.partner, [(self.product, 3)], 30
        )
        self._process_picking(sale_order.picking_ids, self.product, 3)
        sale_order2 = self._create_and_confirm_sale_order(
            self.partner, [(self.product2, 4)], 30
        )
        self._process_picking(sale_order2.picking_ids, self.product2, 4)
        rma = self._create_rma(self.partner, self.product, 3, self.operation)
        rma2 = self._create_rma(self.partner, self.product2, 4, other_operation)
        self.batch.action_ready()
        self.assertEqual(self.batch.state, "ready")
        self.assertTrue(rma.sale_line_id)
        self.assertTrue(rma2.sale_line_id)
