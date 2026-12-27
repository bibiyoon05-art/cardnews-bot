"""매일 이슈 카드뉴스: 초안 생성 → (검수/수정 가능) → 인스타그램 자동 게시.
  python main.py draft     뉴스 수집·Claude 요약·이미지 생성·카드 렌더링 → draft/ 폴더
  python main.py rerender  draft/items.json 을 수정한 뒤 카드만 다시 그리기 (API 호출 없음)
  python main.py publish   draft/ 의 카드를 인스타그램 캐러셀로 게시 (HOLD 파일/PAUSE 변수가 있으면 건너뜀)
  옵션: --mock (API 없이 샘플), --dry-run (게시 직전까지만 확인), --draft 폴더명"""
import argparse, base64, json, os, re, subprocess, sys, time
from datetime import datetime
from zoneinfo import ZoneInfo

HANDLE = os.getenv("ACCOUNT_HANDLE") or "@계정명"
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
IMAGE_PROVIDER = os.getenv("IMAGE_PROVIDER", "cloudflare")   # cloudflare(무료) | gemini | openai | none
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "gpt-image-1")        # openai용
IG_HOST = os.getenv("IG_API_HOST", "https://graph.instagram.com")
IG_VER = os.getenv("IG_API_VERSION", "v25.0")
COUNT = 8   # 표지 + 뉴스 8 + 마무리 = 10장 (인스타 캐러셀 최대 10장)
G = "?hl=ko&gl=KR&ceid=KR:ko"
FEEDS = {
    "종합": "https://news.google.com/rss" + G,
    "국제": "https://news.google.com/rss/headlines/section/topic/WORLD" + G,
    "경제": "https://news.google.com/rss/headlines/section/topic/BUSINESS" + G,
    "IT": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY" + G,
    "과학": "https://news.google.com/rss/headlines/section/topic/SCIENCE" + G,
    "건강": "https://news.google.com/rss/headlines/section/topic/HEALTH" + G,
}
SYSTEM = f"""너는 20~30대 대상 '오늘의 이슈' 카드뉴스 에디터다. 아래 뉴스 목록에서 오늘 가장 중요하고 흥미로운 {COUNT}개를 골라 카드용으로 요약한다.
규칙:
- 제공된 제목과 요약에 있는 사실만 쓴다. 추측하거나 덧붙이지 않는다. 주장·의혹은 '~라고 보도', '~라고 밝혔어요'처럼 주체를 밝힌다.
- 분야를 고르게 섞는다. 정치는 최대 2개이며 어느 한쪽 편을 들지 않는 중립적인 표현만 쓴다. 자극적·선정적 표현, 범죄 피해자 신상, 잔혹한 묘사는 제외한다.
- title은 2줄 배열이다. 각 줄 12자 이내, 둘째 줄이 형광 강조된다. body는 90자 이내의 친근한 '~해요/~했어요' 문체다. 핵심어는 **굵게** 표시해도 된다.
- source는 언론사명, category는 정치/경제/사회/국제/IT/과학/건강/생활/문화/스포츠 중 하나, emoji는 주제에 맞는 이모지 1개다.
- image_prompt는 영어로, 이슈의 분위기를 전달하는 '일반적인 장면'의 에디토리얼 사진 묘사다. 실존 인물, 얼굴 식별 가능한 유명인, 로고·상표, 이미지 속 글자, 실제 사건·참사 현장 재현은 절대 넣지 않는다. 세로 구도, 아래쪽 1/3은 어둡고 단순하게 한다.
- photo_query는 무료 스톡 사진 검색용 영어 키워드 2~4단어다. 일반적인 장면만(예: 'rainy city street', 'oil tanker sea'), 인명·브랜드 금지.
- 출력은 JSON 배열만. 각 원소: {{"category","title":[줄1,줄2],"body","source","url","emoji","image_prompt","photo_query"}}"""
MOCK = [
 {"category":"정치","title":["헌재, 대법원장","탄핵심판 논의 착수"],"body":"헌법재판소가 오늘 재판관회의와 평의를 열고 절차 논의에 착수해요.","source":"라이브투데이","emoji":"⚖️","url":""},
 {"category":"날씨","title":["오늘 서울","비 오고 쌀쌀해요"],"body":"아침 최저 **영하 4도**, 낮 최고 **3도**예요. **비 올 확률은 80%**라 우산을 챙기세요.","source":"웨더뉴스","emoji":"🌧️","url":""},
 {"category":"취업","title":["SK하이닉스","호텔 빌려 면접"],"body":"조선비즈 보도에 따르면 SK하이닉스는 면접을 위해 호텔 객실까지 빌렸어요.","source":"조선비즈","emoji":"🏨","url":""},
 {"category":"국제","title":["호르무즈 해협","유조선 2척 화재"],"body":"이란 혁명수비대는 유조선 2척이 해상 기뢰에 부딪혀 불이 났다고 밝혔어요.","source":"Mehr News","emoji":"🚢","url":""},
 {"category":"경제","title":["중국의 사우디산","원유 수입 60%↑"],"body":"11월 중국의 사우디산 원유 수입이 **1년 전보다 60%** 늘었어요.","source":"스톡나우","emoji":"🛢️","url":""},
 {"category":"사회","title":["병무청 실수로","15개월 현역 복무"],"body":"IQ 54인 21세 청년이 병무청의 실수로 15개월간 현역으로 복무했다고 해요.","source":"헤럴드경제","emoji":"🪖","url":""},
 {"category":"사회","title":["미국 시민권자","국적 회복 신청 논란"],"body":"65세 미국 시민권자가 한국 국적 회복을 신청해 건강보험 이용 논란이 일고 있어요.","source":"머니투데이","emoji":"🏥","url":""},
 {"category":"국제","title":["세르비아 무기공장","폭발, 러시아 배후설"],"body":"FT는 미국 정보당국의 정보에서 러시아 군사정보국이 배후로 시사됐다고 보도했어요.","source":"FT 보도","emoji":"💥","url":""},
]

def kst_now(): return datetime.now(ZoneInfo("Asia/Seoul"))
def date_label(n): return f"{n.year}년 {n.month}월 {n.day}일 {'월화수목금토일'[n.weekday()]}요일"

# ───────── 1) 초안 생성 ─────────
def fetch_news(per_feed=12):
    import feedparser
    seen, out = set(), []
    for name, url in FEEDS.items():
        for e in feedparser.parse(url).entries[:per_feed]:
            t = re.sub(r"\s+-\s+[^-]+$", "", e.get("title", "")).strip()
            if t and t not in seen:
                seen.add(t)
                out.append({"feed": name, "title": e.get("title", "").strip(), "summary": re.sub(r"<[^>]+>", " ", e.get("summary", ""))[:200].strip(), "url": e.get("link", "")})
    return out

def parse_items(text):
    def parse_items(raw: str):
    text = (raw or "").strip()
    # ```json ... ``` 코드블록 제거
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.M).strip()
    # JSON 배열 부분만 추출
    start, end = text.find("["), text.rfind("]")
    if start != -1 and end != -1:
        text = text[start:end + 1]

    # 1차 시도: 그대로 파싱
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 2차 시도: 배열/객체 뒤 불필요한 쉼표 제거 + 제어문자 정리
    cleaned = re.sub(r",\s*([\]}])", r"\1", text)
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # 3차 시도: 항목({ ... }) 단위로 쪼개서 살릴 수 있는 것만 파싱
    recovered = []
    for m in re.finditer(r"\{.*?\}", cleaned, flags=re.S):
        chunk = m.group(0)
        try:
            recovered.append(json.loads(chunk))
        except Exception:
            # 내부의 짝 안 맞는 큰따옴표 최소 보정
            fixed = re.sub(r'(?<!\\)"(?=[^":,\[\]{}\n]*")', r'\"', chunk)
            try:
                recovered.append(json.loads(fixed))
            except Exception:
                continue
    if recovered:
        return recovered
    raise ValueError(f"JSON 복구 실패: {text[:300]}")

def select_items(news):
    import anthropic
    client = anthropic.Anthropic()
    listing = "\n".join(f"{i+1}. [{n['feed']}] {n['title']} | {n['summary']} | {n['url']}" for i, n in enumerate(news))
    for _ in range(3):
        try:
            msg = client.messages.create(model=CLAUDE_MODEL, max_tokens=6000, system=SYSTEM, messages=[{"role": "user", "content": listing}])
            raw_text = "\n".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", None) == "text")
            items = parse_items(raw_text)
            if len(items) >= COUNT: return items[:COUNT]
            print(f"항목 부족({len(items)}), 재시도", file=sys.stderr)
        except Exception as ex:
            print("Claude 호출/파싱 실패:", ex, file=sys.stderr); time.sleep(3)
    raise SystemExit("뉴스 선정에 실패했어요.")

def gen_image(prompt):
    """이미지 생성 API. 실패하면 None → 그라데이션으로 대체. 서비스를 바꾸려면 이 함수만 수정한다."""
    if not prompt or IMAGE_PROVIDER in ("none", "stock"): return None
    full = prompt + " Photorealistic editorial photo, natural light, vertical 4:5 composition, no text, no logos."
    try:
        if IMAGE_PROVIDER == "cloudflare" and os.getenv("CLOUDFLARE_API_TOKEN") and os.getenv("CLOUDFLARE_ACCOUNT_ID"):
            import requests
            r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CLOUDFLARE_ACCOUNT_ID']}/ai/run/@cf/black-forest-labs/flux-1-schnell",
                              headers={"Authorization": f"Bearer {os.environ['CLOUDFLARE_API_TOKEN']}"}, json={"prompt": full[:2000], "steps": 6}, timeout=120)
            r.raise_for_status()
            if "image" in r.headers.get("content-type", ""): return r.content
            return base64.b64decode(r.json()["result"]["image"])
        if IMAGE_PROVIDER == "gemini" and os.getenv("GEMINI_API_KEY"):
            from google import genai
            from google.genai import types
            r = genai.Client(api_key=os.environ["GEMINI_API_KEY"]).models.generate_content(
                model=GEMINI_IMAGE_MODEL, contents=full,
                config=types.GenerateContentConfig(response_modalities=["IMAGE"], image_config=types.ImageConfig(aspect_ratio="4:5")))
            for part in r.candidates[0].content.parts:
                if part.inline_data: return part.inline_data.data
            return None
        if IMAGE_PROVIDER == "openai" and os.getenv("OPENAI_API_KEY"):
            from openai import OpenAI
            r = OpenAI().images.generate(model=IMAGE_MODEL, prompt=full, size="1024x1536", quality="medium")
            return base64.b64decode(r.data[0].b64_json)
    except Exception as ex:
        print("이미지 생성 실패:", ex, file=sys.stderr)
    return None

def fetch_stock(query):
    """무료 스톡 사진(Pixabay → Pexels 순). 성공하면 (이미지 bytes, 출처 표기, 크레딧 문구), 실패하면 None."""
    if not query: return None
    import random, requests
    try:
        if os.getenv("PIXABAY_API_KEY"):
            r = requests.get("https://pixabay.com/api/", params={"key": os.environ["PIXABAY_API_KEY"], "q": query[:100], "image_type": "photo", "orientation": "vertical", "safesearch": "true", "per_page": 10}, timeout=30)
            r.raise_for_status(); hits = r.json().get("hits", [])[:5]
            if hits:
                h = random.choice(hits[:3]); img = requests.get(h.get("largeImageURL") or h["webformatURL"], timeout=60); img.raise_for_status()
                return img.content, "Pixabay", f"사진: {h.get('user', '')} (Pixabay)"
        if os.getenv("PEXELS_API_KEY"):
            r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": os.environ["PEXELS_API_KEY"]}, params={"query": query, "orientation": "portrait", "per_page": 5}, timeout=30)
            r.raise_for_status(); ph = r.json().get("photos", [])[:3]
            if ph:
                p = random.choice(ph); img = requests.get(p["src"]["large2x"], timeout=60); img.raise_for_status()
                return img.content, "Pexels", f"Photo by {p.get('photographer', '')} on Pexels"
    except Exception as ex:
        print("스톡 사진 실패:", ex, file=sys.stderr)
    return None

def make_caption(items, date_str, kinds, credits):
    lines = [f"📰 {date_str} 아침 브리핑", ""] + [f"{i}. {' '.join(it['title'])} ({it['source']})" for i, it in enumerate(items, 1)]
    out = "\n".join(lines) + "\n\n#오늘의이슈 #뉴스브리핑 #카드뉴스\n"
    if "ai" in kinds: out += "※ 일부 이미지는 AI로 생성되었습니다.\n"
    cr = sorted({c for c in credits if c})
    if cr: out += "Photos provided by " + " / ".join(sorted({k.split(':')[1] for k in kinds if k.startswith('stock:')})) + "\n" + "\n".join(cr) + "\n"
    return out

def render_draft(draft):
    import asyncio, render
    items = json.load(open(f"{draft}/items.json", encoding="utf-8")); meta = json.load(open(f"{draft}/meta.json", encoding="utf-8"))
    bgs = [open(f"{draft}/bg/bg_{i:02d}.jpg", "rb").read() for i in range(len(items) + 1)]
    ai, total = meta["ai"], len(items) + 2
    pages = [render.tpl_cover(meta["date_str"], len(items), HANDLE, bgs[0], ai[0])]
    for i, it in enumerate(items, 1):
        pages.append(render.TEMPLATES[(i - 1) % 3](it, i + 1, total, HANDLE, bgs[i], ai[i]))
    pages.append(render.tpl_end(HANDLE, total, render.gradient_bg(99), False))
    os.makedirs(f"{draft}/cards", exist_ok=True)
    for f in os.listdir(f"{draft}/cards"): os.remove(f"{draft}/cards/{f}")
    asyncio.run(render.render(pages, f"{draft}/cards"))

def cmd_draft(a):
    import render
    now = kst_now(); date_str = date_label(now)
    items = MOCK if a.mock else select_items(fetch_news())
    prompts = ["A bright morning city skyline with a newspaper on a cafe table, soft light, empty space at the bottom"] + [it.get("image_prompt", "") for it in items]
    queries = ["morning coffee newspaper"] + [it.get("photo_query") or it.get("image_prompt", "")[:60] for it in items]
    os.makedirs(f"{a.draft}/bg", exist_ok=True); kinds, credits = [], []
    for i, (p, q) in enumerate(zip(prompts, queries)):
        raw, kind, credit = (None, "", "") if a.mock else (gen_image(p), "ai", "")
        if not raw and not a.mock:
            st = fetch_stock(q)
            if st: raw, kind, credit = st[0], "stock:" + st[1], st[2]
        open(f"{a.draft}/bg/bg_{i:02d}.jpg", "wb").write(render.fit_photo(raw) if raw else render.gradient_bg(i))
        kinds.append(kind if raw else ""); credits.append(credit if raw else "")
    json.dump(items, open(f"{a.draft}/items.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump({"date": now.strftime("%Y-%m-%d"), "date_str": date_str, "ai": kinds, "credits": credits}, open(f"{a.draft}/meta.json", "w", encoding="utf-8"), ensure_ascii=False)
    open(f"{a.draft}/caption.txt", "w", encoding="utf-8").write(make_caption(items, date_str, kinds, credits))
    render_draft(a.draft); print("초안 완료:", a.draft)

def cmd_rerender(a): render_draft(a.draft); print("다시 그리기 완료")

# ───────── 2) 인스타그램 게시 ─────────
def _ig(method, path, **params):
    import requests
    url, h = f"{IG_HOST}/{IG_VER}/{path}", {"Authorization": f"Bearer {os.environ['IG_ACCESS_TOKEN']}"}
    r = requests.post(url, headers=h, json=params, timeout=90) if method == "POST" else requests.get(url, headers=h, params=params, timeout=60)
    if not r.ok: raise SystemExit(f"Instagram API 오류 {r.status_code}: {r.text}")
    return r.json()

def _wait(cid):
    for _ in range(30):
        st = _ig("GET", cid, fields="status_code").get("status_code")
        if st == "FINISHED": return
        if st in ("ERROR", "EXPIRED"): raise SystemExit(f"미디어 처리 실패: {st}")
        time.sleep(4)
    raise SystemExit("미디어 처리 시간 초과")

def cmd_publish(a):
    d = a.draft
    if os.path.exists(f"{d}/HOLD") or os.getenv("PAUSE", "").lower() == "true": return print("보류(HOLD/PAUSE) → 게시하지 않아요.")
    if os.path.exists(f"{d}/PUBLISHED"): return print("이미 게시된 초안이에요.")
    if not a.dry_run and not (os.getenv("IG_ACCESS_TOKEN") and os.getenv("IG_USER_ID")): return print("인스타그램 키가 없어 자동 게시를 건너뛰어요 (수동 게시 모드).")
    meta = json.load(open(f"{d}/meta.json", encoding="utf-8"))
    if meta["date"] != kst_now().strftime("%Y-%m-%d"): return print("오늘자 초안이 아니에요 → 게시하지 않아요.")
    files = sorted(os.listdir(f"{d}/cards"))
    if not 2 <= len(files) <= 10: raise SystemExit(f"카드 수 오류: {len(files)}장 (2~10장이어야 해요)")
    caption = open(f"{d}/caption.txt", encoding="utf-8").read()
    try: sha = subprocess.check_output(["git", "-C", d, "rev-parse", "HEAD"], text=True).strip()
    except Exception: sha = "SHA"
    base = f"https://raw.githubusercontent.com/{os.getenv('GITHUB_REPOSITORY', 'owner/repo')}/{sha}/cards"
    urls = [f"{base}/{f}" for f in files]
    if a.dry_run: print("게시 예정:\n" + "\n".join(urls) + f"\n\n캡션:\n{caption}"); return
    uid = os.environ["IG_USER_ID"]
    kids = []
    for u in urls:
        cid = _ig("POST", f"{uid}/media", image_url=u, is_carousel_item=True)["id"]; _wait(cid); kids.append(cid)
    car = _ig("POST", f"{uid}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]; _wait(car)
    mid = _ig("POST", f"{uid}/media_publish", creation_id=car)["id"]
    open(f"{d}/PUBLISHED", "w").write(mid); print("게시 완료:", mid)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["draft", "rerender", "publish"])
    ap.add_argument("--draft", default="draft"); ap.add_argument("--mock", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(); {"draft": cmd_draft, "rerender": cmd_rerender, "publish": cmd_publish}[a.cmd](a)

if __name__ == "__main__": main()
