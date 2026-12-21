"""Exercise the deployed supervisor with fake Docker, GPU and sleep commands."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


DOCKER = '''#!/usr/bin/env python3
import os,sys
from pathlib import Path
p=Path(os.environ['DENTON_RUN_DIR']);a=sys.argv[1:];mode=os.environ['CONTROL_MODE']
if a[0]=='inspect' and '-f' in a:
    print('false' if 'Running' in a[a.index('-f')+1] else '2' if mode=='nonzero' else '0')
elif a[0]=='run' and '-d' in a:
    c=p/'starts';n=int(c.read_text())+1 if c.exists() else 1;c.write_text(str(n))
    if mode in ('planned','nonzero'):(p/'PAUSE').touch()
    if n==6:(p/'COMPLETE').touch()
elif a[0]=='run':print('OK fake validator')
'''
SLEEP = '''#!/usr/bin/env python3
import os
from pathlib import Path
(Path(os.environ['DENTON_RUN_DIR'])/'PAUSE').unlink(missing_ok=True)
'''


def check(script):
    results = {}
    for mode in ('planned', 'unplanned', 'nonzero'):
        with tempfile.TemporaryDirectory(prefix='supervisor-control-') as tmp:
            root = Path(tmp); binary = root/'bin'; binary.mkdir()
            for name, text in (('docker', DOCKER), ('sleep', SLEEP), ('nvidia-smi', '#!/bin/sh\nexit 0\n')):
                path=binary/name;path.write_text(text);path.chmod(0o755)
            for name in ('material.development.cfg','validate_snapshot.py','run_wrapper.sh','collision.0001.h5'):
                (root/name).touch()
            env=os.environ | {'PATH':str(binary)+':'+os.environ['PATH'], 'DENTON_RUN_DIR':str(root),
                              'DENTON_ROOT':str(root),'DENTON_CONTAINER_RUN_DIR':'/fixture',
                              'CONTROL_MODE':mode}
            proc=subprocess.run(['bash',str(script)],env=env,text=True,capture_output=True,timeout=20)
            results[mode]={'returncode':proc.returncode,'starts':int((root/'starts').read_text()),
                           'halted':(root/'SUPERVISOR_HALTED').exists()}
            expected=(0,6,False) if mode=='planned' else (1,5,True)
            assert tuple(results[mode].values())==expected,(mode,results[mode],proc.stdout,proc.stderr)
    return {'evidence':'fake_host_controls','supervisor_sha256':hashlib.sha256(script.read_bytes()).hexdigest(),
            'cases':results}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--script',type=Path,required=True)
    print(json.dumps(check(parser.parse_args().script.resolve()),indent=2))
