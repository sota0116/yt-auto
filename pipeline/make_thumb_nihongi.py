# ⑨サムネ（アナザー日本紀の横動画・2026-10-29 新設。ショートはサムネを作らない）
#   python -X utf8 pipeline/make_thumb_nihongi.py <作業フォルダ> [--check]
# ・script.json の thumb {top, big, hl_top, hl_big, bg} から thumb.json を書き、動画スキルの make_thumb.py で thumb_a.jpg（1280x720）を作る（手順書 §7）
#   top＝上の段（ずらしたルール。2行まで。\n で改行）、big＝下の段（意外な結果を1行で横幅いっぱい）、hl_*＝色を変える語、bg＝背景のカットの id（山場の絵）
# ・字の面積が30%未満なら、顔の範囲を空けたまま字を拡大し、必要なら上段を2行に組み直す。
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nihongi_common import VENDOR, vendor_ok, vendor_run  # noqa: E402

W, H = 1280, 720


def fit(text, font_path, width, y0, y1):
    """描画と同じ測り方で、字と黒いふちが収まる最大サイズと y を返す。"""
    from PIL import ImageFont, Image, ImageDraw

    measure = ImageDraw.Draw(Image.new("L", (1, 1)))
    lines = text.split("\n")
    lo, hi = 1, 320
    best = None
    while lo <= hi:
        size = (lo + hi) // 2
        font = ImageFont.truetype(font_path, size)
        line_h = measure.textbbox((0, 0), "A", font=font)[3] + size // 6
        boxes = []
        for i, line in enumerate(lines):
            advance = measure.textlength(line, font=font)
            boxes.append(measure.textbbox(((W - advance) / 2, i * line_h), line, font=font))
        x0, x1 = min(b[0] for b in boxes), max(b[2] for b in boxes)
        top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
        pad = max(6, size // 11) + 6
        if (max(measure.textlength(line, font=font) for line in lines) <= min(width, W - 40)
                and pad <= x0 and x1 <= W - pad and bottom - top + 2 * pad <= y1 - y0):
            y = y0 + (y1 - y0 - bottom + top) // 2 - top
            best = (size, y, (x1 - x0) * (bottom - top))
            lo = size + 1
        else:
            hi = size - 1
    return best


def layout(t, font_path, attempt):
    # 上段の文字だけを割り直す。色を付けた語を行の境目で切らない。
    top = t["top"]
    variants = [top] if len(top.splitlines()) <= 2 else []
    joined = top.replace("\n", "")
    if attempt == 2 or not variants:
        variants.append(joined)
        highlight = t.get("hl_top") or ""
        variants.extend(joined[:i] + "\n" + joined[i:] for i in range(2, len(joined) - 1)
                        if not highlight or highlight in joined[:i] or highlight in joined[i:])
    top_width = (0.80, 0.90, 0.97)[attempt]
    top_end = (0.23, 0.28, 0.30)[attempt]
    bottom_start = (0.72, 0.68, 0.65)[attempt]
    tops = [(text, fit(text, font_path, W * top_width, 8, int(H * top_end))) for text in variants]
    top, (top_size, ty, _) = max((pair for pair in tops if pair[1]), key=lambda pair: pair[1][2])
    big = t["big"].replace("\n", "")
    big_size, by, _ = fit(big, font_path, W * 0.96, int(H * bottom_start), H - 8)
    return [
        {"t": top, "y": ty, "size": top_size, "center": True, "color": "#FFFFFF",
         "hl": [t["hl_top"]] if t.get("hl_top") else [], "hl_color": "#FFD83B", "glow": "#FFFFFF"},
        {"t": big, "y": by, "size": big_size, "center": True, "color": "#FFFFFF",
         "hl": [t["hl_big"]] if t.get("hl_big") else [], "hl_color": ["#FFE0D0", "#FF3B2F", "#B00010"], "glow": "#FFFFFF"},
    ]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("work")
    a.add_argument("--check", action="store_true")
    a = a.parse_args()
    work = os.path.abspath(a.work)
    bad = vendor_ok()
    if bad:
        sys.exit(f"【止まりました】{bad}")
    s = json.load(open(os.path.join(work, "script.json"), encoding="utf-8"))
    t = s.get("thumb") or {}
    if not all(t.get(k) for k in ("top", "big", "bg")):
        sys.exit("【止まりました】script.json の thumb に top・big・bg がありません")
    bg = next((p for p in (f"images/{t['bg']}.png", f"images/{t['bg']}.jpg") if os.path.exists(os.path.join(work, p))), None)
    if not bg:
        sys.exit(f"【止まりました】サムネの背景の絵がありません：images/{t['bg']}.png")
    sys.path.insert(0, VENDOR)
    from common import load_config, font_file
    ff = font_file(load_config(work)["font_heavy"])
    spec_path = os.path.join(work, "thumb.json")
    for attempt in range(3):
        spec = {"bg": bg, "size": "long", "out": "thumb_a.jpg", "shade": "both",
                "texts": layout(t, ff, attempt)}
        with open(spec_path, "w", encoding="utf-8") as out:
            json.dump(spec, out, ensure_ascii=False, indent=1)
        print(f"■ サムネの字の組み方 {attempt + 1}/3", flush=True)
        r = vendor_run("make_thumb.py", spec_path, "--preview")
        print(r.stdout, r.stderr[-500:])
        if r.returncode or not os.path.exists(os.path.join(work, "thumb_a.jpg")):
            sys.exit("【止まりました】サムネが作れませんでした")
        ng = re.findall(r"^\s+NG (.+)$", r.stdout, re.M)
        if not a.check or not ng:
            return
        if not all("面積30%未満" in line or "横幅いっぱい" in line for line in ng):
            break
    sys.exit(1)


if __name__ == "__main__":
    main()
