# Adds what VitaDB lists and the catalog does not have yet.
# Usage: python3 tools/vitadb_sync.py [--write] [--only NAME]
# Runs watch_vitadb.py first and works through its list of new entries.
# Vita homebrews with a VPK in their GitHub release point at that release.
# Everything else is taken over from VitaDB as it is.
# Skipped: blocklist entries, Gameloft and nightly-only entries.
import datetime, hashlib, json, os, re, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
WRITE = '--write' in sys.argv
ONLY = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
VDB = 'https://www.rinnegatamante.eu/vitadb/'
EP = {'Vita homebrews': ('list_hbs_by_titleid', 'apps.json'),
      'Plugins': ('list_plugins_json', 'preserved/plugins.json'),
      'PSP homebrews': ('list_psp_hbs_json', 'psp_apps.json'),
      'PC tools': ('list_tools_json', 'preserved/tools.json')}
FILES = [f for _, f in EP.values()]
PLACEHOLDER = {'apps.json': '18746b487153dc1ca3d728ce57b841b6e8faeca65a0900aa46864f73d07642c8.png',
               'psp_apps.json': '69c8d9a67034bd7c494bf68a82d26dfe065782e0ec9b12dced99e314cd62d851.png'}
SKIP = {'Shards of Dawn'}
BAD = re.compile(r'-logging|-debug|-test|_test|blank|source|symbols', re.I)
TYP = {'1': 'original', '2': 'port', '4': 'utility', '5': 'emulator'}
MULTI = re.compile(r'&|,|\sand\s|/')
BL = json.load(open('blocklist.json', encoding='utf-8'))
AL = json.load(open('author_aliases.json', encoding='utf-8'))


def load(f):
    return json.load(open(f, encoding='utf-8'))


def save(f, d):
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    for x in d:
        if not x.get('added'):
            x['added'] = stamp
    json.dump(d, open(f, 'w', encoding='utf-8'), indent=4, ensure_ascii=False)


def next_id():
    return str(max(int(x['id']) for f in FILES for x in load(f)) + 1)


def gh(p):
    r = subprocess.run(['gh', 'api', p], capture_output=True, text=True, timeout=90)
    return json.loads(r.stdout) if r.returncode == 0 else None


def get(u, t=120):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'VitaHomebrewDB'}), timeout=t).read()


def blocked(v, name, author, src):
    if any(b['match'].lower() in (author + ' ' + src).lower() for b in BL['authors']):
        return 'blocklist'
    if any(re.search(b['match'], name, re.I) for b in BL['names']):
        return 'blocklist'
    text = ' '.join(str(v.get(k) or '') for k in ('name', 'author', 'description', 'long_description'))
    if re.search(r'gameloft', text, re.I):
        return 'Gameloft'
    return None


def icon_from(v, f):
    i = (v.get('icon') or '').strip()
    if i:
        try:
            b = get(i if i.startswith('http') else VDB + 'icons/' + i, 60)
            if b[:8] == b'\x89PNG\r\n\x1a\n':
                n = hashlib.sha256(b).hexdigest() + '.png'
                open(os.path.join('icons', n), 'wb').write(b)
                return n
        except Exception:
            pass
    return PLACEHOLDER.get(f, '')


def take_over(v, label, author):
    f = EP[label][1]
    d = load(f)
    keys = list(d[0].keys()) if d else list(v.keys())
    e = {}
    for k in keys:
        x = v.get(k)
        e[k] = '' if x is None else (x if isinstance(x, str) else str(x))
    for k in ('url', 'data'):
        if e.get(k) and not e[k].startswith('http'):
            e[k] = VDB + e[k].lstrip('/')
    for k in ('size', 'data_size', 'trophies', 'status', 'score', 'downloads'):
        if k in e and not e[k]:
            e[k] = '0'
    e.update(id=next_id(), author=AL.get(author, author), date=datetime.date.today().isoformat(),
             downloads='0', screenshots='', added='')
    if 'updated' in e:
        e['updated'] = ''
    if 'icon' in keys:
        e['icon'] = icon_from(v, f)
    d.insert(0, e)
    save(f, d)
    return e['id'], f


def from_release(v, name, author, repo, best):
    r, a = best
    info = gh('repos/' + repo) or {}
    org = (info.get('owner') or {}).get('type') == 'Organization'
    au = author if org or MULTI.search(author) else repo.split('/')[0]
    ver = 'v.' + (re.sub(r'^[^\d]*', '', r['tag_name']) or '1.0')
    desc = (v.get('description') or name + ' for PSVITA.').strip()
    args = ['python3', 'add_app.py', '--url', a['browser_download_url'], '--type', TYP.get(str(v.get('type')), 'original'),
            '--author', au, '--desc', desc, '--long-desc', (v.get('long_description') or desc).strip(),
            '--source', 'https://github.com/' + repo, '--release-page', 'https://github.com/%s/releases' % repo,
            '--version', ver]
    if (v.get('requirements') or '').strip():
        args += ['--requirements', v['requirements'].strip()]
    if (v.get('data') or '').strip().startswith('http'):
        args += ['--data', v['data'].strip()]
    out = subprocess.run(args, capture_output=True, text=True)
    last = ((out.stdout + out.stderr).strip().splitlines() or ['?'])[-1]
    return out.returncode == 0, ver, last


subprocess.run(['python3', 'watch_vitadb.py'], capture_output=True)
if not os.path.exists('vitadb_issue.md'):
    print('nichts Neues bei VitaDB')
    sys.exit(0)
vd = {}
for label, (ep, _) in EP.items():
    req = urllib.request.Request(VDB + ep + '.php', data=b'', headers={'User-Agent': 'VitaHomebrewDB'})
    for a in json.load(urllib.request.urlopen(req, timeout=90)):
        vd[(label, a['name'])] = a
t = open('vitadb_issue.md', encoding='utf-8').read()
neu = re.findall(r'^- \*\*(.+?)\*\* by (.+?) \*\((.+?), (.+?)\)\*  —  (.+)$', t, re.M)
if ONLY:
    neu = [x for x in neu if x[0] == ONLY]
done = ok = 0
for name, author, label, datum, src in neu:
    src = '' if src.strip() == 'no repository' else src.strip()
    v = vd.get((label, name))
    if not v:
        print('  HAND  %-34s nicht mehr auf VitaDB' % name[:34])
        continue
    why = blocked(v, name, author, src)
    if why:
        print('  SKIP  %-34s %s' % (name[:34], why))
        continue
    if name in SKIP or 'nightly' in (v.get('version') or '').lower():
        print('  SKIP  %-34s nightly' % name[:34])
        continue
    m = re.search(r'github\.com/([^/\s]+/[^/\s?#]+)', src)
    repo = re.sub(r'(\.git)?/*$', '', m.group(1)) if m else None
    best = None
    if label == 'Vita homebrews' and repo:
        rel = gh('repos/%s/releases?per_page=3' % repo) or []
        best = next(((r, a) for r in rel if not r.get('draft') for a in r.get('assets', [])
                     if a['name'].lower().endswith('.vpk') and not BAD.search(a['name'])), None)
    if not WRITE:
        print('  OK    %-34s %s' % (name[:34], 'GitHub-Release' if best else 'von VitaDB (%s)' % label))
        continue
    if done and len(neu) < 50:
        time.sleep(60)
    done += 1
    if best:
        good, ver, last = from_release(v, name, author, repo, best)
        if good:
            ok += 1
            print('  OK    %-34s GitHub %s' % (name[:34], ver), flush=True)
            continue
        print('        add_app: %s, nehme VitaDB' % last[:70])
    try:
        nid, f = take_over(v, label, author)
        ok += 1
        print('  OK    %-34s von VitaDB, id %s in %s' % (name[:34], nid, f), flush=True)
    except Exception as e:
        print('  FEHLER %-33s %s' % (name[:34], e), flush=True)
print('\n%d von %d eingetragen' % (ok, len(neu)) if WRITE else '\n%d Kandidaten (Probelauf, --write zum Eintragen)' % len(neu))
