# Adds a PSP homebrew to psp_apps.json from a ZIP (or a bare EBOOT.PBP) link.
# Usage: python3 tools/psp_add.py --url URL --type port --author NAME --desc TEXT
#        [--name NAME] [--version v.1.0] [--source URL] [--release-page URL] [--requirements TEXT]
# Reads TITLE and DISC_ID from the first EBOOT.PBP (PSP/GAME/... first) and stores its ICON0.PNG.
import argparse, datetime, hashlib, io, json, os, re, struct, sys, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TYPES = {'original': '1', 'port': '2', 'utility': '4', 'emulator': '5'}
PLACEHOLDER = '69c8d9a67034bd7c494bf68a82d26dfe065782e0ec9b12dced99e314cd62d851.png'


def parse_sfo(buf):
    magic, ver, kt, dt, n = struct.unpack_from('<4sIIII', buf, 0)
    out = {}
    for i in range(n):
        ko, fmt, dlen, dmax, do = struct.unpack_from('<HHIII', buf, 20 + i * 16)
        k = buf[kt + ko:buf.index(b'\0', kt + ko)].decode()
        v = buf[dt + do:dt + do + dlen]
        out[k] = v.rstrip(b'\0').decode('utf-8', 'replace') if fmt == 0x0204 else struct.unpack_from('<I', v)[0]
    return out


def parse_pbp(b):
    if b[:4] != b'\0PBP':
        raise ValueError('not an EBOOT.PBP')
    off = list(struct.unpack_from('<8I', b, 8)) + [len(b)]
    return parse_sfo(b[off[0]:off[1]]), b[off[1]:off[2]]


p = argparse.ArgumentParser()
p.add_argument('--url', required=True)
p.add_argument('--type', required=True, choices=sorted(TYPES))
p.add_argument('--author', required=True)
p.add_argument('--desc', required=True)
p.add_argument('--name')
p.add_argument('--version')
p.add_argument('--source', default='')
p.add_argument('--release-page', default='')
p.add_argument('--requirements', default='')
a = p.parse_args()

print('downloading %s' % a.url)
blob = urllib.request.urlopen(urllib.request.Request(a.url, headers={'User-Agent': 'VitaHomebrewDB'}), timeout=600).read()
if blob[:4] == b'\0PBP':
    eboot = blob
else:
    z = zipfile.ZipFile(io.BytesIO(blob))
    ebs = sorted((n for n in z.namelist() if n.upper().endswith('EBOOT.PBP')),
                 key=lambda n: (0 if '/GAME/' in n.upper() else 1, n.count('/'), n))
    if not ebs:
        sys.exit('ERROR: no EBOOT.PBP in the archive')
    eboot = z.read(ebs[0])
    print('using %s' % ebs[0])
sfo, icon = parse_pbp(eboot)
print('PARAM.SFO: TITLE=%s DISC_ID=%s' % (sfo.get('TITLE'), sfo.get('DISC_ID')))

if icon[:8] == b'\x89PNG\r\n\x1a\n':
    icon_file = hashlib.sha256(icon).hexdigest() + '.png'
    open(os.path.join(ROOT, 'icons', icon_file), 'wb').write(icon)
else:
    icon_file = PLACEHOLDER

files = ('apps.json', 'psp_apps.json', 'preserved/plugins.json', 'preserved/tools.json')
load = lambda f: json.load(open(os.path.join(ROOT, f), encoding='utf-8'))
nid = str(max(int(x['id']) for f in files for x in load(f)) + 1)
apps = load('psp_apps.json')
ver = a.version or 'v.' + (re.sub(r'^0+(?=\d)', '', str(sfo.get('APP_VER') or '')) or '1.0')
now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
e = {k: '' for k in apps[0].keys()}
e.update({
    'name': a.name or sfo.get('TITLE', ''), 'icon': icon_file, 'version': ver, 'author': a.author,
    'type': TYPES[a.type], 'description': a.desc, 'id': nid, 'date': datetime.date.today().isoformat(),
    'titleid': sfo.get('DISC_ID', ''), 'screenshots': '', 'long_description': a.desc, 'downloads': '0',
    'status': '0', 'source': a.source, 'release_page': a.release_page, 'trailer': '', 'size': str(len(blob)),
    'data_size': '0', 'hash': hashlib.md5(blob).hexdigest(), 'hash2': '', 'changelog': '- First Release',
    'requirements': a.requirements, 'trophies': '0', 'tags': '', 'url': a.url, 'data': '', 'added': now,
})
if 'updated' in e:
    e['updated'] = ''
apps.insert(0, e)
json.dump(apps, open(os.path.join(ROOT, 'psp_apps.json'), 'w', encoding='utf-8'), indent=4, ensure_ascii=False)
print('added "%s" as id %s to psp_apps.json' % (e['name'], nid))
