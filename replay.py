"""Execute a case's declared tests against each pinned revision on a disposable runner."""
import argparse, collections, json, os, re, shlex, shutil, signal, subprocess, sys, time
import tomllib
from pathlib import Path

args=argparse.ArgumentParser()
args.add_argument('pr',type=int);args.add_argument('phase_names',nargs='?',default='parent,fix')
a=args.parse_args()
root=Path(__file__).resolve().parent
case=json.loads((root/'cases'/f'{a.pr}.json').read_text())
source_repo=(root.parent/'source').resolve();src=source_repo;out=(root.parent/'evidence').resolve();out.mkdir(exist_ok=True)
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
 global src
 if src!=source_repo and (src/'target').is_dir():
  shutil.rmtree(src/'target')
 src=source_repo
 rev=case.get(phase) or follow[phase]
 if git('rev-parse','--is-shallow-repository')=='true':
  try:git('cat-file','-e',rev+'^{commit}')
  except subprocess.CalledProcessError:git('fetch','--no-tags','--depth=1','origin',rev)
 # Lifecycle checks can create root-owned caches. Give the next revision its own checkout.
 checkout=root.parent/('checkout-'+phase)
 git('worktree','add','--quiet','--detach',str(checkout),rev)
 src=checkout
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
 if phase not in ('parent','fix'):
  chosen=set(follow.get('select',[]))
  tests=[t for t in tests if t['name'] in chosen]
  # A missing or moved historical declaration must not become a pass from an unrelated filter.
  tests=[t for t in tests if (src/t['path']).is_file() and re.search(
   r'\b(?:fn|def)\s+'+re.escape(t['name'])+r'\b',(src/t['path']).read_text(errors='replace'))]
 for t in tests:
  if t[side+'_unit']:groups[t[side+'_unit']].add(t['name'])
 extra=list(case['jobs'] if phase in ('parent','fix') else follow.get('jobs',[]))
 if phase=='fix' and follow.get('frozen_fixture'):
  extra.append('frozen-lifecycle-fixture')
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
   p=Path(unit[7:]);argv=[sys.executable,str(root/'python_tests.py'),str(p),*sorted(filters)]
   if not (src/p).is_file():
    pr['units'].append({'unit':unit,'status':'absent','matched':{},'rc':None});save();continue
   nearest=next((parent for parent in (src/p).parents if (parent/'pyproject.toml').is_file() and parent!=src.parent),None)
   if nearest:
    argv=['uv','run','--project',str(nearest),*(['--frozen'] if (nearest/'uv.lock').exists() else []),'--python','3.11','python',*argv[1:]]
  else:
   parts=unit.split(':');argv=['cargo','test','--locked','-p',parts[0],'--'+parts[1],*parts[2:],'--',*sorted(filters)]
  res,log=run(argv,f'{phase}-unit-{ix}',env,720)
  if unit.startswith('python:'):
   receipt=re.search(r'^REPLAY_TEST_RESULTS (.*)$',log,re.M)
   actual=json.loads(receipt[1]) if receipt else {}
   saw=receipt is not None
  else:
   # PTY fixtures can print a terminal mode sequence directly before libtest's verdict.
   log=re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]','',log)
   actual=dict(re.findall(r'^test ([\w:]+)(?: - should panic)? \.\.\. (ok|FAILED|ignored[^\n]*)',log,re.M))
   saw='test result:' in log
  norm={k:('pass' if v=='ok' else 'skip' if v.startswith(('ignored','skipped')) else 'fail') for k,v in actual.items()}
  unrelated=[q for q in norm if re.split(r'::|\.',q)[-1] not in filters]
  for q in unrelated:del norm[q]
  status='timeout' if res['rc']==124 else ('fail' if 'fail' in norm.values() else 'pass' if 'pass' in norm.values() and not res['rc'] else 'no tests' if saw and not res['rc'] else 'build or setup error')
  res.update(unit=unit,status=status,matched=norm,requested=sorted(filters))
  pr['units'].append(res);save()
 for ix,unit in enumerate(extra):
  if unit=='workspace-all-targets':argv=['cargo','check','--workspace','--all-targets','--locked']
  elif unit=='build-shipped-cli':argv=['cargo','build','--locked','-p','pa-cli','--bin','prime-agent']
  elif unit=='vendor-keystroke-test':
   test_name='a_keystroke_in_the_same_poll_as_a_resize_arrives'
   vendor=src/'vendor/crossterm'
   if not any(test_name in f.read_text(errors='replace') for f in vendor.glob('src/**/*.rs')):
    pr['units'].append({'unit':unit,'status':'absent','matched':{},'rc':None});save();continue
   standalone=Path(os.environ['RUNNER_TEMP'])/('vendored-crossterm-'+phase)
   shutil.copytree(vendor,standalone)
   manifest=standalone/'Cargo.toml'
   contents=manifest.read_text()
   # The upstream package declares examples that the repository did not vendor.
   # Remove only example target declarations and verify all other TOML values are intact.
   trimmed=re.sub(r'(?ms)^\[\[example\]\]\n.*?(?=^\[(?:\[?\w)|\Z)','',contents)
   original=tomllib.loads(contents)
   original.pop('example',None)
   assert tomllib.loads(trimmed)==original
   manifest.write_text(trimmed)
   shutil.copy2(src/'Cargo.lock',standalone/'Cargo.lock')
   cargo=['cargo','test','--manifest-path',str(standalone/'Cargo.toml'),'--lib',test_name,'--','--color','never']
   # The resize fixture reads the terminal size. Supply a controlling PTY with a known size.
   env=dict(env,TERM='xterm-256color')
   argv=['script','--quiet','--return','--command','stty rows 24 cols 80 && '+shlex.join(cargo),os.devnull]
  elif unit=='cold-workspace-lock-refresh':
   workflow_path=src/'.github/workflows/release-prepare.yml'
   if not workflow_path.exists():
    pr['units'].append({'unit':unit,'status':'absent','matched':{},'rc':None});save();continue
   workflow=workflow_path.read_text()
   assert re.search(r'(?m)^ +cargo update --workspace(?: --offline)?$',workflow)
   manifest=src/'Cargo.toml'
   contents=manifest.read_text()
   old=tomllib.loads(contents)['workspace']['package']['version']
   major,minor,_=old.split('.')
   new=f'{major}.{int(minor)+1}.0'
   contents,replaced=re.subn(r'(?m)^version = "'+re.escape(old)+'"$','version = "'+new+'"',contents,count=1)
   assert replaced==1
   manifest.write_text(contents)
   env=dict(env,CARGO_HOME=str(Path(os.environ['RUNNER_TEMP'])/('cold-registry-'+phase)))
   argv=['cargo','update','--workspace']+(['--offline'] if re.search(r'(?m)^ +cargo update --workspace --offline$',workflow) else [])
  elif unit.startswith('cargo-check:'):argv=['cargo','check','--locked','-p',unit.split(':',1)[1]]
  elif unit=='cargo-metadata':argv=['cargo','metadata','--locked','--format-version','1']
  elif unit=='python-lock':argv=['uv','lock','--project','prime-agent-runtime','--check']
  elif unit.startswith('js-check:'):argv=['node','--check',unit.split(':',1)[1]]
  elif unit.startswith('workflow-syntax:'):argv=['ruby','-rpsych','-e','Psych.parse_file(ARGV.fetch(0))',unit.split(':',1)[1]]
  elif unit=='frozen-lifecycle-fixture':
   fixture=follow['frozen_fixture']
   spec=case['parent']+':'+fixture['path']
   assert git('rev-parse',spec)==fixture['git_blob']
   dest=(src/fixture['path']).with_name('replay_frozen_factory_navigation.py')
   dest.write_bytes(subprocess.check_output(['git','-C',str(src),'show',spec]))
   argv=[sys.executable,str(dest),'--receipt',str(out/f'{phase}-receipt-{ix}.json')]
  elif unit.startswith('lifecycle:'):
   argv=[sys.executable,'scripts/'+unit.split(':',1)[1],'--receipt',str(out/f'{phase}-receipt-{ix}.json')]
  else:raise ValueError(unit)
  res,log=run(argv,f'{phase}-extra-{ix}',env,600);res.update(unit=unit,status='pass' if res['rc']==0 else 'fail' if res['rc']!=124 else 'timeout',matched={})
  if unit=='vendor-keystroke-test' and not re.search(r'test .*a_keystroke_in_the_same_poll_as_a_resize_arrives \.\.\. (ok|FAILED)',log):
   res['status']='no test or unsupported vendor target'
  pr['units'].append(res);save()
def execute_phase(phase):
 try:run_phase(phase)
 except Exception as e:
  record['phases'].setdefault(phase,{})['infrastructure_error']=str(e);save()

def observations(phase):
 out={}
 for unit in record['phases'].get(phase,{}).get('units',[]):
  for name,status in unit.get('matched',{}).items():
   out[(unit['unit'],name)]=status
 return out

for phase in names:execute_phase(phase)
if names==['parent','fix'] and follow:
 before=observations('parent')
 after=observations('fix')
 stable={(t['parent_unit'],t['name']) for t in case['tests']
         if t['parent_body'] and t['parent_body']==t['fix_body'] and t['parent_unit']==t['fix_unit']}
 recovered={re.split(r'::|\.',q)[-1] for (unit,q),status in before.items()
            if status=='fail' and after.get((unit,q))=='pass' and (unit,re.split(r'::|\.',q)[-1]) in stable}
 follow['select']=sorted(set(follow.get('select',[]))|recovered)
 if follow.get('select') or follow.get('jobs'):
  for phase in ('intro_parent','intro'):execute_phase(phase)
save()
# An incomplete experiment should be visible even when the result collector itself succeeded.
partial=any('infrastructure_error' in v or any(u.get('status') in ('build or setup error','timeout','no tests','no test or unsupported vendor target') for u in v.get('units',[])) for v in record['phases'].values())
record['execution_status']='incomplete' if partial else 'finished'
save()
if partial:sys.exit(2)
