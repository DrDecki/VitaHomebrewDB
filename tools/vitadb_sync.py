# Adds what VitaDB lists and the catalog does not have yet.
# Usage: python3 tools/vitadb_sync.py [--write] [--only NAME]
# Runs watch_vitadb.py first and works through its list of new entries.
# Vita homebrews with a VPK in their GitHub release point at that release.
# Everything else is taken over from VitaDB as it is.
# Skipped: blocklist entries and Gameloft. Nightly builds are allowed, tools/nightly.py keeps them current.
# VitaDB download links (get_hb_url.php) are replaced by the GitHub asset they
# point at, or by a copy in the mirror release.
# python3 tools/vitadb_sync.py --fix-urls does that for entries already in the catalog.
import datetime, hashlib, json, os, re, subprocess, sys, tempfile, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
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


class _Chain(urllib.request.HTTPRedirectHandler):
    def __init__(self):
        self.urls = []

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.urls.append(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def resolve(url, tag):
    """Return (url, size, md5) for a VitaDB download link: the GitHub asset it
    redirects to, or a copy uploaded to the mirror release. size/md5 are None
    when the file was not downloaded."""
    ch = _Chain()
    r = urllib.request.build_opener(ch).open(urllib.request.Request(url, headers={'User-Agent': 'VitaHomebrewDB'}), timeout=900)
    gh_asset = next((u for u in ch.urls if re.match(r'https://github\.com/[^/]+/[^/]+/releases/download/', u)), None)
    if gh_asset:
        r.close()
        return gh_asset, None, None
    final = r.geturl()
    if 'text/html' in (r.headers.get('Content-Type') or ''):
        r.close()
        raise ValueError('web page instead of a file: ' + final[:80])
    data = r.read()
    base = os.path.basename(urllib.parse.unquote(urllib.parse.urlparse(final).path)) or 'download.bin'
    p = os.path.join(tempfile.gettempdir(), re.sub(r'[^A-Za-z0-9._-]+', '_', tag + '-' + base))
    open(p, 'wb').write(data)
    from media import mirror_upload
    m = mirror_upload(p)
    os.unlink(p)
    if not m:
        raise ValueError('mirror upload failed')
    return m, str(len(data)), hashlib.md5(data).hexdigest()


def fix_url(e):
    """Replace a get_hb_url link in entry e. Returns an error text or None."""
    if 'get_hb_url' not in (e.get('url') or ''):
        return None
    m = re.search(r'id=(\d+)', e['url'])
    try:
        u, size, md5 = resolve(e['url'], 'vitadb%s' % (m.group(1) if m else e['id']))
    except Exception as x:
        return str(x)
    e['url'] = u
    if size:
        e['size'], e['hash'] = size, md5
    return None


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
    err = fix_url(e)
    if err:
        print('        Download-Link bleibt bei VitaDB: %s' % err)
    d.insert(0, e)
    save(f, d)
    return e['id'], f


def words(t):
    return set(re.findall(r'[a-z]+|\d+', t.lower())) - {'vita', 'psvita', 'ps', 'psv', 'port', 'vpk', 'the', 'a', 'v'}


def fit(name, other):
    """How well two names match, from 0 to 1. Extra words count against it,
    so "Game" does not pick "Game 2"."""
    x, y = words(name), words(other)
    return len(x & y) / len(x | y) if x | y else 0


def strip_version(t):
    return re.sub(r'[-_. ]?v?\d+(\.\d+)+.*$', '', re.sub(r'\.vpk$', '', t, flags=re.I), flags=re.I)


def pick_asset(rel, name):
    """The VPK that belongs to the entry. One repository can ship several games,
    either as several VPKs in a release or with tags like ports/<game>/<version>."""
    rel = [(r, [a for a in r.get('assets', []) if a['name'].lower().endswith('.vpk') and not BAD.search(a['name'])])
           for r in rel if not r.get('draft')]
    rel = [(r, c) for r, c in rel if c]
    if not rel:
        return None
    if len({r['tag_name'].rsplit('/', 1)[0] for r, _ in rel if '/' in r['tag_name']}) > 1:
        rel = [(r, c) for r, c in rel if '/' in r['tag_name']]
        game = max((r['tag_name'].rsplit('/', 1)[0].rsplit('/', 1)[-1] for r, _ in rel), key=lambda g: fit(name, g))
        if not fit(name, game):
            return None
        rel = [(r, c) for r, c in rel if r['tag_name'].rsplit('/', 1)[0].rsplit('/', 1)[-1] == game]
    r, c = rel[0]
    return r, max(c, key=lambda a: fit(name, strip_version(a['name'])))


def in_catalog(url):
    """The Vita entry that already uses this file, if any."""
    file = lambda u: re.sub(r'/releases/download/.*/', '/', u or '').lower()
    return next((x for x in load('apps.json') if file(x['url']) == file(url)), None)


SEEN = 'vitadb_seen.json'


def mark_seen(label, v):
    d = load(SEEN)
    k = '%s:%s' % (label, v.get('id'))
    if k not in d:
        json.dump(sorted(d + [k]), open(SEEN, 'w', encoding='utf-8'), indent=1)


def from_release(v, name, author, repo, best):
    r, a = best
    info = gh('repos/' + repo) or {}
    org = (info.get('owner') or {}).get('type') == 'Organization'
    au = author if org or MULTI.search(author) else repo.split('/')[0]
    ver = 'v.' + (re.sub(r'^[^\d]*', '', r['tag_name'].rsplit('/', 1)[-1]) or '1.0')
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


if '--fix-urls' in sys.argv:
    for f in FILES:
        d = load(f)
        hit = False
        for e in d:
            if 'get_hb_url' in (e.get('url') or ''):
                err = fix_url(e)
                hit = hit or not err
                print('  %-6s %-34s %s' % ('FEHLER' if err else 'OK', e['name'][:34], err or e['url'][:90]), flush=True)
        if hit:
            save(f, d)
    sys.exit(0)

subprocess.run(['python3', 'watch_vitadb.py'], capture_output=True)
if not os.path.exists('vitadb_issue.md'):
    print('nichts Neues bei VitaDB')
    sys.exit(0)
vd = {}
for label, (ep, _) in EP.items():
    req = urllib.request.Request(VDB + ep + '.php', data=b'', headers={'User-Agent': 'VitaHomebrewDB'})
    for a in json.load(urllib.request.urlopen(req, timeout=90)):
        vd[(label, a['name'], a.get('author') or '?')] = a
t = open('vitadb_issue.md', encoding='utf-8').read()
neu = re.findall(r'^- \*\*(.+?)\*\* by (.+?) \*\((.+?), (.+?)\)\*  —  (.+)$', t, re.M)
if ONLY:
    neu = [x for x in neu if x[0] == ONLY]
done = ok = 0
for name, author, label, datum, src in neu:
    src = '' if src.strip() == 'no repository' else src.strip()
    v = vd.get((label, name, author))
    if not v:
        print('  HAND  %-34s nicht mehr auf VitaDB' % name[:34])
        continue
    why = blocked(v, name, author, src)
    if why:
        print('  SKIP  %-34s %s' % (name[:34], why))
        continue
    if name in SKIP:
        print('  SKIP  %-34s in SKIP' % name[:34])
        continue
    m = re.search(r'github\.com/([^/\s]+/[^/\s?#]+)', src)
    repo = re.sub(r'(\.git)?/*$', '', m.group(1)) if m else None
    best = None
    if label == 'Vita homebrews' and repo:
        best = pick_asset(gh('repos/%s/releases?per_page=100' % repo) or [], name)
    old = in_catalog(best[1]['browser_download_url']) if best else None
    if old:
        print('  HAND  %-34s same file as %s %s' % (name[:34], old['id'], old['name']))
        continue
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
            mark_seen(label, v)
            print('  OK    %-34s GitHub %s' % (name[:34], ver), flush=True)
            continue
        print('        add_app: %s, nehme VitaDB' % last[:70])
    try:
        nid, f = take_over(v, label, author)
        ok += 1
        mark_seen(label, v)
        print('  OK    %-34s von VitaDB, id %s in %s' % (name[:34], nid, f), flush=True)
    except Exception as e:
        print('  FEHLER %-33s %s' % (name[:34], e), flush=True)
print('\n%d von %d eingetragen' % (ok, len(neu)) if WRITE else '\n%d Kandidaten (Probelauf, --write zum Eintragen)' % len(neu))
