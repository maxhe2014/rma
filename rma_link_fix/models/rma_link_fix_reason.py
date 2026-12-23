# Copyright 2025
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class RmaLinkFixReason(models.Model):
    _name = "rma.link.fix.reason"
    _description = "RMA Link Fix Reason"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)