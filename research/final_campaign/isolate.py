"""Execute benchmark commands in a pinned, networkless Docker workspace."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import uuid

IMAGE='sha256:b66f77a332babd8b2b0190f10a65eeb90c49d8da4696f7a3436baf1b1220eeec'
LABEL='microforge.final-isolation=true'


def sandbox(work):
    return [sys.executable,str(Path(__file__).resolve()),'--work',str(work)]


def install():
    import permissive_reference, counterexample_relay
    permissive_reference.sandbox=sandbox
    counterexample_relay.sandbox=sandbox


def main(args):
    if args[:1]!=['--work']:raise ValueError('Expected workspace')
    work=Path(args[1]).resolve();args=args[2:];mounts=[]
    while args[:1]==['--ro-bind']:
        source,target=args[1:3];mounts+=['--mount',f'type=bind,src={Path(source).resolve()},dst={target},readonly'];args=args[3:]
    if args[:1]!=['--']:raise ValueError('Expected command separator')
    name='microforge-isolate-'+uuid.uuid4().hex
    command=['docker','run','--name',name,'--rm','--network','none','--read-only','--cap-drop','ALL',
             '--security-opt','no-new-privileges','--pids-limit','128','--memory','2g','--cpus','2',
             '--user',f'{os.getuid()}:{os.getgid()}','--label',LABEL,
             '--tmpfs','/tmp:rw,nosuid,size=256m,mode=1777','--tmpfs','/home:rw,nosuid,size=32m,mode=1777',
             '--env','HOME=/home','--env','PATH=/usr/bin:/bin:/usr/local/bin','--env','LC_ALL=C.UTF-8',
             '--mount',f'type=bind,src={work},dst=/work','--workdir','/work',*mounts,IMAGE,*args[1:]]
    def stop(*unused):raise InterruptedError('isolation interrupted')
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    try:return subprocess.call(command)
    finally:subprocess.run(['docker','rm','-f',name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)


if __name__=='__main__':sys.exit(main(sys.argv[1:]))
