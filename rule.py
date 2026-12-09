"""Conservative test-file specialization of Prime Agent's existing package map."""
import ast
import functools
import os
from pathlib import PurePosixPath
import re
import subprocess
import tomllib

REPO = os.environ.get('HISTORY_GIT', '../upstream.git')
PIN = '821925f705ce9f20ac8a9d5a0ff1ec834d89d01c'
# The two paths were identified before looking at historical outcomes.
SHARED = {'crates/pa-daemon/tests/support/daemon_socket.rs',
          'crates/pa-core/tests/fixtures/mcp/plugins-catalog.v2.json'}
def git(*args, allow=(0,)):
    p = subprocess.run(['git','--git-dir',REPO,*args],capture_output=True)
    if p.returncode not in allow: raise RuntimeError(p.stderr.decode(errors='replace'))
    return p.stdout.decode(errors='replace')
@functools.lru_cache(None)
def config(blob):
    tree=ast.parse(git('cat-file','blob',blob))
    graph={}; meta=()
    for node in tree.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='WORKSPACE_DEPS' for t in node.targets):
            graph=ast.literal_eval(node.value)
        if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id=='GUARANTEED_METADATA_PREFIXES':
            meta=ast.literal_eval(node.value)
    assert graph
    return graph,tuple(meta)
def schema(rev):
    return config(git('rev-parse',rev+':scripts/ci_pr_crates.py').strip())
def closure(graph, owner):
    found={owner}
    if owner=='pa-types':return set(graph)
    while True:
        expanded=found | {k for k,v in graph.items() if v & found}
        if expanded==found:return found
        found=expanded
@functools.lru_cache(32000)
def text(rev,path):
    return git('show',rev+':'+path,allow=(0,128))
def leaf(rev,pkg,path):
    manifest=tomllib.loads(text(rev,'crates/'+pkg+'/Cargo.toml'))
    return (manifest.get('package',{}).get('autotests',True) or
            any(t.get('path')==path.split('/',2)[2] for t in manifest.get('test',[])))
@functools.lru_cache(30000)
def consumers(rev,path):
    owner=path.split('/')[1]
    name=PurePosixPath(path).name
    # Check all tracked Rust-package files, including non-Rust fixtures. A
    # basename collision may select extra packages. Dynamic reads are a limit.
    out=git('grep','-l','-F','-e',name,rev,'--','crates',allow=(0,1))
    result={owner}
    for line in out.splitlines():
        _, f=line.split(':',1)
        if f.startswith('crates/'):result.add(f.split('/')[1])
    return result
def predict(row,policy):
    graph,meta=policy
    paths=[]
    for s,*names in row['changes']:
        if s[0] in 'RC':
            paths.extend([(names[0],[row['parent']]),(names[1],[row['sha']])])
        else:
            revs=[row['parent']] if s=='D' else [row['sha']] if s=='A' else [row['parent'],row['sha']]
            paths.append((names[0],revs))
    inputs=[(p,revs) for p,revs in paths if not p.startswith(meta)]
    if len(row['changes'])>=3000 or not inputs or any(len(p.split('/'))<3 or p.split('/')[0]!='crates' or p.split('/')[1] not in graph for p,_ in inputs):
        return set(graph),set(graph),[]
    owners={p.split('/')[1] for p,_ in inputs}
    baseline=set.union(*(closure(graph,o) for o in owners))
    result=set()
    special=[]
    for p,revs in inputs:
        pkg=p.split('/')[1]
        is_leaf=bool(re.fullmatch('crates/[^/]+/tests/[^/]+[.]rs',p))
        if not is_leaf and p not in SHARED:
            result.update(closure(graph,pkg))
    if result==baseline: return baseline,result,[]
    for p,revs in inputs:
        pkg=p.split('/')[1]
        is_leaf=bool(re.fullmatch('crates/[^/]+/tests/[^/]+[.]rs',p))
        if not is_leaf and p not in SHARED:continue
        if is_leaf and not all(leaf(rev,pkg,p) for rev in revs):
            result.update(closure(graph,pkg));continue
        use=set.union(*(consumers(rev,p) for rev in revs))
        result.update(use);special.append({'path':p,'kind':'integration target' if is_leaf else 'reviewed shared input','consumers':sorted(use)})
    return baseline,result,special

