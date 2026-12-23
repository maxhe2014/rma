# Copyright 2025
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "RMA Link Fix",
    "summary": "Let administrators correct the sale order and delivery of an RMA",
    "version": "17.0.1.2.1",
    "category": "RMA",
    "license": "AGPL-3",
    "depends": ["rma_sale", "rma_sale_auto_detect"],
    "data": [
        "security/ir.model.access.csv",
        "data/rma_link_fix_reason_data.xml",
        "wizard/rma_link_fix_views.xml",
        "views/rma_link_fix_reason_views.xml",
        "views/rma_views.xml",
    ],
    "installable": True,
}