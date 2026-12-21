"""Continue unfinished curves and compare free versus constrained edit decoding."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import random
import tempfile

import campaign as base
import daytime
from campaign import ROOT, read, save
from host import SIM
from microforge.agent import Budget
from microforge.backend import Reply
from microforge.bench import evaluate

WORKFLOWS = ('baseline', 'range-repair', 'structured-edit', 'constrained-edit')


def schedule(previous, completed):
    backlog = [e.copy() for e in previous['entries'] if e['id'] not in completed]
    for e in backlog:
        e.pop('manifest', None)
        e['continuation'] = {'campaign_id': previous['campaign_id'], 'entry_id': e.pop('id'),
                             'policy': 'Fresh assignment; never reuse partial replies or erase prior cost.'}
    entries = []
    def transport(seeds, tasks, caps, workflows=WORKFLOWS, cohort='transport-cap'):
        for seed in seeds:
            for task in tasks:
                order=list(caps);random.Random(20261221+seed+base.CASES.index(task)).shuffle(order)
                for i, cap in enumerate(order):
                    methods=list(workflows);random.Random(521+seed+i).shuffle(methods)
                    for strategy in methods:
                        entries.append({'kind':'case','cohort':cohort,'suite':'engineering','case':task,
                                        'model_key':'gemma','strategy':strategy,'seed':seed,'public_evidence':'stock',
                                        'budget':{'attempts':1,'context_chars':8000,'output_tokens':cap,
                                                  'seconds':900,'check_seconds':30}})
    def carry(predicate):
        selected=[e for e in backlog if predicate(e)]
        entries.extend(selected)
        backlog[:]=[e for e in backlog if e not in selected]
    transport((0,),base.CASES[:2],daytime.CAPS)
    # Fresh protocol controls make population admission independent of old run reuse.
    for e in daytime.schedule():
        if e['kind']=='peer_pilot' and e['tokens_per_turn'] in (1024,2048):
            entries.append({k:v for k,v in e.items() if k!='id'})
    carry(lambda e:e['kind']=='bindings')
    carry(lambda e:e['kind']=='peers' and e['seed']==0 and e['population']==16)
    transport((1,),base.CASES[:2],daytime.CAPS)
    carry(lambda e:e['cohort']=='allocation' and e['seed']==1)
    carry(lambda e:e['kind']=='peers' and (e['seed']==0 or e['population']<=8))
    carry(lambda e:e['cohort']=='allocation')
    carry(lambda e:e['kind']=='peers')
    assert not backlog, 'Unscheduled continuation treatment'
    transport((2,3,4),base.CASES[:2],daytime.CAPS)
    transport((0,1,2),base.CASES[2:],(8192,),WORKFLOWS[1:],'transport-transfer')
    for i,e in enumerate(entries):
        e['id']=f'{i:04d}-{e["cohort"]}-{e["model_key"]}-{e["case"]}-s{e["seed"]}'
    return entries


def freeze(state, previous_state, restore_at, recovery_control):
    previous=read(previous_state/'plan.json')
    old_host=read(previous_state/'host-status.json')
    if not old_host.get('simulation_resumed'):
        raise RuntimeError('Previous simulation recovery must be verified before starting another campaign')
    control=read(recovery_control/'host-status.json')
    if not control.get('simulation_resumed') or not control.get('supervisor_pause_acknowledged'):
        raise RuntimeError('The live maintenance acknowledgement/recovery control must pass before launch')
    if 'clean exit during intentional PAUSE; not counting as a failure' not in (SIM/'supervise_collision.sh').read_text():
        raise RuntimeError('The simulation supervisor maintenance fix is missing')
    completed={e['id'] for e in previous['entries'] if (previous_state/'runs'/e['id']/'done.json').exists()}
    daytime.freeze(state)
    plan=read(state/'plan.json')
    # Orchestration changes are declared. Model/task/judge/editor inputs must stay matched.
    old,new=previous['inputs'],plan['inputs']
    for key in ('runtime_sha256','manifests'):
        if old['base'][key]!=new['base'][key]:raise ValueError('Continuation changed runtime or task inputs')
    for key in ('expanded','extra_files','relay_reference','contracts'):
        if old[key]!=new[key]:raise ValueError('Continuation changed fixture, judge or evidence inputs')
    for key,value in old['base']['study_sources'].items():
        if key.startswith('research/expanded/') and new['base']['study_sources'].get(key)!=value:
            raise ValueError('Continuation changed an expanded study implementation')
    entries=schedule(previous,completed)
    for e in entries:
        if e.get('public_evidence')=='contracts':e['manifest']=str(state/'contracts/suite.json')
    if restore_at.tzinfo is None:raise ValueError('The restoration deadline needs a time zone')
    plan.update({'campaign_type':'overnight_followup','title':'Overnight follow-up, December 20–21',
                 'timer_prefix':'overnight-followup','worker_script':str(Path(__file__).resolve()),
                 'stop_at':(restore_at-timedelta(minutes=25)).isoformat(),
                 'watchdog_at':(restore_at-timedelta(minutes=20)).isoformat(),
                 'review_at':restore_at.isoformat(),'restore_by':restore_at.isoformat(),
                 'entries':entries,'previous_campaign':{'state':str(previous_state),
                    'campaign_id':previous['campaign_id'],'plan_sha256':base.sha((previous_state/'plan.json').read_bytes()),
                    'completed':len(completed),'uncompleted':len(previous['entries'])-len(completed)},
                 'simulation_control_sha256':{name:base.sha((SIM/name).read_bytes()) for name in
                                              ('supervise_collision.sh','run_wrapper.sh','validate_snapshot.py')},
                 'live_recovery_control':{'state':str(recovery_control),
                                          'status_sha256':base.sha((recovery_control/'host-status.json').read_bytes())}})
    plan['questions']=[
        'Primary: structured-edit versus constrained-edit at six per-call caps, paired task/seed/input/permissions; only backend schema enforcement differs.',
        'Range blocks versus JSON line operations share source visibility and permissions; baseline is a separate bundle/control comparison.',
        'Finish every unfinished daytime allocation/population treatment with fresh inference and preserved prior interruption costs.',
        'Repeat public note calibration before admitting remaining populations; retain invalidity and role coverage separately from full-task success.',
        'Transfer the line-edit formats across the remaining five existing Python fixtures at 8192 tokens; these are development tasks, not held-out repositories.']
    plan['notes'] += [
        'Transport cap grid: two milestone tasks, five seeds, four workflows, six caps; one call and common 900-second ceiling.',
        'Structured-edit and constrained-edit use identical prompts, source excerpts and edit permissions; the latter requests the existing JSON schema. No schema is newly authored from judge failures.',
        'Baseline has different source presentation and edit permissions. Do not label baseline versus line editing a pure decoding ablation.',
        'Continuation rows are fresh assignments in a new campaign. Prior interrupted work remains charged in the prior journals, not retried at zero historical cost.',
        'The daytime recovery deadline was missed because the supervisor counted planned clean stops as failures. It was repaired and live recovery tested before this launch.',
        'The supervisor must acknowledge PAUSE before tests. Recovery requires three observations of the running solver child; legitimate halt markers are preserved.']
    save(state/'plan.json',plan)
    return {'queued':len(entries),'cohorts':dict(Counter(e['cohort'] for e in entries))}


def checks():
    old={'campaign_id':'offline','entries':daytime.schedule()}
    completed={e['id'] for e in old['entries'][:690]}
    entries=schedule(old,completed)
    assert len(entries)==439,len(entries)
    assert Counter(e['cohort'] for e in entries)=={'transport-cap':240,'transport-transfer':45,
           'peer-interface':4,'allocation':114,'population':32,'binding-canary':4}
    carried=[e for e in entries if 'continuation' in e]
    assert len(carried)==150 and len({e['continuation']['entry_id'] for e in carried})==150
    # All line formats apply the authored repair and replay through the normal judge.
    with tempfile.TemporaryDirectory(prefix='night-transport-controls-') as tmp:
        state=Path(tmp);(state/'repo').mkdir();(state/'repo/core.py').write_text('VALUE = 1\n')
        spec={'version':1,'cases':[{'id':'transport','repo':'repo','task':'Set VALUE to two.',
              'verify':['{python}','-c','from core import VALUE; assert VALUE == 2'],
              'accept':['{python}','-c','from core import VALUE; assert VALUE == 2'],
              'regression':['{python}','-c','import core; assert isinstance(core.VALUE,int)']}]}
        manifest=state/'suite.json';save(manifest,spec)
        class Authored:
            def __init__(self,strategy):self.strategy=strategy;self.schema=None;self.messages=None
            def complete(self,messages,limit,timeout,seed):
                self.messages=messages
                if self.strategy=='baseline':text=json.dumps([{'path':'core.py','old':'VALUE = 1','new':'VALUE = 2'}])
                elif self.strategy=='range-repair':text='<<<REPLACE core.py:1-1>>>\nVALUE = 2\n<<<END>>>'
                else:text=json.dumps({'edits':[{'operation':'splice','path':'core.py','line':1,'count':1,'text':'VALUE = 2\n'}]})
                return Reply(text,output_tokens=20,finish_reason='stop')
            def complete_structured(self,messages,limit,timeout,seed,schema):
                self.schema=schema;return self.complete(messages,limit,timeout,seed)
        clients={}
        for strategy in WORKFLOWS:
            client=Authored(strategy);clients[strategy]=client
            report=evaluate(manifest,strategy,Budget(attempts=1,output_tokens=8192,seconds=30),0,
                            lambda:base.AuditedBackend(client,state/(strategy+'.jsonl')),'deployment','authored',trace=True)
            assert report['cases'][0]['success'],report
            replay=evaluate(manifest,strategy,Budget(attempts=1,output_tokens=8192,seconds=30),0,
                            None,'replay',None,replay_report=report)
            assert replay['cases'][0]['success']
        assert clients['structured-edit'].messages==clients['constrained-edit'].messages
        assert clients['structured-edit'].schema is None and clients['constrained-edit'].schema is not None
        a,b=(json.loads((state/(name+'.jsonl')).read_text()) for name in ('structured-edit','constrained-edit'))
        assert a['messages_sha256']==b['messages_sha256']
        assert a['schema_sha256'] is None and b['schema_sha256'] is not None
    return {'evidence':'authored_controls','queued':len(entries),'continued':len(carried),
            'checks':['exact continuation coverage','paired free/constrained prompts','all four authored transports','independent judge and replay']}


def main():
    os.umask(0o077);p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state',type=Path);p.add_argument('--previous-state',type=Path)
    p.add_argument('--recovery-control',type=Path)
    p.add_argument('--restore-at');p.add_argument('--freeze',action='store_true');p.add_argument('--launch',action='store_true')
    p.add_argument('--run-one',type=int);p.add_argument('--summarize',action='store_true');p.add_argument('--check-controls',action='store_true')
    a=p.parse_args()
    if a.state:a.state=a.state.resolve()
    if a.check_controls:r=checks()
    elif a.run_one is not None:r=daytime.run_one(a.state,a.run_one)
    elif a.launch or a.freeze:
        restore=datetime.fromisoformat(a.restore_at);prior=a.previous_state.resolve();control=a.recovery_control.resolve()
        if a.launch:
            from launch_daytime import launch
            r=launch(a.state,lambda state:freeze(state,prior,restore,control))
        else:r=freeze(a.state,prior,restore,control)
    else:r=daytime.summarize(a.state)
    print(json.dumps(r,indent=2))


if __name__=='__main__':main()
