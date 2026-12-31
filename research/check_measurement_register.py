"""Validate research coverage and evidence references, not scientific truth."""
import argparse
import copy
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / 'research/measurement-register.json'
CLAIMS = {'observation', 'paired_contrast', 'curve_estimate', 'generalization'}


def fail(message):
    raise ValueError(message)


def reference(value):
    if not isinstance(value, str):
        fail('Reference must be a repository-relative path')
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        fail(f'Missing or outside-repository reference: {value}')
    return value


def strings(values, label):
    if not isinstance(values, list) or not values or any(not isinstance(v, str) or not v.strip() for v in values):
        fail(f'{label} must be a nonempty list of statements')


def quantitative(levels, minimum=3):
    return (isinstance(levels, list) and len(levels) >= minimum
            and all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in levels)
            and len(set(levels)) >= minimum)


def validate(register):
    if register.get('schema') != 1:
        fail('Expected schema 1')
    reference(register['standard'])
    defaults = register.get('shared_next_design', {})
    strings(defaults.get('freeze_before_execution'), 'Frozen design fields')
    if not defaults.get('budget_rule') or not defaults.get('reporting'):
        fail('Shared stopping/resource and reporting rules are required')
    studies = register.get('studies')
    if not isinstance(studies, list) or not studies:
        fail('Study register is empty')
    identifiers, docs, evidence = set(), set(), set()
    for study in studies:
        identity = study.get('id')
        if not isinstance(identity, str) or not identity or identity in identifiers:
            fail('Missing or duplicate study id')
        identifiers.add(identity)
        for field, collection in (('documents', docs), ('evidence', evidence)):
            strings(study.get(field), f'{identity} {field}')
            collection.update(reference(path) for path in study[field])
        for field in ('scope', 'observation'):
            if not isinstance(study.get(field), str) or not study[field].strip():
                fail(f'{identity}: {field} is required')
        strings(study.get('not_established'), f'{identity} limits')
        claim = study.get('claim_level')
        if claim not in CLAIMS:
            fail(f'{identity}: unknown claim level')
        if claim == 'paired_contrast' and not study.get('pairing'):
            fail(f'{identity}: describe what is paired')
        if claim == 'curve_estimate':
            levels = study.get('observed_quantitative_levels', [])
            if not quantitative(levels) or not study.get('uncertainty_summary'):
                fail(f'{identity}: two points do not identify a curve; record broader coverage and uncertainty')
        if claim == 'generalization':
            strings(study.get('held_out_evidence'), 'Held-out references')
            for path in study['held_out_evidence']:
                reference(path)
            if not study.get('selection_freeze'):
                fail(f'{identity}: describe selection freeze before generalization')
        design = study.get('next_measurement', {})
        if design.get('execution_status') != 'proposal_not_launched':
            fail(f'{identity}: this register contains proposals, not live campaign state')
        strings(design.get('controls'), f'{identity} controls')
        if not design.get('decision_rule'):
            fail(f'{identity}: next measurement needs a decision/stopping rule')
        axes = design.get('axes')
        if not isinstance(axes, list) or not axes:
            fail(f'{identity}: specify the next contrast or sweep')
        for axis in axes:
            levels = axis.get('levels')
            if not axis.get('name') or not isinstance(levels, list):
                fail(f'{identity}: invalid axis')
            if axis.get('kind') == 'quantitative':
                purpose = axis.get('purpose', 'response_shape')
                if purpose not in ('response_shape', 'point_contrast'):
                    fail(f'{identity}: unknown quantitative question')
                minimum = 3 if purpose == 'response_shape' else 2
                if not quantitative(levels, minimum):
                    fail(f'{identity}: {purpose} needs at least {minimum} distinct finite nonnegative levels')
            elif axis.get('kind') == 'categorical':
                if len(set(levels)) < 2 or any(not isinstance(v, str) or not v for v in levels):
                    fail(f'{identity}: categorical contrast needs at least two named levels')
            else:
                fail(f'{identity}: unknown axis kind')
    required = {'research/measurement-policy.md', 'research/evaluation-protocol.md'}
    for directory in ('studies', 'plans', 'campaigns', 'archive'):
        required.update(path.relative_to(ROOT).as_posix()
                        for path in (ROOT / 'research' / directory).rglob('*.md')
                        if path.name != 'README.md')
    uncovered = required - docs - {'research/README.md'}
    if uncovered:
        fail('Research notes missing from register: ' + ', '.join(sorted(uncovered)))
    return {'studies': len(studies), 'documents': len(docs), 'evidence_files': len(evidence),
            'meaning': 'Coverage and structure verified; scientific conclusions still require review.'}


def checks(register):
    result = validate(register)
    def rejects(changed):
        try:
            validate(changed)
        except ValueError:
            return
        raise AssertionError('Invalid measurement register accepted')
    changed = copy.deepcopy(register)
    changed['studies'][0]['claim_level'] = 'curve_estimate'
    changed['studies'][0]['observed_quantitative_levels'] = [4096, 8192]
    changed['studies'][0]['uncertainty_summary'] = 'Two observed cells'
    rejects(changed)
    changed = copy.deepcopy(register)
    changed['studies'][0]['claim_level'] = 'curve_estimate'
    changed['studies'][0]['observed_quantitative_levels'] = ['small', 'medium', 'large']
    changed['studies'][0]['uncertainty_summary'] = 'Invalid numeric axis'
    rejects(changed)
    changed = copy.deepcopy(register)
    changed['studies'][0]['evidence'] = ['research/results/missing-evidence.json']
    rejects(changed)
    changed = copy.deepcopy(register)
    changed['studies'][0]['next_measurement']['axes'][0]['levels'] = [4096, 8192]
    rejects(changed)
    # A two-level categorical question remains valid; do not demand a curve.
    changed = copy.deepcopy(register)
    changed['studies'][0]['next_measurement']['axes'] = [
        {'name': 'parser', 'kind': 'categorical', 'levels': ['strict', 'permissive']}]
    assert validate(changed)['studies'] == result['studies']
    # Two numerical settings also support a bounded contrast, without a curve claim.
    changed = copy.deepcopy(register)
    changed['studies'][0]['next_measurement']['axes'] = [
        {'name': 'token_cap', 'kind': 'quantitative', 'purpose': 'point_contrast', 'levels': [4096, 8192]}]
    assert validate(changed)['studies'] == result['studies']
    return result | {'control_cases': 6}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-controls', action='store_true')
    args = parser.parse_args()
    register = json.loads(REGISTER.read_bytes())
    print(json.dumps(checks(register) if args.check_controls else validate(register), indent=2))
