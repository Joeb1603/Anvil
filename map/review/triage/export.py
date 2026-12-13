"""Split every problem the checker flagged (on the text as it now stands) into N files for reviewers."""
import json, sys, random
sys.path.insert(0, '/home/user/Anvil')
from mapbuilder.review import records, text_hash, requests
import os
N = int(sys.argv[1]); out = sys.argv[2]
only = set(sys.argv[3].split(',')) if len(sys.argv) > 3 else None
first = int(sys.argv[4]) if len(sys.argv) > 4 else 1
v = json.load(open('/home/user/Anvil/map/review/verify.json'))
recs = {r['id']: r for r in records()}
items = []
for k, x in v.items():
    if x.get('verdict') not in ('minor', 'major') or k not in recs:
        continue
    r = recs[k]
    if only and r['type'] not in only:
        continue
    if text_hash(r['text']) != x['hash']:
        continue  # rewritten since it was checked
    items.append({'id': k, 'type': r['type'], 'text': r['text'], 'page': r.get('page'),
                  'problems': [dict(p, n=i) for i, p in enumerate(x['problems'])]})
reqs = requests({{'place_overview':'place','place_history':'place'}.get(t,t) for t in (only or {'event','fight','town','place','recap'})})
os.makedirs(out + '/inputs', exist_ok=True)
for it in items:
    q = reqs.get(it['id']) or {}
    f = out + '/inputs/' + it['id'].replace('/', '_').replace(':', '__')[:150] + '.txt'
    open(f, 'w').write(q.get('user', '(no request)'))
    it['input_file'] = f
# balance by number of problems, keeping types mixed
items.sort(key=lambda i: (-len(i['problems']), i['id']))
bins = [[] for _ in range(N)]; load = [0] * N
for it in items:
    j = load.index(min(load)); bins[j].append(it); load[j] += len(it['problems'])
for j, b in enumerate(bins):
    json.dump({'records': b}, open(f'{out}/set{j+first}.json', 'w'), ensure_ascii=False, indent=1)
print(len(items), 'records', sum(load), 'problems', load)
