# Umair Pinterest Generator - Render-ready enhanced version
# Features:
# - 1000x1500 (2:3) pins
# - Multiple templates: classic, side_by_side, double_grid
# - Text shadow styles
# - Attractive color themes
# - Canva-style templates
# - Side-by-side image grids
# - Bold text with gradient background option
# - Downloads fonts automatically into ./fonts
# - Returns a ZIP of generated pins
#
# Usage: Deploy to Render (render.yaml provided) or run locally with:
#   pip install -r requirements.txt
#   python main.py

from flask import Flask, request, render_template_string, send_file
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import requests, os, random, zipfile, math
from bs4 import BeautifulSoup
from io import BytesIO
from urllib.parse import urljoin

app = Flask(__name__)

# --------------------------
# CONFIG
# --------------------------
PIN_SIZE = (1000, 1500)
FONTS_DIR = "fonts"
FONTS = [
    ("Montserrat", "https://github.com/google/fonts/raw/main/ofl/montserrat/Montserrat-Bold.ttf"),
    ("Poppins", "https://github.com/google/fonts/raw/main/ofl/poppins/Poppins-Bold.ttf"),
    ("PlayfairDisplay", "https://github.com/google/fonts/raw/main/ofl/playfairdisplay/PlayfairDisplay-Bold.ttf"),
    ("Lora", "https://github.com/google/fonts/raw/main/ofl/lora/Lora-Bold.ttf"),
    ("Raleway", "https://github.com/google/fonts/raw/main/ofl/raleway/Raleway-Bold.ttf"),
]

# Attractive color themes (background, text)
COLOR_THEMES = [
    ("#ffffff", "#0f172a"),
    ("#0f172a", "#f8fafc"),
    ("#f8fafc", "#0b1220"),
    ("#FFFBEB", "#7C2D12"),
    ("#FEF2F2", "#7F1D1D"),
    ("#EEF2FF", "#0B3D91"),
    ("#F5FDF9", "#065F46"),
    ("#FFF7ED", "#92400E"),
    ("#0F172A", "#FDE68A"),
    ("#0B1220", "#EC4899"),
]

# Text background styles
TEXT_BG_MODES = ["none", "semi_transparent", "solid", "gradient"]

# Templates
TEMPLATES = ["classic", "side_by_side", "double_grid", "canva_card"]

# Text shadow styles
TEXT_SHADOWS = ["none", "small", "large"]

# --------------------------
# UTILITIES
# --------------------------

def ensure_fonts():
    os.makedirs(FONTS_DIR, exist_ok=True)
    for name, url in FONTS:
        path = os.path.join(FONTS_DIR, f"{name}.ttf")
        if not os.path.exists(path):
            try:
                r = requests.get(url, timeout=30)
                r.raise_for_status()
                with open(path, "wb") as f:
                    f.write(r.content)
                print("Downloaded font:", name)
            except Exception as e:
                print("Font download failed for", name, e)

def fetch_metadata(url):
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        r = requests.get(url, headers=headers, timeout=15)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        # title
        title_tag = soup.find("meta", property="og:title")
        if title_tag and title_tag.get("content"):
            title = title_tag.get("content").strip()
        elif soup.title:
            title = soup.title.get_text().strip()
        else:
            h1 = soup.find("h1")
            title = h1.get_text().strip() if h1 else "Untitled Article"
        # image
        img_tag = soup.find("meta", property="og:image")
        img = None
        if img_tag and img_tag.get("content"):
            img = img_tag.get("content")
        else:
            # try twitter:image
            timg = soup.find("meta", attrs={"name":"twitter:image"})
            if timg and timg.get("content"):
                img = timg.get("content")
            else:
                # fallback to first sensible <img>
                imgs = soup.find_all("img")
                for i in imgs:
                    src = i.get("src") or i.get("data-src")
                    if not src: continue
                    if src.startswith("//"): src = "https:" + src
                    if src.startswith("/"): src = urljoin(url, src)
                    if any(k in src.lower() for k in ["logo","icon","sprite"]): continue
                    img = src
                    break
        return title, img
    except Exception as e:
        print("fetch_metadata error:", e)
        return "Untitled Article", None

def download_image(url):
    if not url: return None
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent":"Mozilla/5.0"})
        r.raise_for_status()
        im = Image.open(BytesIO(r.content)).convert("RGB")
        return im
    except Exception as e:
        print("download_image failed:", e)
        return None

def fit_image_to_box(img, box_w, box_h, focus_x=0.5, focus_y=0.5):
    # Crop and resize to fill box while keeping center focus
    iw, ih = img.size
    target_ratio = box_w / box_h
    img_ratio = iw / ih

    if img_ratio > target_ratio:
        # crop width
        new_h = ih
        new_w = int(target_ratio * new_h)
    else:
        new_w = iw
        new_h = int(new_w / target_ratio)

    left = max(0, int((iw - new_w) * focus_x))
    top = max(0, int((ih - new_h) * focus_y))
    # ensure within bounds
    left = min(left, iw - new_w)
    top = min(top, ih - new_h)
    box = img.crop((left, top, left + new_w, top + new_h))
    return box.resize((box_w, box_h), Image.LANCZOS)

def draw_text_with_shadow(draw, position, text, font, fill, shadow_style):
    x, y = position
    if shadow_style == "small":
        draw.text((x+2, y+2), text, font=font, fill="black")
    elif shadow_style == "large":
        # multiple layers
        for dx,dy in [(-2,-2),(2,2),(-2,2),(2,-2),(0,3)]:
            draw.text((x+dx, y+dy), text, font=font, fill="black")
    draw.text((x, y), text, font=font, fill=fill)

def create_gradient_box(w, h, start_color, end_color, horizontal=False):
    base = Image.new("RGBA", (w, h))
    for i in range(w if horizontal else h):
        t = i / (w-1) if horizontal else i / (h-1)
        if horizontal:
            r = int(start_color[0] + (end_color[0]-start_color[0])*t)
            g = int(start_color[1] + (end_color[1]-start_color[1])*t)
            b = int(start_color[2] + (end_color[2]-start_color[2])*t)
            a = int(start_color[3] + (end_color[3]-start_color[3])*t)
            line = Image.new("RGBA", (1, h), (r,g,b,a))
            base.paste(line, (i,0))
        else:
            r = int(start_color[0] + (end_color[0]-start_color[0])*t)
            g = int(start_color[1] + (end_color[1]-start_color[1])*t)
            b = int(start_color[2] + (end_color[2]-start_color[2])*t)
            a = int(start_color[3] + (end_color[3]-start_color[3])*t)
            line = Image.new("RGBA", (w, 1), (r,g,b,a))
            base.paste(line, (0,i))
    return base

# --------------------------
# PIN TEMPLATES
# --------------------------

def template_classic(title, src_img, font_path, theme, text_bg_mode, text_shadow):
    W, H = PIN_SIZE
    pad = 40
    canvas = Image.new("RGB", (W, H), theme[0])
    draw = ImageDraw.Draw(canvas)

    img_h = 350
    if src_img:
        top = fit_image_to_box(src_img, W - pad*2, img_h)
        bottom = fit_image_to_box(src_img, W - pad*2, img_h)
        canvas.paste(top, (pad, pad))
        canvas.paste(bottom, (pad, H - pad - img_h))

    # Text background area (centered)
    box_w = W - pad*2
    box_h = 420
    box_x = pad
    box_y = (H - box_h)//2

    if text_bg_mode == "semi_transparent":
        overlay = Image.new("RGBA", (box_w, box_h), (0,0,0,160))
        canvas.paste(overlay, (box_x, box_y), overlay)
    elif text_bg_mode == "solid":
        overlay = Image.new("RGBA", (box_w, box_h), (0,0,0,255))
        canvas.paste(overlay, (box_x, box_y), overlay)
    elif text_bg_mode == "gradient":
        start = (255, 56, 92, 220)  # pink-red
        end = (0, 0, 0, 160)
        grad = create_gradient_box(box_w, box_h, start, end, horizontal=False)
        canvas.paste(grad, (box_x, box_y), grad)

    # Draw title
    max_w = box_w - 80
    font_size = 80
    font = ImageFont.truetype(font_path, font_size)
    # wrap
    words = title.split()
    lines = []
    cur = ""
    while words:
        w = words.pop(0)
        test = (cur + " " + w).strip()
        if draw.textsize(test, font=font)[0] <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    # shrink if too many lines
    while len(lines) > 4 and font_size > 28:
        font_size -= 4
        font = ImageFont.truetype(font_path, font_size)
        # rewrap
        words = title.split()
        lines = []; cur = ""
        while words:
            w = words.pop(0)
            test = (cur + " " + w).strip()
            if draw.textsize(test, font=font)[0] <= max_w:
                cur = test
            else:
                lines.append(cur); cur = w
        if cur: lines.append(cur)

    total_h = sum([draw.textsize(l, font=font)[1] for l in lines]) + (len(lines)-1)*10
    y = box_y + (box_h - total_h)//2
    for line in lines:
        w, h = draw.textsize(line, font=font)
        x = (W - w)//2
        draw_text_with_shadow(draw, (x, y), line, font, theme[1], text_shadow)
        y += h + 10

    return canvas

def template_side_by_side(title, src_img, font_path, theme, text_bg_mode, text_shadow):
    W, H = PIN_SIZE
    pad = 40
    canvas = Image.new("RGB", (W, H), theme[0])
    draw = ImageDraw.Draw(canvas)
    # left image area: full height with padding, right area for text and small images
    left_w = int((W - pad*3) * 0.6)
    right_w = (W - pad*3) - left_w

    if src_img:
        left_img = fit_image_to_box(src_img, left_w, H - pad*2)
        canvas.paste(left_img, (pad, pad))
        # right top small image
        small_h = int((H - pad*3) * 0.5)
        small_img = fit_image_to_box(src_img, right_w, small_h)
        canvas.paste(small_img, (pad + left_w + pad, pad))
        small_img2 = fit_image_to_box(src_img, right_w, small_h)
        canvas.paste(small_img2, (pad + left_w + pad, pad + small_h + pad))

    # Text area on right with background
    box_x = pad + left_w + pad
    box_y = pad + 20
    box_w = right_w
    box_h = H - pad*2 - 40

    if text_bg_mode == "semi_transparent":
        overlay = Image.new("RGBA", (box_w, box_h), (0,0,0,160))
        canvas.paste(overlay, (box_x, box_y), overlay)
    elif text_bg_mode == "solid":
        overlay = Image.new("RGBA", (box_w, box_h), (0,0,0,255))
        canvas.paste(overlay, (box_x, box_y), overlay)
    elif text_bg_mode == "gradient":
        start = (14, 165, 233, 220)  # cyan
        end = (6, 95, 70, 160)       # teal
        grad = create_gradient_box(box_w, box_h, start, end)
        canvas.paste(grad, (box_x, box_y), grad)

    # Draw text inside right box
    max_w = box_w - 40
    font_size = 44
    font = ImageFont.truetype(font_path, font_size)
    # wrap
    words = title.split()
    lines = []; cur = ""
    while words:
        w = words.pop(0)
        test = (cur + " " + w).strip()
        if draw.textsize(test, font=font)[0] <= max_w:
            cur = test
        else:
            lines.append(cur); cur = w
    if cur: lines.append(cur)
    # increase font if few lines
    if len(lines) <= 3:
        font_size = 56
        font = ImageFont.truetype(font_path, font_size)
        # rewrap
        words = title.split(); lines = []; cur = ""
        while words:
            w = words.pop(0)
            test = (cur + " " + w).strip()
            if draw.textsize(test, font=font)[0] <= max_w:
                cur = test
            else:
                lines.append(cur); cur = w
        if cur: lines.append(cur)
    total_h = sum([draw.textsize(l, font=font)[1] for l in lines]) + (len(lines)-1)*8
    y = box_y + (box_h - total_h)//2
    for line in lines:
        w,h = draw.textsize(line, font=font)
        x = box_x + (box_w - w)//2
        draw_text_with_shadow(draw, (x, y), line, font, theme[1], text_shadow)
        y += h + 8

    return canvas

def template_double_grid(title, src_img, font_path, theme, text_bg_mode, text_shadow):
    W, H = PIN_SIZE
    pad = 40
    canvas = Image.new("RGB", (W, H), theme[0])
    draw = ImageDraw.Draw(canvas)
    # 2x2 grid top and bottom split by centered text overlay
    grid_w = (W - pad*3)//2
    grid_h = int((H - pad*4 - 220)//2)  # leave room for text area in middle

    positions = [
        (pad, pad),
        (pad + grid_w + pad, pad),
        (pad, pad + grid_h + pad + 100),
        (pad + grid_w + pad, pad + grid_h + pad + 100),
    ]
    if src_img:
        for pos in positions:
            img_box = fit_image_to_box(src_img, grid_w, grid_h)
            canvas.paste(img_box, pos)

    # text box center
    box_w = W - pad*4
    box_h = 200
    box_x = pad*2
    box_y = (H - box_h)//2

    if text_bg_mode == "semi_transparent":
        overlay = Image.new("RGBA", (box_w, box_h), (0,0,0,150))
        canvas.paste(overlay, (box_x, box_y), overlay)
    elif text_bg_mode == "solid":
        overlay = Image.new("RGBA", (box_w, box_h), (255,255,255,255))
        canvas.paste(overlay, (box_x, box_y), overlay)
    elif text_bg_mode == "gradient":
        start = (236, 72, 153, 220)
        end = (79, 70, 229, 160)
        grad = create_gradient_box(box_w, box_h, start, end, horizontal=True)
        canvas.paste(grad, (box_x, box_y), grad)

    # draw title
    font_size = 56
    font = ImageFont.truetype(font_path, font_size)
    max_w = box_w - 40
    words = title.split()
    lines = []; cur = ""
    while words:
        w = words.pop(0)
        test = (cur + " " + w).strip()
        if draw.textsize(test, font=font)[0] <= max_w:
            cur = test
        else:
            lines.append(cur); cur = w
    if cur: lines.append(cur)
    y = box_y + (box_h - sum(draw.textsize(l,font=font)[1] for l in lines))//2
    for line in lines:
        w,h = draw.textsize(line, font=font)
        x = (W - w)//2
        draw_text_with_shadow(draw, (x, y), line, font, theme[1], text_shadow)
        y += h

    return canvas

def template_canva_card(title, src_img, font_path, theme, text_bg_mode, text_shadow):
    # Canva-like card: big centered image with asymmetric text ribbon and small badge
    W, H = PIN_SIZE
    pad = 36
    canvas = Image.new("RGB", (W, H), theme[0])
    draw = ImageDraw.Draw(canvas)

    # big hero image (center)
    hero_h = 800
    if src_img:
        hero = fit_image_to_box(src_img, W - pad*2, hero_h, focus_x=0.5, focus_y=0.35)
        canvas.paste(hero, (pad, pad+30))

    # ribbon for text (diagonal or rectangle)
    ribbon_h = 260
    ribbon_w = W - pad*2
    ribbon_x = pad
    ribbon_y = H - pad - ribbon_h

    if text_bg_mode == "gradient":
        start = (34,197,94,230)  # green
        end = (16,185,129,200)
        grad = create_gradient_box(ribbon_w, ribbon_h, start, end, horizontal=True)
        canvas.paste(grad, (ribbon_x, ribbon_y), grad)
    elif text_bg_mode == "solid":
        overlay = Image.new("RGBA", (ribbon_w, ribbon_h), (0,0,0,240))
        canvas.paste(overlay, (ribbon_x, ribbon_y), overlay)
    elif text_bg_mode == "semi_transparent":
        overlay = Image.new("RGBA", (ribbon_w, ribbon_h), (255,255,255,200))
        canvas.paste(overlay, (ribbon_x, ribbon_y), overlay)

    # small badge
    badge_w, badge_h = 160, 48
    badge = Image.new("RGBA", (badge_w, badge_h), (255,255,255,220))
    bx = pad + 20; by = ribbon_y - badge_h - 10
    canvas.paste(badge, (bx, by), badge)
    bfont = ImageFont.truetype(font_path, 20)
    bd = ImageDraw.Draw(canvas)
    bd.text((bx+12, by+8), "New", font=bfont, fill="#111")

    # main title on ribbon
    font_size = 48
    font = ImageFont.truetype(font_path, font_size)
    max_w = ribbon_w - 80
    words = title.split()
    lines = []; cur = ""
    while words:
        w = words.pop(0)
        test = (cur + " " + w).strip()
        if draw.textsize(test, font=font)[0] <= max_w:
            cur = test
        else:
            lines.append(cur); cur = w
    if cur: lines.append(cur)
    # reduce lines if needed
    while len(lines) > 3 and font_size > 28:
        font_size -= 4
        font = ImageFont.truetype(font_path, font_size)
        words = title.split(); lines = []; cur = ""
        while words:
            w = words.pop(0)
            test = (cur + " " + w).strip()
            if draw.textsize(test, font=font)[0] <= max_w:
                cur = test
            else:
                lines.append(cur); cur = w
        if cur: lines.append(cur)

    total_h = sum(draw.textsize(l,font=font)[1] for l in lines) + (len(lines)-1)*6
    y = ribbon_y + (ribbon_h - total_h)//2
    for line in lines:
        w,h = draw.textsize(line,font=font)
        x = (W - w)//2
        draw_text_with_shadow(draw, (x, y), line, font, theme[1], text_shadow)
        y += h + 6

    return canvas

# --------------------------
# CREATE PIN (router)
# --------------------------

def make_pin(title, src_img, font_choice, theme_choice, template_choice, text_bg_mode, text_shadow):
    fonts_map = {f[0]: os.path.join(FONTS_DIR, f"{f[0]}.ttf") for f in FONTS}
    font_path = fonts_map.get(font_choice, list(fonts_map.values())[0])
    theme = theme_choice
    # choose template
    if template_choice == "classic":
        return template_classic(title, src_img, font_path, theme, text_bg_mode, text_shadow)
    elif template_choice == "side_by_side":
        return template_side_by_side(title, src_img, font_path, theme, text_bg_mode, text_shadow)
    elif template_choice == "double_grid":
        return template_double_grid(title, src_img, font_path, theme, text_bg_mode, text_shadow)
    else:
        return template_canva_card(title, src_img, font_path, theme, text_bg_mode, text_shadow)

# --------------------------
# WEB UI
# --------------------------

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        links_text = request.form.get("links","").strip()
        if not links_text:
            return "Please paste at least one URL (one per line).", 400
        links = [l.strip() for l in links_text.splitlines() if l.strip()]
        if len(links) > 500:
            links = links[:500]
        pins_per = int(request.form.get("pins_per","1"))
        pins_per = max(1, min(4, pins_per))
        font_choice = request.form.get("font_choice", FONTS[0][0])
        theme_index = int(request.form.get("theme_index","0"))
        theme_choice = COLOR_THEMES[theme_index % len(COLOR_THEMES)]
        template_choice = request.form.get("template_choice","classic")
        text_bg_mode = request.form.get("text_bg_mode","semi_transparent")
        text_shadow = request.form.get("text_shadow","small")

        ensure_fonts()

        # Generate ZIP in memory
        bio = BytesIO()
        zf = zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED)
        count = 0
        for link in links:
            title, img_url = fetch_metadata(link)
            src_img = download_image(img_url)
            for i in range(pins_per):
                # slight variation per pin: pick theme randomly around chosen
                theme = theme_choice
                pin = make_pin(title, src_img, font_choice, theme, template_choice, text_bg_mode, text_shadow)
                b = BytesIO()
                pin.save(b, format="JPEG", quality=92)
                b.seek(0)
                zf.writestr(f"pin_{count+1}.jpg", b.read())
                count += 1
        zf.close()
        bio.seek(0)
        return send_file(bio, mimetype="application/zip", as_attachment=True, download_name="pins.zip")

    fonts = [f[0] for f in FONTS]
    themes = COLOR_THEMES
    return render_template_string(\"\"\"<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Umair Pinterest Generator - Enhanced</title>
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <style>
    body{font-family:Arial,Helvetica,sans-serif;background:#f3f4f6;color:#0f172a;padding:20px}
    .card{max-width:980px;margin:20px auto;background:#fff;padding:20px;border-radius:10px;box-shadow:0 6px 20px rgba(2,6,23,0.08)}
    textarea{width:100%;height:160px;padding:12px;border-radius:8px;border:1px solid #e6e6e6}
    select,input,button{padding:8px;border-radius:8px;border:1px solid #d1d5db}
    .row{display:flex;gap:12px;align-items:center;margin-top:12px}
    .col{flex:1}
    label{font-weight:600}
    .small{font-size:13px;color:#6b7280}
  </style>
</head>
<body>
  <div class="card">
    <h2>Umair Pinterest Generator — Enhanced</h2>
    <p class="small">Paste up to 500 article URLs (one per line). Choose template, theme, fonts, and styles. Click generate to download all pins as a ZIP.</p>
    <form method="post">
      <label>Article links (one per line)</label><br>
      <textarea name="links" placeholder="https://example.com/article-1"></textarea>

      <div class="row">
        <div class="col">
          <label>Pins per link</label><br>
          <select name="pins_per"><option>1</option><option>2</option><option>3</option><option>4</option></select>
        </div>

        <div class="col">
          <label>Font</label><br>
          <select name="font_choice">{% for f in fonts %}<option value="{{f}}">{{f}}</option>{% endfor %}</select>
        </div>

        <div class="col">
          <label>Template</label><br>
          <select name="template_choice">
            {% for t in templates %}
              <option value="{{t}}">{{t.replace('_',' ').title()}}</option>
            {% endfor %}
          </select>
        </div>
      </div>

      <div class="row">
        <div class="col">
          <label>Theme</label><br>
          <select name="theme_index">
            {% for i,th in enumerate(themes) %}
              <option value="{{i}}">{{th[0]}} / {{th[1]}}</option>
            {% endfor %}
          </select>
        </div>

        <div class="col">
          <label>Text background</label><br>
          <select name="text_bg_mode">
            <option value="semi_transparent">Semi-transparent</option>
            <option value="solid">Solid</option>
            <option value="gradient">Gradient</option>
            <option value="none">None</option>
          </select>
        </div>

        <div class="col">
          <label>Text shadow</label><br>
          <select name="text_shadow">
            <option value="none">None</option>
            <option value="small">Small</option>
            <option value="large">Large</option>
          </select>
        </div>
      </div>

      <div style="margin-top:14px">
        <button type="submit">Generate & Download ZIP</button>
      </div>
    </form>

    <hr>
    <p class="small">Notes: Fonts download on first run. If an article loads images via JavaScript, image extraction may fail — test with articles that have a clear featured image (og:image).</p>
  </div>
</body>
</html>\"\"\", fonts=fonts, templates=TEMPLATES, themes=themes)

if __name__ == "__main__":
    ensure_fonts()
    port = int(os.environ.get("PORT", "5000"))
    print("Starting on port", port)
    app.run(host="0.0.0.0", port=port)
