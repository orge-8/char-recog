import asyncio
import base64
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

# QA 修复（gstack-qa-lead, 2026-10-22）：README 声称 maibot_sdk 缺失时本模块整模块跳过，
# 但原先直接 exec plugin.py 会在收集阶段抛 ModuleNotFoundError，导致整个 pytest 运行
# 以 "Interrupted: N errors during collection" 中断。改为显式 importorskip，与文档一致。
pytest.importorskip("maibot_sdk", reason="plugin.py 依赖宿主 SDK maibot_sdk，缺失时整模块跳过")

spec = importlib.util.spec_from_file_location(
    "self_plugin_test",
    Path(__file__).parents[1] / "plugin.py",
    submodule_search_locations=[str(Path(__file__).parents[1])],
)
module = importlib.util.module_from_spec(spec)
import sys

sys.modules[spec.name] = module
spec.loader.exec_module(module)


def instance(message, model_status="ok"):
    plugin = module.create_plugin()
    plugin._ctx = SimpleNamespace(message=SimpleNamespace(get_by_id=AsyncMock(return_value=message)))
    seen = []
    plugin.service = SimpleNamespace(
        infer=lambda raw, timeout=8, character="", *, wait=True: seen.append(raw) or {"status": model_status, "judgment": "不确定"}
    )
    return plugin, seen


def test_unload_before_load_and_after_service_creation():
    plugin = module.create_plugin()
    asyncio.run(plugin.on_unload())
    closed = []
    plugin.service = SimpleNamespace(close=lambda: closed.append(True))
    asyncio.run(plugin.on_unload())
    assert closed == [True]


def test_report_navigation_does_not_write_shared_settings():
    from recog.store import Store
    plugin = module.create_plugin()
    calls = []
    plugin.service = SimpleNamespace(store=SimpleNamespace(
        style_coverage=lambda character: [],
        validate_character=Store.validate_character,
        job_or_model=lambda job_id: {"state": "complete", "character": "洛天依", "created": 0},
        images=lambda page, view, job_id, character, style="", has_text="": calls.append(
            (page, view, job_id, character, style, has_text)
        ) or {},
    ))
    assert asyncio.run(plugin.select_report("first")) == {
        "navigate_page": "training", "navigate_params": {"job_id": "first"}
    }
    assert asyncio.run(plugin.select_errors("second")) == {
        "navigate_page": "images", "navigate_params": {"job_id": "second", "view": "errors", "character": "洛天依"}
    }
    assert asyncio.run(plugin.images(1, "errors", "洛天依", "second"))["errors_active"]
    assert not asyncio.run(plugin.images(1, "all", "洛天依"))["errors_active"]
    assert calls == [
        (1, "errors", "second", "洛天依", "", ""),
        (1, "all", "", "洛天依", "", ""),
    ]
    assert asyncio.run(plugin.clear_errors()) == {"navigate_page": "images", "navigate_params": {"view": "all"}}


def test_required_config_update_and_scope():
    from maibot_sdk import MaiBotPlugin

    plugin = module.create_plugin()
    assert type(plugin).on_config_update is not MaiBotPlugin.on_config_update
    plugin._plugin_config_instance = module.Config(characters=["新角色"], worker_python="new-python.exe")
    calls, settings = [], []
    plugin.service = SimpleNamespace(
        update_config=lambda *args: calls.append(args),
        store=SimpleNamespace(set_setting=lambda key, value: settings.append((key, value))),
    )
    asyncio.run(plugin.on_config_update("bot", {}, "1"))
    asyncio.run(plugin.on_config_update("model", {}, "1"))
    assert not calls and not settings
    asyncio.run(plugin.on_config_update("self", {}, "2"))
    assert calls == [("new-python.exe",)]
    # 0.11.0: the global default gate is synced from config on self updates.
    assert ("default_threshold", "0.600") in settings
    assert ("characters", '["新角色"]') in settings



def test_default_config_has_required_version():
    pytest.importorskip("src.plugin_runtime")
    from maibot_sdk.config import extract_plugin_config_version
    from src.plugin_runtime.runner.plugin_loader import PluginLoader
    from src.plugin_runtime.runner.runner_main import PluginRunner

    plugin = module.create_plugin()
    PluginLoader._validate_sdk_plugin_contract("org.civetc.char-recog", plugin)
    defaults = plugin.get_default_config()
    assert extract_plugin_config_version(defaults) == "0.4.0"
    assert defaults["default_threshold"] == 0.60
    runner = object.__new__(PluginRunner)
    result = runner._normalize_plugin_config(plugin, {}, default_config=defaults, suppress_errors=False)
    assert result.normalized_config["plugin"]["config_version"] == "0.4.0"
    assert result.normalized_config["plugin"]["enabled"] is True
    assert result.normalized_config["default_threshold"] == 0.60
    plugin.set_plugin_config(result.normalized_config)
    assert plugin.config.characters == module.DEFAULT_CHARACTERS
    assert plugin.config.default_threshold == 0.60


def test_multimedia_index_and_readonly():
    plugin, seen = instance(
        dict(
            session_id="chat",
            raw_message=[
                dict(type="text", data="hi"),
                dict(type="image", binary_data_base64=base64.b64encode(b"first").decode()),
                dict(type="emoji", binary_data_base64=base64.b64encode(b"second").decode()),
            ],
        )
    )
    result = asyncio.run(plugin.recognize("message", 1, stream_id="chat"))
    assert result["judgment"] == "不确定" and seen == [b"second"]
    plugin.ctx.message.get_by_id.assert_awaited_once_with("message", stream_id="chat", include_binary_data=True)


@pytest.mark.parametrize(
    "message,index,stream,status",
    [
        (None, 0, "chat", "message_not_found"),
        (dict(session_id="other", raw_message=[]), 0, "chat", "message_not_found"),
        (dict(session_id="chat", raw_message=[]), 0, "chat", "image_not_found"),
        (dict(session_id="chat", raw_message=[dict(type="image")]), 0, "chat", "image_expired"),
        (None, 0, "", "missing_chat_context"),
        (None, -1, "chat", "invalid_image_index"),
    ],
)
def test_concrete_errors_and_stream_isolation(message, index, stream, status):
    plugin, seen = instance(message)
    assert asyncio.run(plugin.recognize("message", index, stream_id=stream))["status"] == status
    assert not seen


def test_failed_training_request_shows_manual_retry_hint(monkeypatch):
    plugin = module.create_plugin()
    plugin._plugin_config_instance = module.Config()
    calls = []

    def submit(*args):
        calls.append(args)
        return {"id": "old-job", "state": "failed", "error": "CUDA unavailable"}

    monkeypatch.setattr(
        module.__package__ + ".recog.environment.status", lambda service: {"installed": True, "cuda": False}
    )
    plugin.service = SimpleNamespace(submit=submit, store=SimpleNamespace(setting=lambda key: "other-key"))
    result = asyncio.run(plugin.submit("same-key", device="cpu"))
    assert result["success"] is False
    assert result["id"] == "old-job"
    assert "CUDA unavailable" in result["error"]
    assert "old-job" in result["error"]
    assert len(calls) == 1


def test_automatic_media_annotations_cache_and_model_switch():
    plugin = module.create_plugin()
    plugin._plugin_config_instance = module.Config(characters=["洛天依"])
    plugin._image_cache = {}
    version = ["first"]
    seen = []

    def infer(raw, timeout, character="", *, wait=False):
        seen.append(raw)
        return {
            "status": "ok",
            "results": [{
                "status": "ok",
                "character": "洛天依",
                "score": 0.8 if raw == b"positive" else 0.3,
                "version": version[0],
            }],
        }

    plugin.service = SimpleNamespace(
        store=SimpleNamespace(
            style_coverage=lambda character: [],
            active_characters=lambda: ["洛天依"], active=lambda c: version[0], thresholds=lambda: {}
        ),
        infer=infer,
        inference_enabled=True,
    )

    def media(raw, kind="image"):
        return {"type": kind, "binary_data_base64": base64.b64encode(raw).decode()}

    message = {
        "raw_message": [
            media(b"positive"),
            media(b"negative", "emoji"),
            {"type": "forward", "data": [{"content": [media(b"positive")]}]},
        ]
    }
    result = asyncio.run(plugin.annotate_received_images(message))["modified_kwargs"]["message"]["raw_message"]
    assert len(result) == 4 and result[1]["type"] == "text"
    assert len(result[3]["data"][0]["content"]) == 2
    assert seen == [b"positive", b"negative"]
    assert len(message["raw_message"]) == 3
    asyncio.run(plugin.annotate_received_images(message))
    assert len(seen) == 2
    plugin.service.inference_enabled = False
    assert asyncio.run(plugin.annotate_received_images(message)) == {"action": "continue"}
    assert len(seen) == 2
    plugin.service.inference_enabled = True
    version[0] = "second"
    asyncio.run(plugin.annotate_received_images(message))
    assert len(seen) == 4


def test_automatic_media_disabled_or_untrained():
    plugin = module.create_plugin()
    plugin._plugin_config_instance = module.Config()
    plugin.service = SimpleNamespace(
        store=SimpleNamespace(active_characters=lambda: []), inference_enabled=True
    )
    assert asyncio.run(plugin.annotate_received_images({"raw_message": []})) == {"action": "continue"}


def test_test_image_reidentify_and_expiry(tmp_path):
    from recog.store import Store
    from PIL import Image
    import io
    plugin = module.create_plugin()
    calls = []
    plugin.service = SimpleNamespace(
        store=Store(tmp_path),
        infer=lambda raw, timeout=8, character="", *, wait=True: calls.append(raw) or {"status": "ok", "version": str(len(calls)), "score": 0.8},
    )
    data = io.BytesIO()
    Image.new("RGB",(20,30),"orange").save(data,format="PNG")
    first = plugin.run_test(data.getvalue(), "a"*32)
    second = asyncio.run(plugin.test_upload(result_id=first["id"]))
    assert second["version"] == "2" and len(calls) == 2
    assert len(asyncio.run(plugin.test_result())["rows"]) == 1
    assert plugin.service.store.images(character="洛天依")["total"] == 0
    with pytest.raises(ValueError):
        plugin.read_test_image("../escape")
    for i in range(24):
        plugin.run_test(data.getvalue(),f"{i:032x}")
    assert not (tmp_path/"test-images"/(first["id"]+".image")).exists()
    with pytest.raises(ValueError,match="过期"):
        plugin.read_test_image(first["id"])


def test_remove_all_forwards_character():
    from recog.store import Store

    plugin = module.create_plugin()
    calls = []
    plugin.service = SimpleNamespace(
        store=SimpleNamespace(
            style_coverage=lambda character: [],
            validate_character=Store.validate_character,
            batch_update=lambda ids, operation, character="": calls.append((ids, operation, character))
            or {"updated": 1},
        )
    )
    assert asyncio.run(plugin.remove_all_images("洛天依")) == {"updated": 1}
    assert calls == [("", "remove_all", "洛天依")]
    # An empty character must fail closed instead of wiping every character.
    assert asyncio.run(plugin.remove_all_images("")) == {"success": False, "error": "缺少角色名"}
    assert len(calls) == 1


def test_report_metrics_expose_numeric_values():
    plugin = module.create_plugin()
    metrics = {
        "precision_numerator": 12,
        "precision_denominator": 15,
        "precision": 0.8,
        "recall": 0.75,
        "f1": 0.774,
        "accuracy": 0.9,
        "count": 20,
        "balanced_accuracy": 0.88,
        "other_recall": 0.95,
        "confusion_matrix": [[9, 1], [2, 8]],
    }
    report = {
        "selection": {"epoch": 3, "validation": metrics},
        "test": metrics,
        "historical_test": False,
        "comparable_to_previous": True,
        "total_seconds": 12.5,
        "training_seconds_including_validation": 10.0,
        "audit": {"passed": True},
        "character": "洛天依",
        "history": [],
        "test_predictions": [],
        "validation_predictions": [],
    }
    plugin.service = SimpleNamespace(
        store=SimpleNamespace(
            style_coverage=lambda character: [],
            job_or_model=lambda job_id: {"character": "洛天依", "created": 0},
            report=lambda job_id: report,
            threshold=lambda character: 0.6,
        )
    )
    result = asyncio.run(plugin.report("job"))
    test_row = next(row for row in result["metrics"] if row["split"] == "测试")
    assert test_row["precision"] == "12/15 = 80.0%"
    assert test_row["precision_value"] == 0.8
    assert test_row["recall_value"] == 0.75
    assert test_row["f1_value"] == 0.774
    assert test_row["recall"] == "75.0%", "展示字段仍是百分比字符串"
