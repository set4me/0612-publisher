"""0612 발행기 — 승인된 대기열 게시물을 예약 시각에 인스타그램·페이스북에 게시한다.

대기열: queue/<폴더>/post.json  (approved=true, publish_at 지난 것만, result.json 없는 것만)
환경변수 (GitHub Secrets):
  IG_TOKEN       인스타그램 게시용 토큰 (Meta 앱에서 발급한 장기 토큰)
  FB_PAGE_TOKEN  페이스북 페이지 토큰 (없으면 IG_TOKEN 사용)
  IG_USER_ID     인스타그램 비즈니스 계정 ID
  FB_PAGE_ID     페이스북 페이지 ID
  PUBLIC_BASE    카드 이미지 공개 주소 앞부분 (예: https://raw.githubusercontent.com/<계정>/0612-publisher/main/)
  GRAPH_VERSION  기본 v23.0
  DRY_RUN=1      실제 게시 없이 호출 내용만 출력
"""
import json, os, sys, time, pathlib, datetime as dt
import urllib.request, urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
KST = dt.timezone(dt.timedelta(hours=9))
DRY = os.getenv('DRY_RUN') == '1'
VER = os.getenv('GRAPH_VERSION', 'v23.0')
API = f'https://graph.facebook.com/{VER}'
LOG = []

def log(*a):
    msg = ' '.join(str(x) for x in a); print(msg); LOG.append(msg)

_fake = [0]
def call(method, path, token, **params):
    """Graph API 호출. 실패 시 예외."""
    if DRY:
        _fake[0] += 1
        shown = {k: (v[:60] + '…' if isinstance(v, str) and len(v) > 60 else v) for k, v in params.items()}
        log(f'  [모의] {method} {path} {shown}')
        if path.endswith('?fields=status_code'): return {'status_code': 'FINISHED'}
        if 'permalink' in path: return {'permalink': 'https://www.instagram.com/p/MOCK/'}
        return {'id': f'MOCK{_fake[0]}', 'post_id': f'MOCK{_fake[0]}'}
    params['access_token'] = token
    data = urllib.parse.urlencode(params).encode()
    if method == 'GET':
        req = urllib.request.Request(f'{API}/{path}{"&" if "?" in path else "?"}{data.decode()}')
    else:
        req = urllib.request.Request(f'{API}/{path}', data=data, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'{method} {path} 실패: {e.read().decode()[:400]}')

def wait_ready(cid, token, tries=20):
    for _ in range(tries):
        st = call('GET', f'{cid}?fields=status_code', token).get('status_code')
        if st == 'FINISHED': return
        if st in ('ERROR', 'EXPIRED'): raise RuntimeError(f'컨테이너 {cid} 상태 {st}')
        time.sleep(3)
    raise RuntimeError(f'컨테이너 {cid} 준비 시간 초과')

def ig_caption(post):
    lines = [post.get('caption', '').strip()]
    per = [s for s in post['slides'] if s.get('caption')]
    if post.get('ig_include_slide_captions', True) and per:
        lines.append('')
        for i, s in enumerate(per, 1):
            lines.append(f'{i}. {s.get("title", "").replace(chr(10), " ").replace("*", "")}')
            lines.append(s['caption'])
    tags = post.get('hashtags', [])[:30]
    if tags: lines += ['', ' '.join('#' + t.lstrip('#') for t in tags)]
    return '\n'.join(lines)[:2200]

def publish_instagram(post, urls, env):
    tok, uid = env['IG_TOKEN'], env['IG_USER_ID']
    if len(urls) == 1:
        c = call('POST', f'{uid}/media', tok, image_url=urls[0], caption=ig_caption(post))['id']
    else:
        kids = [call('POST', f'{uid}/media', tok, image_url=u, is_carousel_item='true')['id'] for u in urls[:10]]
        for k in kids: wait_ready(k, tok)
        c = call('POST', f'{uid}/media', tok, media_type='CAROUSEL', children=','.join(kids), caption=ig_caption(post))['id']
    wait_ready(c, tok)
    mid = call('POST', f'{uid}/media_publish', tok, creation_id=c)['id']
    link = call('GET', f'{mid}?fields=permalink', tok).get('permalink')
    log(f'  인스타 게시 완료: {link}')
    return {'media_id': mid, 'permalink': link}

def publish_story(post, urls, env):
    tok, uid = env['IG_TOKEN'], env['IG_USER_ID']
    src = urls[post.get('story_slide', 1) - 1]
    c = call('POST', f'{uid}/media', tok, image_url=src, media_type='STORIES')['id']
    wait_ready(c, tok)
    sid = call('POST', f'{uid}/media_publish', tok, creation_id=c)['id']
    log('  스토리 게시 완료'); return {'media_id': sid}

def publish_facebook(post, urls, env):
    tok, pid = env.get('FB_PAGE_TOKEN') or env['IG_TOKEN'], env['FB_PAGE_ID']
    ids = []
    for s, u in zip(post['slides'], urls):  # 장별 캡션: 사진마다 설명을 따로 붙임
        desc = '\n'.join(x for x in [s.get('title', '').replace('*', ''), s.get('subtitle', ''), s.get('caption', '')] if x)
        ids.append(call('POST', f'{pid}/photos', tok, url=u, caption=desc, published='false')['id'])
    msg = post.get('caption', '')
    tags = post.get('hashtags', [])
    if tags: msg += '\n\n' + ' '.join('#' + t.lstrip('#') for t in tags)
    params = {'message': msg}
    for i, fid in enumerate(ids): params[f'attached_media[{i}]'] = json.dumps({'media_fbid': fid})
    r = call('POST', f'{pid}/feed', tok, **params)
    log(f'  페이스북 게시 완료: {r.get("id")}'); return {'post_id': r.get('id')}

def due_posts(now):
    for f in sorted((ROOT / 'queue').glob('*/post.json')):
        folder = f.parent
        if folder.name.startswith('_'): continue           # _로 시작하는 폴더는 샘플
        if (folder / 'result.json').exists(): continue      # 이미 게시됨
        post = json.loads(f.read_text(encoding='utf-8'))
        if not post.get('approved'): continue              # 승인 전
        if dt.datetime.fromisoformat(post['publish_at']) > now: continue
        yield folder, post

def main():
    env = {k: os.getenv(k, '') for k in ['IG_TOKEN', 'FB_PAGE_TOKEN', 'IG_USER_ID', 'FB_PAGE_ID', 'PUBLIC_BASE']}
    if not DRY and not (env['IG_TOKEN'] and env['IG_USER_ID'] and env['PUBLIC_BASE']):
        sys.exit('필수 비밀값(IG_TOKEN, IG_USER_ID, PUBLIC_BASE)이 없습니다.')
    now = dt.datetime.now(KST)
    if os.getenv('FORCE_NOW'): now = dt.datetime.fromisoformat(os.getenv('FORCE_NOW'))
    failed = 0
    for folder, post in due_posts(now):
        log(f'▶ {folder.name} 게시 시작')
        rel = folder.relative_to(ROOT).as_posix()
        urls = [env['PUBLIC_BASE'].rstrip('/') + f'/{rel}/' + s['card'] for s in post['slides']]
        res = {'published_at': now.isoformat(), 'channels': {}}
        for ch, fn in [('instagram', publish_instagram), ('facebook', publish_facebook), ('story', publish_story)]:
            if ch not in post.get('channels', []): continue
            try: res['channels'][ch] = {'ok': True, **fn(post, urls, env)}
            except Exception as e:
                failed += 1; res['channels'][ch] = {'ok': False, 'error': str(e)}; log(f'  ✖ {ch} 실패: {e}')
        if not DRY:
            (folder / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    if not LOG: log('게시할 승인 게시물 없음')
    summ = os.getenv('GITHUB_STEP_SUMMARY')
    if summ: open(summ, 'a').write('\n'.join(LOG) + '\n')
    if failed: sys.exit(f'{failed}건 실패')

if __name__ == '__main__':
    main()
