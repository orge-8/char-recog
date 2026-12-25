"""0.11.0: `default_threshold` config field, its guard, and the sync into settings.

Three contracts live here:
- D5: an out-of-range / non-numeric configured value never rejects the plugin
  load; it is coerced to 0.60 with a warning (real SDK would raise otherwise);
- D8: the SDK schema still advertises min=0.05 / max=0.95 for the WebUI;
- D3: on_load / on_config_update(scope="self") persist the value into
  settings via `sync_threshold()` so the worker and Hook pick it up next image.

`tests/conftest.py` installs a stub `maibot_sdk` for the whole pytest process,
so everything that needs the real pydantic validation / schema generation runs
in a subprocess (see `test_real_sdk_*`).
"""

import asyncio
import json
import logging
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import importlib.util

ROOT = Path(__file__).parents[1]
pytest.importorskip("maibot_sdk")

spec = importlib.util.spec_from_file_location(
    "self_plugin_threshold_config",
    ROOT / "plugin.py",
    submodule_search_locations=[str(ROOT)],
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


def _real_sdk(script: str) -> dict:
    """Run `script` in a fresh interpreter that has the real SDK (no conftest stub).

    The script must end with `print(json.dumps(result))`; returns the parsed dict.
    With no SDK installed (the CI runner only installs pytest/pillow/numpy/psutil)
    the subprocess reports a skip instead of raising ModuleNotFoundError.
    """
    header = (
        "import importlib.util, json, sys, logging\n"
        "try:\n"
        "    import maibot_sdk\n"
        "except Exception as exc:\n"
        "    print(json.dumps({'__skip__': 'maibot_sdk 未安装（%s）' % exc}))\n"
        "    sys.exit(0)\n"
        f"ROOT = {str(ROOT)!r}\n"
        "spec = importlib.util.spec_from_file_location('chk_threshold', ROOT + '/plugin.py', "
        "submodule_search_locations=[ROOT])\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "sys.modules['chk_threshold'] = mod\n"
        "spec.loader.exec_module(mod)\n"
        "logging.basicConfig(level=logging.WARNING)\n"
    )
    completed = subprocess.run(
        [sys.executable, "-c", header + script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    if "__skip__" in payload:
        pytest.skip(payload["__skip__"])
    return payload


def test_default_threshold_field_declares_range_and_widget():
    result = _real_sdk(
        "from maibot_sdk.config import generate_plugin_config_schema\n"
        "schema = generate_plugin_config_schema(mod.Config)\n"
        "field = schema['sections']['general']['fields'].get('default_threshold')\n"
        "print(json.dumps({k: field.get(k) for k in ('type', 'default', 'min', 'max', 'ui_type', 'step')} "
        "if field else {}))\n"
    )
    assert result == {"type": "number", "default": 0.6, "min": 0.05, "max": 0.95, "ui_type": "slider", "step": 0.01}


@pytest.mark.parametrize("bad", ["0.99", "-0.1", "'abc'", "None", "float('nan')"])
def test_invalid_configured_value_falls_back_without_rejecting(bad):
    result = _real_sdk(
        "from maibot_sdk.config import validate_plugin_config\n"
        f"config = validate_plugin_config(mod.Config, {{'default_threshold': {bad}}})\n"
        "print(json.dumps({'value': config.default_threshold}))\n"
    )
    assert result["value"] == 0.60


def test_valid_configured_value_is_kept():
    result = _real_sdk(
        "from maibot_sdk.config import validate_plugin_config\n"
        "a = validate_plugin_config(mod.Config, {'default_threshold': 0.55}).default_threshold\n"
        "b = validate_plugin_config(mod.Config, {}).default_threshold\n"
        "print(json.dumps({'a': a, 'b': b}))\n"
    )
    assert result == {"a": 0.55, "b": 0.60}


def test_old_030_config_is_rebuilt_with_the_new_field():
    """D9: version 0.3.0 -> 0.4.0 triggers the host rebuild that adds the field."""
    result = _real_sdk(
        "from maibot_sdk.config import rebuild_plugin_config_data, merge_plugin_config_data, extract_plugin_config_version\n"
        "defaults = mod.create_plugin().get_default_config()\n"
        "old = {'plugin': {'enabled': True, 'config_version': '0.3.0'}, 'characters': ['旧角色']}\n"
        "merged, changed = merge_plugin_config_data(defaults, old)\n"
        "rebuilt = rebuild_plugin_config_data(defaults, merged)\n"
        "print(json.dumps({'default_version': extract_plugin_config_version(defaults), "
        "'changed': changed, 'rebuilt_version': rebuilt['plugin']['config_version'], "
        "'threshold': rebuilt.get('default_threshold')}))\n"
    )
    assert result["default_version"] == "0.4.0"
    assert result["changed"] is True
    assert result["rebuilt_version"] == "0.4.0"
    assert result["threshold"] == 0.6


def test_sync_threshold_persists_a_valid_value():
    plugin = module.create_plugin()
    plugin._plugin_config_instance = module.Config(default_threshold=0.75)
    stored = []
    plugin.service = SimpleNamespace(
        store=SimpleNamespace(set_default_threshold=lambda value: stored.append(value))
    )
    plugin.sync_threshold()
    assert stored == [0.75]


def test_sync_threshold_falls_back_on_a_non_numeric_value(caplog):
    plugin = module.create_plugin()
    plugin._plugin_config_instance = module.Config()
    plugin.config.default_threshold = "oops"  # bypass the field guard like a stub would
    stored = []
    plugin.service = SimpleNamespace(
        store=SimpleNamespace(set_default_threshold=lambda value: stored.append(value))
    )
    with caplog.at_level(logging.WARNING, logger="char-recog"):
        plugin.sync_threshold()
    assert stored == [0.60]
    assert any("default_threshold" in record.message for record in caplog.records)


def test_config_update_scope_self_resyncs_the_default_gate():
    plugin = module.create_plugin()
    plugin._plugin_config_instance = module.Config(default_threshold=0.8)
    stored = []
    plugin.service = SimpleNamespace(
        update_config=lambda *args: None,
        store=SimpleNamespace(set_setting=lambda key, value: stored.append((key, value))),
    )
    asyncio.run(plugin.on_config_update("bot", {}, "1"))
    assert stored == []
    asyncio.run(plugin.on_config_update("self", {}, "2"))
    assert ("default_threshold", "0.800") in stored