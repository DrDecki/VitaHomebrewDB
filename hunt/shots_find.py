"""Find real console screenshots for games without any (Vita 960x544, PSP 480x272).

Looks at the README, the release notes and the image files of each linked repository.
Writes hunt/shots.json and contact sheets (hunt/sheets/*.jpg) for review. Changes no catalog file.
"""
import io, json, os, re, subprocess, shutil, tempfile, hashlib, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw
IMG = r'\.(?:png|jpe?g|webp|bmp)'
BAD = re.compile(r'sce_sys|livearea|live_area|/(?:pic[01]|bg\d*|bg0|icon\w*|startup|splash|logo|banner|cover|template|background|loading)\b|badge|shields\.io|\bicon|box ?art|ko-fi|assets/(?:ui|gfx|textures?)|textures?/', re.I)
HINT = re.compile(r'screen|shot|capture|gameplay|in-?game|preview|vita|psp|\d{4}-\d\d-\d\d', re.I)
def get(u, n=8_000_000):
    r = urllib.request.Request(u, headers={'User-Agent': 'VitaHomebrewDB'})
    return urllib.request.urlopen(r, timeout=30).read(n)
def refs(text, repo):
    out = re.findall(r'!\[[^\]]*\]\(\s*<?([^)\s>]+)', text) + re.findall(r'<img[^>]+src\s*=\s*["\']?([^"\'\s>]+)', text, re.I) + re.findall(r'https://github\.com/user-attachments/assets/[\w-]+', text)
    res = []
    for u in out:
        m = re.match(r'https?://github\.com/([^/]+/[^/]+)/(?:blob|raw)/(.+)', u)
        if m: u = 'https://raw.githubusercontent.com/%s/%s' % (m.group(1), m.group(2).split('?')[0])
        elif not re.match(r'https?:', u): u = 'https://raw.githubusercontent.com/%s/HEAD/%s' % (repo, u.split('?')[0].lstrip('./'))
        res.append(u)
    return res
def job(e):
    try:
        repo, psp = e['repo'], e['db'] == 'psp_apps.json'; text = '\n'.join(e.get('notes', [])); files = []
        t = tempfile.mkdtemp()
        try:
            env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
            subprocess.run(['git', 'clone', '-q', '--depth', '1', '--filter=blob:none', '--no-checkout', 'https://github.com/' + repo, t + '/r'], capture_output=True, timeout=120, env=env)
            files = subprocess.run(['git', '-C', t + '/r', '-c', 'core.quotepath=off', 'ls-tree', '-r', '--name-only', 'HEAD'], capture_output=True, text=True, timeout=60).stdout.split('\n')
        except Exception: pass
        shutil.rmtree(t, ignore_errors=True)
        raw = lambda p: 'https://raw.githubusercontent.com/%s/HEAD/%s' % (repo, urllib.parse.quote(p))
        for f in files:
            if re.match(r'(?:docs/|\.github/)?readme[^/]*$', f, re.I):
                try: text += '\n' + get(raw(f)).decode('utf8', 'replace')
                except Exception: pass
        c = refs(text, repo) + [raw(f) for f in files if re.search(IMG + '$', f, re.I) and HINT.search(f.rsplit('/', 1)[-1] + ' ' + '/'.join(f.split('/')[-3:-1]))]
        seen, out = set(), []
        for u in list(dict.fromkeys(c))[:60]:
            if BAD.search(urllib.parse.unquote(u.split('/HEAD/')[-1])): continue
            try: b = get(u); im = Image.open(io.BytesIO(b)); w, h = im.size; im.load()
            except Exception: continue
            ok = (w, h) == (960, 544) or (psp and (w, h) in ((480, 272), (1440, 816), (1920, 1088)))
            weak = not ok and w >= 640 and 1.74 < w / h < 1.79 and bool(re.search('vita|psv|psp', repo, re.I))
            s = hashlib.sha256(b).hexdigest()
            if not (ok or weak) or s in seen or im.format not in ('PNG', 'JPEG', 'WEBP', 'BMP'): continue
            seen.add(s); th = im.convert('RGB'); th.thumbnail((240, 136))
            out.append(dict(url=u, sha=s, size=[w, h], fmt=im.format, exact=ok, th=th))
        out.sort(key=lambda x: not x['exact'])
        return e, out[:8]
    except Exception as x:
        print(e.get('repo'), repr(x)[:80]); return e, []
def main():
    todo = []
    for db in ('apps.json', 'psp_apps.json'):
        for e in json.load(open(db)):
            if e['screenshots'] or e['type'] in ('4', '5'): continue
            m = re.search(r'github\.com/([\w.-]+/[\w.-]+)', e['source'] or '') or re.search(r'github\.com/([\w.-]+/[\w.-]+)', e['release_page'] or '') or re.search(r'github\.com/([\w.-]+/[\w.-]+)', e['url'] or '')
            if m and not m.group(1).startswith('DrDecki/VitaHomebrewDB'): todo.append(dict(db=db, id=e['id'], name=e['name'], repo=re.sub(r'\.git$', '', m.group(1))))
    print(len(todo), 'Spiele zu pruefen', flush=True)
    for i in range(0, len(todo), 50):
        p = todo[i:i + 50]
        q = '{' + ' '.join('r%d:repository(owner:%s,name:%s){releases(first:6,orderBy:{field:CREATED_AT,direction:DESC}){nodes{description}}}' % (n, *map(json.dumps, e['repo'].split('/'))) for n, e in enumerate(p)) + '}'
        r = subprocess.run(['gh', 'api', 'graphql', '-f', 'query=' + q], capture_output=True, text=True)
        try: d = json.loads(r.stdout).get('data') or {}
        except ValueError: d = {}
        for n, e in enumerate(p): e['notes'] = [x['description'] or '' for x in ((d.get('r%d' % n) or {}).get('releases') or {}).get('nodes', [])]
    with ThreadPoolExecutor(16) as x: res = [r for r in x.map(job, todo) if r[1]]
    os.makedirs('hunt/sheets', exist_ok=True); js = []
    for f in os.listdir('hunt/sheets'): os.remove('hunt/sheets/' + f)
    for i in range(0, len(res), 10):
        part = res[i:i + 10]; sh = Image.new('RGB', (8 * 244, len(part) * 156), 'white'); dr = ImageDraw.Draw(sh)
        for y, (e, o) in enumerate(part):
            dr.text((4, y * 156 + 2), ('#%d %s | %s | %s' % (i + y, e['name'], e['repo'], e['db'])).encode('latin1', 'replace').decode('latin1'), fill='black')
            for k, s in enumerate(o):
                sh.paste(s['th'], (k * 244, y * 156 + 16)); dr.text((k * 244 + 3, y * 156 + 18), '%d%s' % (k, '' if s['exact'] else ' ?%dx%d' % tuple(s['size'])), fill='red')
            js.append(dict(n=i + y, db=e['db'], id=e['id'], name=e['name'], repo=e['repo'], shots=[{a: b for a, b in s.items() if a != 'th'} for s in o]))
        sh.save('hunt/sheets/%03d.jpg' % (i // 10), quality=72)
    json.dump(js, open('hunt/shots.json', 'w'), indent=1); print(len(js), 'Spiele mit Kandidaten', sum(len(x['shots']) for x in js), 'Bilder')
main()
