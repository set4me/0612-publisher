"""0612 카드뉴스 렌더러 (vblk 레퍼런스 스타일): post.json의 slides → 1080x1350 PNG
- 왼쪽 아래 '0612 | Category' 라벨, 메인 타이틀(서브타이틀 없음), 작은 캡션
- title_style: plain(흰 글자) / boxed(흰 띠 위 검은 글자)
- tags: 사진 위 작은 흰 라벨 [{"text":"..","x":80,"y":120}]
사용: python cards/render.py queue/<폴더>
"""
import json, sys, html, re, pathlib
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
TPL = (ROOT / 'cards' / 'template.html').read_text(encoding='utf-8')
MARK = (ROOT / 'assets' / 'mark.svg').as_uri()

def esc(t, em=True):
    t = html.escape(t or '')
    if em: t = re.sub(r'\*(.+?)\*', r'<em>\1</em>', t)
    return t

def title_html(title, boxed):
    lines = [esc(l) for l in (title or '').split('\n')]
    if boxed:
        return '<br>'.join(f'<span>{l}</span>' for l in lines)
    return '<br>'.join(lines)

def build(s, i, n, folder, post):
    style = s.get('title_style', post.get('title_style', 'plain'))
    boxed = style == 'boxed'
    title = s.get('title', '')
    size = s.get('title_size') or (60 if i == 0 else 52)
    longest = max((len(l) for l in title.split('\n')), default=0)
    if longest > 16: size = int(size * 16 / longest)
    tags = ''.join(f'<div class="tag" style="left:{t["x"]}px;top:{t["y"]}px">{esc(t["text"], False)}</div>' for t in s.get('tags', []))
    cap = s.get('caption') if s.get('caption_on_card', True) else ''
    rep = {
        '{{IMG}}': (folder / s['image']).resolve().as_uri() if s.get('image') else '',
        '{{BGPOS}}': s.get('focus', 'center'),
        '{{BODYCLASS}}': 'boxed' if boxed else '',
        '{{MARK}}': f'<img class="mark" src="{MARK}">' if i == 0 and post.get('cover_mark', False) else '',
        '{{TAGS}}': tags,
        '{{CAT}}': esc(s.get('category', post.get('category', '')), False),
        '{{TITLE}}': title_html(title, boxed), '{{TSIZE}}': str(size),
        '{{CAP}}': f'<div class="cap">{esc(cap, False)}</div>' if cap else '',
        '{{BOTTOM}}': '72',
    }
    h = TPL
    for k, v in rep.items(): h = h.replace(k, v)
    return h

def render(folder):
    folder = pathlib.Path(folder).resolve()
    post = json.loads((folder / 'post.json').read_text(encoding='utf-8'))
    slides = post['slides']
    if not 4 <= len(slides) <= 8:
        raise SystemExit(f'카드는 4~8장이어야 합니다 (지금 {len(slides)}장)')
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={'width': 1080, 'height': 1350})
        for i, s in enumerate(slides):
            tmp = folder / f'_slide{i+1:02d}.html'
            tmp.write_text(build(s, i, len(slides), folder, post), encoding='utf-8')
            pg.goto(tmp.as_uri()); pg.wait_for_timeout(200)
            name = f'card_{i+1:02d}.png'; pg.screenshot(path=str(folder / name)); tmp.unlink()
            s['card'] = name; out.append(name)
        b.close()
    (folder / 'post.json').write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding='utf-8')
    return out

if __name__ == '__main__':
    print(render(sys.argv[1]))
