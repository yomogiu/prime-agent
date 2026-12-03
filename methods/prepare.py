"""Build base-era test inventories and anonymous selector inputs from a historical Git clone."""
import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

CASES = {
    'A': ('4a7081221bd210fa0ba808b7d465deb50b322281', '1aa1886c8d612ad89a9e68810bb5269f02b582c5'),
    'B': ('c174739ad3b0e020a181596da36f30533ccd74cd', 'aa330c1f4572d866d88db9a9a6c34dd785222773'),
}
ROOT = Path(__file__).resolve().parents[1]

def save(path, obj):
    path.write_text(json.dumps(obj, indent=2) + '\n')

def inventory(tree):
    meta = json.loads(subprocess.check_output(['cargo', 'metadata', '--no-deps', '--offline', '--format-version=1'], cwd=tree))
    result = {}
    for pkg in meta['packages']:
        for target in pkg['targets']:
            kind = target['kind'][0]
            if kind not in ('lib', 'bin', 'test') or not target['test']:
                continue
            source = Path(target['src_path'])
            content = source.read_text()
            if re.search(r'(?m)^#!\[cfg\((?:windows|target_os\s*=\s*"windows")\)\]', content):
                continue
            package, name = pkg['name'], target['name']
            key = f'{package}#{kind}:{name}'
            names = []
            if kind == 'test':
                names = re.findall(r'#\[(?:tokio::|async_std::)?test\b[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*(?:async\s+)?fn\s+(\w+)', content)
            flags = ['--lib'] if kind == 'lib' else [f'--{kind}', name]
            result[key] = dict(path=source.relative_to(tree).as_posix(), names=names,
                               argv=['cargo', 'test', '--locked', '-p', package, *flags])
    for path in tree.rglob('test*.py'):
        try:
            module = ast.parse(path.read_text())
        except (SyntaxError, UnicodeDecodeError):
            continue
        classes = [c for c in module.body if isinstance(c, ast.ClassDef) and
                   any(isinstance(b, ast.Attribute) and b.attr in ('TestCase','IsolatedAsyncioTestCase') or
                       isinstance(b, ast.Name) and b.id in ('TestCase','IsolatedAsyncioTestCase') for b in c.bases)]
        if not classes:
            continue
        rel = path.relative_to(tree).as_posix()
        names = [f'{c.name}.{f.name}' for c in classes for f in c.body
                 if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name.startswith('test')]
        result[rel] = dict(path=rel, names=names, argv=['python3', '-m', 'unittest', 'discover', '-s', str(Path(rel).parent), '-p', path.name, '-v'])
    return result

def normalized(path):
    stem = Path(path).stem.lower()
    return re.sub(r'(_tests?|_e2e)$', '', re.sub(r'^tests?_', '', stem))

def path_score(a, b):
    ap, bp = Path(a), Path(b)
    depth = len(Path(os.path.commonpath([str(ap.parent),str(bp.parent)])).parts)
    x, y = normalized(a), normalized(b)
    xt, yt = set(re.findall(r'[a-z0-9]+', x)), set(re.findall(r'[a-z0-9]+', y))
    return a == b, x == y, depth, Fraction(len(xt & yt),len(xt | yt) or 1)

def prepare(repo, packets, case, base, head):
    def git(*args):
        return subprocess.check_output(['git', f'--git-dir={repo}', *args])
    assert git('merge-base',base,head).decode().strip()==base
    with tempfile.TemporaryDirectory() as tmp:
        catalogs = []
        for revision in (base,head):
            tree = Path(tmp,revision).resolve();tree.mkdir()
            archive = subprocess.Popen(['git',f'--git-dir={repo}','archive',revision],stdout=subprocess.PIPE)
            subprocess.run(['tar','-x','-C',str(tree)],stdin=archive.stdout,check=True)
            assert archive.wait()==0
            catalogs.append(inventory(tree))
    before, after = catalogs
    catalog = {k:before[k] for k in sorted(before.keys() & after.keys()) if before[k]['path']==after[k]['path']}
    changed = git('diff','--no-renames','--name-only',base,head).decode().splitlines()
    ranking = sorted(catalog, key=lambda k: tuple(-x for x in max(path_score(catalog[k]['path'],p) for p in changed))+(k,))
    diff = git('diff','--no-ext-diff','--no-color',base,head).decode()
    diff = re.sub(r'(?m)^index [0-9a-f]+\.\.[0-9a-f]+(?: [0-7]+)?\n','',diff)
    lines = [json.dumps(dict(id=k, path=v['path'], names=v['names']),separators=(',',':')) for k,v in catalog.items()]
    packet = (ROOT/'methods/instruction.txt').read_text()+'\n<inventory>\n'+'\n'.join(lines)+'\n</inventory>\n<patch>\n'+diff+'\n</patch>\n'
    (packets/f'{case}.txt').write_text(packet)
    dest = ROOT/'inputs'/case;dest.mkdir(parents=True,exist_ok=True)
    save(dest/'catalog.json',catalog)
    save(dest/'baseline.json',ranking[:3])
    save(dest/'provenance.json',dict(base=base,head=head,catalog_size=len(catalog),packet_sha256=hashlib.sha256(packet.encode()).hexdigest(),changed=changed))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('git_dir',type=Path)
    parser.add_argument('packet_dir',type=Path)
    args=parser.parse_args()
    for case,(base,head) in CASES.items():
        prepare(args.git_dir.resolve(),args.packet_dir.resolve(),case,base,head)
