import datetime, difflib, hashlib, io, json, os, re, subprocess, sys, time, urllib.parse, urllib.request, zipfile
from media import mirror_upload, MIRROR_RE
import changelog
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ('apps.json', 'psp_apps.json', 'preserved/plugins.json', 'preserved/tools.json')
WRITE = '--write' in sys.argv
ONLY = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
BAD = ('-logging', '-debug', '-test', '_test', '_wip', '-wip', 'blank', 'source', 'partial', 'symbols', 'no-demo', 'nodemo')
NOTVITA = ('psp', 'windows', 'linux', 'macos', 'android', 'ios', '3ds', 'switch', 'builder', 'importer', 'source')
MIRROR = 'https://github.com/DrDecki/VitaHomebrewDB/releases/download/mirror/'
HOSTS = [('github', r'https?://github\.com/([^/\s]+)/([^/\s?#]+)'),
         ('gitlab', r'https?://gitlab\.com/([^/\s]+)/([^/\s?#]+)')]
DEAD = {}
def get(u):
    host = u.split('/')[2]
    if DEAD.get(host, 0) >= 2: return None
    try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'VitaHomebrewDB'}), timeout=15))
    except Exception:
        DEAD[host] = DEAD.get(host, 0) + 1
        if DEAD[host] == 2: print('  %s antwortet nicht, wird uebersprungen' % host, flush=True)
        return None
GHCACHE = {}
def prefetch(keys):
    keys = sorted(set(keys))
    for i in range(0, len(keys), 50):
        part = keys[i:i + 50]; q = []
        for n, k in enumerate(part):
            o, r = k.split('/', 1)
            q.append('r%d: repository(owner: %s, name: %s) { releases(first: 4, orderBy: {field: CREATED_AT, direction: DESC}) '
                     '{ nodes { tagName isPrerelease isDraft description releaseAssets(first: 40) { nodes { name downloadUrl size } } } } }'
                     % (n, json.dumps(o), json.dumps(r)))
        res = subprocess.run(['gh', 'api', 'graphql', '-f', 'query={' + ' '.join(q) + '}'], capture_output=True, text=True, timeout=180)
        try: data = json.loads(res.stdout).get('data') or {}
        except Exception: data = {}
        for n, k in enumerate(part):
            repo = data.get('r%d' % n)
            if not repo: continue
            GHCACHE[k] = [{'tag_name': x['tagName'], 'prerelease': x['isPrerelease'], 'draft': x['isDraft'], 'body': x.get('description') or '',
                           'assets': [{'name': y['name'], 'browser_download_url': urllib.parse.quote(y['downloadUrl'], safe=':/%?=&'), 'size': y['size']}
                                      for y in x['releaseAssets']['nodes']]} for x in repo['releases']['nodes']]
        print('  vorab geladen: %d / %d Repos' % (min(i + 50, len(keys)), len(keys)), flush=True)
def releases(host, key):
    if host == 'github': return GHCACHE.get(key)
    if host == 'gitea': return get('https://git.silica.codes/api/v1/repos/%s/releases?limit=4' % key)
    raw = get('https://gitlab.com/api/v4/projects/%s/releases?per_page=4' % urllib.parse.quote(key, safe='')) or []
    return [{'tag_name': r.get('tag_name'), 'prerelease': False, 'draft': False, 'body': r.get('description') or '',
             'assets': [{'name': l.get('name'), 'browser_download_url': l.get('url'), 'size': 0}
                        for l in (r.get('assets') or {}).get('links') or []]} for r in raw]
def repo_of(a):
    for field in ('release_page', 'source', 'url'):
        v = a.get(field) or ''
        if 'DrDecki/VitaHomebrewDB' in v: continue
        for host, pat in HOSTS:
            m = re.match(pat, v)
            if m: return host, '%s/%s' % (m.group(1), re.sub(r'\.git$', '', m.group(2)))
    return None, None
def vernum(s): return [int(x) for x in re.findall(r'\d+', s or '')[:4]]
def slug(s): return re.sub(r'[^a-z0-9]', '', (s or '').lower())
def ok_asset(x, ext): return os.path.splitext(x['name'])[1].lower() == ext and not any(w in x['name'].lower() for w in BAD) and 'discordapp' not in (x.get('browser_download_url') or '')
todo, keys = [], []
for f in FILES:
    for a in json.load(open(os.path.join(ROOT, f), encoding='utf-8')):
        if ONLY and slug(a['name']) != slug(ONLY): continue
        h, k = repo_of(a)
        if h == 'github': keys.append(k)
prefetch(keys)
for f in FILES:
    for a in json.load(open(os.path.join(ROOT, f), encoding='utf-8')):
        if 'nightly' in (a.get('version') or '').lower(): continue
        if ONLY and slug(a['name']) != slug(ONLY): continue
        host, key = repo_of(a)
        if not key: continue
        rel = releases(host, key)
        if not rel: continue
        ext = os.path.splitext(a['url'].split('?')[0])[1].lower()
        oname = a['url'].split('?')[0].rsplit('/', 1)[-1].lower()
        stem = re.sub(r'\d', '', slug(os.path.splitext(oname)[0]))
        wrap = bool(re.match(MIRROR_RE, a['url'])) and ext == '.vpk'
        best = None
        allpre = not any(not x.get('prerelease') and not x.get('draft') for x in rel)
        curpre = bool(re.search(r'alpha|beta|rc|pre|playtest', a.get('version') or '', re.I))
        for r in rel:
            if r.get('draft') or (r.get('prerelease') and not (allpre or curpre)): continue
            cands = [x for x in r.get('assets', []) if ok_asset(x, ext) and (lambda st: not stem or not st or stem in st or st in stem)(re.sub(r'\d', '', slug(os.path.splitext(x['name'])[0])))]
            if cands:
                exact = [x for x in cands if x['name'].lower() == oname]
                best = (r, exact[0] if exact else max(cands, key=lambda c: difflib.SequenceMatcher(None, c['name'].lower(), oname).ratio()), False); break
            if wrap:
                zs = [x for x in r.get('assets', []) if ok_asset(x, '.zip') and not any(w in x['name'].lower() for w in NOTVITA)]
                if zs: best = (r, zs[0], True); break
        if not best: continue
        r, x, z = best
        kern = re.sub(r'^(v|ver|version|release|vita)[-_. ]*', '', r['tag_name'] or '', flags=re.I)
        if not re.match(r'^[0-9]+(\.[0-9]+)*[a-z]?(-?(alpha|beta|rc)[.-]?[0-9]*)?$', kern, re.I): continue
        nv, av, bv = 'v.' + kern, vernum(kern), vernum(a.get('version'))
        if [i for i in av if i] == [i for i in bv if i] or av <= bv: continue
        if x['browser_download_url'] == a['url']: continue
        data = None
        d0 = (a.get('data') or '').strip()
        if d0 and '/releases/download/' in d0:
            dn = d0.rsplit('/', 1)[-1]
            data = next(((y['browser_download_url'], y.get('size', 0)) for y in r['assets'] if y['name'] == dn), None)
        print('  %-28s %-14s -> %-12s %s%s%s' % (a['name'][:28], (a.get('version') or '')[:14], nv, x['name'][:26], '  +data' if data else '', '  (aus ZIP)' if z else ''), flush=True)
        todo.append((f, a['id'], a['name'], a.get('version'), nv, kern, oname, x['browser_download_url'], x['name'], data, z, r.get('body') or ''))
print('\n%d Aktualisierungen%s' % (len(todo), '' if WRITE else ' (Probelauf)'))
if not WRITE: sys.exit()
done = []
for k, (f, i, name, ov, nv, kern, ofile, url, nfile, data, z, notes) in enumerate(todo):
    if k and len(todo) < 50: time.sleep(60)
    try: b = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'v'}), timeout=900).read()
    except Exception as e: print('  %s: Download fehlgeschlagen, %s' % (name, type(e).__name__)); continue
    if z:
        zf = zipfile.ZipFile(io.BytesIO(b)); vi = next((m for m in zf.infolist() if m.filename.lower().endswith('.vpk')), None)
        if not vi: print('  %s: keine VPK in der ZIP' % name); continue
        b = zf.read(vi); nfile = '%s-%s.vpk' % (re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-'), kern)
        tmp = os.path.join('/tmp', nfile); open(tmp, 'wb').write(b)
        url = mirror_upload(tmp)
        if not url: print('  %s: Upload fehlgeschlagen' % name); continue
    short = changelog.shorten(notes); why = changelog.check(notes, short)
    if '/drdecki/' in url.lower() and '/vitahomebrewdb/' not in url.lower(): short = changelog.original(notes); why = '' if short else 'no usable release notes'
    p = os.path.join(ROOT, f); d = json.load(open(p, encoding='utf-8'))
    for a in d:
        if a['id'] == i:
            a.update(changelog=short, version=nv, url=url, size=str(len(b)), hash=hashlib.md5(b).hexdigest(),
                     updated=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
            if data: a.update(data=data[0], data_size=str(data[1] or a.get('data_size') or '0'))
    json.dump(d, open(p, 'w', encoding='utf-8'), indent=4, ensure_ascii=False)
    done.append('- **%s** %s -> %s  \n  `%s` -> `%s` (%.1f MB)%s' % (name, ov, nv, ofile, nfile, len(b) / 1048576.0, (', data file updated too' if data else '') + ('  \n  changelog: ' + why if why else '')))
    print('  geschrieben: %s %s' % (i, nv), flush=True)
open(os.path.join(ROOT, 'update_report.md'), 'w', encoding='utf-8').write('## Updates found\n\n' + ('\n'.join(done) if done else 'None.') + '\n')
if os.environ.get('GITHUB_OUTPUT'):
    open(os.environ['GITHUB_OUTPUT'], 'a').write('count=%d\n' % len(done))
