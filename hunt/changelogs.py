"""Fetch the release notes for every catalog entry with a GitHub repository.

Reads the catalogs from main, writes hunt/changelogs.json. Changes no catalog file.
"""
import json, re, subprocess, time, urllib.request
RAW = 'https://raw.githubusercontent.com/DrDecki/VitaHomebrewDB/main/'
def repo(e):
    for k in ('url', 'release_page', 'source'):
        m = re.search(r'github\.com/([\w.-]+/[\w.-]+)', e.get(k) or '')
        if m and not m.group(1).startswith('DrDecki/VitaHomebrewDB'): return re.sub(r'\.git$', '', m.group(1))
repos = {}
for f in ('apps.json', 'psp_apps.json', 'preserved/plugins.json', 'preserved/tools.json'):
    for e in json.loads(urllib.request.urlopen(RAW + f).read()):
        r = repo(e)
        if r: repos.setdefault(r.lower(), r)
todo, out = list(repos.values()), {}
print(len(todo), 'repositories', flush=True)
def ask(p):
    q = '{' + ' '.join('r%d:repository(owner:%s,name:%s){releases(first:15,orderBy:{field:CREATED_AT,direction:DESC}){totalCount nodes{tagName name publishedAt isPrerelease description releaseAssets(first:30){nodes{name}}}}}' % (n, *map(json.dumps, r.split('/'))) for n, r in enumerate(p)) + '}'
    for t in range(3):
        r = subprocess.run(['gh', 'api', 'graphql', '-f', 'query=' + q], capture_output=True, text=True)
        try:
            d = json.loads(r.stdout).get('data')
            if d: return d
        except ValueError: pass
        time.sleep(5)
    print('retry failed', r.stderr[:150], flush=True)
for i in range(0, len(todo), 20):
    p = todo[i:i + 20]; d = ask(p)
    if d is None:
        d = {}
        for n, r in enumerate(p): d['r%d' % n] = (ask([r]) or {}).get('r0')
    for n, r in enumerate(p):
        x = d.get('r%d' % n)
        if not x: print('missing', r); continue
        x = x['releases']
        out[r.lower()] = dict(total=x['totalCount'], rel=[dict(tag=y['tagName'], name=y['name'], date=y['publishedAt'], pre=y['isPrerelease'], text=y['description'] or '', files=[z['name'] for z in y['releaseAssets']['nodes']]) for y in x['nodes']])
json.dump(out, open('hunt/changelogs.json', 'w'), indent=0, ensure_ascii=False)
print(len(out), 'done')
