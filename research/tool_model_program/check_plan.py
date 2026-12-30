"""Check a research design and its analysis prerequisite; never launch work."""

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import tempfile


ROOT = Path(__file__).resolve().parents[2]
PLAN = Path(__file__).with_name('plan.json')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reference(name):
    require(isinstance(name, str), 'Repository reference must be a string')
    path = (ROOT / name).resolve()
    require(path.is_relative_to(ROOT) and path.is_file(), 'Missing repository reference: ' + name)
    return path


def validate(plan):
    require(plan.get('schema') == 1, 'Unknown program schema')
    require(plan.get('status') == 'blocked_on_current_campaign_analysis', 'Design must retain its analysis barrier')
    require(plan.get('is_launcher') is False and plan.get('automatic_start') is False, 'This file is a design, not a launcher')
    document = reference(plan['document']).read_text(encoding='utf-8')
    reference(plan['supersedes_run_allocations'])
    deployment = plan['deployment']
    require(deployment['maximum_resident_parameters'] == 8_000_000_000, 'Resolve changes to the provisional strict deployment limit explicitly')
    require(deployment['resident_checkpoints'] == 1, 'Core hardware assumption is one resident checkpoint')
    require(deployment['larger_reference_is_deployable'] is False, 'Larger reference is outside the deployment track')
    require(plan['tool_profiles'] == ['A', 'B', 'C', 'D'], 'Expected four declared tool profiles')
    inventory = plan['tool_inventory']
    require(len({row['family'] for row in inventory}) == 6, 'Expected six distinct tool families')
    for row in inventory:
        require(row['components'], 'Tool family needs implementation references')
        for name in row['components']:
            reference(name)
    rows, trained = plan['adaptation_rows'], plan['trained_rows']
    require(len(rows) == len(set(rows)) == 9, 'Expected nine distinct adaptation rows')
    require(len(trained) == len(set(trained)) == 7 and set(trained) < set(rows), 'Expected seven trained rows')
    expected_trained = {'generic_coding_sft', 'syntax_only_sft', 'mixed_sft'} | {'sft_' + name for name in plan['tool_profiles']}
    require(set(trained) == expected_trained and set(rows) == expected_trained | {'frozen', 'prompt_demonstrations'}, 'Adaptation controls missing')
    doses = plan['training']['assistant_token_doses']
    require(doses == sorted(set(doses)) and len(doses) >= 5 and doses[0] == 0
            and all(type(value) is int and value >= 0 for value in doses), 'Dose curve requires zero and at least four distinct positive levels')
    seeds = plan['training']['training_seeds']
    require(len(seeds) == len(set(seeds)) >= 3, 'Replicated training needs three distinct seeds')
    require(plan['training']['pilot_training_seed'] in seeds, 'Pilot seed must be declared')
    require(plan['training']['pilot_assistant_tokens'] in doses[1:], 'Pilot dose must be on the declared grid')
    require(plan['inference']['selection_feedback'] == 'public_only', 'Candidate selection cannot use the independent judge')
    require(plan['inference']['final_acceptance_feedback'] == 'independent_not_model_visible', 'Independent acceptance must remain hidden')
    require(len(set(plan['primary_contrast'][key] for key in ('selection_panel', 'dose_panel', 'final_panel'))) == 3,
            'Selection, dose and final panels must be distinct')
    operations = plan['operations']
    for name in ('exclusive_gpu_lease', 'owned_pause_only', 'independent_recovery_required', 'restore_simulation_between_gated_stages'):
        require(operations[name] is True, 'Missing operational control: ' + name)
    require(operations['email_configuration_in_repository'] is False, 'Private notification configuration stays outside Git')

    experiments = plan['experiments']
    index = {row['id']: row for row in experiments}
    require(len(index) == len(experiments) and 'G0' in index, 'Duplicate/missing experiment identifiers')
    totals = {'evaluations': 0, 'training_jobs': 0}
    for row in experiments:
        require(row['status'] == 'planned_not_launched', 'Manifest does not record actual execution')
        require(row['requires_analysis'] is (row['id'] != 'G0'), 'Every live stage requires analysis')
        require(type(row['optional']) is bool, 'Stage optional flag must be explicit')
        require(all(name in index for name in row['depends_on']), 'Unknown experiment dependency')
        require(row['additional_gate'], 'Stage needs a freeze or readiness gate')
        require(row['panel'] is None or row['panel'] in plan['panels'], 'Unknown task panel')
        for kind, workload in row['workloads'].items():
            factors = workload['factors']
            require(kind in totals and factors and all(type(v) is int and v > 0 for v in factors.values()), 'Invalid workload factors')
            require(math.prod(factors.values()) == workload['ceiling'], 'Workload ceiling mismatch: ' + row['id'])
            if 'tasks' in factors:
                require(factors['tasks'] == plan['panels'][row['panel']]['tasks'], 'Workload/panel task count mismatch')
            if not row['optional']:
                totals[kind] += workload['ceiling']
    visiting, visited = set(), set()

    def walk(identity):
        require(identity not in visiting, 'Dependency cycle')
        if identity in visited:
            return
        visiting.add(identity)
        for dependency in index[identity]['depends_on']:
            walk(dependency)
        visiting.remove(identity)
        visited.add(identity)

    def ancestors(identity):
        direct = index[identity]['depends_on']
        return set(direct).union(*(ancestors(name) for name in direct))

    for identity in index:
        walk(identity)
    for identity in index:
        require(identity == 'G0' or 'G0' in ancestors(identity), 'Analysis barrier bypass: ' + identity)
    for name, value in totals.items():
        require(value == plan['core_ceilings'][name], 'Core resource accounting mismatch: ' + name)
    require(f"**{totals['training_jobs']} training jobs and {totals['evaluations']:,} evaluation" in ' '.join(document.split()),
            'Document/program workload ceilings differ')
    require(index['E3']['workloads']['evaluations']['factors']['adaptation_rows'] == len(rows), 'Pilot rows differ from adaptation matrix')
    require(index['E3']['workloads']['training_jobs']['factors']['trained_rows'] == len(trained), 'Pilot training row count mismatch')
    require(index['E4']['workloads']['training_jobs']['factors']['nonzero_doses'] == len(doses) - 1, 'Dose job count mismatch')
    require(index['E4']['workloads']['training_jobs']['factors']['training_seeds'] == len(seeds), 'Dose seed count mismatch')
    require(index['E4']['workloads']['evaluations']['factors']['trained_and_frozen_checkpoint_instances']
            == index['E4']['workloads']['training_jobs']['ceiling'] + 1, 'Fresh dose panel needs its own frozen control')
    final = plan['panels']['final']
    require(final['power'] >= 0.8 and final['noninferiority_margin'] == 0.05
            and final['one_sided_confidence'] == 0.95, 'Final comparison must retain the project evaluation contract')
    return {'stages': len(experiments), 'core_ceilings_before_reuse': totals,
            'analysis_gate': 'not_checked', 'gpu_launch_ready': False,
            'meaning': 'Design structure checked; tasks, science, costs and executable stages still need qualification.'}


def check_analysis_gate(plan, state, receipt_path):
    """Read-only structural check. A complete report is not scientific certification."""
    state, receipt_path = Path(state), Path(receipt_path)
    campaign = read(state / 'plan.json')
    summary = read(state / 'summary.json')
    status = read(state / 'host-status.json')
    require(campaign['campaign_id'] == plan['source_campaign']['id'], 'Wrong prerequisite campaign')
    require(campaign['source_base'] == plan['source_campaign']['frozen_commit'], 'Prerequisite source freeze changed')
    queued = len(campaign['entries'])
    require(summary['queued'] == queued and summary['completed'] + summary['errors'] == queued
            and summary['pending'] == 0 and not summary['pending_ids'] and not summary['incomplete_runs'], 'Current campaign is not closed')
    require(len(summary['completed_runs']) == summary['completed'] and len(summary['failed_runs']) == summary['errors'], 'Campaign accounting is incomplete')
    require(status.get('phase') in {'complete', 'restored'} and status.get('simulation_resumed') is True
            and status.get('server_override_active') is False and not status.get('active_worker')
            and not status.get('recovery_errors'), 'Verified resource restoration is missing')
    publication = read(state / 'published.json')
    require(re.fullmatch(r'[0-9a-f]{40}', publication.get('commit', '')) is not None, 'Publication commit is missing')
    receipt = read(receipt_path)
    require(receipt.get('schema') == 1 and receipt.get('status') == 'analysis_complete', 'Analysis receipt is not complete')
    require(receipt['campaign_id'] == campaign['campaign_id'], 'Analysis belongs to a different campaign')
    for name, filename in [('campaign_plan_sha256', 'plan.json'), ('summary_sha256', 'summary.json')]:
        require(receipt[name] == digest(state / filename), 'Stale analysis input: ' + filename)
    require(receipt['publication_commit'] == publication['commit'], 'Analysis/publication identities differ')
    require(re.fullmatch(r'[0-9a-f]{40}', receipt.get('analysis_code_revision', '')) is not None, 'Analysis code revision is missing')
    report_path = (receipt_path.parent / receipt['analysis_report']['path']).resolve()
    require(receipt['analysis_report']['sha256'] == digest(report_path), 'Analysis report hash differs')
    report = report_path.read_text(encoding='utf-8')
    for section in plan['gates']['required_analysis_sections']:
        require(re.search(r'^#{1,6}\s+' + re.escape(section) + r'\s*$', report, flags=re.MULTILINE) is not None,
                'Analysis report section missing: ' + section)
    for name in plan['gates']['required_decisions']:
        require(bool(receipt.get('decisions', {}).get(name)), 'Analysis decision missing: ' + name)
    if summary['errors']:
        require(bool(receipt.get('execution_errors_disposition')), 'Execution errors need an explicit disposition')
    return {'analysis_gate': 'passed', 'gpu_launch_ready': False,
            'meaning': 'Analysis artifacts and prerequisite closure checked; remaining stage gates and runner are still required.'}


def controls(plan):
    """Authored negative controls: no actual campaign, GPU or simulation is touched."""
    checked = 0

    def rejects(function, *args):
        nonlocal checked
        try:
            function(*args)
        except (ValueError, FileNotFoundError, KeyError):
            checked += 1
        else:
            raise AssertionError('Invalid design/gate accepted')

    for mutate in [
        lambda p: p.update(automatic_start=True),
        lambda p: p['experiments'][1].update(depends_on=[]),
        lambda p: p['experiments'][0].update(depends_on=['E3']),
        lambda p: p['training'].update(assistant_token_doses=[0, 2_000_000]),
        lambda p: p['training'].update(training_seeds=[11]),
        lambda p: p['inference'].update(selection_feedback='independent_judge'),
        lambda p: p['experiments'][3]['workloads']['evaluations'].update(ceiling=1),
        lambda p: p['operations'].update(independent_recovery_required=False),
        lambda p: p['primary_contrast'].update(dose_panel='pilot'),
    ]:
        changed = copy.deepcopy(plan)
        mutate(changed)
        rejects(validate, changed)
    with tempfile.TemporaryDirectory(prefix='microforge-analysis-gate-') as temporary:
        state = Path(temporary)

        def save(name, value):
            (state / name).write_text(json.dumps(value), encoding='utf-8')

        campaign = {'campaign_id': plan['source_campaign']['id'], 'source_base': plan['source_campaign']['frozen_commit'], 'entries': ['authored']}
        summary = {'queued': 1, 'completed': 1, 'errors': 0, 'pending': 0, 'pending_ids': [], 'incomplete_runs': [], 'completed_runs': ['authored'], 'failed_runs': []}
        status = {'phase': 'complete', 'simulation_resumed': True, 'server_override_active': False, 'active_worker': None}
        save('plan.json', campaign)
        save('summary.json', summary)
        save('host-status.json', status)
        save('published.json', {'commit': 'a' * 40})
        (state / 'analysis.md').write_text('\n'.join('## ' + name + '\nAuthored control only.\n' for name in plan['gates']['required_analysis_sections']), encoding='utf-8')
        receipt = {'schema': 1, 'status': 'analysis_complete', 'campaign_id': campaign['campaign_id'],
                   'campaign_plan_sha256': digest(state / 'plan.json'), 'summary_sha256': digest(state / 'summary.json'),
                   'publication_commit': 'a' * 40, 'analysis_code_revision': 'b' * 40,
                   'analysis_report': {'path': 'analysis.md', 'sha256': digest(state / 'analysis.md')},
                   'decisions': {name: ['authored control'] for name in plan['gates']['required_decisions']}}
        save('receipt.json', receipt)
        assert check_analysis_gate(plan, state, state / 'receipt.json')['analysis_gate'] == 'passed'
        save('host-status.json', status | {'simulation_resumed': False})
        rejects(check_analysis_gate, plan, state, state / 'receipt.json')
        save('host-status.json', status)
        save('summary.json', summary | {'pending': 1})
        rejects(check_analysis_gate, plan, state, state / 'receipt.json')
        save('summary.json', summary)
        for changed in [receipt | {'summary_sha256': '0' * 64},
                        receipt | {'publication_commit': '0' * 40},
                        receipt | {'decisions': {}},
                        receipt | {'status': 'not_analyzed'}]:
            save('receipt.json', changed)
            rejects(check_analysis_gate, plan, state, state / 'receipt.json')
        save('receipt.json', receipt)
        (state / 'analysis.md').write_text('# Only a completion summary\n', encoding='utf-8')
        save('receipt.json', receipt | {'analysis_report': {'path': 'analysis.md', 'sha256': digest(state / 'analysis.md')}})
        rejects(check_analysis_gate, plan, state, state / 'receipt.json')
    return {'authored_negative_controls': checked, 'authored_positive_gate': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-controls', action='store_true')
    parser.add_argument('--campaign-state', type=Path)
    parser.add_argument('--analysis-receipt', type=Path)
    args = parser.parse_args()
    if bool(args.campaign_state) != bool(args.analysis_receipt):
        parser.error('--campaign-state and --analysis-receipt must be supplied together')
    try:
        plan = read(PLAN)
        result = validate(plan)
        if args.check_controls:
            result.update(controls(plan))
        if args.campaign_state:
            result.update(check_analysis_gate(plan, args.campaign_state, args.analysis_receipt))
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({'analysis_gate': 'blocked', 'gpu_launch_ready': False, 'reason': str(error)}, indent=2))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
