"""Public synthetic fixture; measure new process and equal scalar answers."""
from pathlib import Path
import tempfile, subprocess, time, statistics, json, os, sys, shutil
p=Path(__file__).resolve().parents[1]
bin=p/'package'/'skills'/'fauja-search'/'bin'
rg=Path(os.environ.get('RIPGREP') or shutil.which('rg') or sys.exit('Set RIPGREP to the path of rg.exe or install Ripgrep on PATH.'))
def run(args, cwd, kind):
 t=time.perf_counter();r=subprocess.run([str(x) for x in args],cwd=cwd,capture_output=True,encoding='utf-8',timeout=60)
 if r.returncode!=0: raise RuntimeError(f'{kind}: {r.returncode} {r.stderr}')
 value=sum(int(x) for x in r.stdout.splitlines()) if kind=='rg' else json.loads(r.stdout)
 return {'ms':round((time.perf_counter()-t)*1000,3),'value':value,'bytes':len(r.stdout.encode())}
with tempfile.TemporaryDirectory() as td:
 root=Path(td)/'sample';root.mkdir()
 data=('this line is ordinary, and not a hit.\n'*128+'FAUJA_MATCH exact\n')*16
 for i in range(256): (root/f'f{i:03}.txt').write_text(data,encoding='utf-8')
 big=root/'big.txt'; big.write_text(data*64,encoding='utf-8')
 result={}
 for case,target in [('single',big),('directory',root)]:
  native=[bin/'fauja-native.exe','--root',root,'--literal','FAUJA_MATCH','--return','NB_OCCURRENCES','--threads','2']
  facade=[bin/'fauja-search.exe','modux','--search',
          f'REGEX MOTIF="FAUJA_MATCH" SOURCE '+('FICHIER="big.txt"' if case=='single' else 'DOSSIER="." RECURSIF="VRAI"'),
          '--root',root,'--return','NB_OCCURRENCES']
  standard=[rg,'-F','--count-matches','--no-filename','--no-heading','--no-ignore','--hidden','-j','2','FAUJA_MATCH',target]
  if case=='single':native+=['--file','big.txt']
  expected=16*64 if case=='single' else 16*(256+64)
  rows={k:[] for k in ('native','rg','facade')}
  for i in range(6):
   for kind,args in ((('native',native),('rg',standard)) if i%2==0 else (('rg',standard),('native',native))):
    row=run(args,root,kind); assert row['value']==expected,(case,kind,row,expected);rows[kind].append(row)
  for _ in range(3):
   row=run(facade,root,'facade');assert row['value']==expected,(case,row,expected);rows['facade'].append(row)
  stats={k:{'median_ms':statistics.median(vv['ms'] for vv in v),'stdout_bytes':v[0]['bytes'],'measurements':v} for k,v in rows.items()}
  result[case]={'expected':expected,'files':1 if case=='single' else 257,'input_bytes':big.stat().st_size if case=='single' else sum(f.stat().st_size for f in root.iterdir()),'stats':stats}
  print(case,{k:round(v['median_ms'],2) for k,v in stats.items()},flush=True)
(p/'docs'/'benchmark.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
