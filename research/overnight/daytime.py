"""Frozen omnibus response curves; isolated cohorts and bounded admission rules."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import uuid

import campaign as base
from campaign import ROOT, read, save, MODELS, CASES
from microforge.agent import Budget, run
from microforge.backend import Reply
from microforge.bench import command_args, digest, evaluate, read_support
from microforge.workspace import snapshot, source_context, verify

CAPS = (512, 1024, 2048, 4096, 8192, 16384)
SEEDS = (0, 1, 2, 3, 4)
STRATEGIES = ('baseline', 'scaffold')


def schedule():
    result, seen = [], set()
    def case(cohort, task, strategy, seed, tokens, context=8000, attempts=1, evidence='stock', model='gemma'):
        e = {'kind': 'case', 'cohort': cohort, 'suite': 'engineering', 'case': task, 'model_key': model,
             'strategy': strategy, 'seed': seed, 'public_evidence': evidence,
             'budget': {'attempts': attempts, 'output_tokens': tokens, 'context_chars': context,
                        'seconds': 1800 if cohort == 'allocation' else 900, 'check_seconds': 30}}
        if cohort == 'allocation': e['per_call_cap'] = 8192
        add(e)
    def peer(kind, seed, population=2, tokens=2048, mode='private', regime='pilot'):
        add({'kind': kind, 'cohort': 'peer-interface' if kind == 'peer_pilot' else 'population',
             'suite': 'architecture', 'case': 'lendline', 'model_key': 'gemma', 'seed': seed,
             'population': population, 'rounds': 2, 'mode': mode, 'regime': regime,
             'tokens_per_turn': tokens, 'seconds_per_turn': 120,
             'worker_seconds': 2 * population * 120 + 240})
    def add(e):
        key = json.dumps(e, sort_keys=True)
        if key in seen: return
        seen.add(key); result.append(e)
    def caps_block(model, tasks, seeds):
        for seed in seeds:
            for task in tasks:
                # Rotate cap and workflow order by a fixed block seed, unrelated to outcomes.
                order = list(CAPS); random.Random(20261220 + seed + CASES.index(task)).shuffle(order)
                for i, cap in enumerate(order):
                    for strategy in STRATEGIES[::1 if (i+seed)%2 == 0 else -1]:
                        case('completion-cap', task, strategy, seed, cap, model=model)
    def contexts(tasks, seeds):
        for seed in seeds:
            for task in tasks:
                levels = [1000,2000,4000,8000,16000]
                random.Random(309 + seed + CASES.index(task)).shuffle(levels)
                for size in levels:
                    for strategy in ('baseline','hybrid'):
                        case('context',task,strategy,seed,8192,context=size)
    def allocations(seeds):
        for seed in seeds:
            for task in ('lease-api','partial-refunds'):
                for evidence in ('stock','contracts'):
                    levels = [1,2,4,8]; random.Random(417+seed).shuffle(levels)
                    for attempts in levels:
                        for strategy in ('baseline','candidates','scaffold','scaffold-candidates'):
                            case('allocation',task,strategy,seed,8192*attempts,attempts=attempts,evidence=evidence)
    def populations(seeds, sizes):
        for seed in seeds:
            for size in sizes:
                for regime in ('fixed-per-worker','fixed-total'):
                    for mode in ('private','immediate'):
                        peer('peers',seed,size,2048 if regime=='fixed-per-worker' else 16384//(2*size),mode,regime)
    # First collect complete small curves in each priority cohort.
    caps_block('gemma',CASES[:2],(0,1))
    contexts(('lease-api','access-policy'),(0,))
    for tokens in (256,512,1024,2048):
        for seed in (0,1): peer('peer_pilot',seed,tokens=tokens)
    caps_block('mistral',CASES[:2],(0,1))
    allocations((0,))
    populations((0,),(1,2,4,8))
    # Expanded repetitions and tasks remain queued if the deadline arrives.
    caps_block('gemma',CASES,SEEDS)
    contexts(('lease-api','access-policy','partial-refunds','earth-models'),(0,1,2))
    allocations((0,1,2))
    populations((0,1),(1,2,4,8,16,32))
    for model in ('gemma','mistral'):
        for name in ('spread','relay'):
            add({'kind':'bindings','cohort':'binding-canary','suite':'bindings','case':name,'model_key':model,
                 'seed':5,'tokens_per_call':4096,'seconds_per_call':420})
    for i,e in enumerate(result): e['id']=f'{i:04d}-{e["cohort"]}-{e["model_key"]}-{e["case"]}-s{e["seed"]}'
    return result


def data_inputs(state):
    path=state/'contracts/suite.json'; spec=read(path)
    expanded={}
    for name in ('lendline-architecture.json','spread-stability.json','relay-plugins.json'):
        manifest=ROOT/'benchmarks/expanded'/name;suite=read(manifest)
        expanded[name]={'manifest':base.sha(manifest.read_bytes()),
                        'support':{k:base.sha(v) for k,v in read_support(manifest.parent,suite['support_files']).items()},
                        'snapshots':{c['id']:digest(snapshot(manifest.parent/c['repo'])) for c in suite['cases']}}
    paths=('research/expanded/report_contracts/lendline-bound.json',
           'research/expanded/observations/lendline-trace.json',
           'research/expanded/public_checks/relay_lifecycle_public.py',
           'research/engineering-cycle/prepare_feedback.py',
           'research/engineering-cycle/contract_checks.py','research/engineering-cycle/public_checks.py')
    return {'base':base.inputs(),'expanded':expanded,'extra_files':{p:base.sha((ROOT/p).read_bytes()) for p in paths},
            'relay_reference':digest(snapshot(ROOT/'benchmarks/expanded/references/relay-plugins')),
            'contracts':{'manifest':base.sha(path.read_bytes()),
            'support':{k:base.sha(v) for k,v in read_support(path.parent,spec['support_files']).items()},
            'snapshots':{c['id']:digest(snapshot(path.parent/c['repo'])) for c in spec['cases'] if c['id'] in ('lease-api','partial-refunds')}}}


def prepare(state):
    sys.path.insert(0,str(ROOT/'research/engineering-cycle'))
    from prepare_feedback import prepare as stage
    return stage(ROOT/'benchmarks/engineering',state/'contracts',contracts=True)


def freeze(state):
    state.mkdir(mode=0o700)
    prepare(state)
    for model in MODELS.values():
        with Path(model['weights']).open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=model['weight_sha256']:
                raise ValueError('Checkpoint digest mismatch')
    entries=schedule()
    for e in entries:
        if e.get('public_evidence')=='contracts':e['manifest']=str(state/'contracts/suite.json')
    server=read_server()
    plan={'schema':1,'campaign_type':'daytime_curves','campaign_id':str(uuid.uuid4()),
          'source_base':base.subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
          'worker_script':str(Path(__file__).resolve()),'models':MODELS,'endpoint':'http://127.0.0.1:11434/v1',
          'temperature':0.2,'permissive_json':True,'permissive_blocks':True,'server_runtime':server,
          'stop_at':'2026-12-20T17:45:00-05:00','watchdog_at':'2026-12-20T17:50:00-05:00',
          'review_at':'2026-12-20T18:05:00-05:00','entries':entries,'inputs':data_inputs(state),
          'peer_admission':{'rule':'At least 7/8 valid notes at 2048 tokens across the two interface pilot seeds; ignores independent judge correctness.',
                            'maximum_tokens_per_turn':2048,'minimum_valid_notes':7},
          'questions':['Completion-cap response across six levels at a common 900-second ceiling.',
                       'Context coverage and outcome across five character budgets, baseline versus lexical retrieval.',
                       'Aggregate attempts 1/2/4/8 with an 8192-token per-call reservation; public-feedback versus independent proposals.',
                       'Existing public contract checks versus stock verification, without private-judge feedback.',
                       'Population curves at fixed per-worker and fixed aggregate token reservations; compare private/immediate notes.'],
          'notes':['Development fixtures, not held-out confirmation. Keep cohorts, tasks, seeds and failure stages separate.',
                   'One model resident and one active client; existing warm server cache is retained, not matched to historic cold CPU timing.',
                   'All cap-cohort time limits are 900 seconds; do not pool legacy 300/480-second points.',
                   'Allocation uses unchanged early-stop public selection. Actual calls can be below reservations; no private best-of-N selection.',
                   'Peer population admission is decided by protocol validity alone. Nonadmitted rows are not model-task failures.',
                   'Peer fixed-total reservation is 16384 tokens for all turns; per-turn limits shrink with population and may cause protocol failures.',
                   'At N=1 or 2, a two-turn catalogue investigation cannot cover all roles. Measure topic coverage and valid turns, not only final score.',
                   'Only seven Python engineering cases; Node-dependent cases are excluded. Hard cutoff preserves pending and interrupted rows.']}
    save(state/'plan.json',plan)
    return {'queued':len(entries),'cohorts':dict(Counter(e['cohort'] for e in entries))}


def read_server():
    server=json.loads(base.subprocess.check_output(['docker','inspect','llama-cpp',
                       '--format','{"image_id":{{json .Image}},"image":{{json .Config.Image}},"argv":{{json .Config.Cmd}},"started_at":{{json .State.StartedAt}}}'],text=True))
    return server


def run_peer(plan,e,directory,mock):
    import swarm_peers as study
    profile={'evidence':'deployment','model':plan['models'][e['model_key']]['model'],'seed':e['seed'],
             'api':'openai','endpoint':plan['endpoint'],'temperature':plan['temperature'],
             'weight_sha256':plan['models'][e['model_key']]['weight_sha256']}
    report=study.run(directory/'peer-state',e['mode'],e['population'],e['rounds'],
                     study.Scripted() if mock else base.backend(plan,e),profile=None if mock else profile,
                     tokens=e['tokens_per_turn'],seconds=e['seconds_per_turn'],progress=True)
    report['original_harness_evidence_label']=report['evidence']
    report['evidence']='scripted_control' if mock else 'fresh_deployment'
    save(directory/'report.json',report)
    resources=report['resources']; final=report['outcomes']['final']
    return {'success':final['judge']['success'],'correct_roles':len(final['correct_roles']),
            'role_count':report['role_count'],'judge':final['judge'],'valid_notes':len(report['valid_notes']),
            'scheduled_turns':e['population']*e['rounds'],'attempted_agents':resources['attempted_agents'],
            'completed_agents':resources['completed_all_turns_agents'],'cooperation':report['cooperation'],
            'inference_calls':resources['inference_calls'],'output_tokens':resources['generated_tokens'],
            'seconds':report['this_invocation_seconds'],'resources':resources}


def peer_gate(state,plan):
    notes=turns=0
    for e in plan['entries']:
        if e['kind']=='peer_pilot' and e['tokens_per_turn']==2048:
            p=state/'runs'/e['id']/'done.json'
            if not p.exists(): return False,'pilot_incomplete'
            r=read(p)['result'];notes+=r['valid_notes'];turns+=r['scheduled_turns']
    return notes>=7 and turns==8, f'{notes}/{turns} valid calibration notes at 2048 tokens'


def run_one(state,index,mock=False):
    plan=read(state/'plan.json')
    if plan['inputs']!=data_inputs(state):raise ValueError('FROZEN_INPUT_CHANGED')
    e=plan['entries'][index];directory=state/'runs'/e['id'];directory.mkdir(parents=True,exist_ok=True)
    if (directory/'done.json').exists():
        done=read(directory/'done.json')
        if done['mock']!=mock:raise ValueError('Evidence category changed')
        return done
    if e['kind']=='peers':
        admitted,reason=peer_gate(state,plan)
        if not admitted:
            done={'entry':e,'mock':mock,'status':'not_admitted','result':{'success':None,'inference_calls':0,'output_tokens':0,'admission_reason':reason}}
            save(directory/'done.json',done);return done
    if e['kind']=='case':
        result=base.run_case(plan,e,directory,mock)
        private=read(directory/'report.private.json')
        limits=[a['reserved_output_tokens'] for c in private['cases'] for a in c['attempts']]
        result['request_token_limits']=limits
        if e['cohort']=='allocation' and any(v!=8192 for v in limits):raise ValueError('Per-call allocation changed')
        if e['cohort']=='context':
            manifest=base.manifest_for(e);case=next(c for c in read(manifest)['cases'] if c['id']==e['case'])
            files=snapshot(manifest.parent/case['repo']);complete=set()
            text=source_context(files,case['task'],e['budget']['context_chars'],ranked=e['strategy']=='hybrid',complete=complete)
            result['source_coverage']={'snapshot_bytes':sum(len(v[0]) for v in files.values()),
                                      'context_characters':len(text),'complete_paths':sorted(complete),
                                      'context_sha256':base.sha(text.encode())}
    elif e['kind']=='bindings': result=base.run_bindings(plan,e,directory,mock)
    else: result=run_peer(plan,e,directory,mock)
    done={'entry':e,'mock':mock,'status':'completed','result':result};save(directory/'done.json',done);return done


def summarize(state):
    plan=read(state/'plan.json');completed=[];errors=[];pending=[];nonadmitted=[]
    for e in plan['entries']:
        directory=state/'runs'/e['id']
        if (directory/'done.json').exists():
            d=read(directory/'done.json')
            (nonadmitted if d.get('status')=='not_admitted' else completed).append(d)
        elif (directory/'error.json').exists():errors.append({'entry':e,'error':read(directory/'error.json')})
        else:pending.append(e['id'])
    summary={'schema':1,'campaign_type':plan['campaign_type'],'source_base':plan['source_base'],'stop_at':plan['stop_at'],
             'queued':len(plan['entries']),'completed':len(completed),'errors':len(errors),'pending':len(pending),
             'not_admitted':len(nonadmitted),'completed_runs':completed,'failed_runs':errors,
             'pending_ids':pending,'nonadmitted_runs':nonadmitted}
    save(state/'summary.json',summary)
    groups=defaultdict(lambda:[0,0,0,0])
    for row in completed:
        e,r=row['entry'],row['result'];b=e.get('budget',{})
        key=(e['cohort'],e['model_key'],e.get('strategy',e.get('mode','bindings')),
             b.get('output_tokens',e.get('tokens_per_turn',4096)),b.get('context_chars','-'),b.get('attempts',1),
             e.get('public_evidence','-'),e.get('population','-'),e.get('regime','-'))
        g=groups[key];g[0]+=int(bool(r['success']));g[1]+=1;g[2]+=r.get('output_tokens') or 0;g[3]+=int(r.get('output_tokens') is None)
    aggregate={'group_columns':['cohort','model','workflow/mode','token_budget','context_chars','attempts','public_evidence','population','population_budget_regime'],
               'groups':[{'key':k,'passed':v[0],'completed':v[1],'tokens':v[2],'unknown_token_runs':v[3]} for k,v in groups.items()]}
    save(state/'aggregate.json',aggregate)
    lines=['# '+plan.get('title','Daytime omnibus')+': observed points','',f'{len(completed)}/{len(plan["entries"])} completed; {len(errors)} execution errors; {len(nonadmitted)} not admitted; {len(pending)} pending.','',
           'Cohorts are separate experiments. Partial curves are not fitted laws. Peer rows are complete-report success, with role and valid-turn counts in JSON.','',
           '| Cohort | Model | Workflow/mode | Tokens | Context | Attempts | Public checks | N | Regime | Passed / completed | Reported tokens |',
           '| --- | --- | --- | ---: | ---: | ---: | --- | ---: | --- | ---: | ---: |']
    for k,v in groups.items():lines.append('| '+' | '.join(map(str,(*k,f'{v[0]}/{v[1]}',v[2])))+' |')
    (state/'morning-brief.md').write_text('\n'.join(lines)+'\n')
    (state/'daytime-brief.md').write_text('\n'.join(lines)+'\n')
    (state/'campaign-brief.md').write_text('\n'.join(lines)+'\n')
    save(state/'curve-points.json',{'records':[{'entry':r['entry'],'result':r['result']} for r in completed],
                                   'warning':'Observed development points; incomplete cohorts and task-group uncertainty must remain explicit.'})
    pairs=defaultdict(dict)
    for row in completed:
        e=row['entry']
        if e['cohort'].startswith('transport-') and e.get('strategy') in ('structured-edit','constrained-edit'):
            pairs[(e['cohort'],e['case'],e['seed'],e['budget']['output_tokens'])][e['strategy']]=row
    paired=[]
    for key,arms in pairs.items():
        if len(arms)!=2:continue
        a,b=(arms[name] for name in ('structured-edit','constrained-edit'))
        ar,br=a['result'].get('requests',[]),b['result'].get('requests',[])
        matched=(len(ar)==len(br)==1 and ar[0]['messages_sha256']==br[0]['messages_sha256']
                 and ar[0]['seed']==br[0]['seed'] and ar[0]['reserved_tokens']==br[0]['reserved_tokens']
                 and ar[0]['schema_sha256'] is None and br[0]['schema_sha256'] is not None)
        paired.append({'key':key,'submitted_requests_matched_except_schema':matched,
                       'unconstrained_entry':a['entry']['id'],'constrained_entry':b['entry']['id'],
                       'unconstrained_success':a['result']['success'],'constrained_success':b['result']['success']})
    save(state/'transport-pairs.json',{'completed_pairs':len(paired),'pairs':paired})
    return summary


def checks():
    entries=schedule();assert len(entries)==840,len(entries)
    caps=[e for e in entries if e['cohort']=='completion-cap' and e['model_key']=='gemma']
    assert len(caps)==420 and {e['budget']['seconds'] for e in caps}=={900}
    assert {e['budget']['output_tokens'] for e in caps}==set(CAPS)
    allocation=[e for e in entries if e['cohort']=='allocation']
    assert len(allocation)==192
    assert all(e['budget']['output_tokens']//e['budget']['attempts']==8192 for e in allocation)
    # Force every retry: a passing first proposal would never test the allocation.
    class Capture:
        def __init__(self,strategy,attempts):
            self.strategy,self.attempts,self.limits=strategy,attempts,[]
        def complete(self,messages,limit,timeout,seed):
            self.limits.append(limit)
            value=99 if len(self.limits)==self.attempts else len(self.limits)
            text=(f'<<<FILE core.py>>>\nVALUE = {value}\n<<<END>>>' if 'scaffold' in self.strategy
                  else json.dumps([{'path':'core.py','old':'VALUE = 0','new':f'VALUE = {value}'}]))
            return Reply(text,output_tokens=17)
    for strategy in ('baseline','candidates','scaffold','scaffold-candidates'):
        for attempts in (1,2,4,8):
            capture=Capture(strategy,attempts)
            result=run({'core.py':(b'VALUE = 0\n',0o644)},'Set VALUE to 99.',capture,
                       [sys.executable,'-c','from core import VALUE; assert VALUE == 99'],strategy,
                       Budget(attempts=attempts,output_tokens=8192*attempts,seconds=30))
            assert result.status=='passed',result
            assert capture.limits==[8192]*attempts,capture.limits
    with tempfile.TemporaryDirectory(prefix='daytime-controls-') as tmp:
        state=Path(tmp);prepare(state)
        original=read(ROOT/'benchmarks/engineering/suite.json')
        staged=read(state/'contracts/suite.json')
        support=read_support(state/'contracts',staged['support_files'])
        for task in ('lease-api','partial-refunds'):
            before=next(c for c in original['cases'] if c['id']==task)
            after=next(c for c in staged['cases'] if c['id']==task)
            assert {k:v for k,v in before.items() if k!='verify'}=={k:v for k,v in after.items() if k!='verify'}
            files=snapshot(state/'contracts'/after['repo'])
            for field,expected in (('verify','failed'),('accept','failed'),('regression','passed')):
                assert verify(files,command_args(after[field],state/'contracts',support),30).status==expected
        reference=evaluate(state/'contracts/suite.json','baseline',Budget(),0,None,'mock',None,
                           case_ids=['lease-api','partial-refunds'])
        assert all(c['success'] and c['agent_status']=='passed' for c in reference['cases'])
        chosen=[next(e for e in entries if e['cohort']=='completion-cap'),
                next(e for e in entries if e['cohort']=='context'),
                next(e for e in entries if e['cohort']=='allocation' and e['public_evidence']=='contracts'),
                next(e for e in entries if e['kind']=='peer_pilot'),next(e for e in entries if e['kind']=='peers'),
                *(e for e in entries if e['kind']=='peer_pilot' and e['tokens_per_turn']==2048),
                next(e for e in entries if e['kind']=='peers' and e['seed']==1)]
        for e in chosen:
            if e.get('public_evidence')=='contracts':e['manifest']=str(state/'contracts/suite.json')
        plan={'campaign_type':'daytime_curves','models':MODELS,'endpoint':'http://127.0.0.1:11434/v1','temperature':.2,
              'source_base':'scripted','stop_at':'control','entries':chosen,'inputs':data_inputs(state)}
        save(state/'plan.json',plan)
        for i in range(len(chosen)):
            d=run_one(state,i,mock=True)
            assert d['mock']
            if chosen[i]['kind']=='case':assert d['result']['success'],d
            assert run_one(state,i,mock=True)==d
        summary=summarize(state)
        assert summary['completed']==7 and summary['not_admitted']==1
        assert not summary['errors'] and not summary['pending']
        selected=next(c for c in staged['cases'] if c['id']=='lease-api')
        fixture=state/'contracts'/selected['repo']/'frozen-input-control.txt'
        fixture.write_text('changed\n')
        try:run_one(state,0,mock=True)
        except ValueError as exc:assert 'FROZEN_INPUT_CHANGED' in str(exc)
        else:raise AssertionError('Changed frozen fixture was accepted')
    return {'evidence':'scripted_controls','queued':len(entries),'cohorts':dict(Counter(e['cohort'] for e in entries)),
            'checks':['constant-time cap grid','forced 1/2/4/8 calls at 8192 tokens in all four workflows',
                      'public contract stock/reference controls','context coverage','peer protocol','nonadmission denominator','resume','frozen-input rejection']}


def main():
    os.umask(0o077);p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state',type=Path);p.add_argument('--freeze',action='store_true')
    p.add_argument('--run-one',type=int);p.add_argument('--summarize',action='store_true');p.add_argument('--check-controls',action='store_true')
    a=p.parse_args()
    if a.state:a.state=a.state.resolve()
    r=checks() if a.check_controls else freeze(a.state) if a.freeze else run_one(a.state,a.run_one) if a.run_one is not None else summarize(a.state)
    print(json.dumps(r,indent=2))
if __name__=='__main__':main()
