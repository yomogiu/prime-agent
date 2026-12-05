"""Execute a case's declared tests against each pinned revision on a disposable runner."""
import argparse, collections, hashlib, json, os, re, shutil, signal, subprocess, sys, time
from pathlib import Path

args=argparse.ArgumentParser()
args.add_argument('pr',type=int);args.add_argument('phase_names',nargs='?',default='parent,fix')
a=args.parse_args()
root=Path(__file__).resolve().parent
case=json.loads((root/'cases'/f'{a.pr}.json').read_text())
src=(root.parent/'source').resolve();out=(root.parent/'evidence').resolve();out.mkdir(exist_ok=True)
names=a.phase_names.split(',')
plan_file=root/'followup.json'
follow=json.loads(plan_file.read_text()).get(str(a.pr),{}) if plan_file.is_file() else {}
record={'pr':a.pr,'platform':case['platform'],'phases':{},'followup':follow}
def save():
 (out/'results.json').write_text(json.dumps(record,indent=1))
def git(*args):
 return subprocess.check_output(['git','-C',str(src),*args],text=True).strip()
def run(cmd,tag,env,timeout=600):
 start=time.monotonic(); log=out/(tag+'.txt'); print('START',tag,cmd[:9],flush=True)
 try:
  with log.open('wb') as fp:
   kwargs={} if os.name=='nt' else {'start_new_session':True}
   proc=subprocess.Popen(cmd,stdout=fp,stderr=subprocess.STDOUT,cwd=src,env=env,**kwargs)
   try:rc=proc.wait(timeout=timeout)
   except subprocess.TimeoutExpired:
    if os.name=='nt':subprocess.run(['taskkill','/F','/T','/PID',str(proc.pid)],capture_output=True)
    else:
     try:os.killpg(proc.pid,signal.SIGKILL)
     except ProcessLookupError:pass
    proc.wait();rc=124
 except OSError as e:
  log.write_text(str(e));rc=127
 text=log.read_text(errors='replace')
 row={'tag':tag,'rc':rc,'seconds':round(time.monotonic()-start,2)}
 errors=re.findall(r'^(?:error(?:\[E\d+\])?:|ERROR:|ModuleNotFoundError:|AssertionError:).*$',text,re.M)
 if rc:row['diagnostic']=(errors[:3] or text.splitlines()[-4:])[:4]
 print('DONE',tag,rc,row['seconds'],flush=True)
 return row,text
def run_phase(phase):
 rev=case.get(phase) or follow[phase]
 if git('rev-parse','--is-shallow-repository')=='true':
  try:git('cat-file','-e',rev+'^{commit}')
  except subprocess.CalledProcessError:git('fetch','--no-tags','--depth=1','origin',rev)
 git('checkout','--quiet','--force','--detach',rev)
 assert git('rev-parse','HEAD')==rev
 target=src/'target'/'debug';exe='.exe' if os.name=='nt' else ''
 env=dict(os.environ,CARGO_TERM_COLOR='never',CARGO_INCREMENTAL='0',CARGO_PROFILE_DEV_DEBUG='0',CARGO_PROFILE_TEST_DEBUG='0',
  PI_PACKAGE_DIR=str(src),PA_RUST_BINARY=str(target/('prime-agent'+exe)),PYTHONDONTWRITEBYTECODE='1',
  PYTHONPATH=os.pathsep.join(str(src/p) for p in ['prime-agent-runtime/src','scripts','scripts/release','skills/attach-video/src']),
  UV_PROJECT_ENVIRONMENT=str(Path(os.environ['RUNNER_TEMP'])/('runtime-'+phase)))
 pr={'sha':rev,'setup':[],'units':[]};record['phases'][phase]=pr;save()
 groups=collections.defaultdict(set)
 side=phase if phase in ('parent','fix') else 'parent'
 tests=case['tests']
 if phase not in ('parent','fix') and follow.get('select'):tests=[t for t in tests if t['name'] in follow['select']]
 for t in tests:
  if t[side+'_unit']:groups[t[side+'_unit']].add(t['name'])
 extra=case['jobs'] if phase in ('parent','fix') else follow.get('jobs',[])
 if phase in ('intro_parent','intro') and follow.get('compile_unit'):
  groups[follow['compile_unit']].add(follow.get('compile_filter','__compile_test_target_only__'))
 rust=[k for k in groups if not k.startswith('python:')]
 wants_bin=any(k.startswith('lifecycle:') for k in extra) or any(':test:' in k and k.startswith(('pa-cli:','pa-tui:','pa-daemon:','pa-core:','pa-perf:')) for k in rust)
 wants_kernel=any(k.startswith(('pa-core:','pa-daemon:','pa-cli:')) for k in rust) or any(k.startswith('lifecycle:') for k in extra)
 def setup(cmd,tag,limit):
  v,log=run(cmd,phase+'-'+tag,env,limit);pr['setup'].append(v);save();return v['rc'],log
 if (wants_bin or wants_kernel) and os.name!='nt':
  v,_=setup(['cargo','build','--locked','--workspace','--bins'],'binaries',840)
  if v==0 and wants_kernel:
   rc,l=setup([env['PA_RUST_BINARY'],'--prime-agent-bootstrap'],'kernel',300)
   if rc==0:
    m=re.search(r'kernel python:\s*(.+)',l)
    if m and Path(m[1].strip()).is_file():
     env['PA_E2E_KERNEL_PYTHON']=m[1].strip()
 for ix,(unit,filters) in enumerate(sorted(groups.items())):
  if unit.startswith('python:'):
   p=Path(unit[7:]);argv=[sys.executable,'-m','unittest','discover','-s',str(p.parent),'-p',p.name,'-v']
   if not (src/p).is_file():
    pr['units'].append({'unit':unit,'status':'absent','matched':{},'rc':None});save();continue
   nearest=next((parent for parent in (src/p).parents if (parent/'pyproject.toml').is_file() and parent!=src.parent),None)
   if nearest:
    argv=['uv','run','--project',str(nearest),*(['--frozen'] if (nearest/'uv.lock').exists() else []),'--python','3.11','python',*argv[1:]]
  else:
   parts=unit.split(':');argv=['cargo','test','--locked','-p',parts[0],'--'+parts[1],*parts[2:],'--',*sorted(filters)]
  res,log=run(argv,f'{phase}-unit-{ix}',env,720)
  if unit.startswith('python:'):
   found=re.findall(r'^(test\w*) \(([^()\n]+)\)\s*(?:\\n|\n[^\n]*?)?\s*\.\.\. (ok|FAIL|ERROR|skipped[^\n]*)',log,re.M)
   actual={match_id if match_id.endswith('.'+name) else match_id+'.'+name:state for name,match_id,state in found}
   # unittest exposes exceptions in its final failure headings, including unusually formatted result lines.
   for state,name,qual in re.findall(r'^(FAIL|ERROR): (test\w*) \(([^()\n]+)\)',log,re.M):
    actual[qual if qual.endswith('.'+name) else qual+'.'+name]=state
   saw=bool(re.search(r'Ran \d+ tests? in',log))
  else:
   actual=dict(re.findall(r'^test ([\w:]+) \.\.\. (ok|FAILED|ignored[^\n]*)',log,re.M))
   saw='test result:' in log
  norm={k:('pass' if v=='ok' else 'skip' if v.startswith(('ignored','skipped')) else 'fail') for k,v in actual.items()}
  status='timeout' if res['rc']==124 else ('fail' if 'fail' in norm.values() else 'pass' if 'pass' in norm.values() and not res['rc'] else 'no tests' if saw and not res['rc'] else 'build or setup error')
  res.update(unit=unit,status=status,matched=norm,requested=sorted(filters))
  pr['units'].append(res);save()
 for ix,unit in enumerate(extra):
  if unit=='build-shipped-cli':argv=['cargo','build','--locked','-p','pa-cli','--bin','prime-agent']
  elif unit=='vendor-keystroke-test':argv=['cargo','test','--manifest-path','vendor/crossterm/Cargo.toml','--lib','a_keystroke_in_the_same_poll_as_a_resize_arrives']
  elif unit=='cold-workspace-lock-refresh':
   workflow=(src/'.github/workflows/release-prepare.yml').read_text()
   assert re.search(r'(?m)^ +cargo update --workspace(?: --offline)?$',workflow)
   env=dict(env,CARGO_HOME=str(Path(os.environ['RUNNER_TEMP'])/('cold-registry-'+phase)))
   argv=['cargo','update','--workspace']+(['--offline'] if re.search(r'(?m)^ +cargo update --workspace --offline$',workflow) else [])
  elif unit.startswith('cargo-check:'):argv=['cargo','check','--locked','-p',unit.split(':',1)[1]]
  elif unit=='cargo-metadata':argv=['cargo','metadata','--locked','--format-version','1']
  elif unit=='python-lock':argv=['uv','lock','--project','prime-agent-runtime','--check']
  elif unit.startswith('js-check:'):argv=['node','--check',unit.split(':',1)[1]]
  elif unit.startswith('workflow-syntax:'):argv=['ruby','-rpsych','-e','Psych.parse_file(ARGV.fetch(0))',unit.split(':',1)[1]]
  elif unit.startswith('lifecycle:'):
   argv=[sys.executable,'scripts/'+unit.split(':',1)[1],'--receipt',str(out/f'{phase}-receipt-{ix}.json')]
  else:raise ValueError(unit)
  res,log=run(argv,f'{phase}-extra-{ix}',env,600);res.update(unit=unit,status='pass' if res['rc']==0 else 'fail' if res['rc']!=124 else 'timeout',matched={})
  if unit=='vendor-keystroke-test' and not re.search(r'test .*a_keystroke_in_the_same_poll_as_a_resize_arrives \.\.\. (ok|FAILED)',log):
   res['status']='no test or unsupported vendor target'
  pr['units'].append(res);save()
for phase in names:
 try:run_phase(phase)
 except Exception as e:
  record['phases'].setdefault(phase,{})['infrastructure_error']=str(e);save()
