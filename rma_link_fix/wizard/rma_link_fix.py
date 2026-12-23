# Copyright 2025
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import float_compare


class RmaLinkFix(models.TransientModel):
    _name = "rma.link.fix"
    _description = "Fix RMA Links"

    rma_id = fields.Many2one(
        comodel_name="rma",
        string="RMA",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    partner_id = fields.Many2one(related="rma_id.partner_id", readonly=True)
    rma_state = fields.Selection(related="rma_id.state", readonly=True)
    product_id = fields.Many2one(related="rma_id.product_id", readonly=True)
    product_uom = fields.Many2one(
        related="rma_id.product_uom", string="RMA UoM", readonly=True
    )
    product_uom_qty = fields.Float(
        related="rma_id.product_uom_qty",
        string="RMA Quantity",
        readonly=True,
        digits="Product Unit of Measure",
    )
    current_picking_id = fields.Many2one(
        related="rma_id.picking_id",
        string="Current Origin Delivery",
        readonly=True,
    )
    current_move_id = fields.Many2one(
        related="rma_id.move_id",
        string="Current Origin Move",
        readonly=True,
    )
    current_order_id = fields.Many2one(
        related="rma_id.order_id",
        string="Current Sale Order",
        readonly=True,
    )
    reception_move_id = fields.Many2one(
        related="rma_id.reception_move_id",
        string="Current Receipt Move",
        readonly=True,
    )
    picking_id = fields.Many2one(
        comodel_name="stock.picking",
        string="New Origin Delivery",
        required=True,
        domain=[
            ("state", "=", "done"),
            ("picking_type_id.code", "=", "outgoing"),
        ],
        help="Done outgoing transfer that actually delivered the goods.",
    )
    move_id = fields.Many2one(
        comodel_name="stock.move",
        string="New Origin Move",
        required=True,
        domain="["
        "    ('picking_id', '=', picking_id),"
        "    ('picking_id', '!=', False),"
        "    ('state', '=', 'done'),"
        "]",
        help="Done move of the selected delivery that contains the returned product.",
    )
    sale_order_id = fields.Many2one(
        related="move_id.sale_line_id.order_id",
        string="New Sale Order",
        readonly=True,
    )
    move_product_id = fields.Many2one(
        related="move_id.product_id",
        string="Delivered Product",
        readonly=True,
    )
    move_product_uom = fields.Many2one(
        related="move_id.product_uom",
        string="Delivered UoM",
        readonly=True,
    )
    move_qty = fields.Float(
        related="move_id.quantity",
        string="Delivered Quantity",
        readonly=True,
        digits="Product Unit of Measure",
    )
    returnable_qty = fields.Float(
        compute="_compute_returnable_qty",
        string="Available Returnable Quantity",
        digits="Product Unit of Measure",
        help="Quantity of the selected move that is not already used by other "
        "non cancelled RMAs.",
    )
    reason_id = fields.Many2one(
        comodel_name="rma.link.fix.reason",
        string="Reason",
        required=True,
        ondelete="restrict",
    )

    @api.depends("move_id", "move_id.rma_ids", "rma_id", "rma_id.product_uom_qty")
    def _compute_returnable_qty(self):
        for wizard in self:
            move = wizard.move_id
            if not move:
                wizard.returnable_qty = 0.0
                continue
            used_qty = sum(
                rma.product_uom._compute_quantity(rma.product_uom_qty, move.product_uom)
                for rma in move.rma_ids
                if rma != wizard.rma_id and rma.state != "cancelled"
            )
            wizard.returnable_qty = move.quantity - used_qty

    def _check_links(self):
        self.ensure_one()
        rma = self.rma_id
        picking = self.picking_id
        move = self.move_id
        if picking.state != "done" or picking.picking_type_id.code != "outgoing":
            raise ValidationError(
                _("The origin delivery must be a done outgoing transfer.")
            )
        if move.picking_id != picking:
            raise ValidationError(
                _("The selected move does not belong to the selected delivery.")
            )
        if move.state != "done":
            raise ValidationError(_("The selected move must be done."))
        if move.product_id != rma.product_id:
            raise ValidationError(
                _(
                    "The product of the selected move (%(move_product)s) is "
                    "different from the product of the RMA (%(rma_product)s)."
                )
                % {
                    "move_product": move.product_id.display_name,
                    "rma_product": rma.product_id.display_name,
                }
            )
        rma_qty = rma.product_uom._compute_quantity(
            rma.product_uom_qty, move.product_uom
        )
        precision = self.env["decimal.precision"].precision_get(
            "Product Unit of Measure"
        )
        if float_compare(rma_qty, self.returnable_qty, precision_digits=precision) > 0:
            raise ValidationError(
                _(
                    "The RMA quantity (%(rma_qty)s %(rma_uom)s) exceeds the "
                    "quantity still returnable on the selected delivery "
                    "(%(returnable_qty)s %(move_uom)s)."
                )
                % {
                    "rma_qty": rma_qty,
                    "rma_uom": rma.product_uom.name,
                    "returnable_qty": self.returnable_qty,
                    "move_uom": move.product_uom.name,
                }
            )
        return rma_qty

    def action_confirm(self):
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(
                _("Only administrators can change the links of an RMA.")
            )
        rma = self.rma_id
        rma_qty = self._check_links()

        old_state = rma.state
        old_picking = rma.picking_id
        old_move = rma.move_id
        old_order = rma.order_id
        old_location = rma.location_id
        reception = rma.reception_move_id
        receipt_done = bool(reception) and reception.state == "done"
        notes = []

        # A receipt that is not done yet is meaningless once the origin delivery
        # changes: drop it so that it can be recreated from the new delivery.
        if reception and not receipt_done:
            notes.append(
                _("The pending receipt %s has been deleted.")
                % reception.picking_id.name
            )
            reception.picking_id.unlink()
        elif receipt_done:
            notes.append(
                _(
                    "The goods were already received with %s: check that the "
                    "stock operations still match the new delivery."
                )
                % reception.picking_id.name
            )
        if rma.delivery_move_ids:
            notes.append(
                _(
                    "The RMA already has delivery moves (%s): check them against "
                    "the new delivery."
                )
                % ", ".join(rma.delivery_move_ids.mapped("reference"))
            )
        if rma.refund_id:
            notes.append(
                _("The RMA is already linked to the refund %s.") % rma.refund_id.name
            )

        # picking_id triggers the recomputation of move_id and of the product
        # fields, so write in steps and flush in between.
        rma.write({"picking_id": self.picking_id.id})
        rma.flush_recordset()
        rma.write({"move_id": self.move_id.id})
        rma.flush_recordset()
        vals = {
            "product_id": self.move_id.product_id.id,
            "product_uom": self.move_id.product_uom.id,
            "product_uom_qty": rma_qty,
            "order_id": self.move_id.sale_line_id.order_id.id or False,
            "state": old_state,
            "has_sale_auto_detect_issue": False,
            "sale_auto_detect_note": False,
        }
        if receipt_done:
            # The goods are physically in the current RMA location: keep it.
            vals["location_id"] = old_location.id
        rma.write(vals)

        body = Markup(
            _(
                "Links fixed by %(user)s.<br/>"
                "Origin delivery: %(old_picking)s &rarr; %(new_picking)s<br/>"
                "Origin move: %(old_move)s &rarr; %(new_move)s<br/>"
                "Sale order: %(old_order)s &rarr; %(new_order)s<br/>"
                "Reason: %(reason)s"
            )
        ) % {
            "user": self.env.user.name,
            "old_picking": old_picking.name or _("None"),
            "new_picking": self.picking_id.name,
            "old_move": old_move.reference or _("None"),
            "new_move": self.move_id.reference,
            "old_order": old_order.name or _("None"),
            "new_order": self.move_id.sale_line_id.order_id.name or _("None"),
            "reason": self.reason_id.name,
        }
        if notes:
            body += Markup("<br/>") + Markup("<br/>").join(
                Markup("<strong>%s</strong>") % note for note in notes
            )
        rma.message_post(body=body)
        return {"type": "ir.actions.client", "tag": "reload"}