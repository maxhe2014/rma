# AGENTS.md — 在本仓库工作前必读

本文件面向在本仓库（`maxhe2014/rma`，OCA/rma 的 17.0 fork）里改代码的 AI / 协作者。功能
层面的模块说明见 [MODULES.md](MODULES.md)，业务流程见
[docs/returns-process.md](docs/returns-process.md)，**改代码前先看它对应的那一节**。

---

## 1. 这是什么

Odoo **17.0** 的 RMA（退货授权）模块族，OCA 风格仓库，AGPL-3。 8 个模块互为依赖，核心是
`rma`，其余都是它的扩展。**不是**单一 addon。

```
stock_account
└── rma ─────────────────────────┬── rma_sale (sale_stock)
    │                            │   └── rma_sale_auto_detect
    │                            │       └── rma_batch_sale_auto_detect
    │                            └── rma_batch
    └── rma_lot (stock_picking_return_lot)
        └── rma_repair (repair)

sale_management
└── product_warranty     ← 独立，不依赖 rma
```

> 扫码相关扩展**不在本仓库**：`meta_scan_plus_rma`（把扫码收货桥接到 RMA 批次）和
> `meta_scan_plus_rma_batch`（扫码建 RMA 批单）位于 `17.0/addons/meta_scan_plus/`。
> 它们依赖本仓库的 `rma` / `rma_batch` / `rma_lot`，但代码、测试和版本号在扫码仓库维护。

---

## 2. 目录规范（OCA 标准）

每个模块固定这几个目录，改动时别放错位置：

| 目录                    | 放什么                                                                    |
| ----------------------- | ------------------------------------------------------------------------- |
| `__manifest__.py`       | 元数据 + `data` 加载顺序                                                  |
| `models/`               | 业务模型，`__init__.py` 显式 import 每个文件                              |
| `views/`                | XML 视图、菜单、动作                                                      |
| `wizard/` 或 `wizards/` | TransientModel 向导（**两种拼写在本仓库都存在，跟模块现有写法保持一致**） |
| `security/`             | `ir.model.access.csv`、`ir.rule`、`res.groups`                            |
| `data/`                 | 预置数据，谨慎用 `noupdate`                                               |
| `report/`               | QWeb 报表动作与模板                                                       |
| `controllers/`          | 门户路由                                                                  |
| `tests/`                | 测试，文件名 `test_*.py`                                                  |
| `i18n/`                 | `.pot` + 各语言 `.po`                                                     |
| `readme/`               | `DESCRIPTION.md` / `USAGE.md` / `CONFIGURE.md` 等片段 → 生成模块 README   |
| `static/`               | 图标、JS、SCSS、`static/description/index.html`                           |

`README.md`（仓库根）与各模块 `README.rst` 由 pre-commit 的 `oca-gen-addon-readme` 依据
`readme/` 片段生成，**不要手改**。要改说明文字就改 `readme/*.md` 片段。

---

## 3. 本机与远端环境（重要）

### 3.1 本地开发库

- Odoo 17 源码：`17.0/src/odoo`
- Python：`17.0/venv/bin/python`
- 配置：`17.0/config/odoo.conf`
- 测试库：`ot_17.0_111366`
- 启动：

  ```bash
  cd 17.0
  venv/bin/python src/odoo/odoo-bin -c config/odoo.conf
  ```

- 安装/升级/测试：

  ```bash
  venv/bin/python src/odoo/odoo-bin -c config/odoo.conf -d <db> \
    -u <module> --stop-after-init
  venv/bin/python src/odoo/odoo-bin shell -c config/odoo.conf -d <db> --no-http
  ```

- PostgreSQL 可用；`odoo-bin shell` 里做数据验证后**务必 `env.cr.rollback()`**。
- 破坏性安装/升级先在克隆库验证，再动主库；主库重启前记录旧 PID，升级后重新拉起并确认
  HTTP 200。

### 3.2 远端演示/生产库

- 主机：`10.1.3.148`
- Docker Compose：`/home/docker/odoo17e-2`
- 容器：`odoo17e-2-web-1` / `odoo17e-2-db-1`
- 数据库：`V1.1`
- 自定义 addons：`/home/docker/odooapp/17.0`（映射到容器 `/mnt/extra-addons`）
- 同步前备份到 `/home/docker/backup/`
- 升级命令：

  ```bash
  ssh root@10.1.3.148
  cd /home/docker/odoo17e-2
  docker-compose stop web
  docker-compose run --rm --entrypoint odoo web \
    -c /etc/odoo/odoo.conf --db_host db --db_port 5432 \
    --db_user odoo --db_password odoo -d V1.1 \
    -u <module> --stop-after-init
  docker-compose start web
  ```

- 远端是生产/演示库：**先备份、先克隆验证**；测试数据优先用回滚事务，必须落库时用定向
  SQL 清理。
- 远端已有一个既有 `ir.rule` 递归问题：通过 ORM 删除 `rma` / `rma.batch` 可能报
  `RecursionError`，清理测试数据要定向 SQL（先处理 `mail_*` / `ir_attachment`）。

### 3.3 验证纪律

- 没跑就是没跑，结论里要写清"未在 Odoo 环境验证"。
- 能跑时优先跑：模块安装/升级、`odoo-bin shell` 场景、浏览器真实点击。
- 交付前至少确认：安装日志 `EXIT=0`、服务 HTTP 200、目标页面可打开、关键按钮/扫码动作可用。

验证命令示例：

```bash
venv/bin/python src/odoo/odoo-bin -c config/odoo.conf -d rma_test \
  --addons-path=src/odoo/addons,addons/rma \
  -i rma,rma_sale,rma_lot,rma_repair,rma_batch,product_warranty \
  --test-enable --stop-after-init
```

---

## 4. 改动工作流（照这个顺序，别跳步）

1. **定位模块**：先判清要改的是核心 `rma` 还是某个扩展。能扩展就不要改核心——OCA 上游每次
   rebase 都可能覆盖 `rma/models/rma.py`（1600 行，冲突最痛）。
2. **改模型**：字段加在合适模块；跨模块引用用 `_inherit`，不要 `_name` 复制。
3. **同步视图**：新增字段必须在 `views/*.xml` 里 `<field>` 声明，否则报错或不可见。
4. **同步权限**：新模型必须加 `security/ir.model.access.csv`；涉及多公司的加 `ir.rule`。
5. **同步 manifest**：新增 XML/CSV 文件要加进 `__manifest__.py` 的 `data`，**顺序**通常
   是 `security` → `data` → `wizard` → `views` → `menus`。
6. **同步 i18n**：新加的 `_()` 字符串在 `.pot` 里没有不影响运行，但交付前应让
   CI/`--i18n-export` 重新生成，不要手写 `.pot`。
7. **加测试**：`tests/test_<主题>.py`，并在 `tests/__init__.py` 里 import。

---

## 5. 这个仓库特有的技术要点

### 5.1 一切行为由 `rma.operation` 驱动

RMA 的按钮显隐、自动化时机都不是硬编码，而是 `rma.operation` 上的：

- `action_create_receipt`：`manual_on_confirm` / `automatic_on_confirm`
- `action_create_delivery`：上面两个 + `manual_after_receipt` /
  `automatic_after_receipt`
- `action_create_refund`：同上 + `update_quantity`
- `action_create_repair`（`rma_repair` 提供）：4 个时机

**加新动作时，优先照这个模式加一个 `action_create_xxx` 选择字段 + 在对应的时机钩子里判
断**，而不是加按钮硬编码。

### 5.2 状态是真值，靠 compute 字段控制按钮

`can_be_refunded` / `can_be_returned` / `can_be_replaced` / `can_be_split` /
`can_be_locked` / `can_be_finished` 全是 compute，依赖
`state`、`remaining_qty`、`operation_id.*`。改状态流转时要顺手检查这些 compute 是否还成
立，否则会出现「按钮该出不出 / 点了报错」。

### 5.3 库存动作走 procurement，不要直接 create picking

参考 `_prepare_reception_procurements` / `_prepare_delivery_procurements` /
`_prepare_replace_procurements` + `procurement.group.run(...)`。直接建 `stock.picking`
会漏掉库位、路线（`rma_out_route_id` / `rma_out_replace_route_id`）、批次
（`restrict_lot_id`）等配置。

### 5.4 状态同步是回调式的

`rma/models/stock_move.py` 重写了 `_action_done` / `_action_cancel` / `unlink`，在移动完
成/取消时回调：

- `update_received_state_on_reception()`（收货完成）
- `update_replaced_state()` / `update_returned_state()`
- `update_received_state()`（出库被取消后回退）

改这些逻辑要同时考虑「正向完成」和「取消/删除回退」两个方向。

### 5.5 分组行为有两层开关

全局 `res.company.rma_return_grouping`（设置项 _Group RMA returns by customer address
and warehouse_）+ 操作类型级 `rma.operation.prevent_delivery_grouping`。改合并逻辑看
`_get_delivery_group_key` / `_assign_delivery_procurement_group`。旧的
`_delivery_group_key`、`_group_delivery_if_needed` 已废弃（发 DeprecationWarning），**新
代码不要用**。

### 5.6 `copy=False` 的状态字段

`rma.create` 用 `@api.model_create_multi`，`name` 为 `_("New")` 时取序列 `rma`。`state`
是 `copy=False`，`rma_sale_auto_detect` 里为了复制出同状态子 RMA，显式在
`_prepare_new_rma_for_sale_link_values` 里塞回了 `state`——这是有意为之，别"顺手清理"。

### 5.7 门户模板与 token

门户路由在 `rma/controllers/main.py` 与 `rma_sale/controllers/`，用 `access_token` 鉴权
。改门户视图时注意 `_rma_get_page_view_values` 里注入的变量。

### 5.8 扫码扩展（meta_scan_plus_rma / meta_scan_plus_rma_batch）

- `meta_scan_plus_rma`：在扫码收货单上按产品/序列号匹配批次内 RMA；多收拆行、少收留欠。
- `meta_scan_plus_rma_batch`：OWL 全屏扫码页，按序列号反查原出库移动并写
  `move_id` / `picking_id` / `order_id`；`rma_lot.lot_id` 存序列号或批次号。
- 批次号（`tracking='lot'`）重复扫同一个 lot 要**累加数量**；序列号
  （`tracking='serial'`）重复扫要**拦截**，一个序列号只能退一台。
- 前端约定：
  - 客户端动作根节点用 `useRef("root")`，不要用 `this.el`（它不是组件根节点）。
  - 列表滚动直接设容器 `.o_rma_scan_lines.scrollTop`，不要用 `scrollIntoView`
    （手机上会滚外层页面）。
  - 操作结果用 `notification.add` 原生 toast，不要用内联提示条（会撑高页面、卡片上下跳）。
  - 扫码输入要自动聚焦 + 队列 + `barcode` 服务兜底；`orm.create` 返回 `[id]`，取单值。
- 业务顺序必须是**先匹配 → Confirm → 收货**；`rma.batch` 进入 `ready` / `confirmed` 后
  RMA 行只读，收货后不能再补匹配。

---

## 6. 测试

现有测试分布：

| 模块                   | 文件                                                                          |
| ---------------------- | ----------------------------------------------------------------------------- |
| `rma`                  | `test_rma.py`、`test_rma_operation.py`、`test_rma_dashboard.py`               |
| `rma_sale`             | `test_rma_sale.py`、`test_rma_sale_allowed_qty.py`、`test_rma_sale_portal.py` |
| `rma_sale_auto_detect` | `common.py`（基类）+ `test_rma_sale_auto_detect.py`                           |
| 其余                   | 每模块一个 `test_<name>.py`                                                   |

> 扫码扩展的代码与测试不在本仓库，见
> `17.0/addons/meta_scan_plus/meta_scan_plus_rma_batch/`。

约定：

- 用 `TransactionCase` / `SavepointCase` + `Form`，别用 `unittest.TestCase`。
- 公共数据构造放在 `tests/common.py`（`rma_sale_auto_detect` 就是这么做的），多模块复用
  时照抄这个模式。
- 只跑某模块：`--test-tags /rma_sale_auto_detect`。

**本机跑不了**，写测试时只能保证语法与 import 正确，并在结论里说明未执行。

---

## 7. 提交与 CI

- 分支：`17.0`。提交信息用**英文**，同一功能的修补 squash 成一个 commit。
- 提交者：`maxhe2014 <286522352@qq.com>`（仓库级已配置）。
- 提交前跑 OCA `pre-commit`（本机无 python 无法跑，交给 CI 或用户环境）：
  - `prettier`：`printWidth: 88`、`bracketSpacing: false`、plugin-xml、`xmlWhitespaceSensitivity: strict`
  - `ruff`（`.ruff.toml`）、`pylint-odoo`（`.pylintrc` / `.pylintrc-mandatory`）
  - `oca-checks-odoo-module`（manifest 键名、版本号格式、license）
  - `oca-gen-addon-readme`（由 `readme/` 片段生成 README）
  - `check-xml`、`mixed-line-ending --fix=lf`、`end-of-file-fixer`
- 版本号规则：`17.0.<x>.<y>.<z>`，改功能要升 `y`/`z`，CI 会校验 `development_status` 与
  版本匹配。

Git 远程（仓库级已配好，无需 source 任何环境变量）：

```bash
git remote -v
# origin  git@github.com:maxhe2014/rma.git          ← 拉/推
# mirror  https://ghfast.top/https://github.com/maxhe2014/rma.git  ← 慢时用 git fetch mirror
```

---

## 8. 本仓库踩过的坑

1. **`wizard/` 与 `wizards/` 两种目录拼写并存**（`rma`/`rma_sale` 用
   `wizard`，`rma_lot`/`rma_batch` 用 `wizards`）。新建文件跟本模块现有拼写走，别混。
2. **`post_init_hook` 只跑一次**：`rma/hooks.py` 给每个仓库建 RMA 库位、出入库操作类型、
   三条路线、每公司序列。手工删过这些记录后再升级不会自动重建。
3. **新增仓库不会触发 hook**，靠 `stock.warehouse` 的 `_get_locations_values` /
   `_get_picking_type_create_values` / `_get_routes_values` 钩子补齐。改仓库相关逻辑要同
   时看这两条路径。
4. **XML 必须被 `<odoo>` 包裹**，且新增文件要真的加进 manifest，否则静默不加载。
5. **`rma_operation` 的 `name` 有唯一约束**，新增默认操作类型（`data/` 里
   `noupdate="1"`）时注意别撞名。
6. **`stock.move.rma_returnable_uom_qty` 只对 `outgoing` 计算**，其他类型恒为 0；写匹配
   逻辑时别拿它去算入库移动。
7. 仓库根 `README.md` 的模块表**已经过期**（缺 `rma_batch` 等新模块）——这是生成的产物，
   不要拿它当模块清单，以 `__manifest__.py` 和 [MODULES.md](MODULES.md) 为准。
8. **`rma_sale` 的 `product_id` domain 必须放在视图里，不能放在模型字段上**：模型级 domain
   引用 `order_id`，会让不含该字段的视图（如 `rma_batch` 表单）校验失败，报
   `Field 'order_id' used in domain ... must be present in view`。
9. **`stock.move._action_done` 的 RMA 收货校验按单条 RMA 处理**：不要把多条 RMA 关联到同一个
   收货 move，否则 `update_received_state_on_reception` 会报 `Expected singleton`。
10. **核心 `_prepare_move_split_vals` 只复制 `rma_id`，不复制 `rma_receiver_ids`**：分批收货
    时欠单 move 会丢 RMA 关联，需要扩展模块补。
11. **`rma_batch._compute_location_id` 会用批次库位覆盖 `picking_id` 推导的仓库**：A 仓发货、
    B 仓退货时，把批次库位设为 B 仓 RMA 库位即可；不要用 A 仓出库单的 `Return` 按钮建 RMA，
    否则收货会落在 A 仓。
12. **`action_finish` 不能校验 `can_be_returned`**：该标志只有操作类型配置了「退回客户」
    （`action_create_delivery`）才可能为 True，而「收货 + 退款、无退回客户」的操作（如
    单据做废的 RMA）也必须能结束。上游 17.0 曾在弹结束向导弹窗前无条件调用
    `_ensure_can_be_returned()`，导致这类 RMA 永远报「此 RMA 无法执行退货」；本 fork 已删除
    该调用（只保留「收货未完成不能结束」守卫），回归测试见 `tests/test_rma_finish.py`。
13. **`message_post` 的 HTML 消息必须从 `Markup` 开始拼**：`body = _("...<br/>...") % vals`
    得到的是普通 `str`，之后 `body += Markup(...)` 会走 `Markup.__radd__` 把前半段整体转义，
    聊天记录里就会出现字面量 `&lt;br/&gt;`、`&amp;rarr;`。正确写法是
    `body = Markup(_("...")) % vals`（`%` 仍会转义插值，防 XSS），之后追加 `Markup` 段不会被转义。
    `rma_link_fix` 的关联修正消息即此问题，回归断言见 `tests/test_rma_link_fix.py`。
14. **关联修正原因用独立模型 `rma.link.fix.reason`**：不要复用 `rma.finalization`（结束原因）。
    两者语义不同（RMA 结局 vs 改关联的动因），共用会让两个下拉互相污染、报表口径混在一起；
    独立模型自带 `sequence/active`，菜单挂在 RMA 配置下，默认预置「仓库出货漏扫 / 关联单据录入错误 /
    系统数据异常」三条。
15. **改 Many2one 的目标模型必须写 pre-migrate 清理旧数据**：把 `rma.link.fix.reason_id` 从
    `rma.finalization` 改成 `rma.link.fix.reason` 后，旧草稿行里的 id 在新表里不存在，Odoo 执行
    `ALTER TABLE ... ADD FOREIGN KEY` 时报 `violates foreign key constraint
    rma_link_fix_reason_id_fkey`（界面显示「另一个模型要求删除记录」）。这类 transient 表在
    `migrations/<version>/pre-migrate.py` 里先 `DELETE` 即可；不要指望升级自动清空草稿。

---

## 9. 禁止事项

- ❌ 手改 `README.md` / `*.pot` / `static/description/index.html`（生成物）。
- ❌ 在 `rma` 核心模块里硬编码某个下游模块（`rma_sale` / `rma_repair` …）的字段，用
  `_inherit` 反向扩展。
- ❌ 提交 `.ssh/`、`_inbox/`、`__pycache__`、`*.pyc`、`*.log`。
- ❌ 删改 `LICENSE` 与文件头的版权行。
- ❌ 没有实际运行就声称"已测试通过"；本机/远端能跑时，结论要附命令与关键输出。
