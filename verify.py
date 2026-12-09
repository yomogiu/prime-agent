"""Validate the recorded decisions and time both selectors on a local bare mirror."""
import argparse
import ast
import contextlib
import io
import json
from pathlib import Path
from time import perf_counter
import rule

def delta(parent,sha):
    fields=rule.git('diff','--name-status','-z','--find-renames',parent,sha).split('\0')[:-1]
    it=iter(fields)
    return [[s,next(it),next(it)] if s[0] in 'CR' else [s,next(it)] for s in it]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mirror')
    parser.add_argument('--index',default='evidence/history.json')
    parser.add_argument('--output',default='selector-profile.json')
    args=parser.parse_args()
    rule.REPO=str(Path(args.mirror).resolve())
    rows=json.loads(Path(args.index).read_text()); programs={};times=[]
    for obs in rows:
        sha=obs['sha'];row=dict(obs,changes=delta(obs['parent'],sha))
        blob=rule.git('rev-parse',sha+':scripts/ci_pr_crates.py').strip()
        if blob not in programs:
            # Four reviewed, immutable upstream selector implementations.
            src=rule.git('cat-file','blob',blob)
            ns={'__name__':'historical_selector'}
            exec(compile(src,blob,'exec'),ns)
            programs[blob]=ns
        ns=programs[blob]
        mapper=ns['select_crates']
        config=rule.config(blob)
        files=[(ps[-1],ps[0] if len(ps)>1 else '') for _,*ps in row['changes']]
        # Git checkout, PR file discovery and reading policy are prerequisites
        # shared by both paths. No selection caches are shared across PRs.
        start=perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            old=mapper(files)
        elapsed_old=perf_counter()-start
        rule.consumers.cache_clear();rule.text.cache_clear()
        start=perf_counter()
        reconstructed,new,_=rule.predict(row,config)
        elapsed_new=perf_counter()-start
        assert set(old if old is not None else ns['WORKSPACE_DEPS'])==set(obs['baseline'])==reconstructed
        assert new==set(obs['proposed']),(sha,new,obs['proposed'])
        times.append({'sha':sha,'pr':obs['pr'],'baseline_ms':round(elapsed_old*1000,3),'proposed_ms':round(elapsed_new*1000,3)})
    Path(args.output).write_text(json.dumps({'revisions':len(times),'selector_blobs':sorted(programs),'measurements':times},separators=(',',':'))+'\n')
    print('Validated',len(times),'revisions and',len(programs),'versions of the upstream selector.')
if __name__=='__main__':main()

