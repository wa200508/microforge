"""Finite, paired architecture campaign. No private judge enters inference."""
import argparse
import base64
from collections import Counter, defaultdict
from dataclasses import asdict
from functools import partial
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from urllib.request import Request, urlopen
import uuid

ROOT = Path(__file__).resolve().parents[2]
if not __package__:
    sys.path.insert(0, str(ROOT))
from research.runtime.jsonio import read, save, sha
from research.runtime.native_tools import Limits, ToolReply, PROBE
from research.runtime import native_tools, isolation
from microforge.agent import Budget
from microforge.bench import digest, evaluate, read_support
from microforge.retrieval import section_context
from microforge.workspace import snapshot, parse_json
from research.final_campaign import isolate

command = partial(native_tools.command, sandbox_factory=isolate.sandbox)
phase = partial(native_tools.phase, command_runner=command)
challenge = partial(native_tools.challenge, command_runner=command)
probe_result = partial(native_tools.probe_result, command_runner=command)
judge = partial(isolation.judge, sandbox_factory=isolate.sandbox)

MODEL_ROOT = Path.home()/'.cache/microforge/models'
MODELS = {
 'qwen4': {'model':'final-qwen3-4b','file':'Qwen3-4B-Q4_K_M.gguf','repo':'Qwen/Qwen3-4B-GGUF',
           'revision':'bc640142c66e1fdd12af0bd68f40445458f3869b','sha256':'7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5','gpu_layers':99,'role':'small'},
 'qwen8': {'model':'final-qwen3-8b','file':'Qwen3-8B-Q4_K_M.gguf','repo':'Qwen/Qwen3-8B-GGUF',
           'revision':'7c41481f57cb95916b40956ab2f0b139b296d974','sha256':'d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785','gpu_layers':99,'role':'small'},
 'qwen32':{'model':'final-qwen3-32b','file':'Qwen3-32B-Q4_K_M.gguf','repo':'Qwen/Qwen3-32B-GGUF',
           'revision':'938a7432affaec9157f883a87164e2646ae17555','sha256':'efd971561896866f0e910cce52761ca77b1b138090c7f15fe284676d57d1f689','gpu_layers':28,'role':'reference'},
}
ARCHITECTURES=('plain','briefing','obligations','candidates','self_review','peer_review',
               'hierarchy','private_team','shared_team','typed_edits')
SEEDS=(11,29,47)
BUDGETS=(16384,8192,32768)
SYSTEM=('Work on the software task in /work. Use bash to inspect public source and documentation, '
        'make the requested code change and run python3 _microforge_verify.py. Deliver working files, '
        'not just advice. Keep supplied documentation and public checks unchanged. Hidden acceptance '
        'checks are unavailable. Use complete, reasonably small tool commands.')
SHELL={'type':'function','function':{'name':'bash','description':'Read, edit and test files in /work.',
        'parameters':{'type':'object','properties':{'command':{'type':'string'}},
                      'required':['command'],'additionalProperties':False}}}
PLAN_SCHEMA={'type':'object','properties':{'obligations':{'type':'array','items':{'type':'string'},'maxItems':12},
 'steps':{'type':'array','maxItems':3,'items':{'type':'object','properties':{'goal':{'type':'string'},
 'files':{'type':'array','items':{'type':'string'}}},'required':['goal','files'],'additionalProperties':False}}},
 'required':['obligations','steps'],'additionalProperties':False}


def append(path, row):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a') as f:
        f.write(json.dumps(row)+'\n');f.flush();os.fsync(f.fileno())


def lines(path):
    if not path.exists():return []
    return [json.loads(line) for line in path.read_text().splitlines(keepends=True) if line.endswith('\n')]


def pack(messages, maximum=50000):
    """Retain instructions and recent complete assistant/tool exchanges."""
    first=next((i for i,m in enumerate(messages) if m['role']=='assistant'),len(messages))
    head=messages[:first];blocks=[]
    for m in messages[first:]:
        if m['role']=='tool' and blocks:blocks[-1].append(m)
        else:blocks.append([m])
    used=len(json.dumps(head));tail=[]
    for block in reversed(blocks):
        size=len(json.dumps(block))
        if used+size>maximum:continue
        tail.insert(0,block);used+=size
    return head+[m for b in tail for m in b],len(blocks)-len(tail)


class Ledger:
    def __init__(self,path,budget):self.path,self.budget=path,budget
    def totals(self):
        rows=lines(self.path);started={r['id']:r for r in rows if r['state']=='started'}
        settled={r['id']:r for r in rows if r['state'] in ('returned','error')}
        result=Counter();unknown=0
        for key,s in started.items():
            r=settled.get(key,{});n=r.get('output_tokens')
            result['charged_tokens']+=n if n is not None else s['limit']
            result['known_output_tokens']+=n or 0;unknown+=n is None
            result['calls']+=1;result['backend_errors']+=r.get('state')=='error'
            result['input_tokens']+=r.get('input_tokens') or 0
            result['processed_input_tokens']+=r.get('processed_input_tokens') or 0
            result['unknown_input_requests']+=r.get('input_tokens') is None
            result['unknown_processed_input_requests']+=r.get('processed_input_tokens') is None
        for r in rows:
            if r['state']=='shared_charge':
                for key,value in r['totals'].items():result[key]+=value
        result['unknown_requests']+=unknown
        return dict(result)
    @property
    def remaining(self):return max(0,self.budget-self.totals().get('charged_tokens',0))
    def shared(self,identity,totals):
        if not any(r.get('shared_id')==identity for r in lines(self.path)):
            append(self.path,{'state':'shared_charge','shared_id':identity,'totals':totals})


class Backend:
    def __init__(self,plan,e,ledger,tools=True,thinking=True):
        self.plan,self.e,self.ledger,self.tools,self.thinking=plan,e,ledger,tools,thinking
    def complete(self,messages,limit,timeout,seed):return self.request(messages,limit,timeout,seed)
    def complete_structured(self,messages,limit,timeout,seed,schema):
        return self.request(messages,limit,timeout,seed,schema)
    def request(self,messages,limit,timeout,seed,schema=None):
        cap=min(limit,8192,self.ledger.remaining)
        if cap<=0:raise ValueError('ASSIGNMENT_BUDGET_EXHAUSTED')
        packed,dropped=pack(messages)
        body={'model':self.plan['models'][self.e['model_key']]['model'],'messages':packed,
              'max_tokens':cap,'seed':seed,'temperature':0.6,'top_p':0.95,'stream':False,
              'chat_template_kwargs':{'enable_thinking':self.thinking}}
        if schema is not None:body['response_format']={'type':'json_schema','json_schema':{'name':'contract','strict':True,'schema':schema}}
        elif self.tools:body.update(tools=[SHELL],tool_choice='auto')
        identity=str(uuid.uuid4());started=time.monotonic()
        append(self.ledger.path,{'state':'started','id':identity,'limit':cap,'seed':seed,
               'messages_sha256':sha(json.dumps(packed,sort_keys=True).encode()),
               'schema_sha256':sha(json.dumps(schema,sort_keys=True).encode()) if schema else None,
               'dropped_exchanges':dropped})
        try:
            request=Request(self.plan['endpoint']+'/chat/completions',json.dumps(body).encode(),{'Content-Type':'application/json'})
            with urlopen(request,timeout=min(timeout,3600)) as response:data=json.loads(response.read(4_000_001))
            choice=data['choices'][0];message=choice['message'];usage=data.get('usage') or {};timings=data.get('timings') or {}
            reply=ToolReply(text=message.get('content') or '',input_tokens=usage.get('prompt_tokens'),
                  output_tokens=usage.get('completion_tokens'),processed_input_tokens=timings.get('prompt_n'),
                  prompt_seconds=timings.get('prompt_ms',0)/1000,finish_reason=choice.get('finish_reason'),
                  calls=tuple(message.get('tool_calls') or ()))
            append(self.ledger.path,{'state':'returned','id':identity,'seconds':time.monotonic()-started,
                   'input_tokens':reply.input_tokens,'output_tokens':reply.output_tokens,
                   'processed_input_tokens':reply.processed_input_tokens,'finish_reason':reply.finish_reason})
            return reply
        except Exception as exc:
            append(self.ledger.path,{'state':'error','id':identity,'error_type':type(exc).__name__,
                                    'seconds':time.monotonic()-started})
            raise


def protect(candidate,original,keep_probe=False):
    candidate=candidate.copy()
    for name,value in original.items():
        if name.endswith('.md') or name=='smoke.py' or name.startswith('_microforge_'):candidate[name]=value
    if not keep_probe:candidate.pop(PROBE,None)
    return candidate


def briefing(files,task):
    source={k:v for k,v in files.items() if not k.startswith('_microforge_') and k!='smoke.py'}
    return section_context(source,task,8000)


def run_architecture(plan,e,directory,manifest):
    spec=read(manifest);case=next(c for c in spec['cases'] if c['id']==e['case']);root=manifest.parent
    original=snapshot(root/case['repo']);support=read_support(root,spec.get('support_files',[]))
    ledger=Ledger(directory/'requests.private.jsonl',e['tokens']);backend=Backend(plan,e,ledger)
    base=[{'role':'system','content':SYSTEM},{'role':'user','content':case['task']}]
    phases=[]
    def work(name,files,messages,allocation=None,seed_offset=0,keep_probe=False):
        row,candidate=phase(directory/name,files,backend,messages,e['seed']+seed_offset,
                            Limits(max(1,min(allocation or ledger.remaining,ledger.remaining)),21600,48))
        phases.append({'name':name,'state':row['state'],'candidate_sha256':digest(candidate)})
        return row,protect(candidate,original,keep_probe)
    def public(files):
        from microforge.workspace import staged
        with staged(files) as folder:return command(folder,'python3 _microforge_verify.py',60)
    def task_packet(text):return [*base,{'role':'user','content':text}]
    arm=e['architecture'];candidate=original
    if arm=='plain':
        _,candidate=work('engineer',original,task_packet('Implement the complete task.'))
    elif arm=='briefing':
        _,candidate=work('engineer',original,task_packet('Starting source excerpts:\n'+briefing(original,case['task'])+'\nImplement the complete task.'))
    elif arm in ('obligations','hierarchy'):
        planner_path=directory/'plan.private.json'
        if planner_path.exists():proposal=read(planner_path)
        else:
            reply=backend.complete_structured(task_packet('Derive checkable obligations and at most three implementation steps from the public task and source. '
                   'Name files for each step. Do not invent facts.\n'+briefing(original,case['task'])),min(4096,e['tokens']//4),21600,e['seed'],PLAN_SCHEMA)
            proposal=parse_json(reply.text,permissive=False)
            if not isinstance(proposal,dict) or not isinstance(proposal.get('steps'),list) or not isinstance(proposal.get('obligations'),list):
                raise ValueError('INVALID_MANAGER_CONTRACT')
            save(planner_path,proposal)
        if arm=='obligations':
            _,candidate=work('engineer',original,task_packet('Check this proposed obligation list against the task, then implement:\n'+json.dumps(proposal)))
        else:
            steps=proposal.get('steps',[])[:3]
            for i,step in enumerate(steps):
                if ledger.remaining<256:break
                _,candidate=work(f'worker-{i}',candidate,task_packet('You are the implementation worker for this manager-assigned step. '
                   'Complete the step without breaking prior work.\n'+json.dumps(step)+'\nObligations:\n'+json.dumps(proposal.get('obligations',[]))),
                   max(256,ledger.remaining//(len(steps)-i+1)),i*100)
            if ledger.remaining>=256:
                outcome=public(candidate)
                _,candidate=work('integrate',candidate,task_packet('Integrate and finish the complete task. Public result:\n'+outcome.output),seed_offset=400)
    elif arm=='candidates':
        last=original
        for i in range(4):
            if ledger.remaining<256:break
            _,last=work(f'candidate-{i}',original,task_packet('Propose and implement one complete solution independently.'),
                       max(256,ledger.remaining//(4-i)),i*100)
            if public(last).status=='passed':candidate=last;break
        else:candidate=last
        if candidate==original:candidate=last
    elif arm in ('self_review','peer_review'):
        key=f'{e["model_key"]}-{e["case"]}-{e["seed"]}-{e["tokens"]}'
        shared=Path(plan['state'])/'shared-drafts'/key
        shared_ledger=Ledger(shared/'requests.private.jsonl',e['tokens']//2)
        shared_backend=Backend(plan,e,shared_ledger)
        draft,first=phase(shared/'draft',original,shared_backend,task_packet('Implement the complete task.'),
                           e['seed'],Limits(e['tokens']//2,21600,24))
        ledger.shared(key,shared_ledger.totals());first=protect(first,original)
        history=draft['transcript'] if arm=='self_review' else base
        review,reviewed=work('review',first,[*history,{'role':'user','content':
          'Review this candidate against the public task. Produce relay_probe.py only if it is an executable assertion '
          'that fails on a concrete defect. Do not edit application files.'}],e['tokens']//6,100,keep_probe=True)
        script,observed=challenge(first,reviewed)
        revision=first.copy();packet='Complete the task and fix defects. '
        if script is not None:
            revision[PROBE]=script;packet+='The independent public probe failed:\n'+observed['output']
        else:packet+='No failing assertion probe was admitted.'
        _,candidate=work('revise',revision,[*draft['transcript'],{'role':'user','content':packet}],seed_offset=200)
        reference=original|{k:(base64.b64decode(v[0]),v[1]) for k,v in read(root/'reference.private.json').items()}
        phases.append({'name':'counterexample','admitted':script is not None,
                       'passes_final':probe_result(candidate,script)['status']=='passed' if script else None,
                       'passes_authored_reference':probe_result(reference,script)['status']=='passed' if script else None})
    elif arm in ('private_team','shared_team'):
        notes=[];choices=[]
        for i in range(4):
            if ledger.remaining<256:break
            shared='\nEarlier worker notes:\n'+json.dumps(notes)[-12000:] if arm=='shared_team' else ''
            _,proposal=work(f'worker-{i}',original,task_packet('Independently investigate and implement the task. '
                           'Use public checks to test your proposal.'+shared),max(256,ledger.remaining//(5-i)),i*100)
            check=public(proposal)
            from microforge.workspace import patch_for
            patch=patch_for(original,{k:v for k,v in proposal.items() if original.get(k)!=v})
            notes.append({'worker':i,'public':check.status,'feedback':check.output[-2000:],'patch':patch[:10000]});choices.append(proposal)
        start=next((f for f in choices if public(f).status=='passed'),original)
        if ledger.remaining>=256:
            _,candidate=work('integrate',start,task_packet('Use these fallible worker findings to finish the complete task. '
                                  'Verify claims against the source and public tests.\n'+json.dumps(notes)[-24000:]),seed_offset=500)
        else:candidate=start
    elif arm=='typed_edits':
        from unittest.mock import patch
        from microforge.agent import run as agent_run
        from microforge.workspace import Check, check_command, staged
        typed_backend=Backend(plan,e,ledger,tools=False)
        def checked(files,argv,timeout):
            with staged(protect(files,original)) as folder:
                r=check_command(folder,[*isolate.sandbox(folder),'--',*argv],timeout)
                return Check(r.status,r.output)
        with patch('microforge.agent.verify',checked):
            r=agent_run(original,case['task'],typed_backend,['python3','_microforge_verify.py'],'constrained-edit',
                        Budget(attempts=4,context_chars=16000,output_tokens=e['tokens'],seconds=21600,check_seconds=60),
                        e['seed'],permissive_json=True,permissive_blocks=True)
        candidate=protect(original|r.changed,original)
        phases.append({'name':'typed_edits','state':r.status,'events':r.events})
    else:raise ValueError('Unknown architecture')
    checks=judge(candidate,root,case,support)
    changed=[k for k in candidate.keys()|original.keys() if candidate.get(k)!=original.get(k)]
    save(directory/'candidate.private.json',{'files':{k:[v[0].decode('utf-8',errors='replace'),v[1]] for k,v in candidate.items() if k in changed}})
    return {'success':bool(changed) and checks['accept']=='passed' and checks['regression'] in (None,'passed'),
            'checks':checks,'changed_files':changed,'candidate_sha256':digest(candidate),'phases':phases,'resources':ledger.totals()}


def schedule(cases):
    result=[]
    for seed in SEEDS:
        for budget in BUDGETS:
            for model in ('qwen32','qwen4','qwen8'):
                for case in cases:
                    methods=['plain'] if model=='qwen32' else list(ARCHITECTURES)
                    random.Random(seed+budget+len(result)).shuffle(methods)
                    for arm in methods:
                        result.append({'kind':'repair','cohort':'architecture','case':case,'model_key':model,
                                       'architecture':arm,'seed':seed,'tokens':budget,'worker_seconds':22000})
    # Separate fixed-work population study; enough turns to inspect every role even at N=1.
    for model in ('qwen4','qwen8'):
        for seed in SEEDS:
            for population in (1,2,4,8,16,32):
                for mode in ('private','immediate','intermittent'):
                    result.append({'kind':'peers','cohort':'peer-memory','case':'lendline','model_key':model,
                                   'seed':seed,'population':population,'rounds':64//population,'mode':mode,
                                   'tokens_per_turn':1024,'worker_seconds':64*120+300})
    # Predeclared early coverage, independent of scores; every row still runs once.
    priorities=[]
    for model in ('qwen32','qwen4','qwen8'):
        priorities += [e for e in result if e['kind']=='repair' and e['model_key']==model and e['case']=='delayed-retry'
                       and e['architecture']=='plain' and e['seed']==11 and e['tokens']==16384]
    for model in ('qwen4','qwen8'):
        priorities += [e for e in result if e['kind']=='repair' and e['model_key']==model and e['case']=='delayed-retry'
                       and e['architecture']!='plain' and e['seed']==11 and e['tokens']==16384]
    priorities += [e for e in result if e['kind']=='peers' and e['seed']==11 and e['population']==1]
    result=priorities+[e for e in result if e not in priorities]
    for i,e in enumerate(result):e['id']=f'{i:05d}-{e["model_key"]}-{e["case"]}-{e.get("architecture",e.get("mode"))}-s{e["seed"]}'
    return result


def run_one(state,index):
    plan=read(state/'plan.json');e=plan['entries'][index];directory=state/'runs'/e['id'];directory.mkdir(parents=True,exist_ok=True)
    if (directory/'done.json').exists():return read(directory/'done.json')
    if source_inputs()!=plan['source_inputs']:raise ValueError('FROZEN_SOURCE_CHANGED')
    if asset_inputs(state)!=plan['asset_inputs']:raise ValueError('FROZEN_ASSETS_CHANGED')
    started=time.monotonic()
    ledger=Ledger(directory/'requests.private.jsonl',e.get('tokens',e.get('tokens_per_turn',1024)*64))
    if e['kind']=='repair':result=run_architecture(plan,e,directory,Path(plan['cases'][e['case']]['manifest']))
    else:
        from research.expanded import swarm_peers
        profile={'model':plan['models'][e['model_key']]['model'],'seed':e['seed'],'evidence':'deployment',
                 'weight_sha256':plan['models'][e['model_key']]['sha256'],'endpoint':plan['endpoint'],'api':'openai'}
        report=swarm_peers.run(directory/'peers',e['mode'],e['population'],e['rounds'],
                               Backend(plan,e,ledger,tools=False,thinking=False),profile=profile,
                               tokens=1024,seconds=120,progress=True)
        report['original_evidence_label']=report['evidence'];report['evidence']='fresh_deployment';save(directory/'peers-report.json',report)
        result={'success':report['outcomes']['final']['judge']['success'],'roles':len(report['outcomes']['final']['correct_roles']),
                'valid_notes':len(report['valid_notes']),'scheduled_turns':64,'cooperation':report['cooperation'],
                'resources':ledger.totals(),'checks':report['outcomes']['final']['judge']}
    r=result['resources'];result.update(inference_calls=r.get('calls',0),output_tokens=None if r.get('unknown_requests') else r.get('known_output_tokens',0),
                                      backend_errors=r.get('backend_errors',0),seconds=time.monotonic()-started)
    done={'entry':e,'result':result,'evidence':'fresh_deployment'};save(directory/'done.json',done);return done


def source_inputs():
    names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    return {name:sha((ROOT/name).read_bytes()) for name in names if name and (ROOT/name).is_file()}


def asset_inputs(state):
    return {str(p.relative_to(state)):sha(p.read_bytes()) for p in sorted((state/'assets').rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts}


def partial_resources(state,e,folder):
    ledger=Ledger(folder/'requests.private.jsonl',e.get('tokens',65536));totals=Counter(ledger.totals())
    if e.get('architecture') in ('self_review','peer_review'):
        identity=f'{e["model_key"]}-{e["case"]}-{e["seed"]}-{e["tokens"]}'
        if not any(r.get('shared_id')==identity for r in lines(ledger.path)):
            totals.update(Ledger(state/'shared-drafts'/identity/'requests.private.jsonl',e['tokens']//2).totals())
    return dict(totals)


def summarize(state):
    plan=read(state/'plan.json');records=[];errors=[];pending=[];incomplete=[];groups=defaultdict(Counter)
    for e in plan['entries']:
        folder=state/'runs'/e['id']
        if (folder/'done.json').exists():
            d=read(folder/'done.json');records.append(d);r=d['result']
            key=(e['cohort'],e['model_key'],e.get('architecture',e.get('mode')),e.get('tokens',e.get('population')))
            g=groups[key];g['completed']+=1;g['passed']+=bool(r['success']);g['calls']+=r.get('inference_calls',0)
            g['known_tokens']+=r.get('output_tokens') or 0;g['unknown_token_rows']+=r.get('output_tokens') is None
        elif (folder/'terminal-error.json').exists():
            errors.append({'entry':e,'error':read(folder/'terminal-error.json'),'resources':partial_resources(state,e,folder)})
        else:
            pending.append(e['id']);resources=partial_resources(state,e,folder)
            if resources.get('calls'):incomplete.append({'entry':e,'resources':resources})
    by_key={(d['entry']['model_key'],d['entry']['architecture'],d['entry']['case'],d['entry']['seed'],d['entry']['tokens']):d
            for d in records if d['entry']['kind']=='repair'}
    paired=[]
    for model in ('qwen4','qwen8'):
        for arm in ARCHITECTURES:
            for budget in sorted(BUDGETS):
                differences=defaultdict(list);wins=losses=ties=0;infrastructure=0
                for case in plan['cases']:
                    for seed in SEEDS:
                        small=by_key.get((model,arm,case,seed,budget));ref=by_key.get(('qwen32','plain',case,seed,budget))
                        if not small or not ref:continue
                        if small['result'].get('backend_errors') or ref['result'].get('backend_errors'):
                            infrastructure+=1;continue
                        delta=int(small['result']['success'])-int(ref['result']['success'])
                        family='engineering' if case in ('delayed-retry','earth-models','access-policy','lease-api','release-history','partial-refunds','checkpoint-upgrade') else case
                        differences[family].append(delta);wins+=delta==1;losses+=delta==-1;ties+=delta==0
                # Equal weight to five source families; seed repeats are not independent repositories.
                means={k:sum(v)/len(v) for k,v in differences.items()};interval=None
                if len(means)>=2:
                    rng=random.Random(733);values=list(means.values());boots=sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(4000))
                    interval=[boots[100],boots[3899]]
                paired.append({'model':model,'architecture':arm,'tokens':budget,'paired_assignments':wins+losses+ties,
                               'wins':wins,'losses':losses,'ties':ties,'excluded_infrastructure_pairs':infrastructure,
                               'family_differences':means,'mean_family_difference':sum(means.values())/len(means) if means else None,
                               'exploratory_family_bootstrap_95':interval})
    summary={'schema':1,'queued':len(plan['entries']),'completed':len(records),'errors':len(errors),'pending':len(pending),
             'completed_runs':records,'failed_runs':errors,'pending_ids':pending,
             'groups':[{'key':k,**v} for k,v in groups.items()],'paired':paired,'incomplete_runs':incomplete}
    save(state/'summary.json',summary)
    text=['# Final architecture campaign','',f'{len(records)}/{len(plan["entries"])} completed; {len(errors)} execution errors; {len(pending)} pending.','',
          'Exploratory architecture validation; repeated seeds and task variants do not establish held-out parity. Costs include failed attempts; unknown usage remains unknown.','',
          '| Cohort | Model | Approach | Budget / N | Passed / completed | Calls | Known output tokens |',
          '| --- | --- | --- | ---: | ---: | ---: | ---: |']
    for k,g in groups.items():text.append('| '+' | '.join(map(str,(*k,f'{g["passed"]}/{g["completed"]}',g['calls'],g['known_tokens'])))+' |')
    text+=['','Paired comparisons against 32B plain (same task, seed, and aggregate budget). Only pairs without backend errors enter these contrasts. '
           'Engineering fixtures form one source family; attrs, Click, Quarry and Relay form four others. Family bootstrap intervals are exploratory with only five families. '
           'Seeds do not increase the independent repository count. No owner-held test set is available.','',
           '| Small model | Approach | Budget | Paired | Wins / losses / ties | Mean family difference | Exploratory 95% interval |',
           '| --- | --- | ---: | ---: | --- | ---: | --- |']
    for row in paired:
        if not row['paired_assignments']:continue
        text.append('| '+' | '.join(map(str,(row['model'],row['architecture'],row['tokens'],row['paired_assignments'],
                    f'{row["wins"]}/{row["losses"]}/{row["ties"]}',round(row['mean_family_difference'],4),row['exploratory_family_bootstrap_95'])))+' |')
    text+=['','Budget levels are configured ceilings, not consumed work. Token totals above are known output subtotals; inspect unknown-token row counts in results.json. '
           'Per-arm costs include the shared draft in each self/peer comparison; a physically reused draft is not two physical generations. '
           'The peer-memory cohort uses 64 turns at every population and is reported separately from coding correctness. '
           'A missing or failed assignment is not a scientific failure or evidence of parity.','',
           'Completion rule: execute the frozen finite queue; never continue until a favorable result. '
           'Report budget responses as observed points with per-family outcomes. A highest-budget failure does not establish that no larger budget can work. '
           'These workflow bundles do not isolate every mechanism. Distillation, learned routing, training new weights, different quantizations and frontier-model parity remain untested.']
    incomplete_costs=Counter()
    for row in [*errors,*incomplete]:incomplete_costs.update(row['resources'])
    text+=['',f'Execution-error/incomplete assignments: {len(errors)+len(incomplete)} with logged work; '
           f'{incomplete_costs["calls"]} logical calls, {incomplete_costs["known_output_tokens"]} known output tokens, '
           f'{incomplete_costs["unknown_requests"]} unknown requests, {incomplete_costs["charged_tokens"]} conservatively charged tokens. '
           'These costs remain in the export even though the assignments cannot establish a correctness contrast.']
    (state/'report.md').write_text('\n'.join(text)+'\n')
    return summary


if __name__=='__main__':
    os.umask(0o077);p=argparse.ArgumentParser(description=__doc__);p.add_argument('--state',type=Path,required=True)
    p.add_argument('--run-one',type=int);p.add_argument('--summarize',action='store_true');a=p.parse_args();state=a.state.resolve()
    result=run_one(state,a.run_one) if a.run_one is not None else summarize(state)
    print(json.dumps({k:v for k,v in result.items() if k not in ('completed_runs','failed_runs','groups')},indent=2))
