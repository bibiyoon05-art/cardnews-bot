"""카드 HTML 템플릿 + Playwright 렌더링. 사진이 없으면 그라데이션으로 대체한다."""
import asyncio, base64, html, io, re
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from playwright.async_api import async_playwright

W, H = 1080, 1350
LIME = "#BFFF3C"
PALS = [("#0a0d1f", ["#ff3d8b", "#3d6bff", "#7b2dff"]), ("#06151f", ["#00c2b8", "#1e63ff", "#ff7a3d"]),
        ("#1a1030", ["#ff6bd6", "#6b5bff", "#bfff3c"]), ("#101a14", ["#2bd98a", "#2b7bff", "#ffd23d"]),
        ("#1a2230", ["#6b8bb5", "#c9d6e8", "#3b4f6e"])]
CSS = f"""
*{{margin:0;padding:0;box-sizing:border-box;word-break:keep-all}}
body{{width:{W}px;height:{H}px;font-family:'Noto Sans CJK KR','Noto Color Emoji',sans-serif;color:#fff;position:relative;overflow:hidden;background:#000}}
.bg{{position:absolute;inset:0;background-size:cover;background-position:center}}
.shade{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.15) 0%,rgba(0,0,0,0) 28%,rgba(0,0,0,.6) 55%,rgba(0,0,0,.92) 100%)}}
.abs{{position:absolute}}
.top{{position:absolute;left:64px;right:64px;top:54px;display:flex;justify-content:space-between;font-size:28px;font-weight:700;text-shadow:0 2px 12px rgba(0,0,0,.4)}}
.top .r{{opacity:.8;font-weight:500}}
.glass{{position:absolute;border-radius:50%;background:rgba(255,255,255,.16);border:2px solid rgba(255,255,255,.35);display:flex;align-items:center;justify-content:center;box-shadow:0 30px 80px rgba(0,0,0,.35)}}
.chip{{position:absolute;background:#fff;color:#0D0D0D;font-size:30px;font-weight:800;padding:8px 20px}}
.hl{{display:inline-block;background:{LIME};color:#0D0D0D;font-weight:900;padding:0 16px;letter-spacing:-2px}}
.t{{font-size:70px;font-weight:900;line-height:1.35;letter-spacing:-2px}}
.stack{{position:absolute;left:64px;right:64px;bottom:150px}}
.body{{font-size:37px;line-height:1.6;color:#EDEFF3;margin-top:24px;font-weight:500}}
.foot{{position:absolute;left:64px;right:64px;bottom:58px;border-top:2px solid rgba(255,255,255,.4);padding-top:22px;display:flex;justify-content:space-between;font-size:26px;color:#C9CED6}}
.foot b{{color:#fff}}
"""

def esc(s): return html.escape(str(s), quote=False)
def bold(s): return re.sub(r"\*\*(.+?)\*\*", r"<b style='font-weight:900;color:#000'>\1</b>", esc(s))

def gradient_bg(idx):
    base, cols = PALS[idx % len(PALS)]
    rng = np.random.default_rng(idx)
    im = Image.new("RGB", (W, H), base); d = ImageDraw.Draw(im)
    for c in cols:
        x, y, r = int(rng.integers(0, W)), int(rng.integers(0, H)), int(rng.integers(220, 380))
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    im = im.filter(ImageFilter.GaussianBlur(170))
    a = np.asarray(im).astype(np.float32) + rng.normal(0, 7, (H, W, 1))
    return _jpeg(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)))

def _jpeg(im):
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=90); return buf.getvalue()

def fit_photo(raw):
    return _jpeg(ImageOps.fit(Image.open(io.BytesIO(raw)).convert("RGB"), (W, H)))

def uri(b): return "data:image/jpeg;base64," + base64.b64encode(b).decode()

def _title(it, size=70):
    l1, l2 = (list(it["title"]) + [""])[:2]
    return f'<div class=t style="font-size:{size}px">{esc(l1)}</div><div class=t style="font-size:{size}px"><span class=hl>{esc(l2)}</span></div>' if l2 else f'<div class=t><span class=hl>{esc(l1)}</span></div>'

def _foot(n, total, cap): return f"<div class=foot><span>{esc(cap)}</span><b>{n:02d} / {total:02d}</b></div>"
def _tag(ai):  # ai: "" | "ai" | "stock:Pixabay" ...
    return " · AI 생성 이미지" if ai == "ai" else (" · 사진: " + ai.split(":", 1)[1] if str(ai).startswith("stock:") else "")
def _cap(it, ai): return f"출처: {it['source']}" + _tag(ai)
def _fs(text, big=37, small=33, limit=90): return big if len(text) <= limit else small
def _wrap(bg, inner, shade=True, extra=""):
    return f"<html><head><meta charset=utf-8><style>{CSS}{extra}</style></head><body><div class=bg style=\"background-image:url('{uri(bg)}')\"></div>{'<div class=shade></div>' if shade else ''}{inner}</body></html>"
def _top(h): return f"<div class=top><span>{esc(h)}</span><span class=r>DAILY ISSUE</span></div>"
def _glass(emoji, left=300, top=230, size=480, fs=190):
    return f"<div class=glass style='left:{left}px;top:{top}px;width:{size}px;height:{size}px'><span style='font-size:{fs}px'>{emoji}</span></div>"

def tpl_cover(date_str, count, handle, bg, ai):
    return _wrap(bg, _top(handle) + (_glass("📰", 210, 210, 520, 200) if not ai else "") +
        f"<div class=chip style='right:64px;top:600px'># 오늘의뉴스</div>"
        f"<div class=stack><div style='font-size:70px'>📁</div><div class=t>지금 이 순간 가장 핫한</div>"
        f"<div class=t><span class=hl style='font-size:78px'>뉴스 {count}가지 👏</span></div>"
        f"<div class=body style='font-size:32px;color:#C9CED6'>{esc(date_str)} 아침 브리핑</div></div>" + _foot(1, count + 2, "DAILY ISSUE" + _tag(ai)))

def tpl_full(it, n, total, handle, bg, ai):
    return _wrap(bg, _top(handle) + ("" if ai else _glass(it.get("emoji", "📰"))) +
        f"<div class=chip style='right:64px;top:300px'># {esc(it['category'])}</div>"
        f"<div class=stack><div style='font-size:64px'>📁</div>{_title(it)}<div class=body style='font-size:{_fs(it['body'])}px'>{esc(it['body'])}</div></div>" + _foot(n, total, _cap(it, ai)))

def tpl_box(it, n, total, handle, bg, ai):
    label = " ".join(it["title"])
    return _wrap(bg, _top(handle) + ("" if ai else _glass(it.get("emoji", "📰"), 300, 200, 440, 180)) +
        f"<div class=abs style='left:64px;right:64px;bottom:150px'><span class=hl style='font-size:44px;font-weight:800;padding:12px 28px;letter-spacing:0'>{esc(label)}</span>"
        f"<div style='background:#fff;color:#111;padding:36px 40px;font-size:{_fs(it['body'],38,34)}px;line-height:1.6;font-weight:500'>{bold(it['body'])}</div></div>"
        f"<div class=abs style='left:0;right:0;bottom:62px;text-align:center;font-size:28px;font-weight:800'>{esc(_cap(it, ai))}</div>")

def tpl_card(it, n, total, handle, bg, ai):
    inner = (f"<div class=abs style='left:56px;top:56px;width:968px;height:1238px;background:#fff;border-radius:48px;overflow:hidden;color:#111'>"
      f"<div class=abs style='right:36px;top:34px;background:#0D0D0D;color:#fff;font-size:26px;font-weight:700;padding:4px 14px'>{esc(handle)}</div>"
      f"<div class=abs style='left:0;right:0;top:50px;text-align:center;font-size:76px'>📁</div>"
      f"<div class=abs style='left:0;right:0;top:160px;text-align:center'>{_title(it, 62)}</div>"
      f"<div class=abs style='left:0;top:400px;width:968px;height:440px;background:url({uri(bg)}) center/cover'>"
      + ("" if ai else _glass(it.get("emoji", "📰"), 314, 50, 340, 150)) +
      f"<div class=chip style='left:40px;bottom:30px;font-size:28px'># {esc(it['category'])}</div></div>"
      f"<div class=abs style='left:70px;right:70px;top:880px;text-align:center;font-size:{_fs(it['body'],36,32)}px;line-height:1.6;color:#222'>{bold(it['body'])}</div>"
      f"<div class=abs style='left:60px;right:60px;bottom:46px;border-top:2px solid #D0D3D9;padding-top:20px;display:flex;justify-content:space-between;font-size:25px;color:#777'><span>{esc(_cap(it, ai))}</span><b style='color:#000'>{n:02d} / {total:02d}</b></div></div>")
    return f"<html><head><meta charset=utf-8><style>{CSS}body{{background:#D8D9DE}}</style></head><body>{inner}</body></html>"

def tpl_end(handle, total, bg, ai):
    return _wrap(bg, _top(handle) + ("" if ai else _glass("👋")) + "<div class=chip style='left:64px;top:600px'># 저장해두기</div><div class=chip style='right:64px;top:330px;background:#0D0D0D;color:#fff'># 공유하기</div>"
        "<div class=stack><div style='font-size:64px'>📁</div><div class=t>오늘 뉴스는 여기까지,</div><div class=t><span class=hl>내일 또 만나요 👏</span></div>"
        "<div class=body>놓치기 아까운 이슈는 저장해 두고, 함께 보면 좋을 친구에게 공유해 주세요.</div></div>" + _foot(total, total, "매일 오후 1시 · DAILY ISSUE"))

TEMPLATES = [tpl_full, tpl_box, tpl_card]

async def render(pages, outdir):
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": W, "height": H})
        for i, h in enumerate(pages, 1):
            await pg.set_content(h); await pg.wait_for_timeout(150)
            await pg.screenshot(path=f"{outdir}/card_{i:02d}.jpg", type="jpeg", quality=92)
        await b.close()
