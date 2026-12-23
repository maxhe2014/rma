# Copyright 2025
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def migrate(cr, version):
    if not version:
        return
    # Draft wizards of previous versions reference ``rma.finalization`` reasons
    # while the reason is now a dedicated ``rma.link.fix.reason`` model. Those
    # values cannot satisfy the new foreign key, and a mandatory field cannot be
    # added on existing rows either. The wizard is a transient model: the link
    # corrections have already been applied and notified, so pending drafts can
    # safely be dropped before the schema is updated.
    cr.execute("DELETE FROM rma_link_fix")