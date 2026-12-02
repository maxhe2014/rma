# rma 模块群功能说明（Odoo 17.0）

> 仓库：`maxhe2014/rma`，fork 自 OCA/rma 的 `17.0` 分支。本文依据仓库内现有代码整理：各
> 模块 `__manifest__.py`、`models/`、`views/`、`wizard/`、`data/`、`security/` 与
> `readme/` 片段。许可证：AGPL-3（部分模块可单独授权，见各自 `__manifest__.py` 的
> `license` 键）。

---

## 1. 模块总览

本仓库是一个 **RMA（Return Merchandise Authorization，退货授权）** 模块族，共 8 个业务模
块，围绕「客户把货退回来 → 收进 RMA 库位 → 退款 / 换货 / 退回客户 / 转维修 → 结束」这条
主线分层扩展。

| 模块                                                        | 版本       | 直接依赖                            | 一句话作用                                                                     |
| ----------------------------------------------------------- | ---------- | ----------------------------------- | ------------------------------------------------------------------------------ |
| [`rma`](rma/)                                               | 17.0.3.4.0 | `stock_account`                     | 核心：RMA 单据、状态机、收货/退款/换货/退回/拆分/结束，库存与门户集成          |
| [`product_warranty`](product_warranty/)                     | 17.0.1.0.0 | `sale_management`                   | 在产品和供应商上记录保修时长、退货地址、退货说明（**不依赖 rma**，可单独使用） |
| [`rma_sale`](rma_sale/)                                     | 17.0.2.1.0 | `rma`, `sale_stock`                 | 把 RMA 与销售订单/销售行关联，从销售单或门户发起退货                           |
| [`rma_lot`](rma_lot/)                                       | 17.0.1.1.0 | `rma`, `stock_picking_return_lot`   | 按批次/序列号（Lot/Serial）管理退货，收货时锁定具体批次                        |
| [`rma_repair`](rma_repair/)                                 | 17.0.1.0.2 | `rma_lot`, `repair`                 | 从 RMA 生成维修单，维修不成功再走退款/换货                                     |
| [`rma_sale_auto_detect`](rma_sale_auto_detect/)             | 17.0.1.0.2 | `rma_sale`                          | 按「可退期限 + 已交付数量」自动把 RMA 匹配到原始销售出库移动                   |
| [`rma_batch`](rma_batch/)                                   | 17.0.1.0.0 | `rma`                               | 把一次退货中的多张 RMA 装进「批次」，统一确认/取消/跟踪                        |
| [`rma_batch_sale_auto_detect`](rma_batch_sale_auto_detect/) | 17.0.1.0.0 | `rma_batch`, `rma_sale_auto_detect` | 在批次层面批量执行自动匹配，匹配失败的批次落到 «Manual Treatment» 状态         |

### 1.1 依赖树

```
stock_account
└── rma ──────────────────────────────┬── rma_sale (sale_stock)
    │                                 │   └── rma_sale_auto_detect
    │                                 │       └── rma_batch_sale_auto_detect
    │                                 └── rma_batch
    └── rma_lot (stock_picking_return_lot)
        └── rma_repair (repair)

sale_management
└── product_warranty        ← 与本族其余模块无依赖关系
```

### 1.2 组合安装建议

| 场景                               | 建议安装                                                                 |
| ---------------------------------- | ------------------------------------------------------------------------ |
| 只要最基础的退货流程               | `rma`                                                                    |
| 退货要和销售单挂钩（绝大多数业务） | `rma` + `rma_sale`                                                       |
| 需要追溯批次/序列号                | 再加 `rma_lot`                                                           |
| 退货后要维修                       | 再加 `rma_repair`                                                        |
| 客户一次退多个产品、且来自多张订单 | 再加 `rma_batch` + `rma_sale_auto_detect` + `rma_batch_sale_auto_detect` |
| 只是想要保修期字段                 | 单独装 `product_warranty`                                                |

---

## 2. 核心模块 `rma`

### 2.1 定位

`rma` 是 `application: True` 的独立应用（菜单顶层为 **RMA**）。它把退货当作一张可跟踪的
业务单据来管理，并把「退货收货」「退款」「给客户补发货」三类库存/财务动作都落到 Odoo 标
准调拨与发票上。

RMA 的创建入口：

1. **手工新建**：`RMA > Orders > New`。
2. **从发货单退回**：发货单点 _Return_，在退回向导里勾选 _Create RMAs_。
3. **从收件邮箱创建**：RMA Team 配置 Email Alias 后，邮件自动建单（需外部邮件服务器）。

### 2.2 数据模型

| 模型               | 说明                                                                         |
| ------------------ | ---------------------------------------------------------------------------- |
| `rma`              | RMA 主单据，继承 `mail.thread` / `portal.mixin` / `mail.activity.mixin`      |
| `rma.operation`    | 请求的操作类型（Replace / Repair / Refund…），**每个操作类型决定自动化程度** |
| `rma.team`         | RMA 团队，继承 `mail.alias.mixin`，用于分派、订阅通知、邮件建单              |
| `rma.tag`          | 标签，`is_public` 控制客户在门户是否可见                                     |
| `rma.finalization` | 手动结束 RMA 时可选的原因                                                    |

### 2.3 状态机

`rma.state` 共 11 个状态：

| 状态         | 技术名                | 进入方式                                                                |
| ------------ | --------------------- | ----------------------------------------------------------------------- |
| 草稿         | `draft`               | 新建；或从「已取消」点 _Set to draft_                                   |
| 已确认       | `confirmed`           | 点 _Confirm_（校验必填字段；按操作类型可自动生成收货单/换货单/退款单）  |
| 已收货       | `received`            | RMA 收货移动完成（`stock.move._action_done` 回调）                      |
| 等待退回客户 | `waiting_return`      | 点 _Return to customer_ 并经向导生成出库单后                            |
| 等待换货     | `waiting_replacement` | 点 _Replace_ 并经向导生成出库单后                                       |
| 已退款       | `refunded`            | 退款单生成时即置位（`action_refund` 直接写入）                          |
| 已退回客户   | `returned`            | 关联出库移动全部完成、待完成数量 ≤ 0                                    |
| 已换货       | `replaced`            | 关联换货出库全部完成                                                    |
| 已结束       | `finished`            | 点 _Finish_（可配置为需填结束原因），或操作类型无需后续动作时自动可结束 |
| 已锁定       | `locked`              | 点 _Lock_（仅 `received` / `waiting_*` 且仍有待完成数量时可用）         |
| 已取消       | `cancelled`           | 点 _Cancel_（同时取消关联的收货/出库移动）                              |

状态流转主链：

```
draft ──confirm──▶ confirmed ──收货完成──▶ received ──┬── refund ──▶ refunded
                                                      ├── return ──▶ waiting_return ──出货完成──▶ returned
                                                      ├── replace ─▶ waiting_replacement ──出货完成──▶ replaced
                                                      └── finish ──▶ finished
任一状态 ──cancel──▶ cancelled ──draft──▶ draft
received / waiting_* ──lock──▶ locked ──unlock──▶ received
```

> 能否显示某个按钮由 `can_be_refunded` / `can_be_returned` / `can_be_replaced` /
> `can_be_split` / `can_be_locked` / `can_be_finished` 这组 compute 字段控制，**本质取决
> 于「操作类型配置的时机」与「剩余数量」**。

### 2.4 关键字段

通用：`name`（序列号，默认 `RMA` + 4 位，按公司独立）、`origin`（源单据）
、`date`、`deadline`、`user_id`（负责人）、`team_id`、`tag_ids`、`partner_id` /
`partner_shipping_id` / `partner_invoice_id`、`company_id`、`priority`。

商品与数量：`product_id`、`product_uom_qty`、`product_uom`、`return_product_id`（退回的
是**不同**产品时用）、`different_return_product`（相关自操作类型）。

收货侧：`location_id`（RMA 库位）、`warehouse_id`、`reception_move_id`、`delivered_qty`
/ `delivered_qty_done`。

退款侧：`refund_id`、`refund_line_id`、`can_be_refunded`。

补发/退回侧：`delivery_move_ids`、`delivery_picking_count`、`remaining_qty`（剩余可退数
量）、`remaining_qty_to_done`。

拆分：`origin_split_rma_id`（从哪张 RMA 拆出来的）。

### 2.5 操作类型 `rma.operation` —— 自动化的总开关

每个 RMA 选一个「请求的操作」，操作类型上的三个选择字段决定动作是「手工点」还是「自动跑
」，以及跑在哪个时点：

| 字段                                             | 可选值                                                                                            |
| ------------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| `action_create_receipt`（创建收货单）            | `manual_on_confirm` / `automatic_on_confirm`                                                      |
| `action_create_delivery`（创建出库：换货或退回） | `manual_on_confirm` / `automatic_on_confirm` / `manual_after_receipt` / `automatic_after_receipt` |
| `action_create_refund`（创建退款单）             | 同上四项 + `update_quantity`（仅更新数量）                                                        |

其他开关：

- `different_return_product`：允许退回与原单不同的产品。
- `auto_confirm_reception`：RMA 确认后自动确认收货单。
- `prevent_delivery_grouping`：该操作类型生成的出库**不参与**「按客户地址/仓库合并」分组
  。

> 官方默认数据（`noupdate="1"`）预置三个操作：**Replace / Repair / Refund**。

### 2.6 主要按钮与动作

| 按钮                  | 方法                             | 行为                                                                         |
| --------------------- | -------------------------------- | ---------------------------------------------------------------------------- |
| Confirm               | `action_confirm`                 | 校验必填 → 置 `confirmed` → 建收货单（按配置）→ 发确认邮件 → 跑自动出库/退款 |
| (smart) Receipt       | `action_view_receipt`            | 打开收货单                                                                   |
| Refund                | `action_refund`                  | 按「发票地址 + 公司」分组建退款单，并回写 `refund_id` / 状态 `refunded`      |
| Return to customer    | `action_return`                  | 打开 `rma.delivery.wizard`，生成退回客户的出库                               |
| Replace               | `action_replace`                 | 打开同一向导，走「换货」路线                                                 |
| Split                 | `action_split`                   | 打开 `rma.split.wizard`，把部分数量拆成新 RMA                                |
| Finish                | `action_finish`                  | 无需后续动作时直接 `finished`；否则弹结束原因向导                            |
| Lock / Unlock         | `action_lock` / `action_unlock`  | 冻结防止继续出货；解锁回 `received`                                          |
| Cancel / Set to draft | `action_cancel` / `action_draft` | 取消（连带取消移动）；草稿化                                                 |
| Send by email         | `action_rma_send`                | 发送确认邮件给客户                                                           |
| Preview               | `action_preview`                 | 打开门户预览页                                                               |

### 2.7 库存集成

安装 `rma` 的 `post_init_hook` 会为**每个已有仓库**自动补齐：

1. **RMA 库位**：每个仓库一个子库位（`return_location = True`），挂在全局
   `rma.stock_location_rma` 之下。
2. **操作类型**：`RMA Receipts`（`rma_in_type_id`，目标库位 = RMA 库位）与
   `RMA Deliveries`（`rma_out_type_id`，源库位 = RMA 库位），并互相设
   `return_picking_type_id`。
3. **三条路线**：`rma_in_route_id` / `rma_out_route_id` / `rma_out_replace_route_id`（换
   货专用）。
4. **序列**：每公司一条 `rma` 序列（前缀 `RMA`，4 位补零），由
   `res.company.create_rma_index()` 生成，新建公司时也会自动建。

新增仓库时会通过 `stock.warehouse` 的 `_get_locations_values` /
`_get_picking_type_create_values` / `_get_routes_values` 钩子自动带上以上配置，**不需要
手工建**。

### 2.8 邮件与门户

- 三种邮件（均在 `Settings > RMA`）：RMA 确认邮件、收货确认邮件、草稿通知邮件，各自可配
  模板与开关，存于 `res.company`。
- `rma.team` 支持 Email Alias：邮件进来即建 RMA（需启用外部邮件服务器与 alias domain）。
- 客户门户：`/my/rmas` 列表、`/my/rmas/<id>` 详情、调拨单报表路由；用 `access_token` 鉴
  权。

### 2.9 权限

`ir.module.category` = **RMA**，三档：

1. `rma_group_user_own` — User: Own Documents Only（只看自己的）
2. `rma_group_user_all` — User: All Documents（看全部）
3. `rma_group_manager` — Manager（含配置菜单）

另有隐藏组 `group_rma_manual_finalization`（允许手动结束 RMA），以及 `ir.rule`：个人 /
全部 / 门户 / 多公司。

### 2.10 系统设置（`Settings > RMA`）

| 设置                                                | 字段                                                          | 作用                      |
| --------------------------------------------------- | ------------------------------------------------------------- | ------------------------- |
| RMA Manual Finalization                             | `group_rma_manual_finalization`                               | 允许手工结束 RMA          |
| RMA Confirmation Email                              | `send_rma_confirmation` + `rma_mail_confirmation_template_id` | 确认时发邮件              |
| RMA Receipt Confirmation Email                      | `send_rma_receipt_confirmation` + 模板                        | 收货完成时发邮件          |
| RMA draft notification Email                        | `send_rma_draft_confirmation` + 模板                          | 门户建单时发通知          |
| Group RMA returns by customer address and warehouse | `rma_return_grouping`                                         | 多张 RMA 合并成一张出库单 |

### 2.11 向导

| 向导                                 | 用途                                                 |
| ------------------------------------ | ---------------------------------------------------- |
| `stock.return.picking`（`rma` 扩展） | 发货单退回时勾选 _Create RMAs_，每个产品建一张 RMA   |
| `rma.delivery.wizard`                | 生成「退回客户」或「换货」出库，可选数量、仓库、日期 |
| `rma.split.wizard`                   | 按数量拆分 RMA                                       |
| `rma.finalization.wizard`            | 选择结束原因                                         |

---

## 3. 扩展模块

### 3.1 `product_warranty` — 保修信息

**不依赖 `rma`**，可独立安装（只依赖 `sale_management`）。作用是给「销售/采购/退货」提供
保修期与退货指引数据，供 RMA 流程参考。

- `product.template.warranty`（整数）+ `warranty_type`（day / week / month / year，必填
  ，默认 day）。
- `product.supplierinfo`（若装了 purchase）
  ：`warranty_duration`、`warranty_return_partner`（供应商/公司/其他地址）
  、`return_instructions`、`warranty_return_address`、`active_supplier`。
- `return.instruction`：可维护的退货说明库，`is_default` 标记默认项。启用开发者模式后菜
  单在 _Sales > Configuration > Product Return Instructions_。
- `res.company.crm_return_address_id`：公司默认退货地址。

### 3.2 `rma_sale` — 与销售单联动

- `rma` 增加 `order_id`、`sale_line_id`、`picking_id`，以及三个受限域字段
  `allowed_picking_ids` / `allowed_move_ids` / `allowed_product_ids`（按订单与已交付量计
  算，防止选到不该退的单据）。
- 选中销售单后，产品、数量、调拨、移动的可选项都被收窄；退款行会挂到对应发票行。
- 销售单表单出现 **Create RMA** 按钮 → `sale.order.rma.wizard`（按行填数量，数量 > 0 的
  行各生成一张 RMA）。
- 门户：确认过的销售单页面有 _Request RMAs_，可选择每个产品/发货行要退的数量；勾选设置项
  **Single page RMA request**（`show_full_page_sale_rma`）后改为整页而非弹窗。
- `account.move` 的 `button_cancel` / `button_draft` / `unlink` 被改写，以同步解除 RMA
  与退款单的关联，避免状态错乱。

### 3.3 `rma_lot` — 批次/序列号

- `rma.lot_id`（`stock.lot`），产品有跟踪时显示（`lots_visible`）。
- 收货采购单会带 `restrict_lot_id`，保证**只收指定的批次**。
- 依赖 `stock_picking_return_lot`，发货单退回时按行带入批次；扩展了
  `stock.return.picking.line._prepare_rma_vals`。

### 3.4 `rma_repair` — 转维修

- `rma.repair_id` + `can_be_repaired`，RMA 上出现 **Create Repair Order** 按钮，一键按
  RMA 的字段预填维修单（产品、数量、库位、客户、地址、批次）。
- 双向智能按钮：RMA ↔ 维修单（`repair.order.rma_ids`）。
- 操作类型新增 `action_create_repair`（4 个时机选项，与 `action_create_delivery` 同构）
  ，可按「确认时/确认后/收货后」自动建维修单。
- 维修单被取消（`cancel`）后，RMA 才重新允许退款，避免修好又退钱。

### 3.5 `rma_sale_auto_detect` — 自动匹配原始销售出库

解决问题：客户退货时，人工去找「这货是哪张订单、哪次出库发出去的、还在不在可退期内」非常
费劲。

- 操作类型上配置 `return_eligibility_days`（可退天数，0 = 关闭，极大值 ≈ 终身保修）和
  `return_eligibility_order`（`older_first` 先退旧单 / `recent_first` 先退新单）。
- RMA 上带出 `return_eligibility_days`、`return_eligibility_period_exceeded`（是否已超期
  ）。
- `stock.move.rma_returnable_uom_qty`：该出库移动**还能被退多少**（= 移动数量 − 未取消
  RMA 已占用的数量）。
- 点 **Link to sale order**（`action_link_rma_to_sale_line`）：
  1. 若已有 `order_id`，只在该订单的销售行里找；否则按「同一客户（`child_of`）+ 已确认/
     已完成 + 订单日期在可退期内 + 同产品」搜索。
  2. 过滤掉没有可退数量的销售行。
  3. 按操作类型的排序策略排序，然后**按交付数量逐行消费**，把 RMA 关联到具体的出库
     `stock.move`（`move_id` / `picking_id`）。
  4. 数量不够时自动 `copy` 拆分出匹配数量的小 RMA，原 RMA 数量相应减少。
  5. 完全匹配不上的 RMA 打上 `has_sale_auto_detect_issue` 并写 `sale_auto_detect_note`。
- 确认时会校验：退回数量不能超过该出库的可退数量。

### 3.6 `rma_batch` — RMA 批次

背景：客户一次寄回多件货，基础模块会生成多张独立 RMA，只能一张张处理。

- 新模型 `rma.batch`（继承 mail.thread + activity），字段：客户、收货/发票地址、负责人、
  团队、标签、公司、操作类型、默认 RMA 库位；`rma_ids` 反查。
- 状态：`draft`（准备中）→ `ready`（信息完整待确认）→ `confirmed`（批次与其下所有 RMA 一
  起确认）→ `cancelled`（批次与 RMA 一起取消）。编号来自 `rma.batch` 序列，前缀
  `RB{年}{月}-`。
- 批次信息会**同步下发**到成员 RMA（客户、负责人、标签、团队、操作类型、库位），保证一致
  性。
- 自动成批：在发货单退回向导里勾选 _Create RMAs_ 且**生成了多张 RMA** 时，自动建一个
  `confirmed` 状态的批次；只有一张 RMA 则不建批次。

### 3.7 `rma_batch_sale_auto_detect` — 批次级自动匹配

- 给 `rma.batch` 增加状态 **Manual Treatment**（`manual`）。
- 批次上的 _Link to sale order_ 会对批次内**所有** RMA 批量执行 3.5 的匹配逻辑。
- 批次点确认（`action_ready`）时先自动匹配；只要有任意一张 RMA 匹配失败，批次就落到
  `manual` 状态，提示人工处理。

---

## 4. 端到端流程示例

### 4.1 客户从销售单发起退货（自助）

1. 客户登录门户，打开销售单 → _Request RMAs_，填要退的数量。
2. 系统按行生成 RMA（`draft`），关联 `order_id` / `sale_line_id`，并触发草稿通知邮件。
3. 售后在 `RMA > Orders` 确认单据 → 生成收货单。
4. 客户把货寄回，仓库验证收货单 → RMA 变 `received`。
5. 选 **Refund** 生成退款单，或 **Replace** 给客户补发，或 **Finish** 结案。

### 4.2 仓库侧从发货单退回

1. 打开发货单 → _Return_。
2. 勾选 _Create RMAs_，选 RMA 库位、操作类型，点 _Return_。
3. 每个退货产品生成一张 `confirmed` RMA 并关联退回调拨单；多张时自动成批（装了
   `rma_batch`）。

### 4.3 一次退多件、来自多张订单（批次 + 自动匹配）

1. 售票/客服按客户与产品建若干 RMA（`draft`），或从退回向导自动成批。
2. 装 `rma_batch_sale_auto_detect` 后，在批次上点 _Link to sale order_，系统按可退期与已
   交付量把每张 RMA 挂到具体出库。
3. 匹配成功的批次继续 `ready → confirmed`；有失败的转 `manual` 人工修正。
4. 后续按 4.1 的 4~5 步收尾。

### 4.4 保修判定

1. `product_warranty` 在产品上设 `warranty` + `warranty_type`，供应商行上设
   `warranty_duration`。
2. `rma_sale_auto_detect` 的操作类型按业务设 `return_eligibility_days`（例如「无理由退货
   」30 天、「保修」730 天、「终身保修」给一个很大的数）。
3. 超期的 RMA 会通过 `return_eligibility_period_exceeded` 提示，自动匹配时也不会匹配到超
   期订单。

---

## 5. 升级与兼容注意

- 本族模块均为 **17.0** 专用；升级到 18/19 需按各模块 `migrations/` 与 OCA 上游分支逐个
  移植（`rma` 有 `migrations/` 目录）。
- `rma` 的 `post_init_hook` 只在**安装时**跑一次；后续新增仓库靠 `stock.warehouse` 钩子
  补齐，若手工改过库位/路线要自行核对。
- 已废弃方法仍可用但会告警：`_delivery_group_key`、`_group_delivery_if_needed`，新代码请
  用 `_get_delivery_group_key`、`_assign_delivery_procurement_group`。
- `rma_batch` / `rma_sale_auto_detect` / `rma_batch_sale_auto_detect` 是较新的模块，多语
  言目前只覆盖 `it`（+ 部分），中文翻译需另行补充。

---

## 6. 术语

| 术语               | 含义                                                          |
| ------------------ | ------------------------------------------------------------- |
| RMA                | Return Merchandise Authorization，退货授权单                  |
| Operation          | 请求的操作类型，决定收货/出库/退款/维修的自动化时机           |
| Receipt            | 把客户退回的货收进 RMA 库位的入库单                           |
| Delivery           | 从 RMA 库位发给客户的出库单（换货 replace 或原货退回 return） |
| Refund             | 基于原始发票的退款单（贷项通知）                              |
| Batch              | 一次退货事件下多张 RMA 的容器                                 |
| Eligibility period | 可退期限，按操作类型配置                                      |
| Returnable qty     | 某次出库仍可被退货的数量（已扣除未取消 RMA 占用）             |
