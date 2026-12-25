# 更新日志

## 0.11.0 · 2026-12-25（全局默认判定阈值进配置 · 报告文案通俗化 · 聊天捕获图只进训练集）

原先把写死的 `DEFAULT_THRESHOLD = 0.6` 升级成插件配置项 `default_threshold`，没单独设过
`threshold:<角色>` 的角色继承它；训练报告摘要改成人话；聊天捕获确认后的图只进训练集、
永不进验证/测试/评估集。识别算法、选轮与评测口径一条未动。

### 行为

- **全局默认阈值配置化**：插件配置 `config.toml` 新增 `default_threshold`（默认 0.60，
  范围 0.05–0.95，WebUI 配置页显示为滑块，步长 0.01）。配置版本 `plugin.config_version`
  从 `0.3.0` 抬到 **`0.4.0`**，升级旧配置由宿主自动补齐该字段。**覆盖优先**：有
  `threshold:<角色>` 覆盖值的角色继续用覆盖值；没覆盖的跟随全局默认；「恢复默认」删除
  覆盖键后落到当前全局默认（不是写死 0.60）。
- **非法值兜底**：配置里填了范围外 / 非数字（越界、null、NaN 等）会**回退到 0.60 并记一条
  告警日志**，不拒绝加载（SDK 的 `ge/le` 仍保留给 WebUI 拿到 min/max；字段前用
  `field_validator(mode="before")` 拦下非法值，插件侧 `sync_threshold()` 再做一层纯 Python
  兜底，保证测试桩环境同样生效）。
- **实时生效**：`on_load` / `on_config_update(scope="self")` 同步写入 `settings.default_threshold`；
  Hook 的阈值缓存 key、推理 worker 每次请求、报告重算、识别测试与工具判定都读它。
  回滚模型不重置阈值。
- **报告文案通俗化（范围 B）**：报告顶部摘要改成说明「评测方式（换一批没参与训练的图当考卷）」
  「能否与旧报告对比」「当前阈值与训练时评测阈值的含义」「核验是否通过」；指标表头下方加
  「怎么读这些指标」旁注（精确率/召回率/F1/准确率各自在看什么）。指标名、数值字段与
  `technical` JSON 的字段名与含义不变。
- **WebUI「恢复默认」文案去掉写死数字**：`webui.json` 里 `reset_threshold` 的确认文案由
  「恢复该角色的默认判定阈值（0.60）？」改为「恢复该角色的默认判定阈值？」；阈值面板
  按钮仍由后端返回的 `default` 动态渲染实际默认值。
- **聊天捕获图只进训练集**（`chat_capture` 确认后的图）：自动评估集挑选（`eval_plan` /
  `_ensure_eval` / `rebuild_eval`）排除含捕获图的组；`freeze()` 对尚未分配划分的捕获组
  强制写入 `train`，验证/测试名额按**非捕获组**数量计算。**已有划分的旧捕获组不追溯迁移**
  （保持原样）；捕获组的语义说明见 README「聊天捕获图的划分」。

### 不改的东西

- 仍写死的常量和评测口径：`EVALUATION_THRESHOLD=0.5`、`JUDGMENT_BAND=0.20`、
  `AMBIGUITY_MARGIN=0.02`、`CAPTURE_BAND=(0.4,0.9)`、`SUGGEST_MIN=0.5`、
  `TARGET_PRECISION=0.90`、`MIN_THRESHOLD/MAX_THRESHOLD=0.05/0.95`；阈值建议值算法未改。
- 兼容声明随实测更新（2026-12-25 追加，原先决策记录 D6 的「本轮不碰」已解除）：
  `host_application.max_version` `1.4.99` → **`1.5.99`**、`sdk.max_version` `2.21.99` →
  **`2.24.99`**（`min_version` 未动：host 1.3.6 / sdk 2.11.0）。依据：在官方 MaiBot
  **1.5.0** 源码的真实 `PluginLoader(host_version="1.5.0")` 严格模式 + **SDK 2.24.0** 下
  加载 `org.civetc.char-recog 0.11.0` 成功，`failed={}`、`errors=[]`、`warnings=[]`、
  51 个组件、6 个 WebUI 页。
- 指标名、数值字段、`technical` JSON 字段名一字未改。

### 决策记录

`docs/decisions-threshold-config.md`（D1–D13 + 实施备注）。

### 验证

- 新增 `tests/test_capture_splits.py` 5 条（评估集/`eval_plan`/`rebuild_eval` 排除捕获组、
  `freeze` 强制捕获组进 train、已有划分不迁移、捕获图不能凑满各划分）与
  `tests/test_threshold_config.py` 11 条（真实 SDK 下 schema 的 min/max/slider、非法值兜底、
  旧配置升级补齐、`sync_threshold` / `on_config_update` 同步）；`test_thresholds.py`、
  `test_scores.py`、`test_annotation_policy.py`、`test_tool.py`、`test_webui_contract.py` 补用例。
- 全量测试：含 torch 完整环境变更集口径（`tests/` 去掉 `test_security_audit.py` 与
  `test_release_gate.py`）**343 collected**；本机 devkit venv 无 torch，四个 torch 模块
  整模块不收集，对应 323 collected，差额 20 条 = `test_cpu_acceptance` 1 +
  `test_input_size` 8 + `test_performance_optimizations` 9 + `test_resume` 2（与 0.10.0
  同口径）。本版新增 35 条收集条目（468 → 503）：`test_capture_splits` +5、
  `test_threshold_config` +11、`test_thresholds` +15（5 个新用例含两组参数化）、
  `test_scores` +1、`test_annotation_policy` +1、`test_webui_contract` +2。
- 门禁（唯一入口 `gate.sh`，全新 `--basetemp`）：`check_plugin` PASS 76 / WARN 14 / FAIL 0；
  `smoke_test` PASS；`pytest` **492 passed / 15 skipped**（全量 503 collected = 492 passed
  + 11 条用例级 skip；摘要 15 skipped 另含 4 个 torch 模块整模块 skip）；汇总
  **PASS 3 / SKIP 0 / FAIL 0**。
- 兼容区间实测：官方最新 MaiBot v1.5.0（2026-12-20）/ SDK 2.24.0；本地 1.5.0 源码 +
  devkit SDK 2.24.0 严格模式加载通过（51 组件 / 6 页 / 无告警）。发布前提交自查
  `check_submission.py` PASS 25 / FAIL 0 / WARN 4（均为既有项，非本版引入）。
- **CI（未装 SDK 的环境）**：`tests/test_threshold_config.py` 的 8 条真 SDK 子进程
  用例在 `maibot_sdk` 缺失时输出 skip 标记，测试侧 `pytest.skip`，不再抛
  `ModuleNotFoundError`；无 SDK 环境全量跑为 484 passed / 23 skipped / 0 failed
  （本地模拟屏蔽 `maibot_sdk` 验证，对应 GitHub Actions 只装
  `pytest pillow numpy psutil` 的环境）。

## 0.10.0 · 2026-12-25（WebUI 图片标注 / 识别测试页允许上传动图）

宿主的图片上传通道只收静态 JPEG/PNG/WebP（`upload_store.validate_image()` 与
`plugin-custom-page.ts` 的 MIME 白名单），动图原件到不了插件。本版在**插件页内**
把动图压成首帧静态图再走原有上传通道：标注页与识别测试页都能选 GIF / APNG /
动态 WebP，后端 API、数据库结构与识别逻辑一行未动。

### 行为

- **接受三种动图容器**：GIF（含单帧 GIF——宿主容器白名单里没有 GIF）、APNG
  （PNG 的 `acTL` 块）、动态 WebP（`VP8X` 动画位）。按文件头嗅探、不看扩展名。
- **首帧压平**：页面用 `createImageBitmap` 取首帧画到 canvas，先输出无损 PNG
  （保留透明通道，长边钳到 4000）；PNG 超过 20 MiB 时回退白底 JPEG（与宿主大图
  压缩行为一致）。动图上传后的文件名改为 `.png`/`.jpg`。
- **静态图零改动**：静态 JPEG/PNG/WebP 逐字节原样上传，不经过 canvas。
- **预览锁静态首帧**：上传列表预览用压平后的静态首帧 blob，不再让 `<img>` 播原动图。
- **文案明示**：dropzone 改为「JPEG / PNG / WebP / GIF · 动图取首帧 · 长边自动限制到
  4000 像素」；动图行状态显示「GIF/APNG/动态 WebP 已取首帧，等待上传」。
- **两个入口同路径**：标注页（`library`）与识别测试页（`recognition`）共用
  `addFiles` / `startUpload`，行为一致；`test_upload` 的识别与历史记录同样只见首帧。
- **判重接受合并**：WebUI 路径落库是静态首帧，两张「首帧相同、后续帧不同」的动图
  会被判为同一张（返回「图片已存在，复用原标注」）。聊天捕获路径的原件保留语义不变。

### 不改的东西

- `plugin.py` / `recog/*` / `webui.json` 不动：上传仍是 `upload_id` 参数、20 MiB /
  4000 万像素口径、`image_max_edge: 4000` 不变；不存动图原件、不多帧聚合。
- 宿主侧放行（前端 MIME 白名单 / 服务端 `validate_image` / `upload-image.ts` 的大图
  压缩）留作后续事项，不在本版范围。

### 验证

- 新增 `tests/test_upload_animation.py` 8 条静态契约（嗅探要素、首帧压平、静态图
  原样路径、两个入口一致、后端签名不变）；`test_webui_scripts.py` 与
  `test_webui_contract.py` 全绿。
- **真实浏览器验收 38/38**：headless Edge + 真实 iframe + 真实 CSP 沙箱 + 最小
  maibot 桥桩，两个页面各跑一遍：6 个真实文件（5 帧 GIF/APNG/动态 WebP + 单帧 GIF
  + 静态 PNG + 静态 WebP + 被拦截的 text）经真实 `input.files` 注入，验证上传到达
  `maibot.upload` 的字节：三个动图都变成静态首帧 PNG（PIL 解码首像素 (255,0,0)），
  静态 PNG / 静态 WebP 逐字节相等，全部 `is_animated=False`，行状态与 args 正确。
- 全量测试：含 torch 的完整环境 **308 collected**（口径：`tests/` 去掉
  `test_security_audit.py` 与 `test_release_gate.py` 的变更集口径；本机 devkit
  venv 无 torch，四个 torch 模块整模块不收集，对应 288 collected，差额 20 条 =
  `test_cpu_acceptance` 1 + `test_input_size` 8 + `test_performance_optimizations`
  9 + `test_resume` 2，已用只读桩核对收集数）。

### 环境备注

- 门禁 `gate.sh` 的全量 `pytest` 不带 `--basetemp`，会清理系统默认临时目录里累积的
  166 个历史残留，在沙箱内触发批量删除确认导致进程被 SIGTERM 拦停（与 0.9.0 同因，
  与本轮改动无关）。给门禁加 `PYTEST_ADDOPTS="--basetemp=<系统 Temp 下新建目录>"` 后
  一次跑通：`check_plugin` PASS 76 / WARN 14 / FAIL 0、`smoke_test` PASS、
  `pytest` **457 passed / 15 skipped**，汇总 **PASS 3 / SKIP 0 / FAIL 0**。
  468 collected = 457 passed + 11 条用例级 skip；摘要里的 15 skipped 含 4 个
  torch 模块整模块 skip（每个模块一条 skip 记录，不占 collected 条目）。

### 决策记录

`docs/decisions-animated-images.md` 追加 D26–D33（拷打强度=拷打；路线 C；三种容器
一起；UI 明示 A；判重接受合并）。

## 0.9.0 · 2026-11-23（八个下拉换自定义面板 · 键盘选择能力移除）

适配「方角工业风」主题（endfield-theme）的形状与配色。**识别逻辑、提示文案、
阈值、缓存、标注快捷键（1 / 2 / 空格 / U）全部不变。**

### ⚠ 行为变更（明示取舍，不是遗漏）

- **下拉的键盘操作能力消失**。原先 8 个原生 `<select>` 支持 Tab 聚焦 + 方向键选择；
  换成自定义面板后原生元素被视觉隐藏并移出 Tab 序列（`tabIndex = -1`），
  **只能用鼠标点选**。这是本版明确裁决过的取舍（换观感、不要无障碍要求）。
  若将来要恢复键盘能力，`test_native_selects_are_out_of_tab_order` 会拦住，
  必须显式改那条用例而不是悄悄改回去。
- **标注页快捷键不受影响**：`1 / 2 / 空格 / U` 与 `.capture-thumb.active`
  的焦点边框由 JS 变量 `captureFocus` 驱动，与下拉无关，全部照旧。

### 变更

- **8 个下拉统一换成跟随令牌的自定义面板**：角色、查看范围、角色范围、输入尺寸、
  任务范围、任务状态、报告选择、报告对比。
  **实现方式：原生 `<select>` 保留在 DOM 里当数据载体**（视觉隐藏 + `pointer-events:none`），
  外面套一层 `.cr-select` 面板驱动它。这样业务 JS 里 20+ 处
  `.value` / `.innerHTML` / `.options` / `.onchange` / `.hidden` 读写**一行都不用改**：
  - 用户点面板 → 写回 `select.value` → 派发**冒泡** `change` → 既有 `.onchange` 原样触发；
  - 业务重写 `innerHTML` → `MutationObserver` 感知 → 面板选项重建；
  - 业务写 `.value` / `.hidden` / `.disabled` → **实例访问器拦截** → 面板同步。
- **删掉写死的弹层配色**：`#character-select option{color:#24292f;background:#ffffff}`
  与 `:checked{color:#0b57d0}`。原先固定白底深字是为了避免浅色文字落在白色原生弹层上
  不可读；现在面板底色/文字色全部取自 `var(--surface)` / `var(--ink)`，
  深色模式与方角主题下自动跟随，不再需要写死。
- **派生圆角钳位（1 处）**：`.capture-thumb img` 的
  `calc(var(--maibot-radius) - 3px)` → `max(0px, calc(...))`。
- **方角主题跟随**：能力探测（圆角令牌归零 **且** 字体族含宽体拉丁 `saira|bahnschrift`，
  两条都中才认）命中后给 `<html>` 挂 `data-ef-page="on"`，压平触发器与面板圆角。
  按能力判不按品牌判——宿主装主题时 `dashboardStyle` 仍是 `modern`。

### 事实更正（上一版 CHANGELOG 与调研结论中的错误）

- 此前判断「char-recog 用裸 `var(--maibot-radius)` 且无回退值 ⇒ 没装主题时变量不存在
  ⇒ 所有圆角一直是 0（现症）」**是错的**。宿主 `lib/plugin-page-theme.ts:95-118`
  的令牌是**无条件注入**的：从 dashboard 自己的卡片/按钮上 `getComputedStyle` 实测采样，
  与装没装主题无关。官方三风格卡片圆角分别是 **8px（modern）/ 0px（millennium）/
  4px（future-retro）**（`lib/theme/tokens.ts:254/558/431`，Card 用 `rounded-lg`）。
  所以没装主题时圆角**一直是正常的 8px**。真正的问题只有那 1 处减法在千禧风下算出
  `-3px` ⇒ **隐患，不是现症**。其余 10 处裸引用**保持原样未动**。

### 验证

- **真实浏览器验收 27/27**：headless Edge + 真实 iframe + 真实沙箱 + 真实 CSP +
  最小宿主桥桩，逐项验证挂载数、Tab 序列、点选写回、`change` 冒泡到业务、
  `.value` / `innerHTML` / `.hidden` / `.disabled` 四种同步、单面板互斥、
  圆角实际计算值（8px→5px、0px→0px）、探测命中与三种官方风格不误判。
  **★ 这一步抓出 3 个静态测试证明不了的真 bug**：`value` / `hidden` / `disabled`
  都是 IDL 属性，赋值**不改 attribute**，`MutationObserver` 抓不到 ⇒
  面板文案不更新 / 该隐藏的没隐藏 / 该禁用的还能点。修法是覆盖实例访问器。
- **反向验证 12/12**：逐项注入缺陷（拆钳位 / 删原生 select / 清单漏项 /
  拦截清单漏 hidden 或 disabled / change 不冒泡 / 恢复 Tab / 重写死配色 /
  面板底色写死 / 门控泄漏 / 改按品牌探测 / 生成页与源漂移），全部抓住，恢复后逐字节一致。
- **「未装主题外观不变」机器证明**：剥掉门控规则后抽 `(选择器,属性,值)` 三元组做集合差
  —— **非下拉部分净新增 0 / 净删除 0**（522 条声明），差异只有 1 对 `max()` 包装，
  在官方 8px / 4px 下计算等价；下拉部分删 4 条写死配色、新增 73 条**全部属 `.cr-*` 新组件**。
- 新增 10 个静态用例（`tests/test_webui_contract.py` 27 passed）；
  全量 **449 passed / 15 skipped**，门禁 `check_plugin` PASS 75 / WARN 14 / FAIL 0、
  `smoke_test` PASS、`pytest` PASS。

### 环境备注

- 门禁 `pytest` 步骤不带 `--basetemp`，会走系统默认临时目录；该目录累积了 199 个
  历史残留文件，pytest 收尾清理时触发批量删除确认导致进程被拦停、门禁误记 FAIL。
  **与本轮改动无关**。用 `PYTEST_ADDOPTS="--basetemp=<新目录>"` 跑门禁即 3 PASS 全绿。

## 0.8.4 · 2026-11-23（删除永不生效的焦点环声明，页面渲染零变化）

只删一条 CSS 声明，识别逻辑、提示文案、阈值、缓存与键盘工作流均不变。

- **删了什么**：`webui/index.html` 里的
  `a:focus-visible,input[type=checkbox]:focus-visible{outline:2px solid var(--accent)}`，
  并跑 `python webui/build.py` 让 6 个生成页同步。
- **为什么删而不是修**：宿主往每个 custom 页注入
  `:focus,:focus-visible{outline:none!important;--tw-ring-shadow:0 0 #0000!important;…}`
  （1.4.8 `dashboard/src/lib/plugin-page-theme.ts:136`）。CSS 层叠**先比 `!important`
  级别，再比特异性**，插件这条不带 `!important`，即使 `a:focus-visible` 特异性
  (0,1,1) 高于宿主 (0,1,0) 也必输 ⇒ 这条规则**从来没有渲染过**。删掉它屏幕上
  一个像素都不变，只是不再让源文件承诺一个交付不了的焦点提示。
- **键盘工作流不受影响（已逐条核实）**：待确认队列「当前第几组」的可见标记来自
  JS 变量 `captureFocus` → `.capture-thumb.active` 的边框变色，**不是** CSS 焦点环；
  全文无任何 `.focus()` 调用；`1`/`2`/空格/`u` 快捷键（`index.html:873-883`）
  不移动焦点。唯一残留：用 Tab 逐个跳缩略图时看不出停在哪一格——这是宿主
  全局 outline:none 的既有行为，本版未改变它。
- **守护**：`tests/test_webui_contract.py::test_pages_declare_no_focus_ring`
  断言 index + 6 个生成页都不含 `focus-visible`、且无非 `none` 的 outline 声明，
  防止以后随手加回一条同样无效的规则。
- **顺带提交**：`_manifest.json` 的 description 精简（插件中心字数限制）此前
  已在工作区改好但未提交，随本版一并入库；文案变更不影响任何运行时行为。

## 0.8.3 · 2026-11-21（工具描述声明提示等价，消除冗余核验调用）

仅改 `recognize_character_image` 的 description 文案，识别逻辑、提示文案、
阈值与缓存均不变。

- **症状**：图片消息已带「[提示：此图中的角色看起来很可能是 "洛天依"]」，
  Planner 仍调用工具对同一张图重新识别。真机思考记录显示其动机是
  "Earlier image recognition wasn't run on this"——它不知道提示就是识别结论，
  把提示当启发式猜测，把工具当「真正的识别」。每次冗余调用多花一整轮
  Planner 思考（实测约 10 s + 18k token 上下文），推理本身仅 ~230 ms。
- **修复**：description 追加两句——①消息中已附带的角色提示即为本插件的
  识别结论（仅报最高分角色），提示存在时无需重复核验同一图片；
  ②需要完整角色得分、平手判定或提示未覆盖的图片时仍应使用本工具。
- **边界**（与 hook 行为逐条对齐，避免误伤正当调用）：
  - 多命中只报 top-1（margin 0.02），故声明写明「仅报最高分角色」，
    双人图查第二角色、平手（ambiguous 不注入提示）、未命中、
    worker 冷启动跳过等场景工具照常可用；
  - 提示词引导是概率性的，不保证 100% 消除冗余调用，需真机日志观察。

## 0.8.2 · 2026-11-08（WebUI 环境徽章「检测中」卡死修复）

纯前端修复，不改后端行为、模型与数据格式。

- **症状**：冷启动后直接打开「图片标注 / 训练任务」页，右上角徽章永久停在
  「环境 · 检测中」，训练按钮被禁用；点重载才恢复。真机环境本身正常
  （`environment-status.json` = complete，torch 2.11.0+cpu 已装）。
- **根因**：`env` 查询首帧必返 `detecting=true`（探测线程在后台 import torch
  需数秒），而前端 `pollingNeeded()` 只在「运行环境」tab 对 detecting 轮询，
  其余 tab 返回 false，且 `load()` 里 `data.env` 一旦有值就不再重查——首帧的
  「检测中」被永久缓存。
- **修复**（`webui/index.html`，两处）：
  1. `load()`：`data.env.detecting` 期间每次刷新都重查 env；
  2. `pollingNeeded()`：env 处于 `detecting` 或 `progress_running` 时全 tab
     启动 5 秒轮询（原来仅 environment tab）。
- 重跑 `webui/build.py`，6 个侧栏页面同步再生成。

效果：徽章最多 5~10 秒自动翻为「已就绪」，训练按钮自动解锁，无需手动重载。

## 0.8.1 · 2026-11-07（适配 MaiBot 1.4.0 / SDK 2.21.0）

兼容性基线更新，运行逻辑不变。

- 使用官方最新 **MaiBot 1.4.0** 的真实 `PluginLoader` 与 `load_webui_extension` 验证：插件
  0.8.1 严格模式加载成功，51 个组件、6 个页面，`warnings=[]`、`errors=[]`。
- 使用宿主 **1.3.7** loader 做向后验证：同样加载成功且无警告，确认删除 `placement`
  不破坏旧宿主。
- 宿主 1.4.0 已弃用 WebUI 页面的 `placement` 字段；移除 6 个页面的该字段。页面仍由
  宿主侧栏承载，业务查询与动作绑定不变。
- `host_application.max_version`：`1.3.99` → `1.4.99`。
- `sdk.max_version`：`2.13.99` → `2.21.99`（实际运行环境 SDK 2.21.0）。
- `min_version` 保持不变：宿主 `1.3.6`、SDK `2.11.0`。
- 新增 WebUI 契约测试，防止已停用的 `placement` 字段回流。

**验证**（完整环境）：`pytest` **466 passed / 3 skipped（全量 469 项）**，变更集口径
**289 collected**；devkit 门禁 `PASS 3 / SKIP 0 / FAIL 0`。宿主验证使用官方 1.4.0
源码中的实际 loader，不是仅按版本号推断。

## 0.8.0 · 2026-11-07（性能、内存与运行数据治理）

本篇是纯工程优化：不改变模型结构、权重格式、判定公式、阈值语义或 WebUI
业务规则。旧 `weights.pt`、暂停断点、报告与回滚链继续可用。

**启动与内存**

- 推理进程的“运行时就绪”与“全部模型已加载”正式拆开：预热只完成
  `import torch` 与 `ping`，不再逐个加载全部启用模型。首个角色请求按需加载，
  冷启动时间不再随角色数线性增长。
- worker 模型缓存改为有上限的 LRU（默认 16，可用
  `CHAR_RECOG_MAX_MODELS` 调整）。超出后淘汰最久未用模型，常驻内存不再
  与配置角色总数同步增长。
- 主进程的 stdio 通道改为每个 worker 一个常驻 I/O 线程，替代“每次请求
  新建线程”；超时、熔断、进程回收语义保持不变。
- 推理线程默认从最多 4 改为 1。项目既有实测（六模型、4 核）为
  1 线程 311 ms、4 线程 718 ms；需要多线程的宿主可设
  `CHAR_RECOG_INFERENCE_THREADS`。
- 聊天路径直接把宿主已解码的 base64 交给 worker，去掉一次
  base64 解码后再编码的往返。

**训练**

- 图片读取、JPEG 解码与 letterbox 改为下一批预取；增广仍在主线程按原顺序
  执行，随机数消费顺序与旧实现一致。
- 验证集输入在单任务内缓存，上限 128 MiB；不满足整集容量时自动退回原路径。
  test/eval 仍按原语义独立计算。
- RSS 从每批采样改为每秒一次，进度 JSON 最多每 250 ms 写一次。
- 模型、断点、图片与 selection 的 SHA256 改为流式读取，避免一次性复制大文件。

**查询与 WebUI**

- 新增 `images(sha)`、`images(decoded)`、`images(character,removed,reason,label,group_id)`、
  `images(character,source,label)` 索引；只在旧库列迁移完成后创建。
- 同角色近重复匹配先用长宽比范围裁剪，再执行原有 pHash/解码比较。
- 启用角色、模型页 active/previous/threshold、模型目录体积均合并为单次查询/单次遍历。
- 报告 JSON 增加 `(路径, 大小, mtime_ns)` 进程内缓存，最多 4 份；文件被替换时自动失效。
- 缩略图按“条数 + 总字节”双重上限淘汰（96 MiB），命中时 touch 形成 LRU；
  清理从“每张图一次”改为“每页一次”。
- 训练/环境页的固定 5 秒轮询改为活动驱动：只有任务或安装运行时才继续，
  空闲时停止；页面重新可见仍立即刷新。
- 运行环境页新增“存储与模型缓存”面板，可查看逻辑/实际原图占用、去重节省、
  模型/任务/缩略图/安装包占用和 worker 模型缓存状态，并提供缓存清理按钮。

**运行数据**

- 原图改为内容寻址 blob + 每行独立硬链接：数据库路径、审计、备份和读取接口
  均不变，同一 SHA 的跨角色副本只占一份物理空间。非硬链接文件系统自动退回
  复制，不改变正确性。
- 启动时幂等迁移既有重复文件；失败只跳过，不删除原文件。
- 缓存清理只删除可再生成数据：超限缩略图、30 天前安装包缓存、无引用超过
  1 小时的孤儿 blob。原图、模型、报告、任务、暂停断点永不自动删除。
- 新增 `tools/package_plugin.py` 单包发布构建（保留底座，排除 tests/docs/tools/
  Git 与缓存）与 `tools/benchmark_workloads.py` 同机微基准。

**验证**

- 完整环境 **288 collected**（排除 `test_security_audit.py` 与
  `test_release_gate.py` 的变更集口径）。新增回归覆盖常驻通道、按需加载、
  缩略图单次清理与字节 LRU、硬链接去重、缓存安全边界、预取输出等价性与
  发布包清单。
- 未改动 `_manifest.json` 的宿主/SDK 版本区间。官方已发布 MaiBot 1.4.0 /
  SDK 2.21.0，但本轮未取得对应真机加载验证，不能凭开发机测试放宽上限。

## 0.7.3 · 2026-11-07（A1 依赖改由 Host 自动安装）

**背景**：0.7.2 把 phash 增强做成「可选依赖」。2026-11-07 实测发现
`imagehash.phash` 内部 `import scipy.fftpack.dct`，scipy 同样是实际硬依赖；
只装 imagehash 会抛 `ModuleNotFoundError`，被 `compute_phash()` 的异常保护吞掉后
**静默退回 0.7.1 的精确缓存**，部署方看不出任何异常。真机要生效必须手工装包。

**修法**

- `_manifest.json` 的 `dependencies` 新增一条 `python_package`：`imagehash>=4.3,<5`。
  MaiBot 1.3.x 的插件加载流程会对 `python_package` 自动安装（`uv pip install`，
  回退 `pip install`）；该字段此前已用于 Pillow / numpy，本次沿用同一机制。
- **不单独声明 scipy**：ImageHash 4.3.2 的 `Requires-Dist` 明确包含 `scipy`、
  `PyWavelets`、`numpy`、`pillow`，pip/uv 默认随 imagehash 一并装好。单独声明反而会被
  `test_declared_dependencies_cover_the_import_graph` 判为「声明了从不 import 的依赖」
  ——插件代码并不直接 import scipy。
- 补齐该门禁自身漏掉的两处元数据（0.7.2 引入 `recog/phash.py` 时未同步）：
  `HOST_PROCESS_GRAPH` 加入 `recog/phash.py`，`THIRD_PARTY_TO_DISTRIBUTION` 加入
  `imagehash -> imagehash`。**断言没有放宽**，「声明了的必须真的被 import」保持原样。
- `recog/phash.py` **不改**：`PHASH_AVAILABLE` 的降级保护继续保留，覆盖「自动安装失败 /
  Host 以 `--no-deps` 安装 / 自定义底层 Python 环境」等边界，避免把依赖缺失升级成
  插件加载失败。
- `requirements-worker.txt` 与 `pyproject.toml` 的依赖清单**不改**：phash 在
  `plugin.py` 主进程执行（第 33 行顶层导入），不在 torch worker 子进程；这两个清单
  服务于推理环境，不是 Host 自动安装的输入。
- 版本区间写成两段式（`>=4.3,<5`）：`test_release_gate.py` 的 `_declared_ranges()`
  用 `float()` 解析版本串，写三段会抛 ValueError。

**代价与风险**（相对 0.7.2「可选依赖」约定，这是刻意的方向变更）

- imagehash 从可选变**硬依赖**：Host 安装失败可能影响插件加载，不再只是 phash 降级。
- 传递依赖会带入 scipy（wheel 约 36.7 MB）与 PyWavelets；本机 TLS MITM 环境实测
  scipy 下载约 2 分钟。Host 在插件加载阶段安装，首次启动会变慢，离线 / 受限网络
  需预先准备。
- Host 会与自身 `pyproject.toml` 约束做交集冲突检测；scipy 1.18.1 要求
  `numpy>=2.0.0,<2.8`，与插件 `numpy>=2,<3` 有交集，真机仍以 Host 检测结果为准。
- 若 Host 以 `--no-deps` 安装 python_package，scipy 不会被带入，phash 会静默降级；
  此时需显式补装 scipy，或改回「用 numpy 直接实现 DCT-II」的零依赖方案（已实证结果一致）。

**验证**：`gate.sh` 静态自检、系统 py3.12 全量 pytest 与 2026-11-07 的 A1 真实依赖
实测均通过；具体用例数与哈希值见工作区交付报告。**未真机部署验证**。

## 0.7.2 · 2026-11-06（图片感知哈希去重，可选依赖）

**背景**：0.7.1 的推理缓存键是 `sha256(raw)`。同一张图换 URL、重新编码或缩放后字节不同，
精确键必然 miss，于是同一张图会重复跑一次模型推理。参考 mohobot
`mohobot/image_cache.py`（MIT）的感知哈希判定，把「视觉上同一张图」纳入复用。

**修法**

- 新增 `recog/phash.py`：`imagehash` + `Pillow` 为**可选依赖**，任一缺失时
  `compute_phash()` 返回 `None`，整条链路行为与 0.7.1 完全一致。不新增硬依赖、
  不改 `capabilities`、不改 `sdk.max_version`。
- `plugin.py::annotate_received_images`：精确键未命中时，在**完全相同**的
  `(模型版本, 阈值, DECODE_VERSION)` 作用域内查汉明距离 `< 5` 的感知哈希，
  命中则复用已有推理结果。作用域不一致一律拒绝——旧模型 / 旧门槛下的判定
  不允许被当成当前判定（延续 0.7.1 把阈值放进缓存键的约束）。
- 512 条 FIFO 淘汰时同步清理 `_image_phash` 索引，不留悬空条目。
- `NOTICE.md` 补上游 MIT 版权与许可声明全文。

**防护**

- `tests/test_phash_cache.py` 8 条：汉明距离与不可比输入、阈值边界（4 命中 / 5 不命中）、
  缓存作用域隔离、可选依赖降级、感知命中复用推理、改门槛 / 改解码版本不复用、
  FIFO 淘汰同步。
- 既有 `tests/test_annotation_policy.py` 16 条回归通过。

**验证**：`gate.sh` check_plugin PASS 72 / WARN 15 / FAIL 0。devkit 门禁的 pytest
因所选解释器缺依赖记 SKIP（不是通过），已改用系统 Python 3.12 补跑全量：
**437 passed / 13 skipped**（含本次 8 条）；`test_phash_cache.py` +
`test_annotation_policy.py` 单跑 24 passed。两个插件均**未真机验证**：
`imagehash` 未安装时走降级路径，真机是否安装该可选依赖由部署方决定。

## 0.7.1 · 2026-10-28（WebUI：跨区块跳转后改标签报 `API binding is not declared`）

**现象**：在「训练任务」或「模型版本」页点「查看错判」，再在错判网格里点「是X / 不是X」，
弹 `Error: API binding is not declared`，标签改不掉。图片列表本身加载正常。

**根因**：6 个入口页共用同一份 `webui/index.html`（`build.py` 只替换 `HOME_PAGE`），
区块之间靠 `showSection()` 就地跳转：`data-errors` → `images`、`data-report` → `training`、
`data-goto-capture` → `capture`。但宿主按**页**放行 action（`CustomPage.actions`，上限 20 个/页），
`webui.json` 此前只声明了「入口页自己那个区块」需要的 action —— training / models 没有 `label`，
所以跳进图片区块后写操作被宿主拒绝。`queries` 恰好每页都齐（都能查 `pictures`），
于是表现成「列表能看、只有改标签报错」，而不是整块不可用。

**修法**

- `webui.json`：`training` 补 `label` 与 `capture_*` 四个（16/20）；`models` 补 `label`、
  训练区块的 6 个写操作与 `capture_*`（19/20）。跳转可达的写操作全部就地声明，仍在宿主上限内。
- `webui/index.html`：新增 `IMAGE_MANAGEMENT = HOME_PAGE === 'images'` 门控。图片库的批量、
  上传、删除、恢复、全选只在「图片标注」页渲染；从其它页跳进错判视图时只保留单张改标签。
  理由是最省的做法：把图片库 8 个写操作全量复制到 6 个页面会顶破 20 个/页的限制。

**防护**

- `tests/test_webui_contract.py` 新增 3 条：跳转表必须与源码字面量对得上（`showSection('images')`）；
  **每页必须声明其可达区块会触发的全部写操作**（这条直接抓住本次回归）；`IMAGE_MANAGEMENT`
  门控必须落到 6 个生成页且 `HOME_PAGE` 各自正确。
- 旧契约测试只扫「可见区块」的静态标记，而图片网格是 JS 模板拼出来的，所以从 0.3.x 起一直漏检；
  本次把可达性（而非可见性）作为判据。
- 有 torch 环境下 269 collected（口径：`tests/` 去掉 `test_security_audit.py` 与 `test_release_gate.py`）。

## 0.7.0 · 2026-10-27（动图支持：GIF / APNG / 动态 WebP 统一取首帧）

**背景**：此前解码层先数帧、`n_frames != 1` 直接拒收，真实图库里 32.3% 的图片进不了库，
其中绝大多数是扩展名伪装成 `.jpg` 的动图 GIF（实测 583 个 GIF 里 551 个顶着 `.jpg`）。
QQ 聊天的动图主要走表情包通道（NapCat 把 `sub_type=1` 映射成 `emoji`），插件本来收得到，
只卡在解码这一层。

**决策依据**：`docs/decisions-animated-images.md`（D7 格式边界、D14 首帧与多帧实测、
D19 在线只取首帧、D20 原始字节去重、D21 审核页不播动图、D22 宿主压缩边界、D23 工具文案）。

### 新增

- 支持 GIF（含 APNG、动态 WebP）。**统一取第一帧**：识别、训练、缩略图、指纹都只看首帧。
  依据是 509 张真实动图的实测——首帧与 5 帧中位数的判定只差 11 张（2.2%），
  而「任一帧过线」会把负例误报从 32 张抬到 52 张。
- `recog/images.py` 新增 `decode_with_animation()` 与 `DECODE_VERSION`；`decode()` 保持在线语义
  （只解首帧、不读 `n_frames`、不扫后续帧），入库路径才需要动画标识。
- `plugin.py` 新增 `MAX_FORWARD_DEPTH=3`：合并转发最多下钻 3 层，深处的图片不再送 worker，
  恶意深嵌套不再把 `RecursionError` 抛在 6 秒预算里。

### 变更

- 格式白名单从 `JPEG/PNG/WEBP` 扩到 `JPEG/PNG/WebP/GIF`；拒收文案不再提「动图」，
  只报实际探测到的容器格式。
- 动图入库时 `decoded` 指纹写为 `animated:<原始sha>`：像素指纹只覆盖首帧，
  两张「首帧相同、后续帧不同」的动图会算成同一张，直接拿它精确去重会把真变体删掉。
  原始文件逐字节保留，`pHash` 不变，模糊合并照旧走 `similar()`。
- `plugin.py` 的识别缓存 key 并入 `DECODE_VERSION`：解码语义一变，旧判定不再被复用。

### 修复

- 工具 `recognize_character_image` 的描述去掉「（中V）」——插件 0.3.0 起就不再限定中V，
  这个括号会把调用方误导成「只能认中V角色」。同时补上覆盖范围：
  「识别消息中的图片包含哪些角色（仅覆盖已启用模型的角色）」。否则模型会把
  「这个角色没配模型」误报成「不是这个角色」（D23）。

### 防护

- 新增 `tests/test_animated_images.py`（14 条）：GIF/APNG/动态 WebP 首帧断言、
  `is_animated` 与 `n_frames > 1` 等价性、单帧 GIF 不算动图、伪装扩展名按内容识别、
  `MAX_PIXELS` 在解码前生效、原始字节逐字节保留、首帧相同但后续帧不同的两张都保留、
  同字节仍判重、聊天动图以 `label=NULL` 进审核队列、损坏动图不进库。
- `tests/test_annotation_policy.py` 新增 4 条：`DECODE_VERSION` 进缓存 key、
  `emoji` 段 GIF 既出提示也进捕获、forward 3 层照常识别且第 4 层起不下钻（含 60 层深嵌套）。
- `tests/test_security_audit.py` 的 F2/F3 改为「容器白名单 + 首帧语义」：允许集合含 GIF、
  源码不再出现帧数硬拒、`seek(0)` 必须在 `load()` 之前；BMP/SVG/截断文件仍被拒。
- 含 torch 环境下 266 collected（口径：`tests/` 去掉 `test_security_audit.py` 与 `test_release_gate.py`）。

### 已知边界（不修，写进 README）

- 宿主 WebUI 上传仍只收静态图（1.3.14/1.3.15 均如此），动图只能从聊天进来。
- 宿主在 Hook 之前会把 >16 MB 的图片压成首帧 JPEG：≤12 MB 按动图识别；12–16 MB 可能
  整条钩子被跳过；>16 MB 压缩成功时按静态首帧处理，压缩失败插件看不到。
- 审核页只显示首帧静态缩略图，不播动图；多帧在线聚合、多帧训练、MP4/WebM 不在本版范围。

## 0.6.4 · 2026-10-25（embeddable 解释器忽略 PYTHONPATH：子进程改按文件路径自举）

**现象**：0.6.3 的日志首行已经把现场写清楚了 —— 路径全对、`recog/environment.py`
确实存在（preflight 通过），却依旧 `No module named 'recog'`：

```
[launch] python=E:\mai\maibot\.onekey\environments\<uuid>\python.exe
         plugin_root=E:\mai\maibot\plugins\char-recog
         pythonpath=E:\mai\maibot\plugins\char-recog
```

同时「环境 · 检测中」「版本 检测中…」「实际来源 检测中…」永远不结束 —— 环境探针
`-m recog.probes` 撞的是同一堵墙。

**根因**：`.onekey/environments/<uuid>/python.exe` 是 Windows **embeddable** 发行版。
目录里一旦存在 `python*._pth`，Python 就会**忽略 PYTHONPATH**、也**不把 cwd 放进
`sys.path`**（等效于 -E -s）。因此 `python -m recog.x` 在解释器启动阶段就解析失败：
0.6.3 补的 PYTHONPATH 与 cwd 全部无效，preflight 也拦不住（文件确实存在）。

**修法**：不再让解释器去解析模块名，改为按**文件路径**启动 `recog/launcher.py` ——
脚本自身使 `sys.path[0]` 落在 `recog/`，再把插件根显式 `insert` 进去，自举与任何环境
变量配置彻底解耦。overlay 的优先级语义从 `bootstrap.py` 抽成 `activate()` 由 launcher
调用，顺序仍是「overlay → 插件根 → 其余」。

### 修复

- 新增 `recog/launcher.py`：
  `python -X utf8 <插件根>/recog/launcher.py [--overlay <目录>] <模块> [参数...]`。
- 四条启动链统一改走 launcher：安装控制器（`recog.environment`）、训练/推理 worker
  （`recog.worker`）、环境探针（`recog.probes`）、解释器探针（`recog.probes`）。
- `Service.runtime_command` 的 overlay 表达由 `-m recog.bootstrap <目录>` 改为
  `--overlay <目录>`；`bootstrap.py` 抽出 `activate(overlay)`，旧的 `-m recog.bootstrap`
  入口保留兼容。

### 防护

- `tests/test_child_env.py` 扩到 5 条：新增「全仓禁止 `-m recog.*` 命令字面量」（AST 扫描
  list/tuple 中同时出现 `-m` 与 `recog.` 的元素）与「launcher 必须存在且显式插入插件根」。
  反向验证：把 `_spawn` 改回 `-m recog.worker` → 门禁 FAIL 并报出行号。
- `SUBPROCESS_GRAPH` 与安全审计的文件清单纳入 `recog/launcher.py`。
- 本地沙箱实测：`cd C:\` + `PYTHONPATH` 置空 + 走 launcher → `recog.probes` 正常输出；
  同一条件下 `-m recog.environment` 逐字复现真机报错。

### 测试

0.6.0 口径 248 collected（0.6.3 的 246 + 本版新增 2）。

## 0.6.3 · 2026-10-25（安装控制器起不来：`-m recog.*` 只靠 cwd 找包）

**现象**：「运行环境」页点「安装 PyTorch (CPU)」后任务永远停在「处理中」，版本、
实际来源、依赖状态永远「检测中…」，日志只有一行：

```
E:\mai\maibot\.onekey\environments\<uuid>\python.exe: Error while finding module
specification for 'recog.environment' (ModuleNotFoundError: No module named 'recog')
```

**根因**：安装控制器靠 `python -m recog.environment` 启动，而 `-m` 能否解析出这个包
**只**取决于 `sys.path` 里有没有插件根。原实现把这件事单独托付给
`Popen(cwd=Path(__file__).resolve().parents[1])` —— 一个隐含前提。cwd 一旦不是插件根，
子进程在解释器启动阶段就退出：没有 traceback，父进程也无从感知，状态文件一直停在
`running`，前端于是永远「检测中」。

本地复现（在任意不含 `recog/` 的目录执行）：

```
$ cd C:\ && python -X utf8 -m recog.environment
python.exe: Error while finding module specification for 'recog.environment'
(ModuleNotFoundError: No module named 'recog')
```

与真机日志逐字一致；同一命令补上 `PYTHONPATH=<插件根>` 即可正常加载。

### 修复

- **三条子进程启动链都显式带 `PYTHONPATH=插件根`**：`environment.launch`（安装控制器）、
  `service._spawn`（训练/推理 worker）、`dependency_download.wheel_urls`（解释器探针）。
  自举不再依赖 cwd 这一隐含前提；原有 `PYTHONPATH` 叠加而非覆盖，overlay 的优先级仍由
  `recog.bootstrap` 保证，不受影响。
- **启动即死不再沉默**：`launch` 在 spawn 后 0.8 秒探活，退出码非 0 就把日志尾部写进
  `environment-status.json` 并抛错 —— 前端立刻显示失败原因，不再无限「检测中」。
- **preflight**：启动前确认 `<插件根>/recog/environment.py` 存在，缺失时把具体路径写进错误。
- **日志首行固定记录现场**：`[launch] python=… plugin_root=… pythonpath=…`，之后再遇到
  路径类故障可一眼判定。

### 防护

- 新增 `tests/test_child_env.py`（3 条）：AST 断言三处子进程启动都带 `env=`；
  `child_env()` 的插件根必须是 `PYTHONPATH` 第一项且保留原值；`log_tail` 的降级行为。
  反向验证：删掉 `_spawn` 的 `env=` → 门禁 FAIL 并报出具体文件与行号。

### 测试

0.6.0 口径 246 collected（0.6.2 的 243 + 本版新增 3）。

## 0.6.2 · 2026-10-25（WebUI 六个页面全白：模板字符串被改坏，整块脚本不解析）

**现象**：0.6.1 之后，角色识别的每一个自定义页面都停在静态空壳上 —— 角色下拉框空白、
右上是「模型状态加载中 / 环境检测中」、图库一直转圈、页脚「等待首次加载」。服务端
日志干净，那些页面绑定的 API 一个都没被调用。

**根因**：0.6.1 删掉「内容类型」提示（`data.form.coverage_text` 那段）时，把外层
模板字符串的闭合一起带走了 —— 残留 `</p>` 与 `` ` : ""} `` 两处碎片：

```js
... : ''}</p>` : ""}${data.form.eval_groups ? ...
```

`<script type="module">` 在**解析阶段**就抛 `SyntaxError: Unexpected token ':'`，
一行 JS 都不执行。模块脚本的解析失败不触发 DOM 事件，也进不了页面里的任何 `catch`，
所以插件侧完全无感；静态 HTML 又是由 `build.py` 预置好的，外壳照常显示 —— 于是表现成
「页面在、数据全没有」。

定位方式：逐版本 `git show` 出 `webui/index.html`、抽出 module 脚本跑 `node --check`。
0.5.20（`351e1eb`）通过，0.6.1（`dfd4fdd`）首次失败，确认由该版引入。

### 修复

- **`webui/index.html` 就绪度模板补回结构**：删掉 `</p>` 与 `` ` : ""} `` 两处残留，
  `renderTraining` 里的 `${}` 嵌套恢复平衡；`data.form.coverage_text` 的展示按 0.6.1
  的意图保持移除。
- **页面初始化失败不再静默**：原先 `await maibot.ready` 没有超时也没有兜底，宿主不注入
  SDK、或握手不完成时，页面同样是「空壳且零提示」。现在 `boot()` 先显式检查
  `window.maibot`，`ready` 8 秒未完成即超时，两种情况都把原因以红色 banner 写到页面
  顶部（并继续抛出，F12 可见完整堆栈）。

### 防护

- **新增 `tests/test_webui_scripts.py`（8 条）**：对 7 个页面逐一跑 `node --check`；并
  要求 `webui/*.html` 与「用当前 `index.html` 重跑 `build.py`」的结果逐字节一致。
  这正面补上了既有门禁的盲区 —— 此前 30 个测试文件全部只审 Python 侧，没有任何一条
  读过 HTML 里的脚本，0.6.1 的语法错误因此一路通过全检。
- **反向验证**：把 `webui/index.html` 换回 `dfd4fdd` 版本 → 语法门禁 1 条 FAIL、同步
  门禁 FAIL；只改 `index.html` 不重跑 build → 同步门禁 FAIL。两条门禁都能被真实缺陷
  触发，不是摆设。
- **未装 node 时用例 skip 并打印原因**（不静默通过），避免在无 node 的 CI 上出现假绿。

### 测试

0.6.0 口径 243 collected（0.6.1 的 235 + 本版新增 8）。

## 0.6.1 · 2026-10-25（上线前全检修复：聊天捕获失效 / RCE / 迁移原子性 / 门禁假绿）

一次上线前全检（产品评审 + OWASP/STRIDE 安全审计 + QA 门禁）查出 6 个阻塞项，
全部在本版修掉。**最严重的一条让 0.6.0 的主打功能之一完全静默失效，且没有任何
测试报出来** —— 根因是门禁自己瞎了，见下面第四节。

### 修复

- **聊天捕获 100% 失效（P0，功能回归）**：0.6.0 把 `Store.ingest` 从 9 个参数砍到
  6 个（删掉三个标注轴），`result_promote` 调用点同步改了，**`_capture` 漏改** ——
  仍传 8 个位置参数，每次捕获都抛 `TypeError`。异常落在
  `plugin.py` 的 `except Exception` 里只打一行 WARNING，且 `_capture` 跑在
  `loop.run_in_executor` 里返回值无人消费，于是真机表现为「待确认队列永远是空的」，
  没有任何报错。`SELECT * FROM images WHERE source='chat'` 实测 0 行。
- **`torch.load(weights_only=False)` 任意代码执行（P0，CWE-502）**：
  `recog/model.py` 恢复训练断点时显式关闭安全加载。已构造恶意 `.pth` 实战复现
  （`__reduce__` → `eval`，标记文件被写出）。同文件另两处（底座、线上模型）本来就是
  `True`，只有断点这一处是 `False`。改成 `True` 后 RCE 关闭；顺带把断点里的 numpy
  RNG state 从 ndarray 元组改成原生 dict 序列化，避免 `weights_only=True` 的白名单
  逐个登记 `numpy.dtypes.*DType`（实测漏一个就整体加载失败，且换 numpy 版本就变）。
- **断点完整性校验自指（P0，CWE-345）**：原先读 `resume.pt` 同目录的
  `resume-audit.json` 自我印证，而该文件由同一个 worker 紧跟在 `torch.save` 之后
  写入 —— 同目录同写者，伪造一对即可通过（原审计测试逐字复制那套逻辑并断言它确实
  放行）。基准改存数据库新表 `job_checkpoints`，与 `resume.pt` 分处两个文件。
- **0.6.0 表重建迁移非原子、非幂等（P0）**：`images` 表重建的 5 条 DDL/DML 每条
  独立提交，两个崩溃窗口都实测可复现：① 进程死在 `DROP TABLE images` 之后 →
  `images` 表消失、插件下次加载即 `no such table`；② 留下孤儿 `images_v6` →
  真实 `Store()` 抛 `table images_v6 already exists`，**插件再也加载不起来**。
  现在整段包在 SAVEPOINT 里（SQLite 的 DDL 是事务性的），开头先
  `DROP TABLE IF EXISTS images_v6` 使其幂等，并能在检测到孤儿状态时自动补完 RENAME。
- **5 个 API 在空参数下抛裸异常（P1）**：`self_images` 的 `page=0`/未知 `view`、
  `self_select_report`/`self_select_errors` 的空 `job_id`，以及 `self_upload` 把空
  `upload_id` 直接透传宿主。统一走 `_action` 拿错误契约，或前置校验。
- **uploads/ 孤儿文件（P1）**：同根因，`ingest` 一抛异常那个 `.img` 就永久留在磁盘
  且无日志。`_capture` 改 try/finally 清理；`on_load` 增加按 mtime 的孤儿扫描。

### 防护

- **WebUI 自定义 Python 路径加允许列表（P1，提权面）**：原先只校验 `is_file()`，
  而这个路径随后被当作**可执行程序**跑进 `subprocess`（`Popen` / `uv pip install` /
  `recog.probes`）——等于「能登录 dashboard ≈ 宿主任意程序执行」。现在只接受插件
  数据目录内的受管位置（`dependencies/` 或 `venv*`），其余拒绝。
- **角色名字符集（P1，自伤型提示注入）**：角色名经 f-string 原样进入 LLM 上下文
  提示，原先只校验非空 + ≤32 字，换行/引号/方括号/Unicode 双向控制符都能改提示词
  结构。现在禁这一类字符（黑名单而非白名单——角色名要支持中日韩与各种怪名字）。
- **版本约束断流（P1）**：四处都声明 `Pillow>=11,<13` 而覆盖层实装 13.0.0，约束从未
  被强制执行。上限抬到 `<14`，非 torch 依赖改为钉死精确版本，并新增测试断言
  「声明区间必须覆盖实装版本」，防止再次漂移。
- **`activate` 走 offload（P1，事件循环）**：全文唯一一处在 async 里直接碰 SQLite
  的地方。WAL 下看不出问题，但 `sqlite3.connect(timeout=30)` 意味着非 WAL 部署
  （网络盘 / 部分 NAS）下一次读最长挂住事件循环 30 秒，期间整个 bot 收不到消息。

### 性能

- **推理 worker 的 N+1（P1）**：请求循环里每角色一次 `store.active()`，加
  `load()` 里的 `store.models()` 全表扫，每次都新开一条连接。8 角色实测
  42.2 ms + 39.9 ms，改成长连接 + `{version: record}` 索引后 **4.0 ms**（快 10×），
  且 20 角色装机下差距线性放大。
- **全库 SHA256 跑两遍（P1）**：训练前闸门与训练后审计各自 `read_bytes()` 一遍整个
  图库。审计那遍改用 `(size, mtime)` 复核，只有元数据变了才重算 —— 400 文件 / 98 MiB
  实测单遍 0.15 s，真实图库按 GB 计、冷缓存下原本是分钟级的白付 I/O。
- **缩略图缓存设上限**：`thumbnails/<sha>-512.jpg` 只增不减，与图片库同寿命增长。

### 测试与门禁

- **新增 `tests/conftest.py`：装上 SDK 桩，解开「门禁假绿」（P1）**。
  `test_plugin_loads.py` / `test_tool.py` / `test_annotation_policy.py` 三个模块
  `importorskip("maibot_sdk")`，开发机没装宿主 SDK 时**整模块跳过，pytest 连收集都不
  做** —— 共 28 个测试函数对门禁完全不可见，`plugin.py` 897 行零执行覆盖。
  这正是上面那条 `_capture` 漏改能漏网的根本原因。桩只提供 `plugin.py` 实际 import
  的 8 个符号，不实现权限模型与 `ctx`。
  `tests/test_security_audit.py` 里原来「加载完就把桩摘掉」的写法随之改成保存再还原
  —— 无条件 `pop` 发生在 pytest 的**收集阶段**，会把 conftest 的桩一起清掉，
  等那些文件真正执行时报 `ModuleNotFoundError`（实测复现）。
- **CI 无 torch 时不再在收集期崩**：`test_security_audit.py` 原先在模块顶层导入
  `recog.model`（连带 `psutil` / `torch`），而仓库 CI 刻意不装 torch——push 后会在
  collection 阶段直接红。改为该用例按需导入，缺 torch 时只跳过这一条，审计其余用例照常执行。
  `test_changelog_test_count_matches_the_shipped_test_suite` 的 235 条口径同样只在完整
  环境成立，无 torch 时改为跳过（本地含 torch 时仍强制校验）。
- **门禁数字回到文档声明的原样**：0.6.0 条目自称 `235 collected / 234 passed /
  1 skipped`，全检时实测只有 `202 passed / 3 skipped`，一度被当成「文档数字过期」。
  **实际上文档是对的**——差的那 33 条正是被假绿藏住的用例。补上 conftest 后：
  0.6.0 变更集口径 `235 collected / 234 passed / 1 skipped`（与文档完全一致），
  全量 `412 collected / 409 passed / 3 skipped`。
- 新增 `test_A5b`（numpy RNG state 序列化往返）、`test_A4` 改写为证明伪造一对不再
  被接受、两条版本约束断流测试。

### 清理

- 删掉 `training_active` 准死状态：它由 `train_lock` 与 `_state` 两把不同的锁分别
  写，全文只有一次「读自己刚写的值」，没有别的消费者；`desired_threads` 已承载全部语义。
- `freeze()` 的 N+1 改成内存 JOIN；`.fetchone()[0]` 在 groups 缺行时由 `TypeError`
  改为业务上该抛的 `ValueError`。
- base64 入口上限统一为从 `images.MAX_BYTES` 推导的 `MAX_BASE64_BYTES`（原先硬编码
  28 MiB，换算回原始字节 22.1 MiB，已越过 20 MiB 上限，两个口径互相矛盾）。
- `plugin.py` 一处靠 `and` 优先于 `or` 成立的条件补上括号。

### 已知局限（本轮未改，需真机确认）

- **数据目录权限**：审计建议 `chmod 0700`，但 **MaiBot 跑在 Windows 上，POSIX 权限位
  不生效**（实测 `os.chmod(dir, 0o700)` 后 mode 仍是 `0o40777`）。真要收窄得用
  NTFS ACL，超出本版范围，留待后续。
- GPU/CUDA 分支、宿主 dashboard 授权模型、符号链接守卫行为化复现、提示注入实际效果
  等仍需真机验证，详见上线前全检报告第 5 节。

### 升级说明

- 老库首次加载时自动迁移（同 0.6.0，三列物理删除，不可逆），升级前请备份
  `catalog.sqlite3`。0.6.1 的迁移本身是幂等且原子的，重复加载不会报错。
- `job_checkpoints` 是新表，`CREATE TABLE IF NOT EXISTS` 自动建立，无需手工操作。
- 0.6.0 遗留的孤儿 `images_v6`（若曾遇到「插件加载不起来」）会在下次启动时自动补完
  重命名恢复，无需手工删文件。

### 验证

本版变更集口径（即不含 `tests/test_security_audit.py` 与 `tests/test_release_gate.py`
两个上线前审计产物的收集数）：`pytest tests` → **235 collected / 234 passed /
1 skipped / 0 failed**。全量（含那两个文件）：**412 collected / 409 passed /
3 skipped / 0 failed**（313.19s，含 torch）。

> 这两个口径由 `tests/test_release_gate.py::
> test_changelog_test_count_matches_the_shipped_test_suite` 盯着：它只认本条目里
> 第一个 `N collected`，也就是上面这个「变更集口径」的数字。改口径时记得同步改这里，
> 否则这条测试会红。

## 0.6.0 · 2026-10-24（撤掉标注轴：内容类型 / 文字叠加 / 负例分档）

这三个字段从来只喂报告里那三张分档表：不进模型输入、不影响训练、不影响识别。问题在
标注本身不可靠——同一个人隔一周标同一张图会给出不同答案（「平涂」与「厚涂」的界线
本来就是主观的），而**对不可靠标签做聚合，等于把噪声当诊断**。同时素材通常混着各种
画法，按批标注在实际使用中不成立，只能逐张点，成本和收益倒挂。

### 移除

- **数据库**：`images` 表物理删除 `style` / `neg_type` / `has_text` 三列（重建表迁移，
  不依赖 SQLite 3.35+ 的 `DROP COLUMN`）。标签、划分、来源、捕获得分原样保留。
- **后端**：`set_style` / `batch_style` / `style_coverage` / `by_style` / `by_text` /
  `by_neg` / `style_advice` 全部删除；`ingest`、`images`、`confirm_capture` 不再收标注参数。
- **WebUI**：上传弹窗的三个标注字段、图片库的两个筛选器与「未标注类型」视图、批量条
  的三个下拉、训练页与报告页的三张分档表全部下架；`webui.json` 同步移除对应声明与
  参数，`images_batch_style` / `image_style` 两个 action 删除。
- **测试**：`test_style_metrics.py` / `test_neg_axis.py` / `test_text_marker.py` 整删；
  新增 `test_annotation_axes_are_gone_everywhere`，防止这三个字段被悄悄加回来。

### 保留与变化

- **固定评估集保留**（跨版本可比的唯一保障），但预算从「按类型分档累加（每档 25 /
  每个负例分档 15）」改为**每类一个上限 25 组**，加 `(宽,高)` 整批隔离规则不变。
- 报告表格里的「评估集」从三张分档表变成 `metrics` 里的**一行**，与验证集/测试集并列。
- **聊天捕获确认不再强制选内容类型**——0.5.x 里这是全插件唯一的人工标注硬阻断
  （`confirm_capture` 直接抛错），去掉后确认变成一步。
- 「哪类图认不出」改为**单图归因**：报告里的「查看错判」直接列出被判错的图，人眼看
  画风即可，不再需要事先给全库打标签才能聚合出这个问题。

### 升级说明

- 老库首次加载时自动迁移，三列被物理删除，**此操作不可逆**；升级前请备份
  `catalog.sqlite3`。
- 历史报告的 `eval_predictions` 里仍带旧的 `style`/`neg_type`/`has_text` 字段（JSON
  快照不会被改写），新版不再读取它们，历史报告数值不受影响。

### 验证

`pytest tests` → **235 collected / 234 passed / 1 skipped / 0 failed**（分两批跑，单批约
2–3 分钟）。新增 `tests/test_plugin_loads.py`：`check_plugin.py` 与 `smoke_test.py` 用裸
文件 spec 加载 `plugin.py`，对包形态插件一律报 `attempted relative import with no known
parent package`，所以把「能导入 / 能实例化 / 清单与 pyproject 版本一致 / 每个 WebUI 页面
入口存在」按宿主的加载方式补成测试。

## 0.5.26 · 2026-10-24（模型版本可删，使用中与训练引用有保护）

模型页此前只有启用与回退，历史版本会一直占着磁盘。但 `models/<版本>/` 不只是权重：
任务记录被清理后，报告和快照也归档在这里，所以删除不能直接 `rmtree` 了事。

### 删除范围

- 每张非使用中卡片新增「删除版本」，另有复选框 +「删除所选」，一次最多 50 个；
  使用中的卡片不渲染两种入口。
- 批量里只要有使用中的版本，整批拒绝，不做部分删除（与任务记录清理一致）。
- 未结束任务（排队 / 运行 / 暂停中 / 正在取消）把该版本当父模型时拒绝删除，并指出
  任务；已结束任务的 snapshot 不会再被读取，不参与拦截。
- 删除顺序：先删 `models/<版本>/` 整目录（权重、审计、归档报告/快照），成功后删
  `models` 行并清空指向该版本的 `previous:<角色>`；目录被占用时保留该行、回显失败
  数量，可稍后重试。
- 训练任务记录保留；任务记录仍在时，任务页的报告不受影响。
- 启用与删除共用一把短锁：模型加载成功后会再次确认版本仍存在，避免并发删除把刚启用
  的版本移走。
- 版本卡片显示目录占用（含归档文件），确认框按所选合计并写明不可恢复、回退记录会清除。

### 顺手修掉

- `versions` 的 `can_rollback` 原来只判断 `previous` 指针非空。删除回退目标后指针会被
  清空，但旧逻辑也会让指向已消失版本的指针显示成可点按钮；现在要求目标版本仍存在。

### 验证

`pytest tests` → **216 passed / 5 skipped**（59s）。新增 `tests/test_model_delete.py`
覆盖：目录与行删除、任务记录保留、使用中整批拒绝、暂停任务的父模型拦截、已完成任务
不拦截、回退指针清理、非法与超量编号、页面声明。浏览器冒烟（本地假桥）确认：3 张版本
卡只为 2 张非使用中卡片渲染勾选/删除、体积徽标、勾选合计、单卡与批量确认文案、
`delete_versions` 载荷与释放体积提示，无控制台错误；宿主内嵌浏览器当时没有可见视口，
未能截屏做像素级排版检查。

## 0.5.25 · 2026-10-24（任务记录可筛可删，模型报告留档）

训练任务记录原来按时间平铺所有角色，跑到十几条就要滚很久，想找某个角色的某次任务
也只能靠认日期。后端本来就有 50 条上限，所以这一版只改「怎么显示」和「怎么清」。

### 任务记录

- 新增「角色范围」（默认只看当前角色）与「状态」（全部 / 已完成 / 失败或中断 / 已取消 /
  已暂停）筛选，选择写入 `ui_state`，切页回来保持。
- 默认只显示最近 5 条，底部「显示全部 N 条 / 收起」；换筛选后重新折叠。
- 评测报告的两个下拉跟随当前筛选，不再把所有已完成任务平铺成一个长列表。

### 手动清理

- 每张任务卡新增「删除记录」，另有复选框 +「删除所选」，一次最多 50 条。
- 只允许删除已完成、失败、中断、已取消、已暂停的任务；运行中的一律拒绝。
- 删除前用页面内 `<dialog>` 确认（沙箱不允许 `confirm()`）；已暂停任务会额外提示断点
  一并删除。
- **完成的训练任务会留档**：先把 `report.json` 与 `snapshot.json` 复制到
  `models/<任务>/`，再删 `jobs/<任务>/` 与数据库行。模型权重、模型版本、图片标注都不动。
  留档不是可选项——图片列表与下一次增量训练要从快照里读已训练清单，报告和「查看错判」
  也从这里读；只删任务记录会让对应模型版本失去这两项能力。
- 目录被占用（Windows 常见）时保留该任务记录并回显失败数量，可稍后重试，不会留下
  看不见的孤儿目录。
- `store.report()` / `trained_sources()` 改为 jobs → models 两级查找，模型页的
  「查看报告 / 查看错判」在任务记录清理后照常可用。

### 顺手修掉

- 「重建评估集」原来用原生 `confirm()`。宿主 custom 页在 `sandbox="allow-scripts"`
  的 iframe 里，不带 `allow-modals` 时 `confirm()` 静默返回 `false`，按钮等于没反应。
  现在和删除共用页面内确认框。

### 验证

`pytest tests` → **209 passed / 5 skipped**（52s）。新增 `tests/test_job_delete.py`
覆盖：完成态任务删除后模型/权重/报告/快照仍可用、失败与暂停任务清理、运行中拒绝、
非法与超量 id 拒绝、筛选声明与 `ui_state` 白名单。浏览器冒烟确认：默认 8/12 条只渲染
5 张卡、筛选与展开/收起、复选与批量删除确认、`ui_save` 带上新的两个筛选。

## 0.5.24 · 2026-10-24（选项持久化落到插件库 + 静默轮询）

0.5.23 用 `localStorage` 记页面选项，在真机上完全无效：宿主把 custom 页放进
`sandbox="allow-scripts"` 的 iframe，文档是不透明源，读写 `localStorage` 直接抛
`SecurityError`；代码里的 `try/catch` 把它吞了，于是每次切页都回到默认值。上一轮
在普通 HTTP 页面上做的冒烟因此没有代表性。

### 选项改为后端持久化

- `settings.ui_state` 保存角色、图片筛选、训练选项与「待确认」的角色范围；
  新增 `ui` 查询在页面启动、第一轮业务查询之前恢复，新增 `ui_save` 动作回写。
- 所有 6 个页面都声明这两个绑定（页面是独立文档，少一个就会在那一页丢选择）。
- 读写都过白名单：未知键丢弃，非法选项/尺寸/角色名不落库；库里已有脏数据在读取时修复。
- `ui_save` 串行发送：同一时刻最多一个请求，期间的新改动合并成一次，避免撞上宿主的
  并发上限，也不会在用户刚改完就切页时丢最后一次选择。

### 轮询不再闪按钮

- 5 秒自动轮询（训练/环境页）改成静默：不动「刷新」按钮的文字与禁用态。
- 静默加载会比较各区块数据，全部没变就不重建 DOM；手动刷新仍显示「更新中…」。
- 排队的刷新记住自己是否静默，手动刷新排队后不会被后续轮询“洗成”静默。

### 验证

`pytest tests` → **202 passed / 5 skipped**（51s）。新增 `tests/test_ui_state.py`
覆盖往返、合并、显式 `null` 尺寸与脏数据修复，并锁住「每页都声明 `ui` / `ui_save`」。
另外用 `sandbox="allow-scripts"` 的 iframe 复刻真机：确认 `localStorage` 抛
`SecurityError`、两个独立文档之间能恢复角色与筛选，且 5 秒轮询期间按钮文字始终为
「刷新」、查询确实发生。

## 0.5.23 · 2026-10-24（待确认队列跨角色汇总 + 选项持久化）

0.5.22 的「待确认」页沿用了其他页的单角色模型：头部选谁就只能审谁的图。多个角色同时
开着聊天捕获时，得来回切角色才能看全；而宿主每个侧边栏页都是独立文档，切页即重载，
角色和筛选每次都退回默认值。这一版修掉这两个手感问题。

### 待确认：默认看全部角色

- 队列查询允许空角色（**仅** `view=captured`），跨角色按捕获分数全局排序；其他视图
  仍然强制要求角色，不会误把整库混在一起。
- 页面新增「角色范围」筛选，默认「全部角色」，可切到单角色；顶部计数与「已自动处理」
  跟随当前范围。
- 头部角色选择器在该页隐藏，避免两个「角色」控件互相打架；训练页的「去待确认」仍会
  把范围预设为当前角色。
- **配额不变**：仍是每个角色 100 组，跨角色汇总只影响浏览，不影响收集上限。
- 确认/撤销/彻底删除都使用**该图组自己的角色**，与页面筛选无关；防误标的校验照旧生效。
- 「已自动处理」的旧数据清理跟随当前范围：全部角色时清全库，选中单角色时只清该角色。

### 切页后不再丢选项

- 新增 `localStorage` 偏好（键 `char-recog.ui`）：角色、图片筛选（视图/内容类型/文字
  标记）、训练选项（增量或从头、设备、输入尺寸）、待确认的角色范围。
- 全部读值都过白名单校验，损坏或过期数据回落到默认值；勾选图片、跳过组、浏览位置仍
  是一次性状态，不落盘。

### 测试

`pytest tests` → **196 passed / 5 skipped**（89s）。新增跨角色队列、空角色仅限待确认、
确认/撤销按行走、全库清理四条用例；浏览器冒烟验证了快捷键确认取行内角色、以及两个
独立页面之间的偏好恢复。

## 0.5.22 · 2026-10-24（「待确认」页 + 捕获入库闸门）

0.5.20 把聊天里拿不准的图收进了库，但没有单独的审核入口：它们混在「未标注」视图里，
和网页上传的图一起翻，还要回图片标注页补内容类型。这一版给它们一条完整流水线。

### 新页面「待确认」

- 第 6 个侧边栏页（`webui/capture.html`），只列 `source='chat'` 的待审图组，按图组折叠
  （同图变体只问一次）。
- 排序：捕获分数从高到低，同分按时间正序；一页 24 组。
- 键盘优先：`1/2/3` = 是·平涂/厚涂/实拍，`4` = 不是，空格 = 跳过（仅本次浏览，不写库），
  `U` = 撤销上一步。
- 「是」必须同时选内容类型；「不是」可选负例类型；身份与类型在一个事务里写入，
  避免出现「有身份没类型」的半成品。
- 「彻底删除」是次要入口，带确认、不绑快捷键、不进撤销栈；撤销只保留最近一步。
- 空队列、捕获关闭、队列满额分别有说明；顶部显示待确认组数、上限与已自动处理数量。

### 捕获入库闸门（只对 `source='chat'`）

- 纯色/近纯色 → 不写库，删除 `uploads/` 临时文件；
- 要并入的图组已有可用成员（`removed=0 AND reason=''`）→ 不写库——入库必被标
  duplicate，队列又不显示，纯占盘；
- 图组连接了不同 split → 不写库；
- 组内成员全被移除或全是纯色 → 允许入库，它会成为该组唯一可用成员；
- 精确重复（sha/decoded）沿用原逻辑，直接复用已有记录。
- 网页上传不受影响；跳过只删临时文件，聊天路径无感，异常仍只记 debug。

### 配额与清理

- `capture_pending` 从行数改为**可审组数**，谓词与队列一致（未标注、未自动排除、
  同组没有真值）；100 组配额同口径。
- 闸门生效后新捕获不再带 `reason` 入库，训练页「待确认」数字变小是校正后的真实值。
- 「已自动处理」只剩老数据；新增一次性清理动作，只删
  `source='chat' AND reason!='' AND label IS NULL` 的记录与文件，与「彻底删除」
  共用底层 purge。额外的 `label IS NULL` 防止误删身份冲突图里的人工真值。

### 测试

`pytest tests` → **192 passed / 5 skipped**（86s）。新增 `tests/test_capture_review.py`
覆盖闸门、队列口径、确认/撤销/真删、清理与配额，契约测试同步为 6 页清单。

## 0.5.21 · 2026-10-22（异常路径收口：SQLite 错误不再裸奔）

上线前全检（代码审查 + 安全审计 + QA）的两条 🟠 级修复，同一根因：全项目对
`sqlite3.Error`（库锁、IOERR 等 `OperationalError`）零防御，而这类异常既不是
`ValueError` 也不是 `OSError` 的子类，会从所有既有兜底里穿过去。

### 聊天捕获线程：异常不再无声消失

`_capture` 跑在 `run_in_executor` 线程里、返回值无人消费——异常一旦逃逸，连
asyncio 的 "never retrieved" 警告都不会有，入库失败（含库锁超时）对管理员完全
不可见。现在：

- 预期拒绝（`ValueError` / `OSError`）维持原样，记 debug；
- 其余异常（`sqlite3.Error` 等）新增兜底，记 **warning**（含异常类型与消息），
  chat_capture 的静默故障从此在日志里可见。

### WebUI 动作与报告：统一错误结构

- `_action` 是全部 WebUI 动作 / API 的漏斗：新增 `sqlite3.Error` 分支，收敛为
  `{"success": false, "error": "数据库错误：…"}`（后台留 warning 日志），不再把
  裸异常抛给宿主。
- `result_promote` 的取图阶段、报告页的 `style_coverage` / `eval_plan` 降级分支
  同步补上 `sqlite3.Error`——DB 抖动时报告页按既有语义降级，而不是整页报错。

测试：`pytest tests` → 全绿（见报告）。

## 0.5.20 · 2026-10-22（聊天里拿不准的图，进「待确认」队列）

补上 0.5.19 明确留下的缺口：以前聊天里的自动标注只做推理、不落盘，所以「在群里看到判错」
这件事根本无法纠正 —— 证据图在消息处理后就被丢弃了。

### 只收「模型自己也不确定」的那一段

- 捕获区间 **0.4 ≤ 得分 < 0.9**（`CAPTURE_BAND`）：高于 0.9 是模型很确定的，学不到东西；
  低于 0.4 是被直接否掉的，群里的无关图会把它淹掉。
- 取区间内**得分最高**的那个角色作为归属（`capture_candidate()`，用原始结果而不是 `top1` ——
  0.5 这类分数过不了阈值，永远不会成为 top1，而这恰恰是最值得收的）。
- 已知边界：**完全不命中的漏判（<0.4）不会进队列**。要收这类需要把下限调低，但会显著增加存储。

### 收进来的是「待确认」，不是真值

- 入库时 `label=NULL`，同时记 `source='chat'` 与 `model_score`。
- 直接标成「是」等于让下一次训练把模型的猜测当真值（自训练污染），所以不做。
- 训练页显示「聊天捕获待确认 N 张」，图片卡片显示来源与捕获时的分数；确认走原有的单图/批量标注。

### 不在消息路径上做磁盘写

`ingest` 要 decode + sha + phash，实测约 1 秒/张，而钩子预算只有 6 秒。捕获走
`run_in_executor` 后台线程，异常只记 debug 日志，绝不影响聊天；去重沿用 sha，重复图不会重复占位。

### 隐私与配额

- 开关 **`chat_capture` 默认关闭**：这些是别人发在群里的图，开启前需要确认对方知情。
- 每个角色最多积压 **100 张**待确认（`CAPTURE_LIMIT`），满了停止收集 —— 队列不能变成第二个图库。

测试：`pytest tests` → **214 passed / 1 skipped**（294s）。新增 8 例（`tests/test_chat_capture.py`）。


## 0.5.19 · 2026-10-22（操作优化：标签可筛、测试图可入库、阻断项说清）

### 标签终于能用来找图

内容类型与文字标记从 0.5.12 / 0.5.18 就存在，但图片库的「查看范围」只有 6 个固定视图，
**标了没法筛**。现在：

- 新增视图「未标注类型」—— 直接把待补标的图列出来；
- 「查看范围」旁增加两个筛选：内容类型（平涂 / 厚涂 / 实拍）、文字（有 / 无）；
- 三个条件可叠加，切换任一条件回到第 1 页。

### 识别测试的图不再用完就扔

`test-images/` 里的图原先只用于重测，明确不入库 —— 于是「模型认错了」和「训练集学到它」
是两套断开的系统。识别结果卡新增两个按钮：**标为是并入库**、**标为不是并入库**，
一次点击把那张图移进训练库（新接口 `self_result_promote`）。入库后可再用批量栏补类型与文字。

### 训练按钮为什么是灰的，现在逐条说清

原先只有一条 `training-reason`，只显示**第一个**不满足的条件，且不带数字。现在按钮下方
列出全部阻断项，并带实际数量：

```
· 每类需要 20 个可训练图组：是洛天依 12/20、不是洛天依 45/20
· 尚未安装 PyTorch，请到「运行环境」页安装
```

修掉一句过期文案：就绪度提示里的「表情包和其他角色的图都要标一些」—— 表情包在 0.5.17
已经从负例分档删除，这句话指向了不存在的选项。

### 明确没做的一件事

聊天里自动标注的图**不入库**（钩子只做推理，不落盘）。因此「在群里看到判错」这件事
**仍然无法纠正，因为证据图已经丢弃**。本轮按「只在 WebUI 内优化」执行，未改动聊天侧；
若要补这个缺口，需要让钩子按需留图（涉及存储与隐私策略），属于独立改动。

测试：`pytest tests` → **206 passed / 1 skipped**（248s）。新增 9 例：`test_image_filters.py` 6、契约 2、`test_tool.py` 替身随签名更新 1。


## 0.5.18 · 2026-10-21（画法回到三档；文字叠加变成独立标记）

### 一个字段又混了两件事

`composite`（图文/梗图）不是画法：梗图通常是平涂，海报可能是厚涂，截图可能两者都不是。
把它当第四档，等于让「这张图怎么画的」和「图上有没有贴字」共用一个答案 —— 与 0.5.17 从
负例分档里删掉「表情包」是同一种病。

### 改法

- `style` 回到三档：`flat` 平涂/Q版、`paint` 厚涂插画、`photo` 实拍；
- 新增 `has_text`（`yes` / `no` / 空），与三档正交，任何一档的图都可以带字；
- **旧值把信息搬到新字段，而不是删除**：`style='composite'` → `has_text='yes'` + `style=''`。
  「图文/梗图」本来就在说"这图上有字"，这句话现在落在正确的字段里；画法留空是因为
  梗图多为平涂但无法确认，不替用户猜。迁移数量记进 `settings.composite_migrated`。
- 报告新增「文字叠加」表（`scores.by_text()`）：有字 / 无字 各自的召回与样本量，
  `n < 5` 仍显示「样本不足」。它单独成表而不是并进画法表 —— 它是标记，不是分档，
  并进表格会让同一批图被数两次。
- 上传与批量标注各多一个「有没有明显文字」下拉；图库卡片显示该标记。

### 依据与边界

本轮实验给出的量级：**文字叠加 −8 点**（有字 90% / 无字 98%，n=20/41）、
**构图 +1%**（干净 92% / 复杂 92%）、**厚涂不再更差**（画法 −8 点，方向相反）。

但那次实验的召回表**不能用来估计真实准确率**：评估集 16 张负例里 14 张被判成「是」
（87.5%），`balanced_accuracy` 只有 0.55 —— 模型在 275 正 : 100 负的比例下学成了
「像不像动漫梗图」。所以上述数字只作**方向参考**，不作验收基线。

结论与撤回记录在 `docs/experiments-axis.md`；`composite` 的移除依据是「一个字段一个轴」
这条设计原则，而不是那个 8 点数字。

测试：`pytest tests` → **198 passed / 1 skipped**（155s）。

首轮全量出现过一次 `test_cpu_acceptance` 失败（`attempt to write a readonly database`）：
当时 C: 只剩 424M，磁盘写满导致 SQLite 无法建日志文件；单跑该用例 1 passed，腾出空间后
全量复跑全绿。同一套用例的耗时也从 592s 降到 155s —— 那是磁盘压力，不是用例变重。
新增 7 例：`test_text_marker.py` 6 + 契约 2（`test_upload_declares_the_overlay_marker`、
`test_medium_choices_no_longer_mix_an_overlay`）。


## 0.5.17 · 2026-10-21（负例分档只留身份轴；报告真的用上它）

### 一个字段混了两个轴

`neg_type` 原来是 `其他角色 / 非角色内容 / 表情包`。前两项回答「图里是谁」，
「表情包」回答「图是什么形态」—— 一个「其他角色的表情包」同时命中两档，单选强迫用户丢掉一半信息。
而形态本来就有字段：`style=composite`（图文/梗图），且**负例也能带 style**。

更糟的是这个字段**从来没进过报告**：`by_style()` 只按 style 分桶，`NEG_LABELS` 传到前端
后没有任何模板引用它。界面上写着「用来算对哪一类图误报最多」，报告里一个字都没有。

### 改法

- `NEG_LABELS` 只留 `other_character` / `non_character`；写入校验同步收紧。
- 存量 `sticker` 一次性清空，并把清空数量写进 `settings.neg_type_reset` —— 删数据也要留痕，
  不让它静默消失（旧值在删除后会变成「没有标签、也不进抽样」的隐形数据）。
- **未标注分档的负例现在能进评估集**。原来 `_pick_eval_groups` 对负例按 `neg_type` 分组且
  跳过空值，于是只标了内容类型的用户，分档表的「误报」列恒为空 —— 而界面完全看不出原因。
- 新增 `scores.by_neg()` 与报告里的「按负例分档」表：分档 / 张数 / 被判为角色 / 误报率，
  `n < 5` 显示「样本不足」。这是身份轴的第一个消费者，没有它保留这个字段毫无意义。

### 顺带修掉一个真实契约缺口

`webui.json` 的 `upload` 动作只声明了 `upload_id` / `upload_label` / `character`，
但页面从 0.5.12 起就一直在发 `upload_style` 和 `upload_neg_type`。上传走的是 uploads 绑定
而不是 `operate()`，所以既有的契约测试看不到参数表。已补声明，并加测试锁住。

> 这批接口自 0.5.12 起从未在真机跑过（0.5.12–0.5.16 都因 WebUI 声明无效而加载失败），
> 所以「按批标注内容类型」这条路径实际上是**首次可验证**。

### 正例轴：本轮不改，先测

复核发现四档同样混了维度（`flat` = 平涂 + Q版 + 贴纸；`composite` = 图文 + 梗图），
已有两处实际错分：官方三视图（线稿平涂）在 `paint`，3D 渲染因「是 Q 版」被归进 `flat`。

更要紧的是：`洛天依4`（151 张厚涂同人）**根本不在 264 张语料里**，所以「厚涂召回 2%」
是分布外表现，不是同一批数据内的画法对比。90 点差距到底是「画法」还是「构图」，
现有数据无法分离。

因此本轮不改枚举，先按 `docs/experiments-axis.md` 做一次测量（工具在 `char-exp/tools/`）。
在结论出来之前，报告文案不得把分档差异归因于画法。

### 已知待办（数据侧）

`paint` 里有 8 张官方三视图属标签噪声，会拉低该档召回；在图库里批量选中改回 `flat` 即可。

测试：`pytest tests` → **190 passed / 1 skipped**。新增 7 例
（`test_neg_axis.py` 5 + 契约 2）。本轮实测耗时 1605s，明显高于常态 550s ——
同一台机器在跑实验训练，属负载影响，不是用例变重。


## 0.5.16 · 2026-10-20（老库没有评估集时，不再静默给错建议）

场景：0.5.12 的固定评估集只从 `split IS NULL` 的组建（为了不动老库历史划分）。结果是
**已经训练过的库永远建不出评估集**，分档报告恒为空 —— 而报告当时还在说
「给每类标 20–25 张，训练后就能看到」，指向的是用户已经做完的事。

### 改法

- **建议文案分三态**：完全没标类型 → 提示去标；标了但没评估集 → 提示点「重建评估集」；
  标得太少建不出 → 说明每类要留 20 组给训练。
- **训练页就绪度**显示评估集状态：`已建 N 张` 或 `未建立，可建 M 张`。
- **重建确认框给出真实成本**：占用多少张、分别来自训练/验证/测试集，不再只说「不可比」。
  为此新增 `Store.eval_plan()` —— 只计算不写库。
- **重建改为确定性抽取**（与 `eval_plan` 同一个种子）。否则对话框承诺的数字和实际抽到的
  集合对不上，等于用一个精确语气说一个估算值。数据不变时重建是幂等的。
- 报告在没有评估集时追加一行：`可建 44 张评估集（平涂/Q版 24 · 厚涂插画 20），其中来自训练集 0 张`。

### 顺带（外部评价指出的两处）

- `VALIDATION.md` 的 `scripts/check_submission.py` 标明是**外部脚本、本仓库不含**，
  保留当时的输出与判断依据（那段记录的是「eval/exec 为何是误报」）。
- README 补一句：已有训练历史的库升级后需点一次「重建评估集」，确认框会先说明代价。

测试：新增 4 例（三态建议、`eval_plan` 不写库、重建幂等且与计划一致、老库可给出计划）；`pytest tests` → **183 passed / 1 skipped（550s）**。


## 0.5.15 · 2026-10-20（文档去隐私 + README 同步到 0.5.14）

纯文档改动，无代码变更。

### 删除本地隐私信息

- `docs/experiments-sample-size.md`：素材来源里的本机绝对路径（含 Windows 用户名）
  改为 `素材/Ori`、`素材/Thumb`、`系统自带壁纸`。
- `docs/decisions-webui-polish.md`：D1 的工作目录绝对路径改为「本地插件源码目录」。
- `VALIDATION.md`：测试机器描述去掉具体 CPU 型号，只保留「本地 Windows、Python 3.13、4 线程」。

### README 同步到当前实现

- **边际阈值**：正文仍写「分差小于 0.08」，实际 0.5.1 已按实测降到 **0.02**，并补上依据。
- **内容类型**：新增一段说明「每张图可标类型、负例可标来源」，用途与不标的后果。
- **固定评估集**：新增一段说明分档指标跑在哪批图上、为何固定、为什么不进训练与选轮，
  以及「重建评估集会让历史报告不可比」。
- **数据存储**：`settings` 键补上 `eval_built:<角色>`。
- **测试**：去掉过期的 68/142 计数，改为当前实测 **179 passed / 1 skipped**；
  契约测试的描述改为「每页覆盖本页触发面 + 并集覆盖全部调用点」，并说明新增的宿主限额测试。
- `VALIDATION.md` 追加「2026-10-20 复测（0.5.14）」小节，记录本轮新增的覆盖点。

测试：纯文档改动，沿用本轮全量 **179 passed / 1 skipped（588s）**。


## 0.5.14 · 2026-10-20（修复 0.5.13 引入的上传绑定缺失）

**真机现象**：`WebUI 声明无效: 4 validation errors` —
`图片上传必须绑定接受必填字符串 upload_id 的 action`，页面 0/1/2/4 失败，页面 3（test）通过。

**根因**：0.5.13 按页拆分动作后，每个页面的 `uploads` 仍然指向 `upload` 与 `test_upload`，
但只有 images 和 test 还声明这两个动作。宿主要求 `uploads.<kind>.action` 必须在该页的
`actions` 里存在且接受必填 `upload_id`。

**改法**：为声明了 `uploads` 的页面补回它引用的动作（不是删 `uploads` —— 那会改变宿主
对页面能力的判断）：

| 页面 | 动作数 | 补回 |
|---|---:|---|
| images | 10 | test_upload |
| training | 9 | test_upload、upload |
| models | 6 | test_upload、upload |
| test | 2 | — |
| environment | 7 | test_upload、upload |

**契约测试新增两条**（这两条本该在 0.5.13 就存在）：
1. `uploads.<kind>.action` 必须在该页动作里，且参数含必填字符串 `upload_id`；
2. 每个页面 `queries` 引用的 API 必须真实存在于 `plugin.py`。

**教训**：拆分「页面级声明」时，凡是**指向动作的页面级引用**（`uploads`）都必须一起校验，
否则拆得越干净、引用断得越多。0.5.13 只检查了「动作集合本身」，没检查「谁引用了哪些动作」。

测试：受影响子集 48 passed（webui 契约 / 宿主限额 / 图片库 / 任务列，94s）。
全量 `pytest tests` 本轮被中断（跑到 59 项无失败），下一次部署前应补跑一次。


## 0.5.13 · 2026-10-20（修复真机加载失败：每页动作声明超过宿主上限）

**真机现象**：`WebUI 声明无效: 5 validation errors` / `Dictionary should have at most 20 items
after validation, not 24`，插件随后初始化失败并回退旧版本。

**根因**：`webui.json` 里 5 个页面各自复制了**全部**动作声明（24 条）。宿主的
`WebUIExtension` 限制每页最多 20 条动作，超限即整份声明作废 —— 插件因此完全无法加载。

**改法**：每页只声明自己区块能触发的动作，不再复制全集：

| 页面 | 动作数 | 内容 |
|---|---:|---|
| images | 9 | upload、批量标注/删除、类型标注、单张标注与删除恢复 |
| training | 7 | 训练提交/暂停/恢复/取消、重建评估集、阈值应用/重置 |
| models | 4 | 启用、回滚、阈值应用/重置 |
| test | 2 | 识别测试、上传 |
| environment | 5 | 环境模式、推理启停、依赖安装/移除 |

**契约测试同步改**：原来的 `test_pages_declare_identical_actions` 正好强制了「每页都一样」
这个错误设计，已替换为三条更贴近宿主的检查：① 每页 ≤20 条（宿主上限）；
② 每页必须声明其可见区块里的控件能触发的动作；③ 全部 `operate()` 调用点在**并集**里都有声明。
第二条按 DOM 触发属性反推，并用 `<section>` 闭合标签切片，避免把公共脚本里的模板串算进来。

测试：`pytest tests` → 170 passed / 1 skipped（532s，含 torch 全量）。


## 0.5.12 · 2026-10-19（P0 落地：内容类型 + 固定评估集 + 分档报告）

P0 主体实现。训练算法、模型结构、阈值、推理链路均未改动。

### 数据

- `images` 新增 `style`（`flat` / `paint` / `photo` / `composite` / 空）与 `neg_type`
  （`other_character` / `non_character` / `sticker` / 空），只加列不改列；
  老库迁移后所有行仍是 `''`，行为与 0.5.11 逐行一致。
- 上传接口接受 `upload_style` / `upload_neg_type`；新增单张与批量设置接口
  （批量用 `None`＝不改、`''`＝清除，避免设类型时顺手清掉负例分档）。

### 固定评估集

- `groups.split` 增加第 4 个取值 `eval`：不进训练、不进选轮、不参与随机 test。
- 首次训练自动建一次并锁定；只用 `split IS NULL` 的组，所以已训练过的老库
  一个划分都不会被改动。
- 抽样规则：按 `(style, width, height)` 整批归边，禁止同一批跨训练/评估；
  每类预留至少 20 组给训练；稀有类型优先（避免被主导类型吃光预算）。
- 单个批次就超过预算时退化为批内抽样，并记录 `unisolated` —— 不假装隔离成立。
- `rebuild_eval` 供管理员显式重建（会先释放旧评估集，否则只增不减）。

### 报告

- `test_predictions` / `eval_predictions` 带 `style`、`neg_type`。
- 新增 `scores.by_style()` 与 `style_advice()`：按档给召回/误报，`n < 5` 标
  `unreliable`，UI 显示「样本不足」而不是 0%。
- 报告新增 `styles` 段：覆盖矩阵（`missing` / `covered`）+ 分档表 +
  一句点名「哪一档缺失或最弱、建议再补 30 张」。

### UI

- 上传弹窗：正例可选内容类型，负例多一个「这些图是什么」。
- 图库卡片显示类型 chip；批量栏可批量设类型/负例分档。
- 训练页就绪度显示各档数量与缺失项；报告页新增「按内容类型」表格。

### 测试

新增 `tests/test_eval_set.py`（11 例，整批归边、预算、稳定性、老库回归、校验）
与 `tests/test_style_metrics.py`（8 例，分档指标与建议文案）。

测试：`pytest tests` → 169 passed / 1 skipped（529s，含 torch 全量；新增 19 例）。


## 0.5.11 · 2026-10-19（P0 清单 v2：媒材单轴 + 固定评估集；更正「官方立绘」）

文档改动，**无代码变更**。

### 更正一个错误表述

聚类抽样 264 张正例后发现：71% 是 2D 平涂 Q 版贴纸、25% 是梗图/表情包、**官方设定图仅 3%（8 张）**、
1 张 3D 渲染外景。所以文档里「官方立绘 79–91% 召回」是错的，改为「平涂 Q 版贴纸 79–91%」。
同人插画 2% 也不是「二创 vs 官方」，而是训练集里几乎没有厚涂插画。
另加边界：**玩偶实拍是正例**，不能归入「非角色」负例。

### P0 清单改版

`docs/p0-change-list.md` 按本轮追问重写：

- 轴从「来源 × 形态」改为**单轴媒材 4 档** `flat / paint / photo / composite` —— 只有这一轴有实测效应；
- 评估从「分层划分」改为**固定评估集**（`split='eval'`）：每档 15% 只有 3–4 张，指标永远不可算；
- 评估集与训练集**按批次（宽×高）整批隔离** —— 洛天依4 有 47/151 张同为 1242×1863，随机拆会虚高；
- 负例分粗三档 `neg_type`（其他角色 / 非角色内容 / 表情包），用于误报分组；
- 小数据**覆盖率保底**：20 张时也能说「训练集没有实拍类」，不显示 0%。

验收线下调：`paint` 档召回从 0.5.8 的 82% 改为 ≥60%，因为那次随机拆分同源虚高。

测试：无代码变更；受影响子集 60 passed（catalog / webui 契约 / scores）。


## 0.5.10 · 2026-10-19（P0 改动清单：内容类型分层）

只新增文档 `docs/p0-change-list.md`，**无代码变更**。

P0 的目标是让训练报告能分风格说话（「同人 82% · 贴纸 68% · 截图 12%」），
而不是一个混在一起的数字。清单把改动落到 6 个文件、+390 行（含测试）：

- **数据**：`images` 加 `style` 列（official / sticker / fanart / screenshot / 空），
  迁移只加列不改列，组内「任一非空即采用」
- **划分**：`freeze()` 按 (label, style) 联合分层，层内 <4 张整层进 train 并记入 `thin`，
  已有 split 一律不动
- **报告**：`test_predictions` 带 `style`，新增 `scores.by_style()`，报告加第三段
  `styles`（含 `weakest` 与建议文案），`count < 5` 标 `unreliable`
- **UI**：上传下拉、图库批量标注、报告分风格表

两条硬约束写进清单：① 老库迁移后 split 必须与 0.5.9 **逐行一致**（否则历史报告不可比）；
② 不自动推断风格 —— 实测模型在同人画风上 66% 误报，推断必错。

测试：无代码变更，沿用 0.5.9 的门禁结果（150 passed / 1 skipped）。


## 0.5.9 · 2026-10-19（通用角色识别插件架构方案）

只新增文档 `docs/architecture-general.md`，**无代码变更**。

### 一个被否掉的方案

原计划「冻结 ImageNet 骨干 + 最近原型」做冷启动（新角色 5–20 张即可）。实测否掉：

| 每类样本 | 5 | 10 | 20 | 50 |
|---|---:|---:|---:|---:|
| AUC | 0.785 | 0.777 | 0.782 | 0.787 |

**AUC 恒定 0.78，加样本完全不涨** —— ImageNet 特征只编码「二次元少女」，不编码「哪个角色」。
对照：从头训的 CNN 是 0.806→0.865→0.975（N=20/50/200）。

### 方案要点

共享**度量学习**骨干 + 每角色轻量头（不是冻结骨干）；五个组件：

1. **数据**：正例带「内容类型」标签（官方/贴纸/同人/截图），负例分「其他角色/表情包」两类
2. **训练**：按 (角色, 内容类型) 分层抽样，保证每类都进训练
3. **度量**：训练后在**真实群聊图**上出分类型召回/精确率，报告直接点名「哪类最差」
4. **策略**：双阈值 —— 自动模式保守（目标精确率 0.9、只报 top-1），按需模式宽松（报 top-3）
5. **交付**：每角色一个分目录补训包 + 报告固定输出「下一批补什么」

路线图 P0（分层抽样 + 验证回路 + 双阈值，不动架构）→ P1（度量学习骨干，验收判据：新角色
10–20 张达到现方案 N=50 水平）→ P2（可选 2×2 切块）。

测试：`pytest tests` → 无代码变更，沿用 0.5.8 的 150 passed / 1 skipped。


## 0.5.8 · 2026-10-19（域自适应实测：同人图召回 2% → 82%）

**改了一处训练页文案**，其余为文档。

### 实验

用户补的 `洛天依4`（151 张，去重后 145 张，逐张确认为洛天依，多为高清同人插画/贺图）
正好补上第十一节缺的标注。基线模型在这 145 张里只认出 11 张（7.6%），130 张得分低于 0.30。

145 张随机拆成 90 训 / 10 验 / 50 留出，评估集与基线逐张相同：

| 模型 | 留出召回@0.60 | 误报@0.60 | 正例得分中位 |
|---|---:|---:|---:|
| 基线（官方立绘 + 贴纸） | **2.0%**（1/50） | 13.3%（8/60） | 0.000 |
| 加入 90 张同人图 | **82.0%**（41/50） | 18.3%（11/60） | 0.985 |

召回 2% → 82%，误报只涨 5 个点。**模型不是认不出洛天依，是只认得训练时见过的那种画法。**

### 召回不是一个数字，而是一条按内容类型分布的曲线

| 内容类型 | 召回 |
|---|---:|
| 官方立绘（干净测试集） | 79–91% |
| Q 版贴纸 / 表情包 | ~68% |
| 同人插画 / 生日贺图（基线模型） | 2–8% |
| 同人插画（加入同人图训练后） | **82%** |

### 文案

训练页建议从「补到 100 组」改为「补到 100 组，并优先补你实际会遇到的图（群聊截图、画师同人）——
只用官方立绘训练，会在同人图上几乎认不出」。

测试：`pytest tests` → 150 passed / 1 skipped（387s，含 torch 全量）。


## 0.5.7 · 2026-10-19（召回实验被样本量卡死，附功效分析）

只改文档，**无行为变更**。

### 做了什么

切块实验排除了「定位问题」后，测试域自适应：把群聊图本身放进训练集。
14 张已标注群聊正例拆 7 训 / 7 测，评估集与基线逐张相同。

| 模型 | 留出召回 | 误报 | 正例得分中位 |
|---|---:|---:|---:|
| 基线（只用干净插画） | 57.1%（4/7） | 19.2%（5/26） | 0.821 |
| 加 7 张群聊正例 | 28.6%（2/7） | 3.8%（1/26） | 0.092 |

召回反而掉了、误报也掉了 —— 模型整体变保守。**但这个结果不能作数**。

### 为什么不能作数（功效分析）

| 每组正例数 | 能分辨的最小差距（vs 57%，80% 功效） |
|---:|---:|
| 7（当前） | 小于 100% 都分辨不出 |
| 30 | 87% |
| 61 | 80%（正好覆盖 57%→80% 这个量级） |

**要判断域自适应是否有效，需要约 120 张带标注的群聊正例；现在只有 14 张。**
召回这条线因此卡在标注量，不在算法。

### 顺带修的方法论错误

隔离审计连续三次判 fail，根因不是脚本：那 14 张标注正例是 `Thumb` 图的副本，而 `Thumb`
又被当负例池 —— 同一批像素同时被标成正例和负例。跨实验比较必须按逐字节 sha 先剔重叠。

测试：`pytest tests` → 150 passed / 1 skipped（935s，含 torch 全量；本次无代码逻辑改动）。


## 0.5.6 · 2026-10-19（更正：群聊图漏检不是「角色太小」）

只改文档，**无行为变更**。修正 0.5.4 发布的一个错误归因。

### 被否掉的假设

0.5.4 说漏检原因是 `whole_image()` 整帧 letterbox、没有区域提案，并建议把随机裁剪下界降到 0.2–0.3。
用同一个模型对同一批 40 张标注图换输入策略，结果：

| 策略 | 正例召回@0.60 | 负例误报@0.60 |
|---|---:|---:|
| 整帧 | 57.1%（8/14） | 19.2%（5/26） |
| 中心 50% | 42.9% | **7.7%** |
| 2×2 切块 | 57.1% | **7.7%** |
| 3×3 切块 | 57.1% | 15.4% |
| 4×4 密集（50% 重叠） | 57.1% | 15.4% |
| 整帧 ∪ 切块 | 64.3% | 19.2% |

**切块一张都没救回来，哪怕 4×4、50% 重叠。** 裁到只剩角色，模型仍然给 0.00，
说明缺的不是「定位」，是**对这类画风/色调/文字覆盖的表征**。因此「降裁剪下界」不再作为建议。

### 顺带发现的精度旋钮

2×2 切块在召回不变时把负例误报从 19.2% 压到 7.7%。负例只有 26 张，区间很宽，
不能当定量结论，**尚未实装**（代价是 4 倍推理成本）。

### 方法

同一批标注数据、同一个模型（N=100 正 + 400 负 + 强增广）、同一阈值 0.60，只换输入策略。

测试：`pytest tests` → 150 passed / 1 skipped（371s，含 torch 全量；本次无代码逻辑改动）。


## 0.5.5 · 2026-10-19（换角色复现：曲线形状成立，绝对值不可迁移）

只改文档，**无行为变更**。

### 实验

言和补到 118 张正例（用户人工确认 91 张候选后保留 11 张，其余 80 张是艾莎等白毛角色），
划分缩到 20 测试 / 12 验证，跑 N ∈ {20,45,70} × 正负比 {1:1, 1:4} 共 6 组。

| N | 正:负 | AUC | 精确率 | 召回 | F1 |
|---:|---:|---:|---:|---:|---:|
| 20 | 1:1 | 0.845 | 0.800 | 0.600 | 0.686 |
| 20 | 1:4 | 0.905 | 0.857 | 0.600 | 0.706 |
| 45 | 1:1 | 0.884 | 0.692 | 0.900 | 0.783 |
| 45 | 1:4 | 0.921 | 0.824 | 0.700 | 0.757 |
| 70 | 1:1 | 0.938 | 0.850 | 0.850 | 0.850 |
| 70 | 1:4 | 0.953 | 0.800 | 0.800 | 0.800 |

### 复现

- AUC 随 N 单调上升（1:1：0.845→0.884→0.938；1:4：0.905→0.921→0.953）
- 同一 N 下 1:4 的 AUC 始终不低于 1:1

### 没复现的部分

洛天依 N=20 精确率 0.521，言和 N=20 是 0.800。原因不是言和好认，而是**最难负例不同**：
洛天依最怕星尘（同色系，误报 28.6%），言和最像的负例是洛天依（实测误报 0.00）。

**结论：「需要多少张样本」不是全局常数，取决于手上有没有那个「最像的干扰角色」。**

### 顺带修的

- 实验脚本的 tag 没带角色名，换角色跑同一组 N/比例时会覆盖另一个角色的结果 —— 已修，
  被污染的两行已剔除（洛天依原数据完好）。
- 发现「用相似角色模型当相关性过滤器」不可靠：现有言和模型把《冰雪奇缘》艾莎打到 0.97、
  把真言和打到 0.34。抓图得到的 91 张候选只有 11 张是真言和。

测试：`pytest tests` → 150 passed / 1 skipped（369s，含 torch 全量；本次无代码逻辑改动）。


## 0.5.4 · 2026-10-18（Thumb 人工标注：真实 FPR 1.24%，召回只有 6.6%）

只改文档，**无行为变更**。这一版把 `Thumb` 从「上界」换成实测值。

### 标注

40 张（13 张模型高分全查 + 27 张随机抽样），先按「是否含中 V 角色」标，再按「是否含**洛天依**」复核
那 14 张 —— 14 张全部含洛天依，第 5、8 张另有其他中 V 角色。

| 指标 | 值 |
|---|---:|
| `Thumb` 内洛天依图像占比 | **23.2%**（估 122/525，低分档 6/27，95% CI 10.6–40.8%） |
| 真实 FPR @0.60 | **1.24%**（5/403）—— 原上界 2.5% 的一半 |
| 真实召回 @0.60 | **6.6%**（8/122，区间 3.7–12.8%） |
| 该切片精确率 | 61.5%（8/13） |

### 结论：群聊场景的瓶颈是召回，不是误报

干净插画上召回 79–91%，真实群聊图上只有 6.6%。漏检的 6 张得分 `0.000–0.001`，**不是差一点过线，是确信拒绝**。

抽查两张漏检样本：一张是洛天依配大字「梦回 放课后」，一张是 `LOST IN TIANYI` 专辑封面 —— 共同点是
**角色只占画面 1/4 左右，其余是标题字与图形**。命中那 8 张（0.82–1.00）都是角色占主体的贴纸/立绘。

根因是结构性的：`whole_image()` 把整帧 letterbox 到 320 再分类，没有区域提案；0.5.0 加的随机裁剪是
0.6–1.0 倍面积，覆盖不到「角色占 15%」的情形。

### 下一步（尚未跑）

把 `RandomResizedCrop` 下界从 0.6 降到 0.2–0.3，训练时让模型见到「角色只占一角」的裁剪，检验
海报类图的召回是否上升、误报是否可接受。


## 0.5.3 · 2026-10-18（负例来源的因果实验）

只改文档与一处提示文案，**无行为变更**。

### 实验

两臂负例总数相同（400 张），只变来源；评估集全部是两臂都没训过的图。

| 臂 | 表情包 FPR（未见） | 其他角色 FPR（未见） | 测试集精确率 |
|---|---:|---:|---:|
| 全表情包 | **2.7%**（8/292） | **40.2%**（70/174） | 0.761 |
| 混合（300 表情包 + 100 角色） | 6.6%（26/392） | **1.4%**（1/74） | 0.897 |

### 结论

**负例来源决定模型「拒绝哪一类」。** 只用表情包当负例，表情包误报压到 2.7%，但模型对其他角色几乎不设防（40.2%）——比混合来源的 1.4% 差一个数量级。所以「多标表情包」单独做是危险的，必须与角色负例同时存在。

注意：两臂评估集张数不同（全表情包臂没训过任何角色图，评估集是全部 174 张），**两列不能直接横比**，只能看方向；40.2% 本身是干净数字（174 张全部未见）。

### 文案

训练页负例提示改为「表情包和其他角色的图都要标一些——只用一类当负例时，模型对另一类几乎不设防（实测缺口 30–40 个百分点）」。

### 尚未落地

`Thumb` 的人工标注已做 40 张（13 张高分全查 + 27 张随机抽样），但标注口径是「是否含**中 V 角色**」，而模型只识别洛天依 —— 高分里只含言和/星尘的图属于真误报。需再按「是否含洛天依」复核一次，才能给出 `Thumb` 的真实 FPR 与召回。

测试：`pytest tests` → 150 passed / 1 skipped（368s，含 torch 全量；本次无代码逻辑改动）。

## 0.5.2 · 2026-10-18（更正素材分类：表情包是干净负例）

只改文档与一处提示文案，**无行为变更**。

### 更正了什么

0.5.1 把 `aaa` / `新建文件夹 (2)–(11)` 当成「其他角色」，并据此得出「误报集中在长得像的角色」。用户随后澄清了两件事，改动经过两轮才落定：

| 事实 | 影响 |
|---|---|
| 这两批是**群聊表情包**，不是角色合集 | 「误报来源」的结论偏窄 |
| **表情包里没有中 V 角色** | 它们是**干净负例**，12.6% 是真实误报率，不是上界 |
| `Thumb` 是群聊抓图，**可能含中 V 角色** | 只有它需要用「上界」口径，精确率因此被低估 0.02–0.04 |

### 修正后的数字

| 类别 | 张数 | ≥0.60 | 口径 |
|---|---:|---:|---|
| 洛天依（召回） | 264 | 91.3% | 已标注 |
| **表情包** | 692 | **12.6%** | 真实误报率（负例干净） |
| 其他 V-singer | 174 | 9.2% | 真实误报率 |
| `Thumb` | 525 | 2.5% | **上界**（含目标角色） |
| 真实照片 | 24 | 0.0% | 真实误报率 |

结论：**表情包是误报率最高的一类**，而它恰好是群聊里出现频率最高的图；真实照片是 0%。模型不是「对任意图乱报」，而是栽在二次元头像/贴纸上。

### 改的文案

训练页的负例提示从「优先标长得像的角色」改成「把群里常见但不含该角色的图标成负例（表情包、其他角色的图）」。原措辞基于被推翻的结论，必须换掉。

测试：`pytest tests` → 150 passed / 1 skipped（378s，含 torch 全量；本次无代码逻辑改动）。

## 0.5.1 · 2026-10-18（边际阈值按实测校准 + 澄清误报来自哪）

0.5.0 报了两个结论，这一版用新测的数据修正其中一个、收紧一个。

### 1. `AMBIGUITY_MARGIN` 0.08 → 0.02

0.08 是 0.4.0 拍的值。用两个真实模型（洛天依 N=100/1:4、言和 N=30/1:4，均带强增广）测同一批图：

| 图像组 | 通过 0.60 | 被 0.08 抑制 | 边际中位 |
|---|---:|---:|---:|
| 洛天依单人 | 241 | 11（**4.6%**） | 0.676 |
| 异角色 | 13 | 1 | 0.635 |
| 言和单人 | 2 | 2（应当抑制） | −0.195 |

被抑制的 11 张里 top1 全部 ≥0.93（多数 0.99–1.00），top2 都是另一个角色的误报 —— **top-1 已经解决了这个冲突，0.08 只是顺手丢掉了正确的高分命中**。降到 0.02 后只抑制 2/241，它现在只负责抓真正的平手。

### 2. 修正 0.5.0 的一个结论：误报来自「像的角色」，不是「任意图片」

把 1679 张素材按原始目录分开打分（N=100 正 + 400 负 + 强增广的模型）：

| 来源 | 误报率 | 来源 | 误报率 |
|---|---:|---|---:|
| 星尘 | **28.6%** | 诗岸 | 4.2% |
| 新建文件夹 (4) | 25.0% | 言和 | 3.0% |
| 乐正绫 / aaa / 心华 | 13.3% / 10.6% / 9.1% | **非角色（Windows 照片）** | **0.0%**（0/24） |

0.5.0 说「负例画风多样性没收益」，那一轮改的是**画风**（混入 `Thumb` 的异画风角色，实测误报率本来就只有 4.2%）；真正该变的是**相似度**。因此把训练页的负例提示改成「优先标长得像的角色」，而不是「把负例加到 2–4 倍」。

> **注**：这一段的对素材分类判断在 0.5.2 被更正 —— 那两批目录其实是群聊表情包，且不含中 V 角色。结论改为「表情包是误报率最高的一类（12.6%）」，见 0.5.2。

### 顺带

- `Thumb` 里 525 张有 22 张其实是洛天依本人或群像海报（模型 ≥0.60，14 张 ≥0.90），已在文档标注：这会让 0.5.0 的精确率被低估约 0.02–0.04。

测试：`pytest tests` → 150 passed / 1 skipped。

## 0.5.0 · 2026-10-18（样本量实验 → 默认增广 + 就绪度分档）

先用真实素材做了一轮受控实验，再按实验结论改代码。完整方法与数据见
[docs/experiments-sample-size.md](docs/experiments-sample-size.md)。

### 实验结论（128 张测试集，配对比较，2 个种子）

- **每类 20 组正例时，0.60 阈值下的精确率只有 0.52** —— 约一半提示是错的。50/100/200 组分别是 0.64/0.66/0.84。
- **加负例比加正例便宜**：50 正 + 200 负（1:4）精确率 0.799、AUC 0.913，超过 100 正 + 100 负（0.661 / 0.906）；召回没有因此下降。
- **负例画风是否够杂没有可分辨收益**（只用相似角色 vs 混入异画风：AUC 0.901 vs 0.906）。决定质量的是数量，不是多样性。
- **验证集只有 3 张/类时，自动建议阈值会从 0.54 漂到 0.40**（精确率掉 0.07–0.10，校准后 F1 基本不变）。

### 改动

- **新任务默认增广**：颜色抖动 + 随机裁剪（保留 60%–100% 面积）+ 水平翻转。实测 F1 从 0.659→0.723（N=50）、0.716→0.794（N=100）。通过 snapshot 的 `augmentation` 字段生效，**0.5.0 之前创建又暂停的任务仍按原增广恢复**，避免恢复时输入序列突变。
- **训练页就绪度分四档**（不足 / 偏少 / 可用 / 充足），给出对应的建议，并在负例不足正例 2 倍时单独提示「加负例更省力」。硬门槛仍是每类 20 组（不打断已有用户），但文案明确它是下限而非建议值。
- 修一个实装时踩到的坑：torchvision 的 `RandomResizedCrop` 对 PIL 输入返回的**仍是 PIL**（`_transform` 保持输入类型），直接送 `Normalize` 会 `TypeError`。用 `ToTensor` 兜底，并加用例钉住。

### 按结论决定不做

- **改数据划分**：把验证集下限抬到 8 张/类，会让每类 20 组的库只剩 4 张训练。实测显示小验证集损害的是阈值建议的稳定性、不是模型本身，所以改为「把建议样本量抬到 100 组」+「样本不足时标注仅供参考」。
- **硬负例挖掘**：第一轮模型对全部训练负例的最高分只有 0.016，没有可挖的素材；误报都发生在没见过的负例上。多出的收益更可能来自重复样本的正则效果。
- **负例多样化**（专门去凑不同画风）：无收益。

### 已知代价

- 增广增强只对新训练任务生效，**已有模型不会自动变好**；要拿到收益需要重训一次。
- 实验只覆盖一个正类角色、CPU、2 个种子；测试集 40 张正例意味着精确率的 95% 区间约 ±0.15，差值小于 0.10 的条目不要当结论。

测试：`pytest tests` → 148 passed / 1 skipped。

## 0.4.3 · 2026-10-18（插件中心兼容范围整改）

只改 `_manifest.json` 的兼容声明与相关文档，**代码与运行时行为零改动**。

- `sdk.max_version` 由 `2.99.99` 改为 `2.13.99`。`X.99.99` 这类「永远兼容」写法是插件中心 2026-10 起的 AI 审核硬阻断项，会让新版本 Release 被判 `needs-manual-review`。现在是「`2.11.0` 起、`2.13.x` 补丁线内」，依据是验证过的 2.11.0 与 2.13.0。
- `host_application` 维持 `1.3.6 – 1.3.99`（已验证 1.3.6、1.3.7），本就不是被拦的写法。
- 顺带纠正一个误报：自查脚本的 `\b(eval|exec)\s*\(` 会命中 `model.eval()`，那是 PyTorch 的推理模式开关，不涉及动态执行。代码无需改动。
- 代价：SDK 低于 2.11.0、或高于 2.13.x 的宿主会拒绝加载本插件。若在 2.14+ 上验证通过，需再发一版放宽上限。

## 0.4.2 · 2026-10-18（JPEG 缩尺解码）

`decode(raw, draft_edge=None)` 走 `Image.draft`，让 libjpeg 直接按 1/2、1/4、1/8 的尺度解码，省掉全尺寸 IDCT 与大图 Lanczos。**只影响速度，不影响识别能力的上限。**

- 训练：`Dataset` 按该任务的 `input_size` 解（旧的暂停任务 `resize_first=False` 不解，保持原有增强顺序）。
- 推理：worker 按最大输入尺寸 448 解一次，再按各角色的 `input_size` 缩放。
- 缩略图按 512 解；入库指纹与查重**仍按原始尺寸**计算，去重语义不变。
- 修一个必须同时改的地方：`draft()` 会**立即改写 `source.size`**，所以 4000 万像素护栏移到 draft 之前，否则巨型 JPEG 会绕过限制。

实测（真实素材，同会话对比）：`Dataset` 每张 128.6 → 80.8 ms（1.59x，每张省 47.8 ms，2000 张 × 15 轮约省 24 分钟）；12MP 单图推理预处理 202 → 100 ms。分数漂移 0/33 翻转（训练路径均值 0.0048、推理路径 0.0007）。

**已有模型是在未 draft 的输入上训练的，升级后建议重训一次**（漂移很小但不是零）。详见 `VALIDATION.md` 的「draft 实装后的复测」。

测试：`pytest tests` → 146 passed / 1 skipped（新增 draft 尺度、护栏顺序、入库保真三条用例）。

## 0.4.1 · 2026-10-18（装上有 PyTorch 后才跑得到的修复）

0.3.0 起三个需要 PyTorch 的测试模块一直整体跳过，本轮装上 CPU 版 torch 后 8 项失败浮出水面。其中 7 项是测试自身的参数错误，1 项是 0.4.0 的真实缺陷。

- 修复：`activate()` 只等 8 秒冷启动。`import torch` 加逐角色载入在刚跑完训练的机器上可以超过 8 秒，预热仍在继续但代码已经报错，管理员看到「推理服务未能启动」而实际它几秒后就绪。改为等 25 秒；超时且仍在启动时提示「正在启动，请稍后重试」，不再把原因归到运行环境。
- 修复：`tests/test_input_size.py` 把 `input_size` 当成 `character` 传给 `freeze()`、`test_resume.py` 少传 `character`、`test_legacy_weights_use_320` 用了未导入的 `torch`。这些参数自 0.3.0 引入角色维度时就错了，只是从未执行。
- 改进：`decode()` 的拒收信息报出**实际探测到的格式与帧数**。实测一份真实角色图库（1711 张）有 32.3% 被拒，其中 509 张是扩展名为 `.jpg` 的**动图 GIF**、44 张是单帧 GIF；旧文案「仅支持JPEG/PNG/静态WebP」让人无法判断原因。
- 文档：`VALIDATION.md` 新增训练解码缓存的评估结论（**不采纳**，实测数据与理由），以及本次 torch 全量复核。

测试：`pytest tests` → 143 passed / 1 skipped（含 torch 端到端训练、断点恢复、输入尺寸链路）。

## 0.4.0 · 2026-10-18（阈值一致化与两处性能）

报告指标与线上判定从此使用同一个阈值，阈值按角色可配并可直接采纳训练建议；一张图只提示一个角色。插件版本 0.4.0，**配置版本仍为 0.3.0**（配置 schema 未变）。

### 识别质量

- 新增 `recog/scores.py`：零依赖（不 import torch/PIL/numpy），承载 `metrics` / `sweep` / `suggest_threshold` / `wilson_lower` / `judgment` / `select_top`。此前 `metrics()` 在 `recog/model.py` 里，而该模块顶层 `import torch`，宿主进程无法复用它做任何阈值计算。
- 修复：**报告与线上阈值不一致**。报告与选轮一直用 0.5，线上提示用 0.6，导致报告系统性高估线上召回。现在明确区分两个概念：`EVALUATION_THRESHOLD=0.5`（选轮与审计口径，永不改变）与 `DEFAULT_THRESHOLD=0.6`（线上判定，可被角色级设置覆盖）。
- 新增：**每角色判定阈值**，存 `settings["threshold:<角色>"]`，默认 0.60。训练报告按验证集给出建议值（目标精确率 90% 时召回最大）、支持一键采纳、手动输入与恢复默认。回滚模型不重置阈值。
- 新增：报告指标按**当前阈值**重算（每行标注阈值），`technical` 里保留训练时 0.5 的原始口径。验证集预测只在报告里用于计算建议值，**不重跑模型**。
- 修复：**同图多角色各自追加提示**。现在只在通过各自阈值的角色里取最高分，只出一条；与第二名的 raw score 差小于 0.08 时不提示。工具有单独查询需求时仍可拿到全部角色分数与 `top1/margin/ambiguous`。
- 提示缓存 key 加入阈值：改阈值后不会继续复用旧判定（此前最多 512 张图会沿用旧门槛）。
- 改动「查看错判」的口径：错判集合按当前阈值重新判定，不再固定用训练时的 0.5。

### 性能（实测）

| 项 | 改前 | 改后 |
|---|---|---|
| `jobs()` 轮询 | 读最多 50 份完整 `snapshot.json`，1000 图时约 **25 MiB/次**，训练页每 5 秒一次 | `jobs` 表新增 `device`/`input_size` 列，旧行一次性回填后**不再读快照** |
| `training_readiness()` | O(N²) 线性扫描，N=2000 时 **358 ms/次**，每 5 秒一次 | `SourceIndex` 建索引后 O(1) 查询，同规模 **毫秒级** |

- `SourceIndex` 严格保持原 `source_seen` 语义（反转遍历、三键 OR、取第一个命中源）。三个字段各用一张映射表；若平铺成一张表，`row.sha` 与其它 source 的 `decoded` 撞值会产生原实现不存在的匹配。

### 兼容

- 无 `threshold:<角色>` 键、值损坏或越界 → 回退 0.60。
- 旧 `report.json` 没有 `validation_predictions` 时，指标回退到存储值，不显示建议阈值。
- `snapshot.json` 的 `"threshold": 0.5` 保持不动，它是评测口径记录，运行时从不读取。
- `jobs` 位置式 INSERT 已改为显式列名（`tests/test_worker_lifecycle.py`、`tools/migrate_from_maiself.py` 同步修正）。

### 已知未做（本版按决策不做）

- 训练路径的解码缓存。实测 `decode(4000×3000)` ≈ 185 ms + letterbox 38 ms，2000 图 × 15 轮约 1.9 小时纯解码，加 448 缩略图缓存可降到分钟级；但它改训练输入链路，本机无 PyTorch 无法验证，留待下一版。
- 概率校准（温度/Platt）与 open-set 拒识。
- 插件中心合规整改：`_manifest.json` 的 `sdk.max_version: "2.99.99"` 仍是 AI 审核硬阻断项，发新 Release 前必须按实际验证范围改写。（已在 0.4.3 修复）

## 0.3.4 · 2026-10-17（止血版）

修三个会让功能静默失效或丢数据的缺陷，外加四个证据确凿的 P1。没有新功能，训练与识别质量链路（`recog/model.py` 的训练/审计部分）零改动。

### P0 修复

- 修复：**批量标注与批量删除从未生效过**。页面把选中集合发成 JSON 数组字符串
  （`JSON.stringify([...selected])`），后端按逗号切分并校验 32 位 hex，必然抛「无效图片ID」。
  自 0.3.0 引入以来三个版本都不可用，且无测试覆盖。现在前端改发逗号分隔串，后端
  `Store.split_ids()` 同时接受 CSV 与 JSON 数组（旧页面缓存 + 新后端、新页面 + 旧后端都不炸）。
- 修复：**「删除全部」是跨角色清库**。`remove_all` 的 SQL 没有 `character` 过滤，在角色 A 的页面
  点一次会把 B/C 的图片一起软删除。现在 SQL 与确认文案都限定当前角色，空角色名直接失败而不是删全库。
- 修复：**一次推理超时会让自动识别永久失效**。原实现在任一超时/进程退出路径上
  `inference_enabled = False`，之后所有请求直接返回 `inference_stopped`，唯一恢复手段是人工点
  「开启推理」。而冷启动 `import torch` 也被算进单条消息的 6 秒预算 —— 插件刚启动后的第一张图、
  训练期间的任意一张图，都可能让识别无声消失。现在：
  - 冷启动由后台预热线程负责，预算 45 秒，**不占用聊天预算**；
  - 超时/崩溃改为熔断 30 秒 + 30/60/120/300 秒退避，到期后自动重启；
  - 手动「停止推理」仍是粘性状态，只有手动开启或重载插件能恢复；
  - 模型未就绪时该条消息直接 fail-open 不提示，不阻塞聊天。
- 修复：**每个角色都重复解码同一张图**。8 个启用角色 = 同一张图 8 次 PIL 解码 + 8 次 letterbox，
  这是 6 秒预算被打爆的主因。现在每次请求只解码一次，按 `input_size` 复用预处理张量
  （混合尺寸时每个尺寸各一次）。

### P1 修复

- 修复：训练监控线程没有异常保护。一次 `sqlite3.OperationalError` 就会让线程静默退出，
  之后租约不再刷新，训练子进程在 120 秒后按「控制端失联」自杀。现在每轮独立 try/except，
  推理状态检查与租约刷新互不影响。
- 修复：报告对比的精确率差值算错。精确率是 `"12/15 = 80.0%"` 字符串，前端 `parseFloat` 取到 `12`，
  与其它指标的百分点直接相减。现在后端在指标行里返回 `precision_value` 等数值字段，
  前端按百分点计算并标注单位。
- 修复：前端允许上传 64 MiB，后端上限是 20 MiB，20–64 MiB 的文件要传完才失败。现在两端一致。
- 修复：切换角色时不清空选择、报告与错判筛选。旧角色的图片 ID 会被带到新角色页面，
  批量删除时不校验角色（现在也校验了），属于数据丢失级问题。

### 其他

- 推理服务状态对 WebUI 可见：就绪／启动中／冷却中（含剩余秒数）／已手动停止／未启动，
  并区分「未安装 PyTorch」这种尚未安装依赖的场景。
- 训练运行期间推理 worker 自动降为 1 个 CPU 线程，训练结束后恢复；聊天不被阻塞。
- 切换运行环境不再把自动识别永久关掉（改走「丢弃 worker + 用新解释器重新预热」）。
- 新增契约测试：`webui.json` 声明的 action 参数必须与页面里的 `operate(...)` 实参一致，
  五个页面的 action 集合必须完全一致，生成产物必须与共享源同步。

### 已知未修（本版不处理）

- **线上判定阈值 0.6/0.4 与报告指标的 0.5 阈值仍不一致**，因此报告会系统性高估线上召回。
  修法是概率校准 + 每角色阈值 + PR 曲线，属于识别质量升级，留待后续版本。
- 无 open-set 拒识；每角色独立二分类，视觉相近的角色可能同时命中并各自追加提示。
- 增量训练没有 replay/蒸馏，存在灾难性遗忘风险。
- `jobs()` 每次轮询读取最多 50 份完整 `snapshot.json`；训练就绪度是 O(N²)。
- `resume.pt` 使用 `torch.load(weights_only=False)`；取消/失败的训练残留 checkpoint 不会被清理。

## 0.3.3 · 2026-10-17（WebUI 交互打磨）

仅改 `webui/index.html` 共享源（`webui/build.py` 重新生成 5 个页面），训练与推理链路零改动。

- 新增：评测报告支持两任务对比。训练任务页的报告卡片新增「对比」下拉，选中另一份已完成报告后
  并排展示双方指标表格与混淆矩阵，并给出测试集精确率/召回率/F1/准确率的差值行（绿升红降）。
  复用现有 `report` 查询，无后端与 `webui.json` 改动。
  ⚠️ 该差值行在 0.3.3 中**实际不可用**：`precision` 是 `12/15 = 80.0%` 字符串，`parseFloat` 取到 12，
  与其它行的百分数混算，且标签写的是「绿」而实际只是主题主色。0.3.4 已改为消费后端数值字段、
  按百分点计算并标注单位。
- 优化：图片库翻页、切换筛选、切换角色、跳转错判列表时不再整格闪空态 —— 保留当前内容并叠加
  半透明加载遮罩（`pointer-events:none` 防误点），新数据到达后原位替换。
- 优化：图片库分页新增「跳至 N 页」输入框（Enter 或点击跳转，自动夹取到有效范围）。
- 优化：顶部提示条（notice）的成功/普通消息 4 秒后自动消退，错误消息保持常驻直到被替换。
- 优化：上传对话框新增批次总进度条与「已完成 X / 共 Y 张 · 失败 Z 张」文本，百张分批上传时
  不再只有逐文件进度。
- 优化：运行环境页「安装任务与日志」卡片新增「复制日志」按钮（剪贴板 API，失败时回退
  `execCommand`，再失败提示手动复制）。
- 文档：新增 `docs/decisions-webui-polish.md` 决策记录（含对 custom 页面 action 确认弹窗链路
  的源码核实结论：宿主父侧负责弹确认框，45 秒超时自动取消）。

## 0.3.2 · 2026-10-14（插件中心提交前整改）

提交官方插件中心前的整备，全部为文档/测试/健壮性改动，训练与推理链路（`recog/model.py`）零改动。

- 修复：Hook 在 `on_load` 完成前被触发时的 `AttributeError`。宿主先注册组件再调用 `on_load`，
  而 `on_load` 内部会 await 线程化 IO，这段窗口里消息钩子可能被派发 —— 原实现读
  `self.service.inference_enabled` 与 `self._image_cache` 都会抛异常。现在先备好钩子状态、
  并在钩子首行判定 `self.service is None`。
- 修复：`tests/test_cpu_acceptance.py` 仍是单角色时代的用例（`service.submit/activate/rollback/infer`
  都按旧签名调用），导致 `python -m pytest tests` 必红。已按当前签名重写，并让 3 个需要 PyTorch 的
  模块在缺依赖时自动跳过（原本 `test_input_size`/`test_resume` 会在收集阶段报错）。
- 修正：`_manifest.json` 的 `version` 提升到 `0.3.2`，与本次发布对应。
- 文档：README 全面对齐当前实现（插件目录、`characters` 配置、`recognize_character_image` 签名、
  `ctx.paths.data_dir` 数据位置、上传体积上限），新增「依赖模型」「数据流向与网络访问」两节，
  并把原「上游 README 原文」改为「与上游的差异」对照表，避免原文中的旧配置名/旧路径继续误导。
- 文档：`VALIDATION.md` 删除开发者本机临时目录路径，更正「SDK 2.11.0 尚未发布」这一过期结论
  （该版本已于 2026-10-09 发布）。
- 文档：`pyproject.toml` 的 worker 工程名去残留（`mai-recog-self-worker` → `char-recog-worker`），版本对齐 `0.3.2`。
- 文档：`webui/build.py` 与 `tools/migrate_from_maiself.py` 的注释/帮助里残留的旧目录名与旧插件 ID
  （`mai_recog_self`、`org.civetc.cv-char-recog`）改为当前值；`--character` 改为必填，去掉个人角色名默认值。

## 0.3.1 · 2026-10-14（上线前全检整改）

- **消除动态执行面**：worker 探针从 `-c <代码片段>` 改为具名模块 `-m recog.probes <name>`
  （interpreter_info / environment_status），bootstrap 删除 `-c` 分支，运行面不再有 exec。
- 审计清单 12：Hook 对无法解码图片的静默跳过改为 debug 日志留痕（含字节数与原因）。
- 审计其余项结论：网络面（依赖下载）主机硬编码 + SHA256 强校验 + 防穿越，通过；
  资源上限（20MiB/40MP/28MiB base64/512 缓存）齐备；README 引用真实存在；on_unload 清理完整。

## 0.3.0 · 2026-10-13（char-recog 泛化线起点）

基于 SengokuCola/MaiSelfPlugin 0.2.0（GPL-3.0）泛化为「每角色一个二分类模型」的通用角色识别插件（原名 cv-char-recog /「中V角色识别」，0.3.0 起更名泛化；中V名单仅为默认预置）。

- 角色成为一等维度：images/jobs/models 表新增 `character` 列（旧库自动 ALTER 迁移），
  启用/回退/留真值记录按 `active:<角色>` 等 namespaced key 存储。
- 图库、查重、近重复分组、训练快照、评测报告全部按角色隔离；批量标注禁止跨角色。
- `serve` worker 支持多模型常驻：按角色惰性加载、单请求循环推理全部已启用角色，
  返回逐角色得分；单个角色模型加载失败不影响其他角色。
- 自动识别 Hook 对每张图只做一次全角色推理（6 秒预算不变），命中 ≥0.6 逐角色追加提示。
- Tool 更名 `recognize_character_image`，可选 `character` 参数查询单角色判定。
- WebUI 相关 API 增加 `character` 参数（upload/images/training_form/models 等），
  `self_model_activate` 从模型记录反解角色；`self_characters` 返回角色名单与已启用列表。
- config：`character_name`（单角色）→ `characters`（角色名单，默认预置中V主要角色）。
- 训练/审计/指标链路（`model.py`）零改动——"self/other" 语义复用为「是/不是该角色」。
- WebUI 全量适配：头部新增角色选择器，5 页查询/操作声明 `character` 参数与 `self_characters` 查询；
  统计卡、批量按钮、上传弹窗、训练就绪度文案随选中角色动态变化；判断文案去"自己"化（命中/未命中/不确定）。

## 0.2.0 · 2026-10-11（上游 MaiSelfPlugin）

- 训练页可选 224、320、448 输入尺寸，模型保存对应尺寸，识别和回退自动读取。
- 先缩放图片再做颜色增强，减少大图处理耗时。
- 模型保存累计训练来源，增量使用新增或标签已修改的图片，图片库显示训练状态。
- GPU 版 PyTorch 默认选择 CUDA，任务记录显示训练设备和输入尺寸。
- 测试图片支持使用当前模型重新识别，图片库采用紧凑卡片布局。
- 移除每批原图总量 128MiB 的上传限制。
- 下载显示字节进度，插件重载和 MaiBot 重启后恢复任务与进度。
- 自定义 Python 环境由管理员管理，依赖安装仅修改插件覆盖层。
- 停止推理后保持关闭，通过手动开启或重载插件恢复。
- 精简页面和 README 文案，补充插件分类、作者、仓库链接与 SVG 头像。

## 0.1.0 · 2026-10-11

- 提供图片上传、标注、查重、批量管理和训练任务。
- 支持 CPU、CUDA 训练，任务暂停、继续和取消。
- 提供评测报告、错判图片、模型启用与版本回退。
- 自动识别聊天图片和表情，提供 `recognize_self_image` 查询工具。
- 提供识别测试与运行环境管理页面。
