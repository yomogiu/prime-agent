import json
from pathlib import Path
import subprocess
import sys

out=Path('output');out.mkdir()
sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd='source',text=True).strip()
assert sha==sys.argv[1]
p=subprocess.run(['cargo','test','--locked','-p','pa-tui','--lib','--no-run','--message-format=json'],cwd='source',capture_output=True,text=True)
events=[json.loads(l) for l in p.stdout.splitlines() if l.startswith('{')]
errors=[x['message'] for x in events if x.get('reason')=='compiler-message' and x['message'].get('level')=='error']
result={'sha':sha,'rc':p.returncode,'errors':[{'code':m['code']['code'] if m.get('code') else None,'message':m['message'],'locations':[(s['file_name'],s['line_start']) for s in m['spans'] if s['is_primary']]} for m in errors]}
(out/'compile.json').write_text(json.dumps(result,indent=2))
(out/'cargo.txt').write_text(p.stderr)
assert p.returncode==0 or errors

