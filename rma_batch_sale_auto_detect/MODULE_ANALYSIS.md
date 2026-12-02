# rma_batch_sale_auto_detect 模块功能分析

> 分析对象：`17.0/addons/rma/rma_batch_sale_auto_detect`
> 分析版本：`17.0.1.0.0`（OCA `rma` 仓库 17.0 分支）
> 代码规模：7 个有效文件，约 180 行（Python 48 行 / XML 61 行 / 测试 54 行）

---

## 1. 一句话概括

把 `rma_sale_auto_detect`（单条 RMA 自动关联销售出库移动）的匹配能力**下沉到批次**：
在 `rma.batch` 上新增 `Manual Treatment` 状态与批量匹配逻辑，点击一次 “Mark as Ready”
即可对整个批次内的所有 RMA 尝试自动匹配销售订单/出库移动，匹配失败的行留在批次里由人工修正。

---

## 2. 模块概览

| 项目 | 内容 |
|---|---|
| 技术名称 | `rma_batch_sale_auto_detect` |
| 显示名称 | Rma Batch Sale Auto Detect |
| 版本 | 17.0.1.0.0 |
| 作者 / 维护 | ACSONE SA/NV、Odoo Community Association (OCA) |
| 许可 | AGPL-3 |
| 依赖 | `rma_batch`、`rma_sale_auto_detect` |
| 新增模型 | 无 |
| 新增字段 | 无（仅 `state` 增加一个可选值） |
| 新增数据/权限 | 无（无 `security/`、无 `data/`） |
| 视图改动 | 继承 `rma_batch.rma_batch_form_view` 一个表单视图 |

由于没有新增模型和字段，模块安装后不会产生权限配置、菜单或新表，属于典型的**桥接/扩展模块**。

---

## 3. 业务背景

RMA（退货授权）的核心诉求是：客户退回商品时，系统要能回答“退的是哪一单、哪次发货的数量”。
OCA 的 `rma_sale_auto_detect` 已经实现了单条 RMA 的自动匹配：

- 按客户 + 产品 + 退货有效期筛选候选销售行；
- 按发货移动的“可退数量”消耗额度；
- 数量不一致时自动拆分 RMA；
- 匹配不到时打标记提示。

但仓库/客服往往**按批次处理退货**（一个客户一次退回多件、或多客户汇总退货），单条 RMA 逐条点按钮效率低。
本模块解决的问题就是：**在批次层面一次性跑完匹配，并给出“需要人工处理”的明确状态**。

---

## 4. 依赖关系与继承链

```mermaid
flowchart LR
    rma["rma<br/>（核心 RMA 模型）"] --> batch["rma_batch<br/>（批次模型/视图）"]
    rma --> detect["rma_sale_auto_detect<br/>（自动匹配算法）"]
    batch --> mod["rma_batch_sale_auto_detect<br/>（本模块）"]
    detect --> mod
```

继承关系：

| 模型 | 继承方式 | 本模块职责 |
|---|---|---|
| `rma.batch` | `_inherit = "rma.batch"` | 扩展 `state`、`action_ready`，新增批次级匹配方法 |
| `rma` | `_inherit = "rma"` | 仅重写 `_onchange_order_id`，通过上下文开关跳过清空逻辑 |

---

## 5. 文件清单

| 文件 | 行数 | 作用 |
|---|---|---|
| `__manifest__.py` | 15 | 声明依赖 `rma_batch` + `rma_sale_auto_detect`，加载批次表单视图 |
| `models/rma_batch.py` | 32 | 新增 `manual` 状态；重写 `action_ready`；新增 `action_link_rma_to_sale_line` |
| `models/rma.py` | 14 | 重写 `_onchange_order_id`，支持批次列表先选产品再选订单 |
| `views/rma_batch.xml` | 61 | 批量列表的列、只读规则、颜色装饰、状态按钮、上下文 |
| `tests/test_rma_batch_sale_auto_detect.py` | 54 | 2 个用例覆盖“部分失败 → manual → 修正 → ready”和“全部成功 → ready” |
| `i18n/*.pot`、`i18n/it.po` | - | 英文字符串模板 + 意大利语翻译 |
| `readme/*.md`、`README.rst` | - | OCA 标准说明文档 |

---

## 6. 数据模型改动

### 6.1 `rma.batch.state` 增加 `manual`

在原有 `draft / ready / confirmed / cancelled` 基础上插入：

```python
state = fields.Selection(
    selection_add=[("manual", "Manual Treatment")],
    help="...",
)
```

状态语义（模块自定义的 help 文案）：

| 状态 | 含义 |
|---|---|
| Draft | 批次准备中，RMA 可增删改 |
| **Manual Treatment** | **批次内至少一条 RMA 自动匹配失败，需人工处理** |
| Ready | 全部 RMA 已完整，可确认批次 |
| Confirmed | 批次已确认，RMA 全部确认 |
| Cancelled | 批次取消 |

注意：`statusbar_visible` 仍为 `draft,ready,confirmed`，但 Odoo 17 状态栏会把**当前值**强制加入可见项
（见 `web/static/src/views/fields/statusbar/statusbar_field.js` 中 `visibleSelection` 过滤逻辑），
所以处于 `manual` 时状态栏仍能正确显示 “Manual Treatment”。

### 6.2 `rma._onchange_order_id` 覆写（含已实测副作用）

上游 `rma_sale` 的清空逻辑：

```python
# rma_sale/models/rma.py
@api.onchange("order_id")
def _onchange_order_id(self):
    self.product_id = self.picking_id = False
```

也就是说：在页面上先选订单会清掉已选产品。批次明细行是“批量录入”场景，通常先录产品再补订单，
清空会打断录入。本模块本想用上下文开关实现**按视图生效**的旁路：

```python
# rma_batch_sale_auto_detect/models/rma.py
# 注意：这里缺少 @api.onchange("order_id")
def _onchange_order_id(self):
    if not self.env.context.get("ignore_onchange_order_id", False):
        return super()._onchange_order_id()
    return {}
```

对应的批次视图在 `rma_ids` 上注入：

```xml
<attribute name="context">{'ignore_onchange_order_id': True}</attribute>
```

#### 已实测：缺少装饰器导致上游 onchange 被整体注销

Odoo 17 的 onchange 注册完全依赖方法上的 `_onchange` 属性（`odoo/models.py` 的
`_onchange_methods` 通过 `getmembers(cls, hasattr(func, '_onchange'))` 收集，`@api.onchange`
只是 `attrsetter('_onchange', ...)`）。子类覆写方法时若不再加装饰器，基类被遮蔽，注册信息随之丢失。
本模块的覆写恰好没有加装饰器，实测结果：

```text
registry func: odoo.addons.rma_batch_sale_auto_detect.models.rma Rma._onchange_order_id
               has _onchange: False
rma_sale func: odoo.addons.rma_sale.models.rma Rma._onchange_order_id
               has _onchange: True
env['rma']._onchange_methods.get('order_id')  ->  []
```

即安装本模块后：

- `order_id` 的 onchange **在任何视图都不会触发**，包括单条 RMA 表单，
  上游“改订单清空产品/调拨”的行为被关闭；
- 代码中的 `ignore_onchange_order_id` 分支实际只在手工调用该方法时才有意义，Web 端不会走到。

这满足了批次录入“先选产品再选订单”的诉求，但作用域从“仅批次视图”变成了“全局”，属于副作用型缺陷。

> 修复建议（未实施）：在覆写方法上补 `@api.onchange("order_id")`，即可恢复“仅批次视图跳过、单条表单保持上游行为”。
> 这样批次视图依赖 context，其他视图走 `super()`。

---

## 7. 核心业务流程

### 7.1 批次状态机

```mermaid
flowchart TD
    D["Draft<br/>准备批次与 RMA"] -->|"Mark as Ready"| R["action_ready()<br/>批量自动匹配"]
    R -->|"全部 RMA 完成匹配/已被人工指定"| READY["Ready<br/>可确认"]
    R -->|"存在未匹配 RMA"| M["Manual Treatment<br/>人工处理"]
    M -->|"修正 order_id / move_id / 勾选 Ignore"| R2["再次 Mark as Ready"]
    R2 --> READY
    READY -->|"Confirm"| C["Confirmed<br/>批次内 RMA 全部确认"]
    M -->|"Cancel"| X["Cancelled"]
    D -->|"Cancel"| X
    X -->|"Set to Draft"| D
```

### 7.2 `action_ready` 的完整执行顺序

```python
def action_ready(self):
    res = super().action_ready()            # 1. 批次状态直接写为 ready
    self.rma_ids.has_sale_auto_detect_issue = False   # 2. 清空历史失败标记
    self.action_link_rma_to_sale_line()     # 3. 对整个批次跑匹配
    for rec in self:
        if any(rec.rma_ids.mapped("has_sale_auto_detect_issue")):
            rec.state = "manual"            # 4. 有任何失败则回落到 manual
    return res
```

要点：

1. **先置 ready 再回落 manual**：`super().action_ready()` 只是 `write({"state": "ready"})`，
   不影响 RMA 数据；最终状态由第 4 步决定。整个过程在同一事务中，异常会整体回滚。
2. **失败标记先清零**：上一轮 `manual` 的标记不会残留，重复点击是幂等的。
3. **已处理的行会被跳过**：匹配只处理 `not sale_line_id and not ignore_sale_auto_detect` 的 RMA，
   所以人工指定过 `move_id`（`sale_line_id` 是 `move_id.sale_line_id` 的 related 字段）或勾选
   “Ignore sale link” 的行不会再被改动。
4. **第 2 步与第 3 步有重复**：`rma.action_link_rma_to_sale_line()` 内部本身也会清零标记，
   这里显式清零属于冗余但无害。

### 7.3 批次级方法

```python
def action_link_rma_to_sale_line(self):
    self.rma_ids.action_link_rma_to_sale_line()
```

- 没有对应按钮，只在 `action_ready` 内部调用；也可在服务端/自动化规则中直接调用。
- 它把批次内所有 RMA 作为一个记录集一次性交给上游算法，逐条匹配。

---

## 8. 匹配算法（复用 `rma_sale_auto_detect`）

算法主体在 `rma_sale_auto_detect/models/rma.py` 的 `action_link_rma_to_sale_line` 中，本模块原样复用。
整体流程：

```mermaid
flowchart TD
    S["批次内待匹配 RMA 列表<br/>（无 sale_line_id 且未 Ignore）"] --> L1{"RMA 已填 order_id ?"}
    L1 -->|"是"| A["在该订单行中筛选<br/>同产品的订单行"]
    L1 -->|"否"| B["全局搜索候选订单行<br/>客户 child_of（含子联系人）<br/>state in sale/done<br/>date_order >= 今天 - 可退天数<br/>product_id 相同"]
    A --> F["过滤：存在 done 且<br/>rma_returnable_uom_qty > 0 的发货移动"]
    B --> F
    F --> O["按订单日期排序<br/>older_first / recent_first"]
    O --> M["贪心匹配 + 拆分"]
    M --> U{"仍未关联 move_id ?"}
    U -->|"是"| E["has_sale_auto_detect_issue = True<br/>sale_auto_detect_note = 无可退发货"]
    U -->|"否"| OK["sale_line_id 由 move_id 自动带出"]
```

### 8.1 候选订单行筛选条件

| 条件 | 说明 |
|---|---|
| `order_id.partner_id child_of rma.partner_id` | 允许子联系人，匹配“同一客户” |
| `state in ('sale', 'done')` | 已确认/已完成的销售单 |
| `order_id.date_order >= today - return_eligibility_days` | 退货有效期窗口 |
| `product_id = rma.product_id` | 同产品 |
| 发货移动 `state = done` 且 `rma_returnable_uom_qty > 0` | 必须真的发过货且还有可退额度 |
| 仅 outgoing 移动 | `stock_move.rma_returnable_uom_qty` 对非出库类型直接返回 0 |

可退数量计算（`stock_move.py`）：

```python
rma_returnable_uom_qty = product_uom_qty - Σ(未取消 RMA 的 product_uom_qty)
```

即同一发货移动被多条 RMA 引用时，额度会被逐步消耗，**这正是批次内多条 RMA 可以共享候选池而不会超额退货的原因**。

### 8.2 贪心匹配与拆分规则

按 RMA 日期与订单日期双指针推进，比较 `rma_qty` 与 `剩余可退数量`：

| 情况 | 处理 |
|---|---|
| 数量相等 | 直接关联，双方同时前移 |
| RMA 数量 > 剩余额度 | `rma.copy()` 出“已匹配部分”的新 RMA 关联该行；原 RMA 保留差额继续匹配下一行 |
| RMA 数量 < 剩余额度 | 以 `qty_limit=rma_qty` 关联，订单行剩余额度留给下一条 RMA |

一条 RMA 命中同一订单行的多次发货时（`_link_rma_to_delivery_move`）：

- 第 1 个 move 直接 `write` 到当前 RMA；
- 第 2 个及以后通过 `self.copy(values)` 复制出新的 RMA 行。

由于 `batch_id` 是普通多对一字段（可复制），拆分出的新 RMA **仍留在同一批次内**，用户可以在批次明细里直接看到。

### 8.3 有效期字段

| 字段 | 位置 | 说明 |
|---|---|---|
| `rma.operation.return_eligibility_days` | 操作类型 | 默认 30 天；0 表示禁用；可设很大值表示终身保 |
| `rma.operation.return_eligibility_order` | 操作类型 | `older_first`（默认）/ `recent_first`，决定候选订单排序 |
| `rma.return_eligibility_days` | RMA | 由操作类型计算并存储，允许在单据上覆盖 |
| `rma.return_eligibility_period_exceeded` | RMA | 非存储计算：`订单日期 + 可退天数 < 今天` 时为 True（仅 draft 计算） |

`return_eligibility_period_exceeded` 只是**视觉预警**，不参与过滤：如果用户手工在 RMA 上指定了
已超期的 `order_id`，只要该订单还有可退移动，仍会被匹配上。

---

## 9. 视图改造明细

继承 `rma_batch.rma_batch_form_view`，全部改动集中在批次表单：

| XPath 位置 | 改动 | 目的 |
|---|---|---|
| `//button[@name='action_ready']` 之前 | 插入同名的 “Mark as Ready”，`invisible="state != 'manual'"` | 处于 manual 时再次触发匹配（原按钮只在 draft 显示） |
| `//field[@name='rma_ids']//tree` 属性 | 增加 `decoration-danger/info/warning` | 红=匹配失败、蓝=已关联移动、黄=忽略匹配或超出可退期 |
| `//tree//field[@name='operation_id']` 之后 | 增加 `return_eligibility_days`、`order_id`、`move_id`（隐藏） | 展示可退天数；允许修正订单；展示实际关联移动 |
| `//field[@name='rma_ids']` 属性 | `readonly="state not in ('draft','manual')"` | 只有草稿/待人工处理时才能编辑明细 |
| 同上 | `context="{'ignore_onchange_order_id': True}"` | 选订单不清空已录产品 |
| `//field[@name='rma_ids']//tree` 内部 | 增加 `has_sale_auto_detect_issue`（隐藏）、`allowed_product_ids`/`allowed_move_ids`/`commercial_partner_id`（隐藏）、`ignore_sale_auto_detect`、`return_eligibility_period_exceeded` | 满足 17.0 视图校验；允许人工跳过匹配、显示超期预警 |

`order_id` 的只读表达式值得注意：

```xml
<field name="order_id"
       readonly="(not has_sale_auto_detect_issue and move_id) or state not in ('draft', 'manual')" />
```

含义：**已成功匹配的行锁定订单字段，只有匹配失败的行才允许人工修改**。
（Odoo 17 前端会以视图上的 `readonly` 表达式覆盖 Python 字段的 `readonly=True` 默认值，
因此 `ignore_sale_auto_detect` 在批次列表中是可勾选的。）

---

## 10. 使用流程

1. **配置操作类型**（`rma.operation`）：设置 `Return eligibility duration (days)` 与
   `Return eligibility order`（older first / recent first）。
2. 新建 **RMA Batch**，选择客户、操作类型等表头信息（草稿状态）。
3. 在 “RMA” 页签逐行录入产品、数量（可先选产品再选订单，不会被清空）。
4. 点击 **Mark as Ready**：
   - 全部匹配成功 → 批次进入 `Ready`；
   - 有失败行 → 批次进入 `Manual Treatment`，失败行标红并提示 “No delivery move found or insufficient delivered quantity.”
5. 在 manual 状态处理失败行，二选一：
   - 手工补 `order_id`（或直接指定 `move_id`），再点 **Mark as Ready** 重跑；
   - 勾选 **Ignore sale link**，表示该行不需要关联销售单，重跑时跳过。
6. 批次变为 `Ready` 后点 **Confirm**，`rma.batch.action_confirm` 会逐条调用 RMA 的 `action_confirm`。

> 提示：确认时若某条 RMA 的退货数量超过发货移动剩余可退数量，上游会抛
> `ValidationError("The quantity to return exceeds the remaining returnable quantity for this delivery.")`，
> 整批确认回滚。

---

## 11. 测试覆盖分析

测试类继承 `rma_sale_auto_detect` 的 `TestRmaSaleAutoDetectBase`，并覆写 `_create_rma` 把新 RMA 自动挂到批次上。

实测运行（17.0 临时库 `ot_rma17_doc` 安装三模块后执行）：

```bash
# 结果：0 failed, 0 error(s) of 23 tests；rma_batch_sale_auto_detect: 4 tests
python odoo-bin -c config/odoo.conf -d ot_rma17_doc -i rma_batch_sale_auto_detect \
  --test-enable --test-tags /rma_batch,/rma_sale_auto_detect,/rma_batch_sale_auto_detect \
  --stop-after-init --no-http --http-port=8099 --gevent-port=80990 \
  --addons-path=<17.0/src/addons>,<17.0/addons/rma>
```

| 用例 | 场景 | 断言 |
|---|---|---|
| `test_0` | 两笔销售单：30 天前、60 天前；操作类型有效期 30 天 | 第二笔超出有效期 → 无法匹配 → 批次 `manual`；第一笔 `rma.sale_line_id` 有值、第二笔为空；人工指定 `move_id` 后再点 `action_ready` → 批次 `ready` |
| `test_1` | 两笔销售单均在 30 天内 | 两条 RMA 都自动关联成功 → 批次直接 `ready` |

覆盖到的关键路径：

- 有效期过滤（超期订单不进入候选）；
- 批次级失败标记 → `manual` 状态回落；
- 人工补 `move_id` 后二次执行 `action_ready` 的幂等/恢复；
- 全部成功时直接 `ready`。

**未覆盖**（可作为后续补测方向）：

- RMA 数量 > 订单行可退数量的**拆分**（`rma.copy()` 分支）；
- 同一订单行多次发货、一条 RMA 被拆到多个 move 的分支；
- `ignore_sale_auto_detect` 勾选后的跳过行为；
- `older_first / recent_first` 排序差异；
- 批次内 RMA 使用不同 `rma.operation` 的场景（已实测会报错，见 12.1，测试未覆盖）。

---

## 12. 已知限制与注意事项

### 12.1 批次内 RMA 混用不同操作类型会报错（已实测）

排序函数 `_sort_sale_lines_by_order_date` 读取的是：

```python
reverse = bool(self.operation_id.return_eligibility_order != "older_first")
```

在批次流程中，该方法绑定的 `self` 是**多条 RMA 的记录集**（`self.rma_ids.action_link_rma_to_sale_line()`）。
`operation_id` 是多对一字段，多记录访问会合并成记录集；若批次内 RMA 的 `operation_id` 不同，
再访问选择字段 `return_eligibility_order` 就会触发单例校验。实测结果：

```text
MIXED OPS ERROR: ValueError Expected singleton: rma.operation(6, 7)
SAME OP: ok
```

即：**同一批次内的 RMA 必须使用同一个 `rma.operation`**（或都为空），否则 `action_ready` 直接失败并整体回滚。
批次表头本身有必填的 `operation_id`，正常业务下建议明细统一沿用。

**规避方式**：批次内所有 RMA 保持一致的操作类型；或扩展时把排序改为使用批次表头的 `operation_id`。

### 12.2 其他注意点

| 事项 | 说明 |
|---|---|
| `order_id` onchange 被整体注销 | 覆写缺少 `@api.onchange("order_id")`，实测 `_onchange_methods['order_id']` 为空；副作用见 6.2 |
| `has_sale_auto_detect_issue` 只读 | 只能通过重跑 `action_ready` / `action_link_rma_to_sale_line` 或回到草稿来清除，页面上不能手改 |
| 匹配额度是“实时”的 | 可退数量按当前所有未取消 RMA 计算，批次外的 RMA 也会占用额度 |
| 拆分产生新 RMA | 数量拆分/多 move 拆分都会 `copy` 出新 RMA，记录数会变多，属正常设计 |
| 仅出库移动参与 | 非 outgoing 的 stock move 可退数量恒为 0 |
| 日期取值 | 域过滤用 `fields.Date.today()`，超期计算用 `fields.Date.context_today(self)`；服务器时区与用户时区跨日时可能出现一天差异（上游实现，本模块未改动） |
| 无独立按钮 | 批次级匹配不暴露单独按钮，复跑入口就是 “Mark as Ready” |
| 无安全规则 | 完全依赖 `rma` / `rma_batch` 现有权限 |

---

## 13. 二次开发指南

| 想做的事 | 推荐做法 |
|---|---|
| 改匹配优先级/排序 | 覆写 `rma._sort_sale_lines_by_order_date` 或 `_filter_sale_lines_by_delivery_move` |
| 改候选范围（如加仓库/团队限制） | 覆写 `rma._get_eligible_sale_lines_domain` |
| 匹配后做额外校验/通知 | 覆写 `rma.batch.action_ready`，先 `res = super()` 再处理 |
| 新增批次按钮（如“仅重跑失败行”） | 继承 `rma_batch_sale_auto_detect.rma_batch_form_view`，在 header 加按钮调用 `action_link_rma_to_sale_line` |
| 调整列表配色/列 | 继承同一视图，改 `decoration-*` 或追加 `optional` 字段 |
| 增加新失败原因 | 扩展 `sale_auto_detect_note` 的赋值逻辑（在 `rma_sale_auto_detect` 的 `action_link_rma_to_sale_line` 中） |

继承与扩展时要遵守的点：

1. **不要直接修改依赖模块**：`rma_batch`、`rma_sale_auto_detect` 属于 OCA 上游，改动应放在新模块中。
2. **保持上下文开关语义**：`ignore_onchange_order_id` 只应在批次视图注入，避免污染单条 RMA 表单。
3. **新增状态要同步 help 文案与翻译**：`state` 的 help 已重写，新增状态时需同步 `i18n/*.pot`。
4. **拆分逻辑依赖 `copy()`**：新增必填字段时要提供默认值，否则拆分分支会失败。

---

## 14. 验证环境（实测）

本文标注“已实测”的内容均在以下环境执行：

| 项目 | 值 |
|---|---|
| Odoo | 17.0（`17.0/src/odoo`） |
| 配置 | `17.0/config/odoo.conf`（库默认 `ot_17.0_111366`） |
| 临时验证库 | `ot_rma17_doc`（依赖三模块安装成功，测试 0 失败） |

**注意**：`config/odoo.conf` 的 `addons_path` 列出了多个仓库目录，但**不包含** `17.0/addons/rma`，
而本仓库模块实际位于 `17.0/addons/rma/<module>`，因此用默认配置安装会出现：

```text
WARNING ... invalid module names, ignored: rma_batch_sale_auto_detect
```

需要显式补上该路径：

```bash
cd /run/media/max/DATA1/projects/odoo-dev/17.0
source venv/bin/activate
cd src/odoo
python odoo-bin -c ../../config/odoo.conf -d <db> -i rma_batch_sale_auto_detect \
  --stop-after-init --no-http --http-port=8099 --gevent-port=80990 \
  --addons-path=/run/media/max/DATA1/projects/odoo-dev/17.0/src/odoo/addons,/run/media/max/DATA1/projects/odoo-dev/17.0/addons/rma
```

（`17.0/config/odoo.conf` 的 DB 名为 `ot_17.0_111366` 且 8017 端口常被运行中的实例占用；
命令行需覆盖 DB 与端口。`run_tests.sh` 依赖该配置，未补路径时模块会被静默忽略。）

---

## 15. 附录：关键代码位置

| 内容 | 位置 |
|---|---|
| 批次状态与 `action_ready` | `models/rma_batch.py` |
| `_onchange_order_id` 旁路 | `models/rma.py` |
| 批次表单视图改造 | `views/rma_batch.xml` |
| 匹配算法主体 | `../rma_sale_auto_detect/models/rma.py`（`action_link_rma_to_sale_line`、`_link_rma_to_sale_line`、`_link_rma_to_delivery_move`） |
| 可退数量计算 | `../rma_sale_auto_detect/models/stock_move.py` |
| 有效期字段定义 | `../rma_sale_auto_detect/models/rma_operation.py` |
| 用例 | `tests/test_rma_batch_sale_auto_detect.py` |
