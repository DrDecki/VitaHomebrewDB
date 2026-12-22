import json, os, re, subprocess, time, urllib.request
HOOK = os.environ.get('DISCORD_WEBHOOK'); BEFORE = os.environ.get('BEFORE', ''); AFTER = os.environ.get('AFTER', 'HEAD')
FILES = {'apps.json': 'PS Vita', 'psp_apps.json': 'PSP', 'preserved/plugins.json': 'Plugin', 'preserved/tools.json': 'PC tool'}
ICON = 'https://raw.githubusercontent.com/DrDecki/VitaHomebrewDB/main/icons/'
if not HOOK: print('kein Webhook gesetzt'); raise SystemExit
if not BEFORE or set(BEFORE) == {'0'}: BEFORE = AFTER + '~1'
def clean(t): return re.sub(r'[\[\]]', '', t)
def load(rev, f):
    r = subprocess.run(['git', 'show', '%s:%s' % (rev, f)], capture_output=True)
    try: return {a['id']: a for a in json.loads(r.stdout)} if r.returncode == 0 else {}
    except Exception: return {}
lines = []; groups = {}
for f, kind in FILES.items():
    old, new = load(BEFORE, f), load(AFTER, f)
    for i, a in new.items():
        o = old.get(i); link = 'https://drdecki.github.io/#app-%s' % i
        tail = ' <%s>' % link if link else ''
        if o is None:
            groups.setdefault((kind, True), []).append('[%s](%s) %s by %s' % (clean(a['name']), link, a.get('version') or '', a.get('author') or '?'))
            lines.append((True, '**%s** %s by %s was added to VitaHomebrewDB (%s).%s' % (a['name'], a.get('version') or '', a.get('author') or '?', kind, tail)))
        elif (o.get('version') or '') != (a.get('version') or ''):
            groups.setdefault((kind, False), []).append('[%s](%s) %s (was %s)' % (clean(a['name']), link, a.get('version'), o.get('version')))
            lines.append((False, '**%s** was updated to %s (was %s).%s' % (a['name'], a.get('version'), o.get('version'), tail)))
def post(body):
    req = urllib.request.Request(HOOK, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'User-Agent': 'VitaHomebrewDB'})
    urllib.request.urlopen(req, timeout=30); time.sleep(2)
print('%d Aenderungen' % len(lines))
if len(lines) > 30:
    neu = sum(1 for n, l in lines if n)
    post({'content': '**VitaHomebrewDB:** %d new entries and %d updates' % (neu, len(lines) - neu)})
    for (kind, is_new), items in sorted(groups.items(), key=lambda g: not g[0][1]):
        parts = ['']
        for l in items:
            if len(parts[-1]) + len(l) + 1 > 4000: parts.append('')
            parts[-1] += l + '\n'
        for i, p in enumerate(parts):
            title = '%s: %d %s' % (kind, len(items), 'new' if is_new else 'updated') + (' (%d/%d)' % (i + 1, len(parts)) if len(parts) > 1 else '')
            post({'embeds': [{'title': title, 'description': p}]})
else:
    for k, (n, l) in enumerate(lines):
        if k: time.sleep(60)
        post({'content': l, 'flags': 4})
