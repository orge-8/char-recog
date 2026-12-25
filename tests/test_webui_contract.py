"""Static contract checks between webui.json, index.html and plugin.py.

These exist because the batch actions silently broke for three releases: the page
sent a JSON array string while the API split on commas, and nothing verified the
two sides against each other.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
PAGES = ["images", "capture", "training", "models", "test", "environment"]

# `operate(node.dataset.<group>, ...)` dispatches to a group of aliases.
GROUPS = {
    "node.dataset.batch": ["batch_positive", "batch_negative", "batch_remove"],
    "node.dataset.jobAction": ["pause", "resume", "cancel"],
    "node.dataset.imageAction": ["remove", "restore"],
    "node.dataset.action": ["stop", "start"],
}

QUOTES = "'\"`"


def declarations():
    data = json.loads((ROOT / "webui.json").read_text(encoding="utf-8"))
    return {page["id"]: page["actions"] for page in data["pages"]}


def read_source():
    return (ROOT / "webui" / "index.html").read_text(encoding="utf-8")


def slice_call(html: str, start: int) -> str:
    """Return the argument text of the call starting right after `operate(`."""
    depth, index = 1, start
    while index < len(html) and depth:
        char = html[index]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char in QUOTES:
            quote = char
            index += 1
            while index < len(html) and html[index] != quote:
                index += 2 if html[index] == "\\" else 1
        index += 1
    return html[start : index - 1]


def object_keys(args: str):
    """Names of the properties of the first top-level object literal, if any."""
    depth, index = 0, 0
    while index < len(args):
        char = args[index]
        if char in QUOTES:
            quote = char
            index += 1
            while index < len(args) and args[index] != quote:
                index += 2 if args[index] == "\\" else 1
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "{":
            if depth:
                index += 1
                continue
            body, level = [], 1
            index += 1
            while index < len(args) and level:
                current = args[index]
                if current in QUOTES:
                    quote = current
                    body.append(current)
                    index += 1
                    while index < len(args) and args[index] != quote:
                        body.append(args[index])
                        index += 1
                elif current == "{":
                    level += 1
                elif current == "}":
                    level -= 1
                    if not level:
                        break
                body.append(current)
                index += 1
            return parse_keys("".join(body))
        index += 1
    return None


def parse_keys(body: str):
    parts, depth, current, index = [], 0, [], 0
    while index < len(body):
        char = body[index]
        if char in QUOTES:
            quote = char
            current.append(char)
            index += 1
            while index < len(body) and body[index] != quote:
                current.append(body[index])
                index += 1
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if char == "," and not depth:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
        index += 1
    parts.append("".join(current))
    keys = set()
    for part in parts:
        part = part.strip()
        if not part:
            continue
        name = part.split(":", 1)[0].strip() if ":" in part else part
        if re.fullmatch(r"[A-Za-z_$][\w$]*", name):
            keys.add(name)
    return keys


def calls(html: str):
    """[(alias or dataset group, {argument names} or None)] for every operate()."""
    found = []
    for match in re.finditer(r"operate\(", html):
        args = slice_call(html, match.end()).strip()
        alias = re.match(r"'([a-z_]+)'", args)
        group = re.match(r"(node\.dataset\.\w+)", args)
        if alias:
            target = alias.group(1)
        elif group:
            target = group.group(1)
        else:
            continue  # ternary/computed alias; covered by its own schema test
        found.append((target, object_keys(args)))
    return found


def test_operate_arguments_match_declared_parameters():
    html = read_source()
    declared = declarations()
    found = calls(html)
    assert len(found) >= 10, "解析器失效：operate 调用点数量异常"
    # Pages no longer declare the same set: the host caps actions at 20 per page,
    # so each page carries only what its own section can trigger. The union still
    # has to cover every call site, and the spec used is the declaring page's.
    union = set().union(*(set(actions) for actions in declared.values()))
    for target, names in found:
        for alias in GROUPS.get(target, [target]):
            assert alias in union, f"前端调用了未声明的 action {alias}"
            page = next(name for name, actions in declared.items() if alias in actions)
            parameters = declared[page][alias].get("parameters") or {}
            if names is None:
                assert all(not spec.get("required") for spec in parameters.values()), (
                    f"{page}.{alias}: 无参调用但存在必填参数"
                )
            else:
                # Optional parameters may be omitted by a given call site,
                # but everything required must be sent and nothing unknown.
                assert names <= set(parameters), f"{page}.{alias}: 前端多传了 {names - set(parameters)}"
                required = {name for name, spec in parameters.items() if spec.get("required")}
                assert required <= names, f"{page}.{alias}: 缺少必填参数 {required - names}"


def test_pages_bind_upload_actions_they_declare():
    """Host rule: uploads.<kind>.action must exist on that page and require upload_id.

    Missing this is what made 0.5.13 fail on the real host: the pages kept their
    `uploads` blocks while only two of them still declared `upload`/`test_upload`.
    """
    data = json.loads((ROOT / "webui.json").read_text(encoding="utf-8"))
    for page in data["pages"]:
        actions = page["actions"]
        for kind, spec in (page.get("uploads") or {}).items():
            alias = spec["action"]
            assert alias in actions, f"{page['id']}.{kind}: uploads 绑定了未声明的 action {alias}"
            parameters = actions[alias].get("parameters") or {}
            assert parameters.get("upload_id", {}).get("required") is True, (
                f"{page['id']}.{kind}: {alias} 必须接受必填 upload_id"
            )


def test_declared_queries_exist_in_plugin():
    apis = set(re.findall(r'@API\("([^"]+)"', (ROOT / "plugin.py").read_text(encoding="utf-8")))
    data = json.loads((ROOT / "webui.json").read_text(encoding="utf-8"))
    for page in data["pages"]:
        for name, spec in (page.get("queries") or {}).items():
            assert spec["api"] in apis, f"{page['id']}.{name} → {spec['api']} 不存在"


def test_declared_apis_exist_in_plugin():
    apis = set(re.findall(r'@API\("([^"]+)"', (ROOT / "plugin.py").read_text(encoding="utf-8")))
    for page, actions in declarations().items():
        for alias, spec in actions.items():
            assert spec["api"] in apis, f"{page}.{alias} → {spec['api']} 不存在"


def test_pages_stay_within_host_action_limit():
    """The host rejects a page declaring more than 20 actions (WebUIExtension)."""
    for page, actions in declarations().items():
        assert len(actions) <= 20, f"{page}: 声明了 {len(actions)} 个 action，宿主上限 20"


def visible_section(page: str) -> str:
    html = (ROOT / "webui" / f"{page}.html").read_text(encoding="utf-8")
    matches = list(re.finditer(r'<section class="section" id="([^"]+)"([^>]*)>', html))
    for match in matches:
        if "hidden" in match.group(2):
            continue
        # Cut at this section's own closing tag: everything after the last section
        # (dialogs, the shared script) belongs to every page, not to this one.
        end = html.find("</section>", match.start())
        return html[match.start(): end + len("</section>")]
    raise AssertionError(f"{page}: 没有可见区块")


def test_page_declares_the_actions_its_visible_section_triggers():
    """A page must declare every action a control in its own section can fire."""
    for page in PAGES:
        body = visible_section(page)
        needed = set(re.findall(r'data-batch="([a-z_]+)"', body))
        if "data-job-action" in body:
            needed |= {"pause", "resume", "cancel"}
        if "data-image-action" in body:
            needed |= {"remove", "restore"}
        if "data-image-label" in body:
            needed.add("label")
        if "data-env-mode" in body:
            needed.add("environment_mode")
        if "data-open-upload" in body:
            needed.add("upload")
        needed |= set(re.findall(r'data-action="([a-z_]+)"', body))
        missing = needed - set(declarations()[page])
        assert not missing, f"{page}: 区块可触发但未声明 {sorted(missing)}"


# 6 个入口页共用同一份 webui/index.html，区块之间只有这三条就地跳转（showSection）：
# 被点的 data-* 属性 → 落到的区块 → 哪些区块的渲染逻辑会吐出它。
JUMPS = {
    "data-errors": ("images", {"training", "models"}),      # 任务卡 / 报告 / 版本卡 的「查看错判」
    "data-report": ("training", {"training", "models"}),    # 任务卡 / 版本卡 的「查看报告」
    "data-goto-capture": ("capture", {"training"}),         # 就绪度提示的「去待确认」
}


def reachable_sections(page: str) -> set:
    """从某个入口页出发，showSection() 实际能把哪些区块拉到眼前。"""
    edges = {}
    for target, sources in JUMPS.values():
        for source in sources:
            edges.setdefault(source, set()).add(target)
    seen, stack = {page}, [page]
    while stack:
        for nxt in edges.get(stack.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def test_jump_table_is_still_backed_by_the_source():
    """跳转表是手写的，必须和源码对得上，否则下面的断言会静静地失去意义。"""
    html = read_source()
    for attribute, (target, _) in JUMPS.items():
        assert f'node.dataset.{attribute[5:]}' in html or attribute in html, attribute
        assert f"showSection('{target}')" in html, f"没有 showSection('{target}')"
    sections = set(re.findall(r'<section class="section" id="([^"]+)"', html))
    assert {target for target, _ in JUMPS.values()} <= sections


# 每个区块的渲染函数能触发的写操作。图片区块在非图片标注页只留单张改标签，
# 其余（批量/上传/删除/恢复）由 IMAGE_MANAGEMENT 门控，因此这里只列 label。
SECTION_WRITES = {
    "images": {"label"},
    "training": {"submit", "eval_rebuild", "pause", "resume", "cancel", "delete_jobs",
                 "apply_threshold", "reset_threshold", "test_upload", "upload"},
    "capture": {"capture_confirm", "capture_undo", "capture_purge", "capture_cleanup"},
    "models": {"activate", "rollback", "delete_versions",
               "apply_threshold", "reset_threshold", "test_upload", "upload"},
    "test": {"test_upload", "upload", "promote"},
    "environment": {"start", "stop", "environment_mode",
                    "install_dependencies", "remove_dependencies", "test_upload", "upload"},
}
# 图片标注页自己拥有完整的图片库管理能力。
IMAGE_PAGE_WRITES = {
    "label", "remove", "restore", "batch_positive", "batch_negative", "batch_remove",
    "remove_all", "upload",
}


def test_jump_targets_declare_the_actions_they_can_fire():
    """跳进别的区块后，那个区块的按钮必须在本页被声明，否则宿主报 API binding is not declared。

    真机复现：0.7.0 在「训练任务 / 模型版本」页点「查看错判」→ 改标签 → 报
    `Error: API binding is not declared`。根因是 6 个入口页共用同一份文档，
    而 webui.json 只按「入口页自己的区块」声明 action。
    """
    declared = declarations()
    for page in PAGES:
        reached = reachable_sections(page)
        needed = IMAGE_PAGE_WRITES if page == "images" else set().union(
            *(SECTION_WRITES[section] for section in reached)
        )
        missing = needed - set(declared[page])
        assert not missing, f"{page}: 可达区块会触发但未声明 {sorted(missing)}"
        assert len(needed) <= 20, f"{page}: 需要 {len(needed)} 个 action，宿主上限 20"


def test_image_management_is_gated_when_the_section_is_reached_from_another_page():
    """非图片标注页只保留单张改标签；批量/上传/删除/恢复要回图片标注页做。

    宿主按页放行 action（CustomPage.actions 上限 20/页），把图片库的写操作全量复制到
    其它页会顶到上限，所以用 IMAGE_MANAGEMENT 门控，而不是扩大声明。
    """
    html = read_source()
    assert "const IMAGE_MANAGEMENT = HOME_PAGE === 'images';" in html
    # 卡片上的选择框、删除/恢复按钮都必须过门
    assert "IMAGE_MANAGEMENT ? `<label class=\"check\">" in html
    assert "(IMAGE_MANAGEMENT ? button('删除'" in html
    # 工具栏的批量/上传/删除全部也必须在非图片页隐藏
    assert "#images [data-action=\"remove_all\"]" in html
    assert "\nif (!IMAGE_MANAGEMENT) {" in html
    # build.py 只换 HOME_PAGE，门控常量必须跟着落到每一个生成页
    for page in PAGES:
        document = (ROOT / "webui" / f"{page}.html").read_text(encoding="utf-8")
        assert f"const HOME_PAGE = '{page}';" in document, page
        assert "const IMAGE_MANAGEMENT = HOME_PAGE === 'images';" in document, page


def test_batch_uses_csv_and_remove_all_is_scoped():
    actions = declarations()[PAGES[0]]
    for alias in ("batch_positive", "batch_negative", "batch_remove"):
        spec = actions[alias]["parameters"]["image_ids"]
        assert spec["type"] == "string", "image_ids 必须是逗号分隔的字符串"
        assert spec.get("max_length", 0) >= 33_000, "1000 张 ID 需要足够的长度上限"
    character = actions["remove_all"]["parameters"]["character"]
    assert character["required"] is True
    assert character["max_length"] == 32
    assert "仅当前角色" in actions["remove_all"]["confirmation"]


def test_frontend_sends_csv_and_clears_character_state():
    html = read_source()
    assert "[...selected].join(',')" in html, "批量参数必须与后端 CSV 契约一致"
    assert "JSON.stringify([...selected])" not in html
    assert "operate('remove_all', { character })" in html
    assert "selected.clear();" in html
    assert "20 * 1024 * 1024" in html and "64 * 1024 * 1024" not in html
    assert "${key}_value" in html, "报告对比必须消费后端数值字段"
    assert "parseFloat(a[key])" not in html
    assert "个百分点" in html


def test_threshold_controls_are_wired():
    html = read_source()
    declared = declarations()
    owner = next(page for page, actions in declared.items() if "apply_threshold" in actions)
    actions = declared[owner]
    for alias in ("apply_threshold", "reset_threshold"):
        assert alias in actions, f"webui.json 缺少 {alias}"
    assert actions["apply_threshold"]["parameters"]["value"]["type"] == "string"
    assert actions["reset_threshold"]["parameters"]["character"]["required"] is True
    assert "data-threshold-apply" in html
    assert "data-threshold-reset" in html
    assert "operate('apply_threshold'" in html
    assert "operate('reset_threshold'" in html
    assert "function thresholdPanel(" in html


def test_threshold_copy_does_not_hardcode_the_default_number():
    """0.11.0 / D10: the global default is configurable, so the confirmation
    must not claim 0.60 any more."""
    data = json.loads((ROOT / "webui.json").read_text(encoding="utf-8"))
    confirmations = []
    for page in data["pages"]:
        for action in page["actions"].values():
            text = action.get("confirmation")
            if text:
                confirmations.append(text)
    reset = [text for text in confirmations if "默认判定阈值" in text]
    assert reset, "reset_threshold confirmation missing"
    assert all("0.60" not in text and "0.6" not in text for text in reset)
    html = read_source()
    assert "恢复默认 ${t.default.toFixed(2)}" in html


def test_report_table_has_plain_language_notes():
    """0.11.0 / D13: header notes explain what each metric looks at."""
    html = read_source()
    assert "怎么读这些指标" in html
    for keyword in ("判为该角色的结果里", "真的是该角色的图里", "精确率和召回率的综合分", "所有图里判对的比例"):
        assert keyword in html


def test_generated_pages_are_in_sync():
    source = read_source()
    markers = ("[...selected].join(',')", "20 * 1024 * 1024", "${key}_value", "selected.clear();")
    for page in PAGES:
        html = (ROOT / "webui" / f"{page}.html").read_text(encoding="utf-8")
        for marker in markers:
            assert marker in html, f"{page}.html 缺少 {marker}，请重新运行 webui/build.py"
        assert len(html) >= len(source) - 200, f"{page}.html 与共享源明显不同步"


def test_annotation_axes_are_gone_everywhere():
    """0.6.0 removed the medium / text / negative-identity tags.

    The guard is deliberate: the tables were deleted because the labels could not
    be applied consistently, and a column that exists invites a feature to start
    filling it again. Bringing any of this back needs a reason, not a diff.
    """
    html = (ROOT / "webui" / "index.html").read_text(encoding="utf-8")
    data = json.loads((ROOT / "webui.json").read_text(encoding="utf-8"))
    for token in ("upload_style", "upload_has_text", "upload_neg_type", "batch_style", "style-filter", "text-filter"):
        assert token not in html, f"页面仍引用 {token}"
    for page in data["pages"]:
        actions = page.get("actions") or {}
        for alias, spec in actions.items():
            params = spec.get("parameters") or {}
            for name in ("style", "has_text", "neg_type", "upload_style", "upload_has_text", "upload_neg_type"):
                assert name not in params, f"{page['id']}.{alias} 仍声明 {name}"
            assert alias not in {"image_style", "images_batch_style"}, f"{page['id']} 仍声明 {alias}"
        for query_name, query in (page.get("queries") or {}).items():
            params = query.get("parameters") or {}
            for name in ("style", "has_text"):
                assert name not in params, f"{page['id']}.{query_name} 仍声明 {name}"


def test_recognition_results_can_be_promoted_into_the_library():
    data = json.loads((ROOT / "webui.json").read_text(encoding="utf-8"))
    html = (ROOT / "webui" / "index.html").read_text(encoding="utf-8")
    page = next(item for item in data["pages"] if item["id"] == "test")
    action = page["actions"].get("promote")
    assert action is not None, "测试页没有声明 promote"
    assert {"result_id", "character", "label"} <= set(action["parameters"])
    assert "data-promote" in html


def test_pages_do_not_use_the_host_14_removed_placement_field():
    """MaiBot 1.4.0 parses `placement` but emits a deprecation warning.

    Pages now live in the sidebar; keeping the field would make every 1.4.0
    startup noisy and would fail a future schema tightening.
    """
    data = json.loads((ROOT / "webui.json").read_text(encoding="utf-8"))
    offenders = [page["id"] for page in data["pages"] if "placement" in page]
    assert not offenders, f"这些页面仍使用已停用的 placement：{offenders}"


def test_pages_declare_no_focus_ring():
    """0.8.4 removed the focus outline; re-adding it needs a decision, not a diff.

    The host ships `:focus,:focus-visible{outline:none!important}` into every
    custom page (dashboard `lib/plugin-page-theme.ts`). A plugin rule without
    `!important` loses on cascade origin regardless of specificity, so the old
    `a:focus-visible,input[type=checkbox]:focus-visible{outline:2px solid ...}`
    never rendered. Deleting it changes nothing on screen and stops the file
    from promising a focus affordance it cannot deliver.

    Keyboard review is unaffected: the current capture group is marked by the
    `.capture-thumb.active` border driven by the `captureFocus` JS variable, not
    by CSS focus, and the 1/2/Space/U shortcuts do not move focus at all.
    """
    for name in ["index", *PAGES]:
        html = (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")
        assert "focus-visible" not in html, f"{name}.html 又出现了 focus-visible 规则"
        assert not re.search(r"outline\s*:\s*(?!none)[^;}]*", html), (
            f"{name}.html 出现非 none 的 outline 声明"
        )


# ---------------------------------------------------------------------------
# 0.9.0 自定义下拉 + 派生圆角钳位 + 方角主题跟随
# ---------------------------------------------------------------------------

CR_SELECT_IDS = (
    "character-select", "image-filter", "capture-character", "input-size",
    "job-scope", "job-state", "report-select", "report-compare-select",
)


def test_derived_radius_is_clamped():
    """派生圆角必须钳住，其余裸令牌引用保持原样。

    宿主 ``--maibot-radius`` 是**无条件注入**的（从 dashboard 卡片实测采样），
    官方三风格分别为 8px / 0px / 4px。所以 ``calc(var(--maibot-radius) - 3px)``
    在千禧风下算出 -3px：``border-radius`` 不继承，非法值使整条声明被丢弃后
    取初始值 0 —— 在方角主题下碰巧仍是方角，是**隐患不是现症**。
    ``max(0px, ...)`` 让两种模式下都是合法值。
    """
    for name in ["index", *PAGES]:
        html = (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")
        assert not re.search(
            r"border-radius:\s*calc\(var\(--maibot-radius\)\s*-", html
        ), f"{name}.html 仍有未钳住的负值 calc"


def test_native_selects_are_kept_as_data_carriers():
    """★ 8 个原生 select 必须留在 DOM 里当数据载体，不能被 div 取代。

    业务 JS 有 20+ 处 ``.value`` / ``.innerHTML`` / ``.options`` / ``.onchange``
    读写。保留原生元素后这些逻辑一行都不用改；换成 div 就要全部重写。
    """
    for name in ["index", *PAGES]:
        html = (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")
        for select_id in CR_SELECT_IDS:
            assert re.search(
                r"<select[^>]*id=\"" + select_id + r"\"", html
            ), f"{name}.html 丢了原生 select#{select_id}"
        listed = re.search(r"const CR_SELECTS = \[([^\]]*)\]", html)
        assert listed, f"{name}.html 缺少 CR_SELECTS 清单"
        for select_id in CR_SELECT_IDS:
            assert select_id in listed.group(1), (
                f"{name}.html 的 CR_SELECTS 漏了 {select_id}（该下拉不会被挂载）"
            )


def test_idl_property_setters_are_intercepted():
    """★ value / hidden / disabled 是 IDL 属性，赋值不改 attribute。

    MutationObserver 抓不到它们，必须覆盖实例访问器。真实浏览器验收正是靠
    这条抓出 3 个漏同步（面板文案不更新 / 该隐藏的没隐藏 / 该禁用的还能点）。
    删掉任何一个都会让对应行为静默失效。
    """
    for name in ["index", *PAGES]:
        html = (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")
        loop = re.search(r"for \(const key of \[([^\]]*)\]\)", html)
        assert loop, f"{name}.html 缺少 IDL 访问器拦截循环"
        for key in ("value", "hidden", "disabled"):
            assert f"'{key}'" in loop.group(1), (
                f"{name}.html 的拦截清单漏了 {key}"
            )
        assert "HTMLSelectElement.prototype" in html
        assert "HTMLElement.prototype" in html, "hidden 挂在 HTMLElement 原型上"
        assert "Object.defineProperty(select, key" in html


def test_option_click_dispatches_bubbling_change():
    """面板选中必须写回原生 value 并派发**冒泡** change。

    业务既有 ``.onchange`` 属性处理器，document 上还有 change 委托；
    不冒泡就只触发前者，委托那条静默失效。
    """
    for name in ["index", *PAGES]:
        html = (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")
        assert "select.dispatchEvent(new Event('change', { bubbles: true }))" in html, (
            f"{name}.html 选中后没有派发冒泡 change"
        )


def test_native_selects_are_out_of_tab_order():
    """原生 select 视觉隐藏且移出 Tab 序列 —— 键盘选择能力消失是明示的取舍。

    0.9.0 裁决「换观感、不要无障碍」。这条断言把该行为钉住：
    若将来要恢复键盘能力，必须显式改这条用例，而不是悄悄改回去。
    """
    for name in ["index", *PAGES]:
        html = (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")
        assert "select.tabIndex = -1" in html, f"{name}.html 原生 select 未移出 Tab 序列"
        assert "pointer-events:none" in html, f"{name}.html 原生 select 未禁用指针"


def test_hardcoded_option_palette_is_gone():
    """原先写死的白底蓝字弹层配色必须删净，面板配色全部取自令牌。

    写死 ``#ffffff`` 底 + ``#24292f`` 字在深色模式下刺眼，也不跟随主题。
    只扫真实声明，注释里提到这些色值不算违规。
    """
    for name in ["index", *PAGES]:
        html = (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")
        style = html.split("</style>")[0]
        style = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
        for color in ("#24292f", "#0b57d0"):
            assert color not in style, f"{name}.html 样式里仍有写死的 {color}"
        assert "#character-select option" not in style, (
            f"{name}.html 仍在给原生 option 写死配色"
        )


def test_custom_panel_colors_come_from_tokens():
    """面板/触发器/选项的底色与文字色必须来自令牌，不能写死。"""
    for name in ["index", *PAGES]:
        style = (ROOT / "webui" / f"{name}.html").read_text(
            encoding="utf-8").split("</style>")[0]
        for selector in (".cr-trigger{", ".cr-panel{"):
            index = style.index(selector)
            body = style[index:style.index("}", index)]
            assert "var(--surface)" in body, f"{name}.html {selector} 底色未用令牌"
            assert "var(--ink)" in body, f"{name}.html {selector} 文字色未用令牌"


def test_shape_layer_is_fully_gated():
    """方角跟随层每条直角声明都必须带门控，否则没装主题时外观会变。"""
    gate = "html[data-ef-page='on']"
    for name in ["index", *PAGES]:
        style = (ROOT / "webui" / f"{name}.html").read_text(
            encoding="utf-8").split("</style>")[0]
        assert gate in style, f"{name}.html 缺少方角跟随层门控"
        for line in style.splitlines():
            if re.search(r"border-radius:\s*0\s*[;}]", line):
                assert gate in line, f"{name}.html 直角声明没门控: {line.strip()[:120]}"


def test_probe_and_dropdown_identical_across_pages():
    """★ CSP 禁外链 ⇒ 每页内联一份，七页副本必须逐字节一致。

    漏改一页那页就静默不跟随主题 / 下拉行为不一致，不报错、极难发现。
    """
    def segment(name, start, end):
        text = (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")
        head = text.index(start)
        return text[head:text.index(end, head)]

    for start, end in (
        ("const CR_SELECTS = [", "/* ---------- 方角主题能力探测"),
        ("var EF_WIDE_LATIN", "// 宿主 SDK 握手是全部数据的唯一入口"),
    ):
        base = segment("index", start, end)
        for name in PAGES:
            assert segment(name, start, end) == base, (
                f"{name}.html 的内联副本与 index.html 不一致（build.py 未重跑？）"
            )


def test_probe_uses_capability_not_brand():
    """探测按能力（界面长什么样），不按品牌；必须监听 context 事件。"""
    for name in ["index", *PAGES]:
        html = (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")
        for key in ("--maibot-radius", "--maibot-font-body", "maibot:context",
                    "data-ef-page", "removeAttribute", "document.fonts.ready"):
            assert key in html, f"{name}.html 探测缺少要素: {key}"
        assert not re.search(
            r"(?:dataset|context)\s*(?:\.|\[\s*['\"])dashboardStyle", html
        ), f"{name}.html 不得读 dashboardStyle 判主题品牌"
