"""Private server configuration, existing Thea mail transport, and result publication."""
import fcntl
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch
from urllib.request import Request, urlopen

# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from research.final_campaign.study import ROOT, MODEL_ROOT, summarize
from research.runtime.jsonio import read, save, sha


from research.runtime.local import THEA_MAIL_HELPER as MAIL_HELPER
BRANCH='larger-model-benchmarks'
SSH=['git','-c','core.sshCommand=ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10',
     '-c','url.git@github.com:wa200508/.insteadOf=https://github.com/wa200508/']


def command(args,timeout=300,cwd=None):
    return subprocess.run(args,cwd=cwd,check=True,text=True,capture_output=True,timeout=timeout)


def api(plan,path,body=None,timeout=600):
    url=plan['endpoint'].removesuffix('/v1')+path
    req=Request(url,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urlopen(req,timeout=timeout) as r:return json.loads(r.read(4_000_001))


def write_server(state):
    plan=read(state/'plan.json');text=[]
    # Preserve existing aliases for the user's Open WebUI endpoint during the campaign.
    original=api(plan,'/v1/models')['data']
    for m in original:
        if m['id'].startswith('final-'):continue
        text.append(m['status']['preset'])
    for m in plan['models'].values():
        text.append(f'[{m["model"]}]\nmodel = /campaign-models/{m["file"]}\nn-gpu-layers = {m["gpu_layers"]}\n'
                    'ctx-size = 32768\nparallel = 1\nthreads = 12\nbatch-size = 256\nubatch-size = 128\n'
                    'jinja = 1\nreasoning-format = deepseek\nreasoning-budget = 1536\n')
    (state/'server-models.ini').write_text('\n'.join(text)+'\n')
    override={'services':{'llama-cpp':{'image':plan['server_image'],
              'environment':{'GGML_CUDA_DISABLE_FUSION':'1'},
              'command':['--models-preset','/campaign/models.ini','--models-max','1','--host','0.0.0.0','--port','8080','--jinja'],
              'volumes':[f'{state}/server-models.ini:/campaign/models.ini:ro',f'{MODEL_ROOT}:/campaign-models:ro']}}}
    save(state/'compose.override.json',override)
    # Compose resolves relative original mounts from the first configuration's directory.
    command(['docker','compose','-f',plan['compose'],'-f',str(state/'compose.override.json'),'config','--quiet'])


def server(state,restore=False):
    plan=read(state/'plan.json')
    if sha(Path(plan['compose']).read_bytes())!=plan['compose_sha256']:raise ValueError('ORIGINAL_COMPOSE_CHANGED')
    args=['docker','compose','-f',plan['compose']]
    if not restore:args+=['-f',str(state/'compose.override.json')]
    command([*args,'up','-d','--no-deps','--pull','never','llama-cpp'],timeout=300)
    for _ in range(60):
        try:
            models=api(plan,'/v1/models',timeout=5)['data']
            wanted='Mistral-7B-Instruct-v0.3-Q4_K_M' if restore else plan['models']['qwen4']['model']
            if any(m['id']==wanted for m in models):break
        except Exception:pass
        time.sleep(2)
    else:raise RuntimeError('ROUTER_NOT_READY')
    if restore:
        api(plan,'/v1/chat/completions',{'model':wanted,'messages':[{'role':'user','content':'OK'}],'max_tokens':1,'temperature':0},timeout=240)
        actual=json.loads(command(['docker','inspect','llama-cpp','--format','{{json .Config.Cmd}}']).stdout)
        if actual!=plan['original_server']:raise RuntimeError('ORIGINAL_SERVER_ARGUMENTS_NOT_RESTORED')
        environment=command(['docker','inspect','llama-cpp','--format','{{json .Config.Env}}']).stdout.encode()
        if sha(environment)!=plan['original_environment_sha256']:raise RuntimeError('ORIGINAL_SERVER_ENVIRONMENT_NOT_RESTORED')


def load_mail():
    spec=importlib.util.spec_from_file_location('microforge_thea_mail',MAIL_HELPER)
    helper=importlib.util.module_from_spec(spec);sys.modules[spec.name]=helper;spec.loader.exec_module(helper)
    cfg=helper.load_mail_env()
    if not cfg:raise RuntimeError('THEA_MAIL_CONFIGURATION_UNAVAILABLE')
    return helper,cfg


def mail_preflight():
    helper,cfg=load_mail()
    # Exercise the same TLS/auth/quit path, without issuing SMTP DATA or sending mail.
    with patch.object(helper.smtplib.SMTP,'send_message',return_value={}):
        error=helper.send_email(cfg,'Microforge transport preflight','Authentication only; no message is sent.')
    if error:raise RuntimeError('THEA_SMTP_AUTH_PREFLIGHT_FAILED')
    return {'existing_thea_transport':True,'authentication_verified':True,'test_message_sent':False,
            'mail_helper_sha256':sha(MAIL_HELPER.read_bytes())}


def public_export(state):
    summary=summarize(state);plan=read(state/'plan.json')
    allowed=('success','checks','changed_files','candidate_sha256','phases','inference_calls','output_tokens',
             'backend_errors','seconds','resources','roles','valid_notes','scheduled_turns','cooperation')
    export={'campaign_id':plan['campaign_id'],'source_base':plan['source_base'],
            'models':{k:{a:b for a,b in m.items() if a!='weights'} for k,m in plan['models'].items()},
            'cases':{k:{a:b for a,b in c.items() if a!='manifest'} for k,c in plan['cases'].items()},
            'calibration':read(state/'calibration.json') if (state/'calibration.json').exists() else None,
            'source_inputs':plan['source_inputs'],'asset_inputs':plan['asset_inputs'],
            'queued':summary['queued'],'completed':summary['completed'],'errors':summary['errors'],'pending':summary['pending'],
            'runs':[{'entry':d['entry'],'result':{k:v for k,v in d['result'].items() if k in allowed}} for d in summary['completed_runs']],
            'failed_runs':[{'entry':d['entry'],'error_type':d['error']['type'],'resources':d['resources']} for d in summary['failed_runs']],
            'incomplete_runs':summary['incomplete_runs'],
            'groups':summary['groups'],'paired':summary.get('paired',[])}
    text=json.dumps(export,indent=2)+'\n';report=(state/'report.md').read_text()
    _,cfg=load_mail()
    secrets=[cfg[k] for k in ('MAIL_TO','MAIL_FROM','SMTP_USER','SMTP_PASS') if cfg.get(k)]
    if any(value in text or value in report for value in secrets):raise RuntimeError('PUBLIC_EXPORT_PRIVACY_CHECK_FAILED')
    return text,report


def publish(state):
    if (state/'published.json').exists():return read(state/'published.json')
    text,report=public_export(state);plan=read(state/'plan.json');directory=state/'publication'
    command([*SSH,'fetch','origin',BRANCH],cwd=ROOT)
    if not directory.exists():command(['git','worktree','add','--detach',str(directory),'FETCH_HEAD'],cwd=ROOT)
    target=directory/'research/results'/('final-'+plan['campaign_id'][:8]);target.mkdir(parents=True,exist_ok=True)
    (target/'results.json').write_text(text);(target/'review.md').write_text(report)
    command(['git','add',str(target.relative_to(directory))],cwd=directory)
    if subprocess.run(['git','diff','--cached','--quiet'],cwd=directory).returncode:
        command(['git','-c','user.name=Microforge Research','-c','user.email=microforge@localhost',
                 'commit','-m','Record final paired architecture campaign'],cwd=directory)
    for attempt in range(3):
        try:
            command([*SSH,'push','origin','HEAD:'+BRANCH],cwd=directory,timeout=120);break
        except subprocess.CalledProcessError:
            if attempt==2:raise
            command([*SSH,'fetch','origin',BRANCH],cwd=directory)
            command(['git','-c','user.name=Microforge Research','-c','user.email=microforge@localhost','rebase','FETCH_HEAD'],cwd=directory)
    result={'commit':command(['git','rev-parse','HEAD'],cwd=directory).stdout.strip(),
            'report':'research/results/'+target.name+'/review.md','branch':BRANCH}
    save(state/'published.json',result);return result


def notify(state):
    with (state/'notification.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if (state/'email-sent.json').exists():
            if not (state/'published.json').exists():publish(state)
            return
        status=read(state/'host-status.json')
        if not status.get('simulation_resumed') or status.get('server_override_active'):
            return  # Never claim completion before verified restoration.
        summary=summarize(state);complete=summary['completed']+summary['errors']==summary['queued']
        successful=complete and not summary['errors'] and not summary['pending']
        try:publication=publish(state)
        except Exception as exc:publication={'publication_error_type':type(exc).__name__};save(state/'publication-error.json',publication)
        helper,cfg=load_mail();factory=helper.EmailMessage
        plan=read(state/'plan.json')
        def message():
            msg=factory();msg['Message-ID']='<'+plan['campaign_id']+'@microforge.local>';return msg
        helper.EmailMessage=message
        subject='Microforge final batch '+('completed' if successful else 'stopped with incomplete evidence')
        body=(f'{summary["completed"]}/{summary["queued"]} assignments completed; {summary["errors"]} execution errors; '
              f'{summary["pending"]} pending.\nSimulation running and original llama server restored.\n'
              f'Local report: {state}/report.md\nPublication: {json.dumps(publication)}\n\n'+(state/'report.md').read_text())
        try:error=helper.send_email(cfg,subject,body)
        finally:helper.EmailMessage=factory
        if error:
            save(state/'email-error.json',{'status':'SMTP_DELIVERY_FAILED','retry':'independent guard timer'});raise RuntimeError('SMTP_DELIVERY_FAILED')
        save(state/'email-sent.json',{'status':'accepted_by_smtp','message_id':plan['campaign_id'],'publication':publication})
