"""Load pinned finite law tables once, then project structured tool args in memory."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import stat
from types import MappingProxyType
from typing import Mapping

from hermes_constants import get_hermes_home

log = logging.getLogger(__name__)
_MAX_PACK_BYTES = 32 * 1024
_ID = re.compile(r'[A-Z][A-Z0-9-]{0,47}')
_TOKEN = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.:-]{0,63}')
_DIGEST = re.compile(r'[a-f0-9]{64}')
_MODES = {'off', 'shadow', 'enforce'}


def _matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def _no_duplicate_keys(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError('duplicate JSON key')
    return value


def _read_regular(path: Path) -> bytes:
    # Do not let a FIFO/device substitute for a startup configuration file.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('not a regular file')
        payload = stream.read(_MAX_PACK_BYTES + 1)
    if len(payload) > _MAX_PACK_BYTES:
        raise ValueError('law pack is too large')
    return payload


@dataclass(frozen=True)
class Table:
    field: str
    rows: Mapping[str, bool]
    unknown: bool
    version: int
    evidence: str
    alternative: str

    def allows(self, args):
        value = args.get(self.field) if type(args) is dict else None
        if type(value) is str and len(value) <= 64:
            return self.rows.get(value, self.unknown)
        return self.unknown


def parse_table(data, law_id, tool):
    if (type(data) is not dict or type(data.get('schema')) is not int or data['schema'] != 1
            or data.get('id') != law_id or data.get('tool') != tool):
        raise ValueError('unsupported schema or scope mismatch')
    version, field, rows = (data.get(name) for name in ('version', 'field', 'rows'))
    if (type(version) is not int or not 1 <= version <= 1000000 or not _matches(_TOKEN, field)
            or type(rows) is not dict or not 1 <= len(rows) <= 31
            or any(not _matches(_TOKEN, name) or type(allow) is not bool for name, allow in rows.items())
            or data.get('unknown') is not False):
        raise ValueError('invalid finite decision table')
    evidence, alternative = data.get('evidence'), data.get('alternative', '')
    if (not _matches(_TOKEN, evidence) or type(alternative) is not str or len(alternative) > 160
            or any(not ' ' <= ch <= '~' for ch in alternative)):
        raise ValueError('invalid static denial text')
    return Table(field, MappingProxyType(rows.copy()), False, version, evidence, alternative)


def _load(entry, home):
    expected, raw_path = entry.get('sha256'), entry.get('pack')
    if not _matches(_DIGEST, expected) or not isinstance(raw_path, str) or not raw_path or len(raw_path) > 1024:
        raise ValueError('missing pack or pin')
    path = home / raw_path
    raw = _read_regular(path)
    if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected):
        raise ValueError('pin mismatch')
    data = json.loads(raw, object_pairs_hook=_no_duplicate_keys)
    table = parse_table(data, entry['id'], entry['tool'])
    proof = data.get('proof')
    if (type(proof) is not dict or proof.get('verification_scope') != 'bend-emitted-book'
            or proof.get('source_semantics_attested') is not False
            or proof.get('named_rows') != [f'domain_row_{i}' for i in range(len(table.rows) + 1)]
            or any(not _matches(_DIGEST, proof.get(key)) for key in (
                'input_manifest_sha256', 'proof_sha256', 'kernel_sha256_after'))):
        raise ValueError('missing or malformed qualification metadata')
    return table


@dataclass(frozen=True)
class Law:
    law_id: str
    mode: str
    table: Table | None
    denial: str


class LawsGate:
    def __init__(self, ctx):
        self._home = get_hermes_home()
        entries = ctx.get_config('laws', [])
        index = {}
        if not isinstance(entries, list):
            log.error('Bend laws must be a list; no enforce scope could be recovered')
            entries = []
        seen = set()
        for entry in entries:
            if type(entry) is not dict or entry.get('mode') == 'off':
                continue
            law_id, tool, mode = (entry.get(key) for key in ('id', 'tool', 'mode'))
            if not _matches(_TOKEN, tool) or type(mode) is not str or mode not in _MODES:
                log.error('Bend law configuration has no valid tool or mode')
                continue
            rules = index.setdefault(tool, [])
            if not _matches(_ID, law_id) or law_id in seen or len(rules) >= 16:
                if mode == 'enforce' and not any(rule.law_id == 'INVALID-CONFIG' for rule in rules):
                    rules.append(Law('INVALID-CONFIG', mode, None,
                                     'Bend laws: blocked because this tool has invalid enforce configuration.'))
                log.error('Bend law has an invalid or duplicate ID, or exceeds the per-tool limit')
                continue
            seen.add(law_id)
            try:
                table = _load(entry, self._home)
            except (OSError, ValueError, RecursionError):
                log.warning('Bend law %s: pinned pack unavailable', law_id)
                rules.append(Law(law_id, mode, None,
                                 f'{law_id}: blocked because the pinned law pack is unavailable. Contact the operator.'))
            else:
                denial = (f'{law_id} v{table.version}: blocked by the pinned law ({table.evidence}). '
                          f'{table.alternative}').rstrip()
                rules.append(Law(law_id, mode, table, denial))
        self._index = MappingProxyType({tool: tuple(rules) for tool, rules in index.items()})

    def evaluate(self, tool_name, args):
        rules = self._index.get(tool_name, ()) if type(tool_name) is str else ()
        if not rules or get_hermes_home() != self._home:
            return None, ()
        denial = None
        events = []
        for rule in rules:
            if rule.table is not None and rule.table.allows(args):
                continue
            events.append({'id': rule.law_id, 'mode': rule.mode,
                           'result': 'pack_unavailable' if rule.table is None else 'would_deny'
                           if rule.mode == 'shadow' else 'deny'})
            if rule.mode == 'enforce' and denial is None:
                denial = {'action': 'block', 'message': rule.denial}
        return denial, events
