"""Turn release notes into a short changelog: at most five one-line points.

Works with fixed rules only. check() names the results that a person should look at.
"""
import html, re
MAX, WIDTH = 5, 150
GOOD = re.compile(r"change|what'?s new|\bnew\b|fix|add|improv|feature|highlight|novedad|cambio|corre|mejora|novidade|corrig|mudan|update|bug|perform|更新|修复|修復|新增|改|优化", re.I)
AWAY = re.compile(r"install|require|credit|thank|known|download|usage|how to|control|build|note|support|legal|licen|disclaimer|asset|file|data|setup|checksum|sha|verif|test|instal|requis|cr[ée]dit|agradec|descarg|conocid|limita|conhecid|status|compat|upgrad|first.time|quick start|what you need|included|about|warning|important|to ?do|安装|安裝|说明|下载", re.I)
SURE = re.compile(r"what'?s new|change|fix", re.I)
KNOWN = re.compile(r'known|conocid|conhecid', re.I)
SKIP = re.compile(r"full changelog|sha-?256|\bmd5\b|\b[0-9a-f]{32,}\b|^https?://\S+$|^discord\b|install (the|this|with)|installed? .{0,30}vitashell|copy .{0,60}ux0|\.vpk`?$|generated with|co-authored|made their first contribution|^download|you (must|need) (own|provide|to own)|no (rom|game (data|files|assets))|bring your own|\bdonat|ko-fi|patreon|ShaRKF00D|title id|powershell|open in terminal|^unofficial|version code|^(bump(ed)?|release|merge|chore|ci|docs|test)\b", re.I)
OTHER = re.compile(r'[^\x00-\u024f\u2010-\u2027\u20ac\u2190-\u21ff\u2122\u25a0-\u25ff]|[ñãõ¿¡]|\b(los|las|para|del|uma|não|foi|une|les|dans|wurde|della|sono)\b', re.I)

def clean(s):
    s = html.unescape(s)
    s = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', s); s = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', s)
    s = re.sub(r'<[^>]+>', '', s); s = re.sub(r'\*\*|__|`|~~', '', s); s = re.sub(r'(?<!\w)\*([^*]+)\*(?!\w)', r'\1', s)
    s = re.sub(r'( by @[\w-]+)? in https?://\S+|\(#\d+\)|https?://github\.com/\S+', '', s)
    s = re.sub(r'\s*\((?:[0-9a-f]{7,40}|#\d+)\)|\b[0-9a-f]{40}\b|^\b(?=\w*\d)[0-9a-f]{7,10}\b[: ]*', '', s)
    s = re.sub(r'[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d\u2B00-\u2BFF]', '', s)
    return re.sub(r'\s+', ' ', s).strip(' -*•·:|#')

def sections(text):
    text = re.sub(r'```.*?```|<!--.*?-->', '', text.replace('\r', ''), flags=re.S)
    cur = ['', []]; out = [cur]; open_ = False
    for line in text.split('\n'):
        s = line.strip()
        if not s or re.fullmatch(r'[-=_*\s|:]+', s): open_ = False; continue
        h = re.match(r'#{1,6}\s*(.+)', s) or re.fullmatch(r"(?:\*\*|__)([^*]{2,60})(?:\*\*|__):?", s) or re.fullmatch(r"([A-Z][\w' /&]{2,40}):", s)
        if h: cur = [clean(h.group(1)), []]; out.append(cur); open_ = False; continue
        m = re.match(r'(\s*)(?:[-*+•·–]|\d+[.)])\s+(.*)', line)
        if m:
            sub = len(m.group(1).expandtabs(4)) >= 2 and cur[1] and cur[1][-1][0] != 'p'
            cur[1].append(['s' if sub else 'b', m.group(2)]); open_ = True
        elif s[0] in '|>': continue
        elif open_ and cur[1]: cur[1][-1][1] += ' ' + s
        else: cur[1].append(['p', s]); open_ = True
    return out

def line(s):
    fixed = False
    m = re.match(r'(feat(?:ure)?|fix|refactor|perf|ui|i18n)(?:\([^)]*\))?!?:\s*(.+)', s, re.I)
    if m: fixed = m.group(1).lower() == 'fix'; s = m.group(2)
    s = re.sub(r'\s*[—–]\s*', ': ', s, count=1); s = re.sub(r'\s*[—–]\s*', ', ', s)
    m = re.match(r'(.{25,%d}?[.!?;。])(?:\s|$)' % WIDTH, s)
    if m and not re.search(r'\b(e\.g|i\.e|vs|etc)\.$', m.group(1)): s = m.group(1)
    if len(s) > WIDTH:                       # cut at a natural break, never in the middle of a word
        cut = max(s.rfind(x, 40, WIDTH) for x in (': ', ', ', '; ', ' ('))
        s = s[:cut if cut > 0 else s.rfind(' ', 0, WIDTH)]
    if s.count('(') > s.count(')'): s = s[:s.rfind('(')]
    s = s.strip(' .;,:。')
    return ('Fixed: ' if fixed else '') + (s if re.match(r'\S*[/:.]\S', s) else s[:1].upper() + s[1:])

def shorten(text):
    sec = sections(text or '')
    good = [x for x in sec if x[0] and GOOD.search(x[0]) and not KNOWN.search(x[0]) and (SURE.search(x[0]) or not AWAY.search(x[0]))]
    if not any(x[1] for x in good): good = [x for x in sec if not (x[0] and AWAY.search(x[0]))]
    out = []
    for head, items in good:
        top = [x for x in items if x[0] == 'b'] or items
        for kind, s in top:
            s = clean(s)
            if len(s) < 4 or SKIP.search(s): continue
            s = line(s)
            if SURE.search(head) and re.search(r'\bfix', head, re.I) and not re.search(r"\b(fix|new|add|now|no|correct|improv|again|chang|remov|faster|less|better|as soon)", head.replace('fix', '').replace('Fix', '') + ' ' + s, re.I) and not s.startswith('Fixed'): s = 'Fixed: ' + s
            if len(s) > 3 and s not in out: out.append(s)
    return '\n'.join('- ' + s for s in out[:MAX])

def check(text, short):
    """Why somebody should read this one again, or an empty string."""
    if not short: return 'no usable release notes'
    if OTHER.search(short): return 'not in English'
    if len(text) > 1500: return 'shortened from a long text'
    return ''
