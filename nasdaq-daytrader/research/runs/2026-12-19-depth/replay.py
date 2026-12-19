"""Replay frozen checks in a scratch directory using pre-installed local environments."""
from pathlib import Path
import subprocess,sys,os,json,tempfile,shutil
src=Path(__file__).resolve().parent
root=Path(sys.argv[1]).resolve()
envs=Path(sys.argv[2]).resolve()
def run(args,folder,extra=None):
 subprocess.run(args,check=True,cwd=folder,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1',**(extra or {})})
def compare(actual,name):
 a=json.loads(actual.read_text());b=json.loads((src/name).read_text())
 for obj in (a,b):obj.pop('seconds',None)
 assert a==b,name
with tempfile.TemporaryDirectory() as scratch:
 d=Path(scratch);shutil.copy(src/'fixture.csv',d)
 for k in json.loads((src/'before.json').read_text()):
  cmd=[envs/k/'bin/python',src/'trial.py',k]
  run(cmd,d);compare(d/(k+'.json'),k+'.json')
  if k.endswith('calendars'):
   run(cmd+['--nasdaq'],d);compare(d/('nasdaq-'+k+'.json'),'nasdaq-'+k+'.json')
 run([sys.executable,src/'selection.py'],d);compare(d/'control.json','control.json')
 shutil.copytree(root/'daytrader',d/'daytrader',ignore=shutil.ignore_patterns('__pycache__'))
 for name in ['original','guarded']:
  if name=='guarded':run(['patch','-p1','-i',src/'guard.patch'],d)
  run([sys.executable,src/'trial.py','STOCKY'],d,{'PYTHONPATH':str(d)})
  compare(d/'STOCKY.json',name+'.json')
print('All replay outputs match, ignoring timing')
