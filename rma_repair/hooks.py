# Copyright 2026 metaodoo.com
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def merge_repair_operations(env):
    """Keep the original ``rma.rma_operation_return`` record as the single
    "repair and return to customer" operation.

    The record is kept (instead of creating a new one) so existing RMAs keep
    their ``operation_id``.  The former duplicate operation
    ``rma_operation_repair_return_customer`` is removed if it still exists.
    """
    old = env.ref("rma.rma_operation_return", raise_if_not_found=False)
    if not old:
        return

    new = env.ref(
        "rma_repair.rma_operation_repair_return_customer",
        raise_if_not_found=False,
    )
    if new:
        # Defensive: move any RMA still using the duplicate to the survivor
        # before removing it.
        env["rma"].search([("operation_id", "=", new.id)]).write(
            {"operation_id": old.id}
        )
        new.unlink()
        env["ir.model.data"].search(
            [
                ("module", "=", "rma_repair"),
                ("name", "=", "rma_operation_repair_return_customer"),
            ]
        ).unlink()

    # Source value (en_US) and Chinese translation.
    old.with_context(lang="en_US").name = "Repair and return to customer"
    old.with_context(lang="zh_CN").name = "维修后退回客户"

    old.write(
        {
            "action_create_receipt": "automatic_on_confirm",
            "action_create_repair": "automatic_on_confirm",
            "action_create_delivery": "manual_after_receipt",
        }
    )


def post_init_hook(env):
    merge_repair_operations(env)
