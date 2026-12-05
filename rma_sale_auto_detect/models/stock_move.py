# Copyright 2025 ACSONE SA/NV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class StockMove(models.Model):
    _inherit = "stock.move"

    rma_returnable_uom_qty = fields.Float(
        compute="_compute_rma_returnable_uom_qty",
        string="RMA Returnable Quantity",
        digits="Product Unit of Measure",
        help="Quantity of this delivery move still eligible to be returned through RMA",
    )

    @api.depends(
        "rma_ids.state",
        "rma_ids.product_uom_qty",
        "quantity",
        "product_uom_qty",
        "state",
        "picking_type_id.code",
    )
    def _compute_rma_returnable_uom_qty(self):
        for move in self:
            if move.picking_type_id.code != "outgoing" or move.state != "done":
                move.rma_returnable_uom_qty = 0
                continue

            already_in_rma = sum(
                rma.product_uom._compute_quantity(rma.product_uom_qty, move.product_uom)
                for rma in move.rma_ids
                if rma.state != "cancelled"
            )
            # Base the returnable quantity on what was actually delivered, not
            # on the demand: the demand can be edited after the delivery is
            # done or be lower than the delivered quantity (over-delivery).
            move.rma_returnable_uom_qty = move.quantity - already_in_rma
