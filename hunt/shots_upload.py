"""Upload the reviewed screenshots (hunt/shots_pick.json) to the shots-* releases.

Writes hunt/shots_done.json (entry id -> URLs). Changes no catalog file.
"""
import hashlib, io, json, os, subprocess, tempfile, time, urllib.request
from collections import defaultdict
from PIL import Image
REPO = 'DrDecki/VitaHomebrewDB'; BASE = 'https://github.com/%s/releases/download/' % REPO
def gh(*a): return subprocess.run(['gh'] + list(a) + ['--repo', REPO], capture_output=True, text=True)
def get(u):
    for t in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'VitaHomebrewDB'}), timeout=60).read()
        except Exception as x: err = x; time.sleep(3)
    raise err
tmp = tempfile.mkdtemp(); groups = defaultdict(dict); done = []
for e in json.load(open('hunt/shots_pick.json')):
    urls = []
    for s in e['shots']:
        try: b = get(s['url'])
        except Exception as x: print('FEHLER', e['name'], s['url'], x); continue
        if hashlib.sha256(b).hexdigest() != s['sha']: print('GEAENDERT', e['name'], s['url']); continue
        ext = {'PNG': 'png', 'JPEG': 'jpg'}.get(s['fmt'])
        if not ext:
            o = io.BytesIO(); Image.open(io.BytesIO(b)).convert('RGB').save(o, 'PNG'); b, ext = o.getvalue(), 'png'
        n = '%s.%s' % (hashlib.sha256(b).hexdigest(), ext); p = os.path.join(tmp, n); open(p, 'wb').write(b)
        groups['shots-' + n[0]][n] = p; urls.append(BASE + 'shots-%s/%s' % (n[0], n))
    if urls: done.append(dict(db=e['db'], id=e['id'], name=e['name'], urls=urls))
have = set()
for tag, fs in sorted(groups.items()):
    r = gh('release', 'view', tag, '--json', 'assets', '--jq', '.assets[].name'); old = set(r.stdout.split()); new = [p for n, p in fs.items() if n not in old]
    if len(old) + len(new) > 990: print('VOLL', tag, len(old)); continue
    for i in range(0, len(new), 20):
        r = gh('release', 'upload', tag, *new[i:i + 20])
        if r.returncode: print('FEHLER', tag, r.stderr[:200])
    r = gh('release', 'view', tag, '--json', 'assets', '--jq', '.assets[].name'); now = set(r.stdout.split())
    have |= {BASE + tag + '/' + n for n in now}; print(tag, len(old), '->', len(now), flush=True)
for d in done: d['urls'] = [u for u in d['urls'] if u in have]
done = [d for d in done if d['urls']]
json.dump(done, open('hunt/shots_done.json', 'w'), indent=1); print(len(done), 'Eintraege', sum(len(d['urls']) for d in done), 'Bilder')
