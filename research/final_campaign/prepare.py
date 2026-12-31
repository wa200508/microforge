"""Freeze public workspaces and separately mounted judges; validate authored controls."""
import argparse
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import uuid
from datetime import datetime, timedelta, timezone
import subprocess

# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from research.final_campaign.study import ROOT, MODELS, MODEL_ROOT, schedule, source_inputs, asset_inputs
from research.runtime.jsonio import read, save, sha
from research.runtime.local import SIMULATION_DIR, LLAMA_COMPOSE

from microforge.workspace import snapshot, parse_edits
from microforge.bench import digest, read_support
from research.final_campaign.study import judge

CASES = ('delayed-retry', 'lease-api', 'access-policy', 'checkpoint-upgrade',
         'partial-refunds', 'release-history', 'earth-models')


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def public_case(out,manifest,case,reference):
    original=manifest.parent;spec=read(manifest);folder=out/case['id'];folder.mkdir()
    shutil.copytree(original/case['repo'],folder/'repo',ignore=shutil.ignore_patterns('__pycache__','.git'))
    shutil.copytree(original/'support',folder/'support',ignore=shutil.ignore_patterns('__pycache__'))
    c=case.copy();c.pop('replay',None);c['repo']='repo'
    argv=[]
    public_files=[]
    for value in case['verify']:
        if value=='{python}':value='python3'
        elif value.startswith('{support}/'):
            name=value.removeprefix('{support}/');value='_microforge_public/'+name
            # Only declared public checks and their public dependencies enter inference.
            public_files=['public_checks.py','contract_checks.py','lease_operation_checks.py']
            for name in public_files:
                source=original/'support'/name
                if source.exists():
                    target=folder/'repo/_microforge_public'/name;target.parent.mkdir(exist_ok=True);shutil.copy2(source,target)
        argv.append(value)
    wrapper='import subprocess\nraise SystemExit(subprocess.call('+repr(argv)+'))\n'
    (folder/'repo/_microforge_verify.py').write_text(wrapper)
    c['verify']=['{python}','_microforge_verify.py']
    result={'version':1,'group':'architecture-validation','support_files':spec['support_files'],'cases':[c]}
    save(folder/'manifest.json',result)
    stock=snapshot(folder/'repo');ref=stock|reference
    save(folder/'reference.private.json',{k:[base64.b64encode(v[0]).decode(),v[1]] for k,v in reference.items()})
    support=read_support(folder,spec['support_files'])
    controls={'stock':judge(stock,folder,c,support),'reference':judge(ref,folder,c,support)}
    if controls['stock']['accept']=='passed' or controls['stock']['regression']!='passed':
        raise ValueError('Invalid stock control: '+case['id']+' '+str(controls))
    if any(v!='passed' for v in controls['reference'].values() if v is not None):
        raise ValueError('Invalid reference control: '+case['id']+' '+str(controls))
    return {'manifest':str(folder/'manifest.json'),'snapshot_sha256':digest(stock),
            'reference_sha256':digest(ref),'controls':controls,'public_dependencies':public_files}


def prepare(state):
    state.mkdir(mode=0o700,parents=True,exist_ok=False);assets=state/'assets';assets.mkdir()
    sys.path.insert(0,str(ROOT/'research/engineering-cycle'))
    from prepare_feedback import prepare as feedback
    engineering=state/'staging-engineering'
    manifest=feedback(ROOT/'benchmarks/engineering',engineering,contracts=True,lease_operation_checks=True)
    cases={}
    for case in read(manifest)['cases']:
        if case['id'] not in CASES:continue
        files=snapshot(engineering/case['repo']);reference={}
        for row in case['replay']:
            reference.update(parse_edits(row['text'],files|reference,permissive=True))
        cases[case['id']]=public_case(assets,manifest,case,reference)
    transfer=module('transfer_stage',ROOT/'research/transfer/stage.py');upstream=state/'staging-upstream'
    cache=Path.home()/'.cache/microforge/upstream-archives';transfer.stage(upstream,cache)
    for name,spec in transfer.CASES.items():
        manifest=upstream/name/'manifest.json';case=read(manifest)['cases'][0]
        ref=transfer.checkout(name,spec,'reference',cache,state/('reference-'+name))
        cases[case['id']]=public_case(assets,manifest,case,snapshot(ref))
    for name in ('quarry-recovery','relay-plugins'):
        manifest=ROOT/'benchmarks/expanded'/(name+'.json');case=read(manifest)['cases'][0]
        cases[name]=public_case(assets,manifest,case,snapshot(ROOT/'benchmarks/expanded/references'/name))
    # Staging references are not needed by inference or the final judges.
    for p in (engineering,upstream,state/'reference-attrs',state/'reference-click'):shutil.rmtree(p)
    models={}
    for key,spec in MODELS.items():
        path=MODEL_ROOT/spec['file']
        with path.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
        if actual!=spec['sha256']:raise ValueError('WEIGHT_CHECKSUM_MISMATCH: '+key)
        models[key]=dict(spec,weights=str(path))
    entries=schedule(cases);now=datetime.now(timezone.utc)
    hard_stop=now+timedelta(seconds=sum(e['worker_seconds']*2 for e in entries)+86400)
    sim=SIMULATION_DIR
    compose=LLAMA_COMPOSE
    plan={'schema':1,'campaign_type':'final_architectures','campaign_id':str(uuid.uuid4()),'created_at':now.isoformat(),
          'state':str(state),'source_base':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
          'source_inputs':source_inputs(),'asset_inputs':asset_inputs(state),'cases':cases,'models':models,
          'endpoint':'http://127.0.0.1:11434/v1','entries':entries,'stop_at':hard_stop.isoformat(),
          'simulation_control_sha256':{name:sha((sim/name).read_bytes()) for name in ('supervise_collision.sh','run_collision.sh','run_wrapper.sh','validate_snapshot.py')},
          'compose':str(compose),'compose_sha256':sha(compose.read_bytes()),
          'server_image':subprocess.check_output(['docker','inspect','llama-cpp','--format','{{.Image}}'],text=True).strip(),
          'original_server':json.loads(subprocess.check_output(['docker','inspect','llama-cpp','--format','{{json .Config.Cmd}}'],text=True)),
          'original_environment_sha256':sha(subprocess.check_output(['docker','inspect','llama-cpp','--format','{{json .Config.Env}}'])),
          'worker_script':str(ROOT/'research/final_campaign/study.py')}
    save(state/'plan.json',plan)
    print(json.dumps({'state':str(state),'assignments':len(entries),'cases':list(cases),'controls':'passed'}))
    return plan


if __name__=='__main__':
    import os
    os.umask(0o077);p=argparse.ArgumentParser();p.add_argument('--state',type=Path,required=True);a=p.parse_args();prepare(a.state.resolve())
