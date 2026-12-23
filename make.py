"""포스터 · 공지 · 사진을 VRChat 월드가 읽는 그림으로 묶는다.  python make.py [--out site] [--previous https://…/plaza-board/] [--src 다른 폴더]
  posters/ + posters.csv  → 한 장(2048 x 2048)에 포스터 6장씩, 두 장까지
  notices.csv             → 한 장에 공지 6개까지
  photos/ + photos.csv    → 한 장(2048 x 1152)에 사진 하나, 열두 장까지. 두 장부터 걸린다
  board.txt               → 월드가 먼저 읽는 목록 (칸마다 거는 때와 내리는 때, 1970년부터의 분). 날짜는 월드가 보고 걸거나 내린다
그림 이름은 s00–s23(묶음) · f00–f35(사진)을 돌려 쓴다: 내용이 바뀌면 다음 번호. 옛 목록을 들고 있는 사람을 위해 바로 앞의 그림도 한 번 더 남긴다."""
import argparse, csv, datetime as dt, hashlib, html, io, os, sys, time, urllib.request
from PIL import Image, ImageDraw, ImageFont, ImageOps
sys.stdout.reconfigure(encoding='utf-8')
HERE = SRC = os.path.dirname(os.path.abspath(__file__)); FONT = os.path.join(HERE, 'fonts', 'PretendardJPVariable.ttf')
KST = dt.timezone(dt.timedelta(hours=9)); FOREVER = 99999999
S, COLS, ROWS, W, H = 2048, 3, 2, 668, 945          # 묶음 한 장 · 칸 · 포스터 한 장(세로 A판). 나머지는 칸 사이의 여백
PER, POSTERS, NOTICES, POOL = COLS * ROWS, 12, 6, 24
PW, PH, PHOTOS, PHOTO_POOL = 2048, 1152, 12, 36    # 사진 한 장(16 : 9) · 장수 · 사진 이름의 수
INK, SUB, LINE = '#24282C', '#6E7174', '#BDB9B0'


def stop(why): print(f'::error::{why}'); sys.exit('멈춤: ' + why)


def table(name, need):
    p = os.path.join(SRC, name)
    if not os.path.exists(p): return []
    b = open(p, 'rb').read()
    for code in ('utf-8-sig', 'cp949', 'cp932'):     # 엑셀로 저장한 것도 읽는다
        try: t = b.decode(code); break
        except UnicodeDecodeError: pass
    else: stop(f'{name}을 읽지 못했습니다. UTF-8로 저장해 주세요')
    rows = []
    for n, r in enumerate(csv.DictReader(io.StringIO(t)), 2):
        if None in r: stop(f'{name} {n}번째 줄: 칸이 너무 많습니다. 글 안에 쉼표가 있으면 "큰따옴표"로 감싸 주세요')
        r = {(k or '').strip(): (v or '').strip() for k, v in r.items()}
        if any(k not in r for k in need): stop(f'{name}의 첫 줄은 {",".join(need)} 이어야 합니다')
        if any(r.values()): rows.append((f'{name} {n}번째 줄', r))
    return rows


def when(s, where, end):
    """'2026-12-24' 또는 '2026-12-24 21:00' (한국 · 일본 시각). 끝을 날짜만 적으면 그날 밤 12시까지"""
    if not s: return FOREVER if end else 0
    q = s.replace('/', '-').replace('.', '-').replace('T', ' ')
    for f in ('%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try: t = dt.datetime.strptime(q, f).replace(tzinfo=KST)
        except ValueError: continue
        if end and f == '%Y-%m-%d': t += dt.timedelta(days=1)
        return int(t.timestamp() // 60)
    stop(f'{where}: 날짜 {s!r}를 읽지 못했습니다. 2026-12-24 또는 2026-12-24 21:00처럼 적어 주세요')


def span(r, where):
    a, b = when(r['시작'], where, False), when(r['끝'], where, True)
    if b <= a: stop(f'{where}: 끝이 시작보다 빠릅니다')
    return a, b


# ---------------------------------------------------------------- 포스터
def pictures(what, most, draw, now):
    """그 폴더의 그림과 표를 읽는다. 표에 없는 그림은 기한 없이"""
    d = os.path.join(SRC, what); files = sorted((f for f in os.listdir(d) if not f.startswith('.') and f != 'README.md'), key=str.lower) if os.path.isdir(d) else []
    out, seen, kind = [], set(), {'posters': '포스터가', 'photos': '사진이'}[what]
    for where, r in table(what + '.csv', ('파일', '시작', '끝')):
        if r['파일'] not in files: stop(f'{where}: {what} 폴더에 {r["파일"]!r}가 없습니다 (대문자 · 소문자도 같아야 함)')
        if r['파일'] in seen: stop(f'{where}: {r["파일"]!r}가 두 번 적혀 있습니다')
        seen.add(r['파일']); out.append((r['파일'], *span(r, where)))
    out += [(f, 0, FOREVER) for f in files if f not in seen]
    out = [o for o in out if o[2] > now]
    if len(out) > most: stop(f'{kind} {len(out)}장입니다. 한 번에 {most}장까지입니다')
    return [(f, a, b, draw(os.path.join(d, f), f)) for f, a, b in out]


def posters(now): return pictures('posters', POSTERS, fit, now)
def photos(now): return pictures('photos', PHOTOS, frame, now)


def frame(path, name):
    """사진 한 장. 16 : 9가 아니면 자르지 않고 검은 바탕 가운데에 (꺼진 화면과 같은 검정)"""
    try: im = ImageOps.exif_transpose(Image.open(path)).convert('RGBA')
    except Exception: stop(f'{name}: 그림으로 읽지 못했습니다. png나 jpg로 올려 주세요')
    if im.width < 1600 and im.height < 900: print(f'::warning::{name}: 사진이 작아 흐릴 수 있습니다 ({im.width} x {im.height}, 1920 x 1080 이상 권장)')
    k = im.width / im.height / (PW / PH); size = (PW, PH) if abs(k - 1) < .02 else (PW, round(PH / k)) if k > 1 else (round(PW * k), PH)
    page = Image.new('RGBA', (PW, PH), 'black'); page.alpha_composite(im.resize(size, Image.LANCZOS) if im.size != size else im, ((PW - size[0]) // 2, (PH - size[1]) // 2)); return page.convert('RGB')


def fit(path, name):
    try: im = ImageOps.exif_transpose(Image.open(path)).convert('RGBA')
    except Exception: stop(f'{name}: 그림으로 읽지 못했습니다. png나 jpg로 올려 주세요')
    k = im.width / im.height / (W / H)
    if im.height < H: print(f'::warning::{name}: 그림이 작아 흐릴 수 있습니다 ({im.width} x {im.height}, 세로 {H} 이상 권장)')
    if abs(k - 1) < .02: size = (W, H)
    else:
        size = (W, round(H / k)) if k > 1 else (round(W * k), H)
        print(f'::warning::{name}: 세로 A판(1 : 1.414)이 아니라서 여백을 두었습니다 ({im.width} x {im.height})')
    edge = im.resize((32, 32), Image.BOX).load(); ring = [edge[x, y] for x in range(32) for y in range(32) if x in (0, 31) or y in (0, 31)]
    back = tuple(round(sum(c[i] for c in ring) / len(ring)) for i in range(3)); page = Image.new('RGBA', (W, H), back + (255,))
    im = im.resize(size, Image.LANCZOS); page.alpha_composite(im, ((W - size[0]) // 2, (H - size[1]) // 2)); return page.convert('RGB')


# ---------------------------------------------------------------- 공지 (안내판과 같은 글꼴 · 색. 큰 제목은 위, 내용은 아래)
fonts = {}
def font(px, w):
    k = (round(px), w)
    if k not in fonts: f = ImageFont.truetype(FONT, k[0]); f.set_variation_by_axes([w]); fonts[k] = f
    return fonts[k]


HEAD, TAIL = set('、。，．・：；？！）］｝」』】〉》”’…‥ーっゃゅょァィゥェォッャュョぁぃぅぇぉ々,.!?:;)]}~～'), set('（［｛「『【〈《“‘([{')
def wrap(t, f, wide, words):
    """한국어는 띄어쓴 곳에서, 일본어는 글자 사이에서 (줄 머리에 올 수 없는 부호는 앞줄에). | = 줄바꿈"""
    out = []
    for part in t.split('|'):
        line = ''
        for u in ([w + ' ' for w in part.split()] if words else list(part)):
            if line and f.getlength((line + u).rstrip()) > wide and u not in HEAD:
                keep = ''
                if not words and line[-1] in TAIL: line, keep = line[:-1], line[-1]
                out.append(line.rstrip()); line = keep
            while words and f.getlength(u.rstrip()) > wide:                 # 한 단어가 한 줄보다 길 때
                n = next(i for i in range(len(u), 0, -1) if f.getlength(u[:i]) <= wide); out.append(u[:n]); u = u[n:]
            line += u
        out.append(line.rstrip())
    return out


def notices(now):
    need = ('시작', '끝', '제목', '내용', 'タイトル', '本文'); out = []
    for where, r in table('notices.csv', need):
        a, b = span(r, where)
        if b <= now: continue
        if not r['제목'] and not r['タイトル']: stop(f'{where}: 제목이 없습니다')
        out.append((r['제목'] or r['タイトル'], a, b, sheet_of(r, where)))
    if len(out) > NOTICES: stop(f'공지가 {len(out)}개입니다. 한 번에 {NOTICES}개까지입니다')
    return out


def sheet_of(r, where):
    from fontTools.ttLib import TTFont
    if 'cmap' not in fonts: fonts['cmap'] = set(TTFont(FONT).getBestCmap())
    miss = {c for k in ('제목', '내용', 'タイトル', '本文') for c in r[k] if ord(c) not in fonts['cmap']}
    if miss: stop(f'{where}: 글꼴에 없는 글자 {" ".join(sorted(miss))}')
    Q, M = 3, 54                                                              # 세 배로 그려 줄임 · 여백
    for k in [1 - .05 * i for i in range(9)]:                                 # 넘치면 조금씩 줄임
        def block(t, size, w, gap, words): f = font(size * k * Q, w); return [(q, f, size * k * gap) for q in wrap(t, f, (W - 2 * M) * Q, words)] if t else []
        top = [block(r['제목'], 60, 640, 1.24, True), block(r['タイトル'], 40, 560, 1.30, False)]
        low = [block(r['내용'], 29, 480, 1.52, True), block(r['本文'], 27, 480, 1.58, False)]
        tall = lambda bs, gap: sum(l[2] for b in bs for l in b) + gap * max(0, sum(bool(b) for b in bs) - 1)
        if M + 58 + tall(top, 16) + 70 + tall(low, 26) + M <= H: break
    else: stop(f'{where}: 글이 너무 깁니다')
    im = Image.new('RGB', (W * Q, H * Q), 'white'); d = ImageDraw.Draw(im)
    def put(bs, y, gap, colors):
        for b, c in zip(bs, colors):
            for t, f, step in b: y += step; d.text((M * Q, (y - step * .26) * Q), t, font=f, fill=c, anchor='ls')
            y += gap if b else 0
    d.text((M * Q, (M + 20) * Q), '공지  お知らせ', font=font(21 * Q, 520), fill=SUB, anchor='ls')
    put(top, M + 58, 16, (INK, INK))
    if any(low):
        y = H - M - tall(low, 26); d.rectangle([M * Q, (y - 26) * Q, (W - M) * Q, (y - 26 + 1.2) * Q], fill=LINE); put(low, y, 26, (INK, INK))
    return im.resize((W, H), Image.LANCZOS)


# ---------------------------------------------------------------- 묶기
def sheets(pages, back):
    for i in range(0, len(pages), PER):
        im = Image.new('RGB', (S, S), back)
        for k, p in enumerate(pages[i:i + PER]):
            x, y = round((k % COLS + .5) * S / COLS - W / 2), round((k // COLS + .5) * S / ROWS - H / 2)
            im.paste(p, (x, y))
            for box, at, size in (((0, 0, 1, H), (x - 7, y), (7, H)), ((W - 1, 0, W, H), (x + W, y), (7, H)), ((0, 0, W, 1), (x, y - 16), (W, 16)), ((0, H - 1, W, H), (x, y + H), (W, 16))):
                im.paste(p.crop(box).resize(size), at)                        # 가장자리 색을 여백으로 늘여 멀리서 옆 칸이 번지지 않게
        yield im


def pack(im, q): b = io.BytesIO(); im.save(b, 'JPEG', quality=q, subsampling=0, optimize=True); return b.getvalue()


def get(url):
    try: return urllib.request.urlopen(urllib.request.Request(url + f'?t={int(time.time())}', headers={'User-Agent': 'plaza-board'}), timeout=30).read()
    except Exception as e: print(f'  {url}: {e}'); return None


def main():
    a = argparse.ArgumentParser(); a.add_argument('--out', default='site'); a.add_argument('--previous', default=''); a.add_argument('--src', default=HERE); a = a.parse_args()
    global SRC; SRC = a.src
    now = int(time.time() // 60); P, N, F = posters(now), notices(now), photos(now)
    old, last, new = {'s': {}, 'f': {}}, {'s': -1, 'f': -1}, {'s': {}, 'f': {}}      # 지금 올라가 있는 번호 → 그림 (s = 묶음, f = 사진)
    was = (get(a.previous + 'board.txt') or b'').decode('utf-8', 'replace').split('\n') if a.previous else []
    if was and was[0] == 'plaza-board 1':
        for l in was:
            t = l.split()
            for k, names in (('s', ('posters', 'notices')), ('f', ('photos',))):
                if t and t[0] in names: old[k].update((int(i), get(f'{a.previous}{k}{int(i):02d}.jpg')) for i in t[1:])
            if t and t[0] in ('last', 'lastf'): last['f' if t[0] == 'lastf' else 's'] = int(t[1])
    files = {k: {i: b for i, b in v.items() if b} for k, v in old.items()}
    def number(k, b):
        for i, o in old[k].items():
            if o == b and i not in new[k]: new[k][i] = b; return i
        while True:
            last[k] = (last[k] + 1) % {'s': POOL, 'f': PHOTO_POOL}[k]
            if last[k] not in old[k] and last[k] not in new[k]: new[k][last[k]] = files[k][last[k]] = b; return last[k]
    p = [number('s', pack(im, 90)) for im in sheets([x[3] for x in P], '#D9D7D1')]
    n = [number('s', pack(im, 95)) for im in sheets([x[3] for x in N], 'white')]
    f = [number('f', pack(x[3], 90)) for x in F]
    lines = ['plaza-board 1', f'grid {COLS} {ROWS} {W} {H} {S}', ' '.join(['posters', *map(str, p)]), *(f'p {x[1]} {x[2]}' for x in P),
             ' '.join(['notices', *map(str, n)]), *(f'n {x[1]} {x[2]}' for x in N),
             ' '.join(['photos', *map(str, f)]), *(f'f {x[1]} {x[2]}' for x in F), f'last {last["s"]}', f'lastf {last["f"]}', 'end']
    os.makedirs(a.out, exist_ok=True)
    for k, v in files.items():
        for i, b in v.items(): open(os.path.join(a.out, f'{k}{i:02d}.jpg'), 'wb').write(b)
    open(os.path.join(a.out, 'board.txt'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
    open(os.path.join(a.out, 'index.html'), 'w', encoding='utf-8').write(page(P, N, F, p, n, f))
    print(f'포스터 {len(P)}장 · 공지 {len(N)}개 → 그림 {p + n}, 사진 {len(F)}장 → {f}, 모두 {sum(len(b) for v in files.values() for b in v.values()) / 1e6:.1f} MB')


# ---------------------------------------------------------------- 미리보기 페이지
def page(P, N, F, p, n, f):
    def cells(rows, nums, what):
        o = ''
        for k, (name, a, b, _) in enumerate(rows):
            c, r = k % PER % COLS, k % PER // COLS; x, y = ((c + .5) * S / COLS - W / 2) / (S - W) * 100, ((r + .5) * S / ROWS - H / 2) / (S - H) * 100
            o += f'<figure data-a="{a}" data-b="{b}"><div style="background-image:url(s{nums[k // PER]:02d}.jpg);background-position:{x:.3f}% {y:.3f}%"></div><figcaption>{html.escape(name)}<br><time></time></figcaption></figure>'
        return f'<h2>{what} {len(rows)}</h2><section>{o}</section>' if rows else f'<h2>{what} 0</h2>'
    wide = ''.join(f'<figure data-a="{x[1]}" data-b="{x[2]}"><div style="background-image:url(f{i:02d}.jpg)"></div><figcaption>{html.escape(x[0])}<br><time></time></figcaption></figure>' for x, i in zip(F, f))
    return f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="robots" content="noindex"><title>한일교류플라자 게시판</title>
<style>body{{margin:40px auto;max-width:1080px;padding:0 24px;font:15px/1.6 "Pretendard JP",Pretendard,system-ui,sans-serif;color:{INK};background:#F6F4EF}}h1{{font-size:26px;font-weight:600;margin:0}}h2{{font-size:16px;font-weight:600;margin:40px 0 12px;border-top:1px solid {LINE};padding-top:14px}}
section{{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:24px 16px}}figure{{margin:0}}figure div{{aspect-ratio:{W}/{H};background-size:{S / W * 100:.3f}% {S / H * 100:.3f}%;background-color:#fff}}figcaption{{font-size:13px;color:{SUB};margin-top:8px;overflow-wrap:anywhere}}.off div{{opacity:.35}}.wide{{grid-template-columns:repeat(auto-fill,minmax(320px,1fr))}}.wide div{{aspect-ratio:16/9;background-size:cover}}</style>
<h1>한일교류플라자 게시판</h1>{cells(P, p, '포스터')}{cells(N, n, '공지')}<h2>사진 {len(F)}</h2><section class="wide">{wide}</section>
<script>const d=m=>new Date(m*6e4).toLocaleString('ko-KR',{{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}});
for(const f of document.querySelectorAll('figure')){{const a=+f.dataset.a,b=+f.dataset.b,t=Date.now()/6e4,on=a<=t&&t<b;f.className=on?'':'off';f.querySelector('time').textContent=(on?'':t<a?'예정 ':'끝남 ')+(a?d(a):'')+(a||b<{FOREVER}?' – ':'기한 없음')+(b<{FOREVER}?d(b):'')}}</script></html>'''


main()
