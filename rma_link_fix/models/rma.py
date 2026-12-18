# Copyright 2025
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import _, models


class Rma(models.Model):
    _inherit = "rma"

    def action_open_link_fix(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Fix Links"),
            "res_model": "rma.link.fix",
            "view_mode": "form",
            "target": "new",
            "context": {"default_rma_id": self.id},
        }