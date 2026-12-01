"""Offline qualification of a finite author-specified enum law."""
from pathlib import Path
import hashlib
import json
import tempfile

from .laws_gate import _ID, _TOKEN, _matches, _no_duplicate_keys, _read_regular, parse_table
from .pure_run import _calculate
from .verify_core import BendVerifyError


def _book(values, allowed, claims):
    bits = sum(1 << index for index, value in enumerate(values) if value in allowed)
    decision = ('import Base\n\nlaw decision:\n  for index: Nat\n  U32\n\n'
                f'def decision(index):\n  U32.and(U32.shrn({bits}, index), 1)\n')
    laws = decision
    proof = 'import Base\nimport ./LAWS.bend as Laws\n'
    # Named exact claims cover every case; unknown uses a reserved final bit.
    for index, claim in enumerate(claims):
        name = f'domain_row_{index}'
        laws += f'\nlaw {name}:\n  {{decision({index}n) == {int(claim)} : U32}}\n'
        proof += f'\ndef Laws.{name}():\n  {{==}}\n'
    return decision, laws, proof


def qualify(service, spec_file, output):
    try:
        spec = json.loads(_read_regular(Path(spec_file)), object_pairs_hook=_no_duplicate_keys)
        if type(spec) is not dict or set(spec) != {'id', 'version', 'tool', 'field', 'rows', 'unknown', 'allow', 'alternative'}:
            raise ValueError('expected id, version, tool, field, rows, unknown, allow and alternative')
        if not _matches(_ID, spec['id']) or not _matches(_TOKEN, spec['tool']):
            raise ValueError('invalid law ID or tool')
        pack = {key: value for key, value in spec.items() if key != 'allow'}
        pack.update(schema=1, evidence='domain_row_0')
        parse_table(pack, spec['id'], spec['tool'])
        values = sorted(pack['rows'])
        allowed = spec['allow']
        if (len(values) > 31 or type(allowed) is not list or len(allowed) > len(values)
                or any(type(value) is not str or value not in values for value in allowed)
                or len(set(allowed)) != len(allowed)):
            raise ValueError('provide at most 31 enum rows and a unique allow-list of declared values')
    except (ValueError, RecursionError) as exc:
        raise BendVerifyError('invalid_law', str(exc)) from exc
    claims = [pack['rows'][value] for value in values] + [False]
    decision, laws, proof = _book(values, allowed, claims)
    with tempfile.TemporaryDirectory(prefix='hermes-bend-law-') as path:
        root = Path(path)
        (root / 'LAWS.bend').write_text(laws, encoding='ascii')
        (root / 'PROOF.bend').write_text(proof, encoding='ascii')
        receipt = service.verify(path)
        if not receipt['success'] or not receipt.get('kernel_sha256_after'):
            raise BendVerifyError('law_proof_failed', 'BendTT rejected one or more named law rows')
        # Evaluate the same decision definition for the whole domain in a single process.
        terms = [f'U32.shln(decision({i}n), {i}n)' for i in range(len(claims))]
        expression = terms[0]
        for term in terms[1:]:
            expression = f'U32.or({expression}, {term})'
        program = decision + '\nlaw main:\n  IO(Unit)\n\ndef main():\n  IO.print(U32.show(' + expression + '))\n'
        observed = _calculate(service.executable(), program)
        expected = sum(int(claim) << i for i, claim in enumerate(claims))
        if observed != expected:
            raise BendVerifyError('law_decision_mismatch', 'Bend output did not match the proved rows')
    pack['rows'] = {value: bool(observed & (1 << i)) for i, value in enumerate(values)}
    pack['evidence'] = 'named-domain-rows'
    pack['proof'] = {key: receipt[key] for key in ('input_manifest_sha256', 'proof_sha256', 'kernel_sha256_after',
                                                 'runtime_identity', 'verification_scope', 'source_semantics_attested')}
    pack['proof']['named_rows'] = [f'domain_row_{i}' for i in range(len(claims))]
    payload = (json.dumps(pack, sort_keys=True, indent=2) + '\n').encode('ascii')
    with Path(output).open('xb') as stream:
        stream.write(payload)
    return {'success': True, 'law': pack['id'], 'sha256': hashlib.sha256(payload).hexdigest(), 'proof': pack['proof']}
