"""Exercise the loaded plugin through Hermes's pre-dispatch policy seam."""
import hashlib
import json
import shutil
from pathlib import Path

import hermes_yaml as yaml
from hermes_cli import plugins
from tools.registry import registry

ROOT = Path(__file__).resolve().parents[1]


def test_enforce_stops_only_the_disallowed_tool_call(tmp_path, monkeypatch):
    home = tmp_path / 'profile'
    shutil.copytree(ROOT, home / 'plugins' / 'bend', ignore=shutil.ignore_patterns('.git', '__pycache__'))
    bundled = tmp_path / 'empty'
    bundled.mkdir()
    monkeypatch.setenv('HERMES_HOME', str(home))
    monkeypatch.setenv('HERMES_BUNDLED_PLUGINS', str(bundled))
    pack = tmp_path / 'demo.json'
    pack.write_text(json.dumps({
        'schema': 1, 'id': 'DEMO-1', 'version': 1, 'tool': 'bend_run', 'field': 'mode',
        'rows': {'calculate': True, 'preview': False}, 'unknown': False,
        'evidence': 'demo-mode-allow-set', 'alternative': 'Use mode=calculate.',
        'proof': {'verification_scope': 'bend-emitted-book', 'source_semantics_attested': False,
                  'named_rows': ['domain_row_0', 'domain_row_1', 'domain_row_2'],
                  'input_manifest_sha256': 'a' * 64, 'proof_sha256': 'b' * 64,
                  'kernel_sha256_after': 'c' * 64},
    }))
    config = {'plugins': {'enabled': ['bend'], 'entries': {'bend': {'settings': {
        'laws': [{'id': 'DEMO-1', 'tool': 'bend_run', 'mode': 'enforce', 'pack': str(pack),
                  'sha256': hashlib.sha256(pack.read_bytes()).hexdigest()}]
    }}}}}
    (home / 'config.yaml').write_text(yaml.safe_dump(config))
    manager = plugins.PluginManager()
    manager.discover_and_load()
    assert manager._plugins['bend'].error is None
    monkeypatch.setattr(plugins, 'get_plugin_manager', lambda: manager)
    try:
        blocked, modified = plugins._dispatch_pre_tool_call_hooks('bend_run', {'mode': 'preview'})
        assert blocked and 'DEMO-1' in blocked and 'Use mode=calculate.' in blocked
        assert modified is None
        assert plugins._dispatch_pre_tool_call_hooks('bend_run', {'mode': 'calculate'}) == (None, None)
        for malformed in ({}, {'mode': []}, {'mode': 'unknown'}):
            denial, _ = plugins._dispatch_pre_tool_call_hooks('bend_run', malformed)
            assert denial == blocked
        pack.write_text('{}')  # Frozen until reload; no mutable policy read on the hot path.
        assert plugins._dispatch_pre_tool_call_hooks('bend_run', {'mode': 'calculate'}) == (None, None)
        assert plugins._dispatch_pre_tool_call_hooks('bend_verify', {'mode': 'preview'}) == (None, None)
    finally:
        manager.unload('bend')


def test_run_rejects_source_before_looking_for_bend(tmp_path, monkeypatch):
    home = tmp_path / 'profile'
    shutil.copytree(ROOT, home / 'plugins' / 'bend', ignore=shutil.ignore_patterns('.git', '__pycache__'))
    bundled = tmp_path / 'empty'
    bundled.mkdir()
    monkeypatch.setenv('HERMES_HOME', str(home))
    monkeypatch.setenv('HERMES_BUNDLED_PLUGINS', str(bundled))
    (home / 'config.yaml').write_text(yaml.safe_dump({'plugins': {
        'enabled': ['bend'], 'entries': {'bend': {'settings': {'executable': '/nonexistent/bend'}}},
    }}))
    manager = plugins.PluginManager()
    manager.discover_and_load()
    assert manager._plugins['bend'].error is None
    try:
        for expr in (True, 'import Base', {'op': 'shell', 'left': 1, 'right': 2}, 2**32):
            result = json.loads(registry.dispatch('bend_run', {'mode': 'calculate', 'expression': expr}))
            assert result['code'] == 'invalid_expression'
        result = json.loads(registry.dispatch('bend_run', {'expression': {'op': 'add', 'left': 2, 'right': 3}}))
        assert result['code'] == 'bend_not_found'
    finally:
        manager.unload('bend')
