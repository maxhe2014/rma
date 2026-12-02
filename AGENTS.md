# AGENTS.md — 在本仓库工作前必读

本文件面向在本仓库（`maxhe2014/rma`，OCA/rma 的 17.0 fork）里改代码的 AI / 协作者。功能
层面的模块说明见 [MODULES.md](MODULES.md)，**改代码前先看它对应的那一节**。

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

## 3. 本机能力边界（重要，别白费力气）

当前开发容器里：

- **没有 `python3`、没有 Odoo、没有 docker** → 跑不了 `odoo-bin`、跑不了 pytest、跑不了
  `--test-tags`。
- **`/home/node` 与 `/data/dsh/home` 只读** → 不能装包、不能写 `~/.ssh`、不能改
  `~/.bashrc`。
- 能用的只有 `node` + `npm` + `git`。

因此在本机上的工作方式：

1. **静态验证**：读代码、检查 XML 语法（`node` 或人工）、检查 `__manifest__` 的 data 路
   径是否都真实存在、检查新增字段是否在视图里声明。
2. **不声称"测试通过"**：没跑就是没跑，结论里要写清"未在 Odoo 环境验证"。
3. 需要真实运行时，交给外部环境（OCA runboat / 用户自己的测试库）。给出可复制的命令而不
   是假装执行过。

验证命令示例（在**有 Odoo 的环境**里跑，不是本机）：

```bash
odoo-bin -d rma_test --addons-path=/path/to/odoo/addons,/path/to/this/repo \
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

---

## 6. 测试

现有测试分布：

| 模块                   | 文件                                                                          |
| ---------------------- | ----------------------------------------------------------------------------- |
| `rma`                  | `test_rma.py`、`test_rma_operation.py`、`test_rma_dashboard.py`               |
| `rma_sale`             | `test_rma_sale.py`、`test_rma_sale_allowed_qty.py`、`test_rma_sale_portal.py` |
| `rma_sale_auto_detect` | `common.py`（基类）+ `test_rma_sale_auto_detect.py`                           |
| 其余                   | 每模块一个 `test_<name>.py`                                                   |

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

---

## 9. 禁止事项

- ❌ 手改 `README.md` / `*.pot` / `static/description/index.html`（生成物）。
- ❌ 在 `rma` 核心模块里硬编码某个下游模块（`rma_sale` / `rma_repair` …）的字段，用
  `_inherit` 反向扩展。
- ❌ 提交 `.ssh/`、`_inbox/`、`__pycache__`、`*.pyc`、`*.log`。
- ❌ 删改 `LICENSE` 与文件头的版权行。
- ❌ 在没有 Odoo 运行时的环境里声称"已测试通过"。
