"""Construct distinct ordered plans once the blinded choices are immutable."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def plans(case):
    d=ROOT/'inputs'/case
    path=json.loads((d/'baseline.json').read_text())
    model=[r['id'] for r in json.loads((d/'prediction.json').read_text())['choices']]
    return {'path':path,'model':model,'union':list(dict.fromkeys(path+model))}
if __name__=='__main__':
    rows=[]
    for case in ('A','B'):
        seen=set()
        for arm,ids in plans(case).items():
            if tuple(ids) in seen:continue
            seen.add(tuple(ids))
            for trial in (1,2):
                rows.append(dict(case=case,arm=arm,trial=trial,sha=json.loads((ROOT/'inputs'/case/'provenance.json').read_text())['head']))
    print(json.dumps({'include':rows},separators=(',',':')))
