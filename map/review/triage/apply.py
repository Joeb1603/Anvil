"""Fold reviewers' verdicts into the repo: real problems become pinned corrections, every verdict goes in the log."""
import json, sys, glob, datetime, subprocess, collections
sys.path.insert(0, '/home/user/Anvil')
from mapbuilder.review import LOG, save_log
S = '/home/user/Anvil/map/review/triage'  
ROOT = '/home/user/Anvil'
sets = {}
for f in glob.glob(S + '/set*.json'):
    for r in json.load(open(f))['records']:
        sets[r['id']] = r
v = json.load(open(ROOT + '/map/review/verify.json'))
corr_p = ROOT + '/map/summary_corrections.json'
corr = json.load(open(corr_p))
log = json.loads(LOG.read_text())
commit = subprocess.run(['git', '-C', ROOT, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()
today = datetime.date.today().isoformat()
count = collections.Counter(); bytype = collections.Counter(); added = 0; missing = []
for f in sorted(glob.glob(S + '/out*.json')):
    for r in json.load(open(f))['records']:
        rec = sets.get(r['id'])
        if not rec:
            missing.append(r['id']); continue
        probs = {p['n']: p for p in rec['problems']}
        findings = []
        for x in r['problems']:
            p = probs.get(x.get('n'))
            if not p:
                continue
            verdict = x.get('verdict')
            count[verdict] += 1; bytype[(rec['type'], verdict)] += 1
            findings.append({'claim': p['claim'], 'problem': p['kind'], 'checker_severity': p['severity'], 'verdict': verdict,
                             'severity': x.get('severity', ''), 'wiki_says': x.get('wiki_quote', ''), 'page': x.get('page', ''),
                             'fix': x.get('fact', '')})
            if verdict == 'real' and x.get('fact') and x.get('source'):
                lst = corr.setdefault(r['id'], [])
                if not any(c['fact'] == x['fact'] for c in lst):
                    c = {'fact': x['fact'].strip(), 'source': x['source'].strip()}
                    if x.get('expect'):
                        c['expect'] = x['expect'].strip()
                    lst.append(c); added += 1
        real = [y for y in findings if y['verdict'] == 'real']
        status = ('correction_needed' if any(y['severity'] == 'major' for y in real) else 'minor_only' if real else 'verified')
        entry = {'date': today, 'commit': commit, 'hash': v[r['id']]['hash'], 'by': 'session review of the AI check',
                 'status': status, 'findings': findings, 'sources': sorted({y['page'] for y in findings if y['page']})}
        log[r['id']] = [e for e in log.get(r['id'], []) if not (e['by'] == entry['by'] and e['hash'] == entry['hash'])] + [entry]
if '--write' in sys.argv:
    json.dump(corr, open(corr_p, 'w'), ensure_ascii=False, indent=1, sort_keys=True); open(corr_p, 'a').write('\n')
    save_log(log)
print(dict(count)); print(sorted(bytype.items())); print('corrections added', added, '| records with corrections', len(corr))
if missing: print('unknown ids', missing[:5])
