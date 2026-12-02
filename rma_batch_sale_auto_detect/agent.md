# AGENT 指南 — rma_batch_sale_auto_detect（Odoo 17 RMA 批次自动匹配）

本文件给后续 AI/开发者提供模块速览、运行方式、关键约束与踩坑记录。
功能与算法细节见同目录 [MODULE_ANALYSIS.md](./MODULE_ANALYSIS.md)，改动前先读这两份文件。

## 1. 模块是什么

OCA `rma` 仓库（fork：`git@github.com:maxhe2014/rma.git`，分支 `17.0`）中的桥接模块，
位于 `17.0/addons/rma/rma_batch_sale_auto_detect`，由 18.0 版本回移而来。

- 依赖：`rma_batch`（批次模型/视图）、`rma_sale_auto_detect`（单条 RMA 自动匹配算法）。
- 职责：把自动匹配搬到批次层，新增 `manual`（Manual Treatment）状态，一次点击跑完整批。
- **不新增模型、不新增字段、无 security/data**；只改 `rma.batch.state` 的 selection、
  `rma.batch.action_ready`、`rma._onchange_order_id` 和一个表单视图。

上游模块 `rma`、`rma_batch`、`rma_sale_auto_detect` 属于 OCA 代码，**不要直接改**，需要变更行为就在本模块覆写。

## 2. 环境与常用命令

- 根目录：`/run/media/max/DATA1/projects/odoo-dev/17.0`
- 配置：`config/odoo.conf`（默认库 `ot_17.0_111366`，HTTP `8017`，`dev_mode=True`）
- 解释器：`17.0/venv/bin/python`
- 日志：`17.0/logs/odoo.log`
- 源码：`17.0/src/odoo/odoo-bin`

> **路径陷阱**：配置的 `addons_path` 逐个列出了若干仓库目录，但**不含** `17.0/addons/rma`，
> 而本模块在 `17.0/addons/rma/<module>`。不补该路径会出现
> `WARNING ... invalid module names, ignored: rma_batch_sale_auto_detect`，
> 且 `run_tests.sh --install` 仍可能以 0 退出（假成功）。执行时务必显式加 `--addons-path`。

```bash
cd /run/media/max/DATA1/projects/odoo-dev/17.0
AP=/run/media/max/DATA1/projects/odoo-dev/17.0/src/odoo/addons,/run/media/max/DATA1/projects/odoo-dev/17.0/addons/rma

# 安装（或 -u 升级）+ 跑三模块测试
source venv/bin/activate && cd src/odoo
python odoo-bin -c ../../config/odoo.conf -d ot_rma17_doc -i rma_batch_sale_auto_detect \
  --test-enable --test-tags /rma_batch,/rma_sale_auto_detect,/rma_batch_sale_auto_detect \
  --stop-after-init --no-http --http-port=8099 --gevent-port=80990 --addons-path=$AP
# 已有库：把 -i 换成 -u

# 仅 lint 本模块（pylint-odoo，走配置文件即可）
cd /run/media/max/DATA1/projects/odoo-dev/17.0
bash run_tests.sh --lint addons/rma/rma_batch_sale_auto_detect

# 语法快检
venv/bin/python -m py_compile addons/rma/rma_batch_sale_auto_detect/models/*.py \
  addons/rma/rma_batch_sale_auto_detect/tests/*.py
venv/bin/python - <<'PY'
import xml.etree.ElementTree as ET
ET.parse("addons/rma/rma_batch_sale_auto_detect/views/rma_batch.xml")
print("XML OK")
PY
```

已实测：`ot_rma17_doc` 库三模块安装成功，日志为
`0 failed, 0 error(s) of 23 tests`（`rma_batch_sale_auto_detect: 4 tests`）。

端口注意：8017 常被运行中的实例占用，`--no-http` 下仍建议显式 `--http-port`/`--gevent-port` 换端口。

改动的生效方式：

- **Python / XML**：升级模块（`-u rma_batch_sale_auto_detect`）或重启 Odoo（`dev_mode=True`，重启会重载）；
  仅改 Python 逻辑时，`-u` 最稳妥。
- 测试类带 `@tagged("-at_install", "post_install")`，依赖销售/库存数据的后置测试，不能只跑 at_install。

## 3. 代码地图

```
rma_batch_sale_auto_detect/
├── models/rma_batch.py   # state += manual；action_ready 覆写；批次级 action_link_rma_to_sale_line
├── models/rma.py         # _onchange_order_id 覆写（缺 @api.onchange，见 §4）
├── views/rma_batch.xml   # 继承 rma_batch.rma_batch_form_view：按钮/列/只读/装饰/context
├── tests/test_rma_batch_sale_auto_detect.py   # test_0（部分失败→manual→修正→ready）、test_1（全部成功）
├── readme/               # OCA 描述文档；README.rst 由 OCA 工具生成，别手改
└── i18n/                 # pot 模板 + it.po
```

复用自 `rma_sale_auto_detect` 的算法入口（改算法去这些方法，不要复制逻辑）：

| 方法 | 作用 |
|---|---|
| `rma.action_link_rma_to_sale_line` | 批量匹配入口，逐条处理未匹配 RMA |
| `rma._get_eligible_sale_lines_domain` | 候选销售行域（客户/状态/日期/产品） |
| `rma._filter_sale_lines_by_delivery_move` | 仅保留有 `done` 且可退数量 > 0 的发货移动 |
| `rma._sort_sale_lines_by_order_date` | older_first / recent_first 排序 |
| `rma._link_rma_to_sale_line` | 双指针贪心 + 数量拆分 |
| `rma._link_rma_to_delivery_move` | 一条销售行多个发货移动时 `copy` 拆分 RMA |
| `stock.move.rma_returnable_uom_qty` | 可退额度 = 发货数量 - 未取消 RMA 占用 |

## 4. 关键行为与硬约束

- **`action_ready` 的顺序不能变**：`super()` 先写 `ready` → 清 `has_sale_auto_detect_issue` →
  跑匹配 → 有任何失败再把批次 `state` 置 `manual`。整个流程在同一事务，异常即整体回滚。
- **只处理“未匹配且未忽略”的行**：`not sale_line_id and not ignore_sale_auto_detect`。
  人工指定过 `move_id` 的行（`sale_line_id` 是 `move_id.sale_line_id` 的 related 字段）不会被覆盖。
- **重复点击幂等**：每轮先清零失败标记，再重新匹配；manual 状态下的 “Mark as Ready” 就是复跑入口。
- **`manual` 不在 `statusbar_visible`**：不要为此改视图。Odoo 17 状态栏会把当前值强制加入可见项，
  显示正常。
- **`ignore_onchange_order_id` 目前并未按视图生效（已实测缺陷）**：`models/rma.py` 覆写
  `_onchange_order_id` 时**没有** `@api.onchange("order_id")`，而 Odoo 17 的 onchange 注册完全依赖
  方法上的 `_onchange` 属性，覆写会把上游注册整体注销。实测
  `env['rma']._onchange_methods.get('order_id') == []`，注册类函数 `has _onchange: False`，
  上游 `rma_sale` 版本为 `True`。后果：改订单不再清空 `product_id/picking_id`，且不限于批次视图。
  若要让 context 开关真正“只在批次生效”，在覆写上补 `@api.onchange("order_id")`（改前先与用户确认）。
- **拆分出的 RMA 必须留在批次内**：依赖 `batch_id` 可复制；新增字段若 `copy=False` 要评估拆分分支。
- **视图 `readonly` 表达式会覆盖字段的 Python `readonly=True` 默认值**（Odoo 17 前端
  `getFieldInfo`：节点有该属性时不再用字段默认值），批次列表里 `ignore_sale_auto_detect` 因此可编辑，这是有意为之。
- **批次内 RMA 不要混用不同 `rma.operation`（已实测）**：`_sort_sale_lines_by_order_date` 在批次流程里
  以多记录 `self.operation_id` 读取选择字段，操作类型不唯一会抛
  `ValueError: Expected singleton: rma.operation(x, y)`；同一操作类型正常。

## 5. 修改后的验证流程

1. `py_compile` + XML `ElementTree.parse`（见 §2）。
2. 用 §2 的显式命令安装/升级并跑测试（注意 `--addons-path` 必须包含 `17.0/addons/rma`），
   确认 `test_0`、`test_1` 通过、日志无 FAIL/ERROR。
3. 新增/修改行为时补测试：至少覆盖拆分（RMA 数量 > 订单行可退）、`ignore_sale_auto_detect`、
   排序开关；失败场景要断言批次落到 `manual`、成功场景断言 `ready`。
4. 改视图后浏览器实际打开 RMA Batch 表单核对：manual 状态按钮、列颜色（danger/info/warning）、
   `order_id` 是否只在失败行可编辑、`Eligibility Days` 与超期提示。
5. 改 i18n 或视图字符串后同步 `i18n/*.pot`，并在 `17.0/addons/rma` 下跑一次 pre-commit。

## 6. 已知坑

- **17.0 视图校验更严格**：修饰符（`invisible`/`readonly`）和 Python 字段 domain 里引用的字段，
  必须显式出现在视图中，否则安装报 `must be present in view but is missing`。
  本模块为此在批次 tree 里补了 `has_sale_auto_detect_issue`、`allowed_product_ids`、
  `allowed_move_ids`、`commercial_partner_id`、`uom_category_id` 等隐藏字段。
- **17.0 是 `<tree>` 不是 `<list>`**：视图改写与 xpath 都要用 `//tree`；表单底部聊天区用
  `<div class="oe_chatter">` 而不是 `<chatter />`。
- **17.0 退货向导入口是 `create_returns()`**：18.0 的 `action_create_returns()` 在 17 不存在，
  `rma_batch` 的向导覆写已改为 `create_returns`。
- **17.0 产品类型没有 `is_storable`**：测试造数用 `{"type": "product"}` 表示可库存产品。
- **`action_ready` 先 ready 后 manual**：如果调试时看到状态短暂为 ready，是正常中间态（同事务）。
- **改订单不清空产品**：这是 `_onchange_order_id` 未注册的已知缺陷（见 §4），不是缓存或前端问题。
- **`has_sale_auto_detect_issue` 是只读字段**：页面改不了，清标记只能靠重跑或 `action_draft`。
- **可退额度是实时全量计算**：批次外的 RMA 也会占用额度；测试造数时要考虑历史 RMA。
- **非 outgoing 移动可退数量恒为 0**：内部调拨/入库不会成为候选。
- **拆分会产生额外 RMA 记录**：断言数量/条数时不能假设 RMA 条数不变。
- **确认阶段的超退校验**：`rma.action_confirm` 会抛
  “The quantity to return exceeds the remaining returnable quantity”，批次确认是整体回滚。
- **日期口径**：域过滤用 `fields.Date.today()`，超期计算用 `context_today`，跨时区可能差一天；
  属上游行为，改动需评估对既有测试的影响。

## 7. 协作约定

- 分支 `17.0`；上游是 OCA `rma`，代码风格遵循 OCA：ruff / pylint-odoo / prettier / pre-commit。
- 提交信息用英文 Conventional 前缀（如 `fix(rma_batch_sale_auto_detect): ...`）；
  **未经用户明确要求不要提交、推送或 force-push**。
- 改动保持最小：能覆写就不复制上游逻辑，能加视图继承就不改 `rma_batch`。
- 文档联动：行为/状态语义变化时同步更新 `MODULE_ANALYSIS.md` 与 `readme/`；
  `README.rst`、`static/description/index.html` 由 OCA 工具生成，不要手改。
