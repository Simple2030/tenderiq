from pathlib import Path
import subprocess,time,json,os
output={}
for name in Path('report/packages.txt').read_text().split():
 key=name.split('[')[0]
 env=Path('envs')/key
 start=time.monotonic()
 subprocess.run(['uv','venv','--python','3.12',str(env)],check=True)
 py=str(env/'bin/python')
 p=subprocess.run(['uv','pip','install','--python',py,'--only-binary',':all:','--no-cache',name,'pandas<3'],capture_output=True,text=True)
 output[key]=dict(seconds=time.monotonic()-start,ok=p.returncode==0)
 print(key,output[key],p.stderr[-220:],flush=True)
 Path('report/install.json').write_text(json.dumps(output))
 subprocess.run(['uv','pip','freeze','--python',py],stdout=open('report/'+key+'.lock','w'))
