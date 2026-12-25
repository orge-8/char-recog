"""WebUI 上传动图（0.10.0）：浏览器侧识别容器并把动图压成首帧静态图。

宿主的图片上传通道只收静态 JPEG/PNG/WebP（`upload_store.validate_image` 与
`plugin-custom-page.ts` 的 MIME 白名单），动图无法以原始字节到达插件；插件页在
`maibot.upload` 之前取首帧、转成静态 PNG（必要时回退白底 JPEG）。这里不做浏览器
渲染，只对 `webui/index.html` 做源码契约断言：函数存在、容器嗅探规则正确、静态
文件路径不被动、两个上传入口都覆盖到。真实浏览器行为由人工验收脚本（headless
Edge + 真实 iframe/CSP）在本版 CHANGELOG 记录。
"""

from pathlib import Path

ROOT = Path(__file__).parents[1]
PAGES = ["index", "images", "capture", "training", "models", "test", "environment"]


def read(name: str) -> str:
    return (ROOT / "webui" / f"{name}.html").read_text(encoding="utf-8")


def test_upload_input_accepts_gif_and_states_first_frame():
    """选择器与文案：能选 GIF，且明说动图取首帧（用户选择 Q4=A）。"""
    html = read("index")
    assert 'accept="image/jpeg,image/png,image/webp,image/gif"' in html
    assert "JPEG / PNG / WebP / GIF · 动图取首帧" in html
    assert "静态 WebP" not in html, "旧文案还写着只收静态图"


def test_upload_type_whitelist_covers_gif_and_errors_do_not_say_static_only():
    html = read("index")
    assert "const UPLOAD_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/gif'];" in html
    assert "请选择不超过 20 MiB 的 JPEG、PNG 或静态 WebP。" not in html
    assert "请选择不超过 20 MiB 的 JPEG、PNG、WebP 或 GIF。" in html


def test_animation_detection_covers_gif_apng_and_animated_webp():
    """三种容器都要被识别：GIF 魔数、PNG 的 acTL 块、WebP 的 VP8X 动画位。"""
    html = read("index")
    for token in (
        "function uploadAnimationKind(file)",
        "ascii(0, 6) === 'GIF87a'",
        "ascii(0, 6) === 'GIF89a'",
        "name === 'acTL'",
        "ascii(12, 4) === 'VP8X'",
        "head[20] & 0x02",
        "return '动态 WebP'",
        "return 'APNG'",
        "return 'GIF'",
    ):
        assert token in html, f"动图嗅探缺少要素：{token}"
    # 静态 PNG（IDAT/IEND 先出现）与静态 WebP 不命中：必须显式返回空串
    assert "if (name === 'IDAT' || name === 'IEND') return '';" in html


def test_flatten_takes_first_frame_via_bitmap_and_prefers_lossless_png():
    """首帧压平：createImageBitmap 取首帧 → PNG（无损、保留透明）；PNG >20MiB 才回退白底 JPEG。"""
    html = read("index")
    assert "async function flattenUploadFirstFrame(file, kind)" in html
    assert "bitmap = await createImageBitmap(file)" in html
    assert "canvas.toBlob(" in html
    assert "'image/png'" in html
    assert "if (png.size <= MAX_UPLOAD_BYTES) return { blob: png, ext: 'png', type: 'image/png' };" in html
    assert "back.fillStyle = '#ffffff'" in html
    assert "MAX_UPLOAD_EDGE = 4000" in html


def test_static_files_upload_untouched_and_prep_is_awaited_before_push():
    """静态图不压平（字节零改动）；prepareUploadFile 在 push 之前 await 完成。"""
    html = read("index")
    assert "async function prepareUploadFile(file)" in html
    assert "if (!kind) return { file, animated: false, kind: '' };" in html
    assert "prepared = await prepareUploadFile(file)" in html
    # 预览用压平后的静态首帧 blob，不再直接创建原动图对象的 objectURL
    assert "const preview = URL.createObjectURL(prepared.file);" in html
    assert "URL.createObjectURL(file)" not in html


def test_both_upload_entries_share_the_same_path():
    """标注页与识别测试页共用 addFiles/startUpload 同一路径（D30）。"""
    html = read("index")
    assert 'data-open-upload="library"' in html
    assert 'data-open-upload="recognition"' in html
    assert "prepared = await prepareUploadFile(file)" in html
    assert "maibot.upload(uploadKind,row.file,args" in html
    # 行状态提示取自首帧；上传文件名与类型来自 prepared.file
    assert "? `${prepared.kind} 已取首帧，等待上传`" in html


def test_every_generated_page_carries_the_same_upload_code():
    """六个派生页面由 build.py 复制 index，逐页核对关键片段一致。"""
    base = read("index")
    start = base.index("const UPLOAD_TYPES =")
    end = base.index("function renderUpload()", start)
    snippet = base[start:end]
    for name in PAGES[1:]:
        assert snippet in read(name), f"{name}.html 与 index.html 的上传动图代码不一致"


def test_back_end_untouched_for_this_release():
    """不改后端：plugin.py / recog/* / webui.json 不上传动图原件，仍走单静态首帧。"""
    plugin = (ROOT / "plugin.py").read_text(encoding="utf-8")
    assert "@API(\"self_upload\", version=\"1\")" in plugin
    assert "@API(\"self_test_upload\", version=\"1\")" in plugin
    # 后端接口签名不变（upload_id 必填、不新增参数）
    assert "async def upload(" in plugin and "upload_label: str = \"self\"" in plugin
    assert "async def test_upload(self, upload_id: str = \"\", result_id: str = \"\")" in plugin