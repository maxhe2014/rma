# Copyright 2025
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestRmaLinkFix(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Customer"})
        cls.product = cls.env["product.product"].create(
            {"name": "Test Product", "type": "product"}
        )
        cls.product2 = cls.env["product.product"].create(
            {"name": "Test Product 2", "type": "product"}
        )
        cls.operation = cls.env["rma.operation"].create({"name": "Link fix operation"})
        cls.reason = cls.env["rma.link.fix.reason"].create({"name": "Wrong delivery"})
        cls.loc_stock = cls.env.ref("stock.stock_location_stock")
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.loc_stock, 100
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product2, cls.loc_stock, 100
        )

    def _create_delivery(self, product, qty):
        sale_order = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "order_line": [
                    Command.create({"product_id": product.id, "product_uom_qty": qty})
                ],
            }
        )
        sale_order.action_confirm()
        picking = sale_order.picking_ids
        move = picking.move_ids
        move.quantity = qty
        move.picked = True
        move._action_done()
        self.assertEqual(picking.state, "done")
        return sale_order, picking, move

    def _create_rma(self, move, qty=1.0):
        return self.env["rma"].create(
            {
                "partner_id": self.partner.id,
                "product_id": move.product_id.id,
                "picking_id": move.picking_id.id,
                "move_id": move.id,
                "operation_id": self.operation.id,
                "product_uom_qty": qty,
            }
        )

    def _open_wizard(self, rma, picking, move):
        return self.env["rma.link.fix"].create(
            {
                "rma_id": rma.id,
                "picking_id": picking.id,
                "move_id": move.id,
                "reason_id": self.reason.id,
            }
        )

    def test_fix_links(self):
        order1, picking1, move1 = self._create_delivery(self.product, 5)
        order2, picking2, move2 = self._create_delivery(self.product, 3)
        rma = self._create_rma(move1)
        rma.action_confirm()
        wizard = self._open_wizard(rma, picking2, move2)
        self.assertEqual(wizard.returnable_qty, 3)
        wizard.action_confirm()
        self.assertEqual(rma.picking_id, picking2)
        self.assertEqual(rma.move_id, move2)
        self.assertEqual(rma.order_id, order2)
        self.assertEqual(rma.sale_line_id, move2.sale_line_id)
        self.assertEqual(rma.product_uom_qty, 1)
        self.assertEqual(rma.state, "confirmed")
        message = rma.message_ids.filtered(
            lambda m: "Links fixed" in (m.body or "")
        )[:1]
        self.assertTrue(message)
        self.assertIn(self.reason.name, message.body)
        # The notification is HTML: line breaks and arrows must not be escaped.
        self.assertNotIn("&lt;br", message.body)
        self.assertNotIn("&amp;rarr;", message.body)

    def test_fix_links_keeps_pending_receipt(self):
        order1, picking1, move1 = self._create_delivery(self.product, 5)
        order2, picking2, move2 = self._create_delivery(self.product, 3)
        rma = self._create_rma(move1)
        rma.action_confirm()
        rma.action_create_receipt()
        receipt = rma.reception_move_id.picking_id
        wizard = self._open_wizard(rma, picking2, move2)
        wizard.action_confirm()
        self.assertFalse(receipt.exists())
        self.assertFalse(rma.reception_move_id)
        self.assertEqual(rma.state, "confirmed")
        self.assertEqual(rma.move_id, move2)

    def test_fix_links_qty_not_returnable(self):
        order1, picking1, move1 = self._create_delivery(self.product, 5)
        order2, picking2, move2 = self._create_delivery(self.product, 1)
        rma = self._create_rma(move1)
        rma.action_confirm()
        other_rma = self._create_rma(move2)
        other_rma.action_confirm()
        wizard = self._open_wizard(rma, picking2, move2)
        self.assertEqual(wizard.returnable_qty, 0)
        with self.assertRaises(ValidationError):
            wizard.action_confirm()

    def test_fix_links_wrong_product(self):
        order1, picking1, move1 = self._create_delivery(self.product, 5)
        order2, picking2, move2 = self._create_delivery(self.product2, 3)
        rma = self._create_rma(move1)
        rma.action_confirm()
        wizard = self._open_wizard(rma, picking2, move2)
        with self.assertRaises(ValidationError):
            wizard.action_confirm()