"""The only model-facing execution language: a bounded U32 arithmetic tree."""
from pathlib import Path
import re
import subprocess
import tempfile

from tools.registry import tool_error, tool_result

from .verify_core import BendVerifyError, run_process

_OPS = {'add': 'U32.add', 'sub': 'U32.sub', 'mul': 'U32.mul'}
_RUN_SCHEMA = {
    'name': 'bend_run',
    'description': 'Evaluate a pure Bend 2 U32 expression. A leaf is an integer between 0 and 4294967295; '
                   'an operation is {"op":"add"|"sub"|"mul", "left": EXPR, "right": EXPR}. '
                   'Arithmetic wraps modulo 2^32. No source, imports or files. Mode calculate runs it; '
                   'mode preview shows the generated program without running it.',
    'parameters': {'type': 'object', 'properties': {
        'expression': {'description': 'Bounded U32 integer or arithmetic tree.'},
        'mode': {'type': 'string', 'enum': ['calculate', 'preview']},
    }, 'required': ['expression'], 'additionalProperties': False},
}


def _lower(expression):
    remaining = 127

    def visit(node, depth=0):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 12:
            raise BendVerifyError('invalid_expression', 'Expression exceeds 127 nodes or depth 12')
        if type(node) is int and 0 <= node <= 0xFFFFFFFF:
            return str(node)
        if type(node) is dict and len(node) == 3 and node.keys() == {'op', 'left', 'right'}:
            op = node['op']
            if type(op) is str and op in _OPS:
                return f"{_OPS[op]}({visit(node['left'], depth + 1)}, {visit(node['right'], depth + 1)})"
        raise BendVerifyError('invalid_expression', 'Use only U32 literals and add/sub/mul expression nodes')

    return visit(expression)


def _calculate(executable, body):
    with tempfile.TemporaryDirectory(prefix='hermes-bend-run-') as directory:
        root = Path(directory)
        (root / 'Main.bend').write_text(body, encoding='ascii')
        # No user home, credentials, configurable flags, or dependency cache.
        env = {'HOME': directory, 'PATH': '/usr/bin:/bin', 'LANG': 'C',
               'BEND_NO_TELEMETRY': '1', 'BEND_HUB': 'http://127.0.0.1:0'}
        result = run_process([executable, './Main.bend'], cwd=directory, env=env, timeout=5)
        output = result.stdout.strip()
        if result.returncode or not re.fullmatch(r'[0-9]{1,10}', output) or int(output) > 0xFFFFFFFF:
            raise BendVerifyError('bend_run_failed', 'Bend did not return a U32 result; check the installed toolchain')
        return int(output)


def handler(service):
    def run(args, **kwargs):
        try:
            mode = args.get('mode', 'calculate')
            if mode not in ('calculate', 'preview') or args.keys() - {'mode', 'expression'}:
                raise BendVerifyError('invalid_input', 'Only expression and mode are supported')
            expr = _lower(args.get('expression'))
            # Only the plugin-owned entry point prints; the supplied tree cannot do I/O.
            source = 'import Base\n\nlaw main:\n  IO(Unit)\n\ndef main():\n  IO.print(U32.show(' + expr + '))\n'
            if mode == 'preview':
                return tool_result({'success': True, 'source': source})
            return tool_result({'success': True, 'value': _calculate(service.executable(), source)})
        except BendVerifyError as exc:
            return tool_error(str(exc), code=exc.code, success=False)
        except subprocess.TimeoutExpired:
            return tool_error('Bend exceeded the 5 second runtime budget', code='bend_timeout', success=False)
        except OSError:
            return tool_error('Unable to run the configured Bend executable', code='bend_run_failed', success=False)
    return run
