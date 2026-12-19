import subprocess,time,json,os
from pathlib import Path
times={}
for name in ['quantstats','ffn','empyrical-reloaded','PyPortfolioOpt','TA-Lib','skfolio']:
 t=time.monotonic()
 a=subprocess.run(['uv','pip','install','--only-binary',':all:',name],capture_output=True,text=True)
 print(name,a.returncode,a.stderr[-270:],flush=True)
 times[name]=dict(seconds=time.monotonic()-t,success=a.returncode==0)
 Path('report/installation.json').write_text(json.dumps(times))
subprocess.run(['uv','pip','freeze'],stdout=open('report/versions.txt','w'))
