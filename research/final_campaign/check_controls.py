"""Offline controls for accounting, all architecture paths, and unattended recovery."""
import argparse
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from research.final_campaign import study
from research.final_campaign.study import Ledger, append, read, save, ARCHITECTURES, ToolReply, run_architecture
from research.final_campaign import lifecycle
from research.final_campaign import operations



def checks(state=None):
    with tempfile.TemporaryDirectory(prefix='microforge-final-controls-') as tmp:
        folder=Path(tmp);ledger=Ledger(folder/'ledger.jsonl',100)
        append(ledger.path,{'state':'started','id':'lost','limit':60})
        assert ledger.remaining==40
        append(ledger.path,{'state':'started','id':'known','limit':30})
        append(ledger.path,{'state':'returned','id':'known','output_tokens':10,'input_tokens':8})
        assert ledger.remaining==30 and ledger.totals()['unknown_requests']==1
        ledger.shared('draft',{'charged_tokens':12,'calls':1});ledger.shared('draft',{'charged_tokens':12,'calls':1})
        assert ledger.remaining==18
        messages=[{'role':'system','content':'fixed'},{'role':'user','content':'task'}]
        for i in range(6):messages +=[{'role':'assistant','tool_calls':[{'id':str(i)}],'content':'x'*50},
                                    {'role':'tool','tool_call_id':str(i),'content':'y'*50}]
        packed,dropped=study.pack(messages,600)
        assert packed[:2]==messages[:2] and dropped
        ids={c['id'] for m in packed for c in m.get('tool_calls',[])}
        assert all(m.get('tool_call_id') in ids for m in packed if m['role']=='tool')
        plan={'entries':[]};save(folder/'plan.json',plan)
        status={'runner_pid':99999999,'runner_start':'gone','simulation_resumed':False,
                'server_override_active':True,'active_worker':None,'control':True}
        save(folder/'host-status.json',status)
        events=[]
        with (patch.object(lifecycle,'cleanup_containers'),patch.object(lifecycle.host,'PAUSE',folder/'PAUSE'),
              patch.object(lifecycle.ops,'server',side_effect=lambda *a,**k:events.append('server')),
              patch.object(lifecycle.host,'resume',side_effect=lambda *a:events.append('simulation') or {'Running':True})):
            lifecycle.guard(folder)
        assert events==['server','simulation'] and read(folder/'host-status.json')['simulation_resumed']
        save(folder/'host-status.json',status)
        events=[]
        with (patch.object(lifecycle,'cleanup_containers'),patch.object(lifecycle.host,'PAUSE',folder/'PAUSE'),
              patch.object(lifecycle.ops,'server',side_effect=RuntimeError('failed')),
              patch.object(lifecycle.host,'resume',side_effect=lambda *a:events.append('simulation') or {'Running':True})):
            try:lifecycle.recover(folder)
            except RuntimeError:pass
            else:raise AssertionError('Failed restoration hidden')
        assert events==['simulation'] and read(folder/'host-status.json')['server_override_active']
        helper=SimpleNamespace(EmailMessage=lambda:None,send_email=None)
        # An accepted completion notification is idempotent, and no email is sent while paused.
        save(folder/'host-status.json',{'simulation_resumed':False,'server_override_active':True})
        with patch.object(operations,'load_mail',side_effect=AssertionError('Premature email')):operations.notify(folder)
        save(folder/'email-sent.json',{'status':'accepted_by_smtp'})
        with (patch.object(operations,'load_mail',side_effect=AssertionError('Duplicate email')),
              patch.object(operations,'publish',return_value={}) as publish):
            operations.notify(folder);publish.assert_called_once()
        save(folder/'published.json',{'commit':'control'})
        with (patch.object(operations,'load_mail',side_effect=AssertionError('Duplicate email')),
              patch.object(operations,'publish',side_effect=AssertionError('Duplicate publication'))):operations.notify(folder)
        if state:
            plan=read(state/'plan.json');manifest=Path(plan['cases']['delayed-retry']['manifest'])
            original=study.snapshot(manifest.parent/'repo');old='if job.key not in self.scheduled:';new='if self.scheduled.get(job.key) is not entry:'
            target=original['jobs.py'][0].decode();line=target.splitlines().index(next(v for v in target.splitlines() if old in v))+1
            class Scripted:
                def __init__(self,*a,**k):pass
                def complete_structured(self,messages,limit,timeout,seed,schema):
                    if 'obligations' in schema['properties']:
                        text=json.dumps({'obligations':['Replace stale scheduled identity'],'steps':[{'goal':'Fix jobs.py','files':['jobs.py']}]})
                    else:text=json.dumps({'edits':[{'operation':'splice','path':'jobs.py','line':line,'count':1,
                                         'text':target.splitlines()[line-1].replace(old,new)+'\n'}]})
                    return ToolReply(text,1,1)
                def complete(self,messages,limit,timeout,seed):
                    if messages[-1]['role']=='tool':return ToolReply('Finished',1,1)
                    review='Produce relay_probe.py' in messages[-1]['content']
                    code="open('relay_probe.py','w').write('assert False, \\\"control-only invalid probe\\\"\\n')" if review else \
                         'from pathlib import Path\np=Path("jobs.py")\np.write_text(p.read_text().replace('+repr(old)+','+repr(new)+'))'
                    return ToolReply('',1,1,calls=({'id':'control','type':'function','function':{'name':'bash','arguments':json.dumps({'command':'python3 - <<\'CONTROL\'\n'+code+'\nCONTROL'})}},))
            plan=plan|{'state':str(folder),'models':plan['models']}
            with patch.object(study,'Backend',Scripted):
                for arm in ARCHITECTURES:
                    d=folder/arm;d.mkdir();entry={'architecture':arm,'case':'delayed-retry','model_key':'qwen4','seed':11,'tokens':8192}
                    r=run_architecture(plan,entry,d,manifest)
                    assert r['success'],(arm,r)
                    if arm in ('self_review','peer_review'):
                        check=r['phases'][-1];assert check['admitted'] and not check['passes_authored_reference']
                    assert run_architecture(plan,entry,d,manifest)['candidate_sha256']==r['candidate_sha256']
                    print('authored control passed:',arm,flush=True)
    return {'ledger_unknown_reservations':'charged','shared_draft':'charged_once_per_arm',
            'tool_history':'paired','parent_death':'recovers_server_then_simulation',
            'server_failure':'simulation_still_restored','notification':'deferred_until_recovery_and_idempotent',
            'architectures_executed':list(ARCHITECTURES) if state else []}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--state',type=Path);a=p.parse_args();print(json.dumps(checks(a.state),indent=2))
