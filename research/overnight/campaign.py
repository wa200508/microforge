"""Deadline-bounded overnight checkpoints, independent scoring and morning review."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'research/expanded'))
from microforge.agent import Budget
from microforge.backend import LocalBackend, Reply
from microforge.bench import command_args, digest, evaluate, read_support, runtime_fingerprint
from microforge.journal import read_journal
from microforge.workspace import snapshot, verify

CASES = ('delayed-retry', 'lease-api', 'access-policy', 'checkpoint-upgrade',
         'partial-refunds', 'release-history', 'earth-models')
MODELS = {
    'gemma': {'model': 'gemma-4-E4B-it', 'weights': '/home/gus/stacks/ollama/models/gemma-4-E4B-it/gemma-4-E4B-it-Q4_K_M.gguf',
              'weight_sha256': '85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87'},
    'mistral': {'model': 'Mistral-7B-Instruct-v0.3-Q4_K_M', 'weights': '/home/gus/stacks/ollama/models/Mistral-7B-Instruct-v0.3-Q4_K_M.gguf',
                'weight_sha256': '1270d22c0fbb3d092fb725d4d96c457b7b687a5f5a715abe1e818da303e562b6'},
}


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def schedule():
    entries, seen = [], set()
    def case(model, task, strategy, seed, tokens, attempts=1, suite='engineering'):
        key = (model, task, strategy, seed, tokens, attempts, suite)
        if key in seen:
            return
        seen.add(key)
        entries.append({'kind': 'case', 'model_key': model, 'case': task, 'strategy': strategy,
                        'seed': seed, 'suite': suite, 'budget': {'attempts': attempts, 'context_chars': 8000,
                        'output_tokens': tokens, 'seconds': 300 if tokens == 4096 else 480, 'check_seconds': 30}})
    def bindings(model, seed):
        for task in ('spread', 'relay'):
            entries.append({'kind': 'bindings', 'model_key': model, 'case': task, 'seed': seed,
                            'tokens_per_call': 4096, 'seconds_per_call': 420})
    # Confirm the important results first, at matched workflow and generation limits.
    for tokens in (4096, 8192):
        for seed in (1, 2):
            for task in CASES[:2]:
                for strategy in ('scaffold', 'baseline', 'symbols'):
                    case('gemma', task, strategy, seed, tokens)
    for seed in (1, 2):
        bindings('gemma', seed)
    bindings('mistral', 1)
    for seed in (1, 2):
        for task in CASES[:2]:
            for strategy in ('baseline', 'scaffold'):
                case('mistral', task, strategy, seed, 4096)
    # Broad, Python-only engineering transfer. The two Node-dependent cases are excluded.
    for tokens in (4096, 8192):
        for seed in (1, 2, 0, 3, 4):
            for task in CASES:
                for strategy in ('scaffold', 'baseline', 'symbols'):
                    case('gemma', task, strategy, seed, tokens)
    # Same aggregate budget with retries; adaptive is a separate workflow comparison.
    for seed in (0, 1, 2, 3, 4):
        for task in ('delayed-retry', 'partial-refunds'):
            for strategy in ('scaffold', 'adaptive'):
                case('gemma', task, strategy, seed, 8192, attempts=2)
    for seed in (0, 3, 4):
        bindings('gemma', seed)
    # Fill remaining time with cross-seed smoke reproducibility controls.
    smoke = read(ROOT / 'benchmarks/smoke.json')
    for seed in (0, 1, 2, 3, 4):
        for strategy in ('scaffold', 'baseline'):
            for task in smoke['cases']:
                case('gemma', task['id'], strategy, seed, 4096, suite='smoke')
    for index, entry in enumerate(entries):
        entry['id'] = f'{index:03d}-{entry["model_key"]}-{entry["kind"]}-{entry["case"]}-s{entry["seed"]}'
    return entries


def manifest_for(entry):
    if entry.get('manifest'):
        return Path(entry['manifest'])
    return ROOT / ('benchmarks/smoke.json' if entry.get('suite') == 'smoke' else 'benchmarks/engineering/suite.json')


def inputs():
    manifests = {}
    for name in ('benchmarks/smoke.json', 'benchmarks/engineering/suite.json'):
        path = ROOT / name
        spec = read(path)
        manifests[name] = {'manifest_sha256': sha(path.read_bytes()),
                           'support': {k: sha(v) for k, v in read_support(path.parent, spec.get('support_files', [])).items()},
                           'snapshots': {c['id']: digest(snapshot(path.parent / c['repo'])) for c in spec['cases']}}
    sources = [*sorted(Path(__file__).parent.glob('*.py')), *sorted((ROOT / 'research/expanded').glob('*.py'))]
    return {'runtime_sha256': runtime_fingerprint(), 'manifests': manifests,
            'study_sources': {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in sources}}


def freeze(state, stop_at, review_at, watchdog_at):
    for model in MODELS.values():
        with Path(model['weights']).open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != model['weight_sha256']:
                raise ValueError('Weights differ from declared checkpoint')
    state.mkdir(mode=0o700)
    plan = {'schema': 1, 'campaign_id': str(uuid.uuid4()), 'watchdog_at': watchdog_at, 'source_base': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
            'evidence': 'deployment', 'models': MODELS, 'endpoint': 'http://127.0.0.1:11434/v1',
            'temperature': 0.2, 'permissive_json': True, 'permissive_blocks': True,
            'stop_at': stop_at, 'review_at': review_at, 'inputs': inputs(), 'entries': schedule(),
            'notes': ['Fixed priority queue, not adaptive selection after judging.',
                      'Completion deadline censors pending rows; do not count them as failures.',
                      'Binding studies extend the published one-call cap to 4096 tokens; both encodings retain the same catalogue.',
                      'Node-dependent port-buckets and sqlite-store are excluded.',
                      'Source, parser, task and judge stay frozen. No private judge feedback enters a model prompt.']}
    save(state / 'plan.json', plan)
    return plan


def backend(plan, entry):
    return LocalBackend(plan['endpoint'], plan['models'][entry['model_key']]['model'], 'openai', plan['temperature'])


class AuditedBackend:
    """Hash submitted prompts and schemas without storing their content."""
    def __init__(self, client, path):
        self.client, self.path = client, path

    def request(self, messages, limit, timeout, seed, schema=None):
        metadata = {'messages_sha256': sha(json.dumps(messages, sort_keys=True).encode()),
                    'schema_sha256': sha(json.dumps(schema, sort_keys=True).encode()) if schema else None,
                    'seed': seed, 'reserved_tokens': limit}
        with self.path.open('a') as stream:
            stream.write(json.dumps(metadata) + '\n'); stream.flush(); os.fsync(stream.fileno())
        if schema is None:
            return self.client.complete(messages, limit, timeout, seed)
        return self.client.complete_structured(messages, limit, timeout, seed, schema)

    def complete(self, messages, limit, timeout, seed):
        return self.request(messages, limit, timeout, seed)

    def complete_structured(self, messages, limit, timeout, seed, schema):
        return self.request(messages, limit, timeout, seed, schema)


def run_case(plan, entry, directory, mock):
    manifest = manifest_for(entry)
    journals = sorted(directory.glob('cases-*.private.jsonl'))
    restored = None
    for path in journals:
        config, rows = read_journal(path)
        if restored and restored[0] != config:
            raise ValueError('Journal configuration changed')
        restored = (config, (restored[1] if restored else {}) | rows)
    with ((directory / f'cases-{len(journals):03d}.private.jsonl').open('xb') as journal,
          (directory / f'inference-{len(journals):03d}.private.jsonl').open('xb') as inference):
        def record(stream, data):
            stream.write((json.dumps(data) + '\n').encode())
            stream.flush()
        def start(config):
            record(journal, {'type': 'microbench-run', 'configuration': config})
            record(inference, {'type': 'microbench-inference', 'configuration': config})
        report = evaluate(manifest, entry['strategy'], Budget(**entry['budget']), entry['seed'],
                          lambda: AuditedBackend(backend(plan, entry), directory / 'request-metadata.jsonl'),
                          'mock' if mock else 'deployment',
                          plan['models'][entry['model_key']]['model'], trace=True, case_ids=[entry['case']],
                          sampling=None if mock else {'temperature': plan['temperature']}, resume=restored,
                          on_start=start, progress=lambda row: record(journal, row),
                          on_inference=lambda row: record(inference, row), permissive_json=True, permissive_blocks=True)
    save(directory / 'report.private.json', report)
    replay = evaluate(manifest, entry['strategy'], Budget(**entry['budget']), entry['seed'], None, 'replay', None,
                      replay_report=report, case_ids=[entry['case']], permissive_json=True, permissive_blocks=True)
    fields = ('success', 'acceptance', 'regression')
    if [[r[k] for k in fields] for r in report['cases']] != [[r[k] for k in fields] for r in replay['cases']]:
        raise ValueError('Live/replay disagreement')
    save(directory / 'replay.json', replay)
    public = report | {'cases': [{k: v for k, v in row.items() if k not in ('replay', 'patch', 'public_failures', 'judge_logs')}
                                 for row in report['cases']]}
    save(directory / 'report.json', public)
    row = report['cases'][0]
    requests = directory / 'request-metadata.jsonl'
    return {'success': row['success'], 'acceptance': row['acceptance'], 'regression': row['regression'],
            'requests': [json.loads(line) for line in requests.read_text().splitlines(keepends=True)
                         if line.endswith('\n')] if requests.exists() else [],
            'failure': row['failure'], 'agent_status': row['agent_status'],
            'failure_stages': dict(Counter(a.get('failure_stage', a.get('status')) for a in row['attempts'])),
            'input_tokens': report['summary']['input_tokens'],
            'processed_input_tokens': report['summary']['processed_input_tokens'],
            'prompt_seconds': report['summary']['prompt_seconds'],
            'judging_seconds': report['summary']['judging_seconds'],
            'invalid_edit_attempts': sum(a.get('status') == 'invalid_edit' for a in row['attempts']),
            'inference_calls': report['summary']['inference_calls'],
            'output_tokens': report['summary']['output_tokens'], 'seconds': report['summary']['total_seconds'],
            'length_capped': any(a.get('finish_reason') == 'length' for a in row['attempts']),
            'empty_final_replies': sum(not r.get('text') for r in row['replay']), 'backend_errors': sum(a.get('status') == 'backend_error' for a in row['attempts']), 'replay_matches': True}


def run_bindings(plan, entry, directory, mock):
    import call_binding_study as study
    from call_binding_cases import AUTHORED_CHOICES
    class Authored:
        def complete_structured(self, messages, limit, timeout, seed, schema):
            choices = AUTHORED_CHOICES[entry['case']]
            if next(iter(schema['properties'].values())).get('type') == 'string':
                answer = {k: f'{v["call"]}({", ".join(v["arguments"])})' for k, v in choices.items()}
            else:
                answer = choices
            return Reply(json.dumps(answer))
    study.MAX_TOKENS = entry['tokens_per_call']
    study.MAX_SECONDS = entry['seconds_per_call']
    profile = {'evidence': 'scripted_control' if mock else 'deployment', 'model': plan['models'][entry['model_key']]['model'],
               'weight_sha256': plan['models'][entry['model_key']]['weight_sha256'], 'seed': entry['seed'],
               'temperature': plan['temperature'], 'api': 'openai', 'endpoint': plan['endpoint']}
    report = study.study(entry['case'], directory / 'binding-state', profile, Authored() if mock else backend(plan, entry))
    report['evidence'] = profile['evidence']
    save(directory / 'report.json', report)
    resources = [row['resources'] for row in report['arms'].values()]
    generated = [r['generated_tokens'] for r in resources]
    return {'output_tokens': (0 if mock else sum(generated) if all(x is not None for x in generated) else None),
            'seconds': sum(e.get('inference_and_decode_seconds', 0) for r in resources for e in r['dispatches']),
            'arms': {arm: {'success': row['success'], 'state': row['state'], 'checks': row.get('checks'),
                           'resources': row['resources']} for arm, row in report['arms'].items()},
            'success': all(row['success'] for row in report['arms'].values()),
            'inference_calls': 0 if mock else sum(r['inference_calls'] for r in resources)}


def run_one(state, index, mock=False):
    plan = read(state / 'plan.json')
    if plan['inputs'] != inputs():
        raise ValueError('FROZEN_INPUT_CHANGED: use a new campaign for changed source, fixture or judge')
    entry = plan['entries'][index]
    directory = state / 'runs' / entry['id']
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (directory / 'done.json').exists():
        done = read(directory / 'done.json')
        if done['mock'] != mock:
            raise ValueError('Evidence category changed')
        return done
    # Keep partial journals if execution is interrupted; original tokens remain charged.
    result = run_case(plan, entry, directory, mock) if entry['kind'] == 'case' else run_bindings(plan, entry, directory, mock)
    done = {'entry': entry, 'mock': mock, 'result': result}
    save(directory / 'done.json', done)
    return done


def summarize(state):
    plan = read(state / 'plan.json')
    if plan.get('campaign_type') in ('daytime_curves', 'overnight_followup'):
        from daytime import summarize as day_summary
        return day_summary(state)
    completed, errors, pending = [], [], []
    for entry in plan['entries']:
        directory = state / 'runs' / entry['id']
        if (directory / 'done.json').exists():
            completed.append(read(directory / 'done.json'))
        elif (directory / 'error.json').exists():
            errors.append({'entry': entry, 'error': read(directory / 'error.json')})
        else:
            pending.append(entry['id'])
    result = {'schema': 1, 'source_base': plan['source_base'], 'stop_at': plan['stop_at'],
              'queued': len(plan['entries']), 'completed': len(completed), 'errors': len(errors),
              'pending': len(pending), 'completed_runs': completed, 'failed_runs': errors, 'pending_ids': pending}
    save(state / 'summary.json', result)
    groups = defaultdict(lambda: [0, 0, 0, 0, 0])
    for row in completed:
        e, r = row['entry'], row['result']
        key = (e['model_key'], e.get('suite', e['kind']), e.get('strategy', 'bindings'), e.get('budget', {}).get('output_tokens', 4096), e.get('budget', {}).get('attempts', 1))
        g = groups[key]
        g[0] += int(r['success']); g[1] += 1; g[2] += r.get('output_tokens') or 0; g[3] += int(r.get('length_capped', False)); g[4] += int(r.get('output_tokens') is None)
    lines = ['# Overnight Microforge results', '', f'Completed {len(completed)} / {len(plan["entries"])} queued runs; {len(errors)} execution errors; {len(pending)} pending.', '',
             'Pending rows are unexecuted, not failed tasks. Binding runs contain two independently scored encodings.', '',
             '| Model | Suite | Workflow | Token budget | Attempts | Passed / completed | Reported tokens | Capped | Unknown token runs |',
             '| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    lines += ['| ' + ' | '.join(map(str, (*k, f'{v[0]}/{v[1]}', v[2], v[3], v[4]))) + ' |' for k, v in sorted(groups.items())]
    lines += ['', 'This table covers completed runs. Interrupted/error runs retain partial inference journals and are not charged as zero-cost calls. Structured-call cap flags are not inferred from missing finish reasons.']
    save(state / 'aggregate.json', {'group_columns': ['model', 'suite', 'workflow', 'token_cap', 'attempts'], 'groups': [{'key': k, 'passed': v[0], 'completed': v[1], 'tokens': v[2], 'capped': v[3], 'unknown_token_runs': v[4]} for k, v in sorted(groups.items())]})
    (state / 'morning-brief.md').write_text('\n'.join(lines) + '\n')
    return result


def review(state):
    summary = summarize(state)
    plan = read(state / 'plan.json')
    host = read(state / 'host-status.json') if (state / 'host-status.json').exists() else {}
    concise = []
    for row in summary['completed_runs']:
        e, r = row['entry'], row['result']
        concise.append({'model': e['model_key'], 'case': e['case'], 'kind': e['kind'],
                        'suite': e.get('suite', e['kind']), 'cohort': e.get('cohort'),
                        'treatment': {k: e[k] for k in ('strategy', 'public_evidence', 'population', 'rounds', 'mode',
                                                       'regime', 'tokens_per_turn', 'per_call_cap') if k in e},
                        'workflow': e.get('strategy'), 'seed': e['seed'], 'budget': e.get('budget'),
                        'result': r | ({'resources': {k: v for k, v in r['resources'].items() if k != 'dispatches'}}
                                       if 'resources' in r else {})})
    active = {}
    pointer = ROOT / 'research/overnight-runs/active.json'
    if pointer.exists():
        current = Path(read(pointer)['state'])
        if current.resolve() != state.resolve() and (current / 'host-status.json').exists():
            active = {'state': str(current), 'host_status': read(current / 'host-status.json'),
                      'explanation': 'A separate authorized campaign may intentionally own the current simulation pause. '
                                     'Judge this historical campaign recovery from its own host_status.'}
    payload = {'host_status': host, 'aggregate': read(state / 'aggregate.json'),
               'completed': concise, 'errors': summary['failed_runs'],
               'pending_count': summary['pending'], 'not_admitted': summary.get('nonadmitted_runs', []),
               'other_active_campaign': active, 'questions': plan.get('questions', []), 'notes': plan.get('notes', [])}
    payload['models'] = plan['models']
    payload['server_runtime'] = plan.get('server_runtime')
    if (state / 'transport-pairs.json').exists():
        payload['transport_pairs'] = read(state / 'transport-pairs.json')
    payload['pending_entries'] = [e for e in plan['entries'] if e['id'] in set(summary['pending_ids'])]
    design = ('This daytime campaign has separate completion-cap, context, allocation, peer-interface, population and binding cohorts. '
              'Use the frozen questions and notes in the records. Cap-cohort time limits are constant at 900 seconds. '
              'Nonadmitted peer populations are not task failures. Report valid notes, attempted/completed workers, role coverage '
              'and full-report success separately. Fixed-total population arms reduce per-turn tokens as N rises; do not attribute '
              'protocol truncation to a general population effect. Allocation arms keep 8192 tokens per call but early stopping may '
              'spend less than the reserved total; the time ceiling is not proportional to K. '
              'Transport cohorts compare baseline to line-addressed workflows; that is a bundle contrast. '
              'Structured-edit and constrained-edit share prompts, source excerpts and edit permissions; '
              'only constrained-edit requests the existing backend JSON schema. Report those as the primary paired transport contrast. '
              if plan.get('campaign_type') in ('daytime_curves', 'overnight_followup') else
              'Compare queue repair and lease API across seeds and workflows, single 4096/8192-token completions '
              'versus matched total-budget retry arms, all Python engineering tasks, and finite call-binding controls. '
              'The 4096/8192 one-call settings had 300/480-second task limits; this is a settings contrast, not an isolated cap intervention. ')
    prompt = ('Review this Microforge campaign using only the supplied records. Do not use tools, edit files, run more tests, or publish changes. '
              'Verify whether this campaign recorded simulation recovery; clearly flag any failure to resume. '
              'A newer separately authorized campaign can intentionally pause the simulation after this campaign recovered. '
              + design +
              'Keep interrupted, errored and unexecuted runs separate from failed judged candidates. Binding success aggregates require both encodings; inspect arm scores separately. '
              'Reported completion tokens include generation without final edit text. State whether one fixed configuration passed delayed-retry and lease-api on two seeds '
              'with clean regressions. Apply the project measurement standard supplied below to every comparison: populations, communication, model families, representations, budgets, context, verification and costs. '
              'Keep smoke, engineering, diagnosis and binding denominators separate. Milestone readiness is not held-out generalization. '
              'A categorical paired contrast can be useful without a dose curve; do not extrapolate quantitative shape from sparse points. '
              'Two tested token ceilings are screening points, not an identified plateau or scaling curve. '
              'Do not invent uncertainty intervals, fit curves or infer equivalence from equal scores; identify the measurements still needed. '
              'Distinguish configured output caps from actual consumed tokens; normally finished replies do not automatically spend a larger allowance. '
              'Separate single-completion cap effects from aggregate compute spent on additional proposals or feedback. '
              'These are development fixtures, not held-out evidence. Give a concise Markdown assessment with a compact table, relevant costs, '
              'failure stages and one recommended next experiment. Do not claim a result for a missing run.\n\nProject measurement standard:\n'
              + (ROOT / 'research/measurement-policy.md').read_text() + '\n\nRecords:\n' + json.dumps(payload))
    with (state / 'morning-review.log').open('w') as log:
        proc = subprocess.run(['/home/gus/.local/bin/codex', 'exec', '--sandbox', 'read-only', '--no-subagents',
                               '--color', 'never', '-C', str(ROOT), '-o', str(state / 'morning-review.md'), '-'],
                              input=prompt, text=True, stdout=log, stderr=subprocess.STDOUT, timeout=900)
    save(state / 'review-status.json', {'returncode': proc.returncode, 'review_exists': (state / 'morning-review.md').exists()})
    return {'review_returncode': proc.returncode}


def checks():
    entries = schedule()
    keys = [json.dumps({k: v for k, v in e.items() if k != 'id'}, sort_keys=True) for e in entries]
    assert len(keys) == len(set(keys))
    assert not any(e['case'] in ('port-buckets', 'sqlite-store') for e in entries)
    assert len([e for e in entries if e['kind'] == 'bindings']) == 12
    with tempfile.TemporaryDirectory(prefix='overnight-controls-') as tmp:
        state = Path(tmp)
        selected = [next(e for e in entries if e['kind'] == 'case'),
                    next(e for e in entries if e['kind'] == 'bindings'),
                    next(e for e in entries if e.get('suite') == 'smoke' and e['strategy'] == 'scaffold')]
        plan = {'models': MODELS, 'endpoint': 'http://127.0.0.1:11434/v1', 'temperature': 0.2,
                'source_base': 'scripted-control', 'stop_at': 'control', 'inputs': inputs(), 'entries': selected}
        save(state / 'plan.json', plan)
        for index in range(3):
            result = run_one(state, index, mock=True)
            assert result['result']['success']
            assert run_one(state, index, mock=True) == result
        assert summarize(state)['completed'] == 3
        assert {g['key'][1] for g in read(state / 'aggregate.json')['groups']} == {'engineering', 'smoke', 'bindings'}
    return {'evidence': 'scripted_control', 'queued': len(entries), 'case_runs': sum(e['kind'] == 'case' for e in entries),
            'binding_studies': sum(e['kind'] == 'bindings' for e in entries)}


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path)
    parser.add_argument('--freeze', action='store_true')
    parser.add_argument('--stop-at')
    parser.add_argument('--review-at')
    parser.add_argument('--watchdog-at')
    parser.add_argument('--run-one', type=int)
    parser.add_argument('--summarize', action='store_true')
    parser.add_argument('--review', action='store_true')
    parser.add_argument('--check-controls', action='store_true')
    args = parser.parse_args()
    if args.check_controls:
        result = checks()
    elif args.freeze:
        result = freeze(args.state, args.stop_at, args.review_at, args.watchdog_at)
        result = {'queued': len(result['entries']), 'stop_at': result['stop_at']}
    elif args.run_one is not None:
        result = run_one(args.state, args.run_one)
    elif args.review:
        result = review(args.state)
    else:
        result = summarize(args.state)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
