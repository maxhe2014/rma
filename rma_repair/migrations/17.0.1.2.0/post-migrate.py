# Copyright 2026 metaodoo.com
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import SUPERUSER_ID, api

from odoo.addons.rma_repair.hooks import merge_repair_operations


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    merge_repair_operations(env)
