#!/usr/bin/env python3
"""Print a review sheet for candidate repositories.

Usage: python3 tools/check_repos.py list.txt   (one owner/repo per line)
"""
import base64, json, re, subprocess, sys

def gh(path):
    r = subprocess.run(['gh', 'api', path], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None

have = set()
for f in ('apps.json', 'psp_apps.json', 'preserved/plugins.json'):
    try:
        for e in json.load(open(f, encoding='utf-8')):
            for k in ('source', 'release_page', 'url'):
                m = re.search(r'github\.com/([^/]+/[^/#?]+)', e.get(k) or '')
                if m: have.add(m.group(1).lower().removesuffix('.git'))
    except FileNotFoundError:
        pass

KW = re.compile(r'own (copy|legal|game|apk|ipa|data|rom|iso)|legally|not (be )?includ|no game|game (data|files)|data files|mediafire|mega\.nz|drive\.google|archive\.org|steam|gog|\.apk|\.ipa|\.obb|leak|decomp|permission|gameloft', re.I)

for line in open(sys.argv[1], encoding='utf-8'):
    r = line.strip()
    if not r or r.startswith('#'): continue
    print('== ' + r + ('  [ALREADY IN CATALOG]' if r.lower() in have else ''), flush=True)
    i = gh('repos/' + r)
    if not i:
        print('   repo not reachable'); continue
    par = (' of ' + i['parent']['full_name']) if i.get('parent') else ''
    print('   owner=%s license=%s fork=%s%s archived=%s | %s' % (i['owner']['login'], (i.get('license') or {}).get('spdx_id'), i['fork'], par, i['archived'], (i.get('description') or '')[:150]))
    rel = gh('repos/%s/releases?per_page=1' % r)
    if rel:
        print('   %s pre=%s: %s' % (rel[0]['tag_name'], rel[0]['prerelease'], ', '.join('%s %.1fMB' % (a['name'], a['size'] / 1048576) for a in rel[0]['assets'])[:300]))
    else:
        print('   no releases')
    rd = gh('repos/%s/readme' % r)
    if rd:
        t = base64.b64decode(rd['content']).decode('utf-8', 'replace')
        for h in [l.strip()[:160] for l in t.splitlines() if KW.search(l)][:5]:
            print('   > ' + h)
