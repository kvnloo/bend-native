#!/usr/bin/env python3
"""Time Hermes's actual pre-tool-call dispatch after plugin discovery."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hermes-root', type=Path, required=True)
    parser.add_argument('--pack', type=Path, required=True)
    parser.add_argument('--samples', type=int, default=2000)
    args = parser.parse_args()
    if not 1 <= args.samples <= 100000:
        parser.error('--samples must be 1..100000')
    sys.path.insert(0, str(args.hermes_root.resolve()))
    from hermes_cli import plugins
    source = Path(__file__).resolve().parents[1]
    pack = args.pack.resolve()
    digest = hashlib.sha256(pack.read_bytes()).hexdigest()
    cases = [('off', 'calculate', False), ('enforce', 'calculate', False), ('enforce', 'preview', True),
             ('enforce', 'unknown', True), ('shadow', 'preview', False)]
    print(platform.platform())
    print('| mode | class | p50 ms | p95 ms | p99 ms | max ms |')
    print('| --- | --- | ---: | ---: | ---: | ---: |')
    for index, (mode, value, blocked) in enumerate(cases):
        with tempfile.TemporaryDirectory(prefix='bend-bench-') as scratch:
            home = Path(scratch)
            shutil.copytree(source, home / 'plugins/bend', ignore=shutil.ignore_patterns('.git', '__pycache__'))
            (home / 'bundled').mkdir()
            os.environ.update(HERMES_HOME=scratch, HERMES_BUNDLED_PLUGINS=str(home / 'bundled'))
            cfg = {'plugins': {'enabled': ['bend'], 'entries': {'bend': {'settings': {'laws': [
                {'id': 'BEND-DEMO-001', 'mode': mode, 'tool': 'bend_run', 'pack': str(pack), 'sha256': digest}
            ]}}}}}
            (home / 'config.yaml').write_text(json.dumps(cfg))  # JSON is valid YAML; private fixture only.
            manager = plugins.PluginManager()
            manager.discover_and_load()
            assert manager._plugins['bend'].error is None
            original = plugins.get_plugin_manager
            plugins.get_plugin_manager = lambda: manager
            try:
                call = plugins.get_pre_tool_call_block_message
                for _ in range(100):
                    assert bool(call('bend_run', {'mode': value})) is blocked
                times = []
                for _ in range(args.samples):
                    before = time.perf_counter_ns()
                    call('bend_run', {'mode': value})
                    times.append((time.perf_counter_ns() - before) / 1e6)
            finally:
                plugins.get_plugin_manager = original
                manager.unload('bend')
            times.sort()
            report = [times[(len(times) - 1) * p // 100] for p in (50, 95, 99, 100)]
            print(f'| {mode} | {value} | ' + ' | '.join(f'{score:.3f}' for score in report) + ' |')


if __name__ == '__main__':
    main()
