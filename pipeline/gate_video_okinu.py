# ⑧b 完成動画ゲート（金運おきぬ・2026-10-29 新設）：出来上がった動画を、上げる前に機械で見る（Claude に画面を見せる判定は入れていない）
#   python -X utf8 pipeline/gate_video_okinu.py <作業フォルダ> [--video short.mp4|long.mp4]
# ・種類：作業フォルダの名前が S… か script.json の format が short ならショート。それ以外は長尺
# ・形：ショートは 1080x1920・59.5秒以内（ふつうは 25〜45秒）／長尺は 1920x1080 以上の横・8〜20分（1440p の 2560x1440 も可。2026-11-22 制作ルール v2.0 で15〜18分にしたので上を20分に）
# ・声の大きさ：ショート −15 LUFS・長尺 −15 LUFS（v1.7） の ±1.5 以内（ffmpeg の ebur128）
# ・無音：ショートは2秒以上、長尺は3秒以上続く無音が無い（silencedetect −45dB）
# ・ショートの動く絵：build_report.json の「動く絵のカット」が2以上かを注意として出す（Kling を回さない間は静止画に寄りを付けるだけなので、落とさない）
# ・長尺の動き（2026-12-24）：5秒以上続けてカクつく所が2か所以上なら NG・1か所は注意（指摘ナレッジ S118）。
#   041 は制作係が「カクつき疑い」と書いたまま予約まで進み、ここが NG 0 で通していた。
#   測り方：画面の中央（縦横半分）を1コマずつ前のコマと比べ、1秒の中で「止まったコマ」が8コマ以上・止まる／動くの入れ替わりが6回以上ある秒を数える
#   （038〜040・042 は 0 か所、041 は立ち絵の 8 か所。字がぱっと出るカードは入れ替わりが少ないので数えない）
#   動きがごく小さい秒（1コマの差の上位2割が JERK_MIN 未満）は数えない：ゆっくりした寄りは、なめらかに作っても仕上げの圧縮で
#   3コマに1回しか動かなくなる（041 E12・042 C11。差は 0.3 前後）。作り手が直せるカクつき（041 の立ち絵。差は 1.9〜4.7）だけを拾う
# ・長尺の文字カード（2026-12-24）：同じ型の文字カード（photo 以外）が6カットを超えて続いたら NG（041 は big_text が8連続）。組み上がった後の script.json で数える
# ・結果は _gate_video.json。不合格があれば終了コード1。予約の道具 upload_okinu.py は、長尺でこの合格が無いと上げない
import argparse, json, os, re, subprocess, sys

CARD_RUN, JERK_SEC, JERK_MIN = 6, 5, 0.8


def card_runs(cuts):
    """同じ型の文字カードが CARD_RUN カットを超えて続く所"""
    out, cur, ids = [], None, []
    for c in cuts + [{}]:
        ty = c["card"].get("type") if isinstance(c.get("card"), dict) else None
        if ty != cur:
            if cur and cur != "photo" and len(ids) > CARD_RUN:
                out.append(f"{cur} が {len(ids)} カット連続（{ids[0]}〜{ids[-1]}）")
            cur, ids = ty, []
        ids.append(c.get("id"))
    return out


def jerky(v, w, h, sec):
    """JERK_SEC 秒以上続けてカクつく所の（始まりの秒, 続く秒）。測れなかった時は None"""
    import numpy as np  # upload_okinu_auto.py が probe だけを借りるので、ここで読む
    n = (w // 2) * (h // 2)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", v, "-vf", f"crop={w // 2}:{h // 2}", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    prev, d = None, []
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        f = np.frombuffer(b, dtype=np.uint8).astype(np.int16)
        if prev is not None:
            d.append(float(np.abs(f - prev).mean()))
        prev = f
    p.stdout.close()
    if p.wait() != 0 or len(d) < sec * 10:  # 途中で読みが切れた動画を「カクつき 0」で通さない
        return None
    fps, d, runs, start, last = max(1, round(len(d) / sec)), np.array(d), [], None, None
    for s in range(0, len(d) - fps + 1, fps):
        x = d[s:s + fps]
        ref = np.percentile(x, 80)
        low = x < 0.25 * ref
        bad = ref >= JERK_MIN and low.sum() >= fps * 8 // 30 and int((np.diff(low.astype(int)) != 0).sum()) >= 6
        t = s // fps
        if bad and last == t - 1:
            last = t
            continue
        if start is not None and last - start + 1 >= JERK_SEC:
            runs.append((start, last - start + 1))
        start = last = t if bad else None
    if start is not None and last - start + 1 >= JERK_SEC:
        runs.append((start, last - start + 1))
    return runs


def cut_ids(work, cuts, secs):
    """秒ごとに、その時に出ているカットの id（_build/<id>.mp4 の長さを順に足して決める。無ければ「?」）"""
    t, spans = 0.0, []
    for c in cuts:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            os.path.join(work, "_build", str(c.get("id")) + ".mp4")], capture_output=True, text=True).stdout.strip()
        if not r:
            return ["?"] * len(secs)
        spans.append((t, t + float(r), c.get("id")))
        t += float(r)
    return [next((i for a, b, i in spans if a <= s < b), "?") for s in secs]


def ff(args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + args, capture_output=True, text=True, encoding="utf-8", errors="replace").stderr


def probe(v):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", v], capture_output=True, text=True).stdout
    j = json.loads(r)
    return int(j["streams"][0]["width"]), int(j["streams"][0]["height"]), float(j["format"]["duration"])


def main():
    a = argparse.ArgumentParser()
    a.add_argument("work")
    a.add_argument("--video")
    a = a.parse_args()
    work = os.path.abspath(a.work)
    s = json.load(open(os.path.join(work, "script.json"), encoding="utf-8"))
    short = bool(re.match(r"S\d", os.path.basename(work))) or s.get("format") == "short"
    v = os.path.join(work, a.video or ("short.mp4" if short else "long.mp4"))
    if not os.path.exists(v):
        sys.exit(f"【止まりました】動画がありません：{v}")
    w, h, sec = probe(v)
    ng, note = [], []
    if short:
        if (w, h) != (1080, 1920):
            ng.append(f"形が縦 1080x1920 ではありません（{w}x{h}）")
        if sec > 59.5:
            ng.append(f"{sec:.1f}秒（ショートは59.5秒以内）")
        target, sil = -15.0, 2.0
    else:
        if h not in (1080, 1440) or w != h * 16 // 9:
            ng.append(f"形が横 16:9（1920x1080 か 2560x1440）ではありません（{w}x{h}）")
        if not 480 <= sec <= 1200:
            ng.append(f"{sec / 60:.1f}分（長尺は8〜20分）")
        target, sil = -15.0, 3.0
    log = ff(["-i", v, "-af", "ebur128=peak=true", "-f", "null", "-"])
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
    lufs = float(m[-1]) if m else None
    if lufs is None or abs(lufs - target) > 1.5:
        ng.append(f"声の大きさ {lufs} LUFS（{target}±1.5）")
    sl = ff(["-i", v, "-af", "silencedetect=n=-45dB:d=%s" % sil, "-f", "null", "-"])
    longs = [float(x) for x in re.findall(r"silence_duration:\s*([\d.]+)", sl)]
    if longs:
        ng.append(f"{sil:.0f}秒以上の無音が {len(longs)} か所（最長 {max(longs):.1f}秒）")
    if short:
        rp = os.path.join(work, "build_report.json")
        mv = (json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}).get("動く絵のカット")
        if mv is not None and mv < 2:
            note.append(f"動く絵のカットが {mv}（手順書 §6 は2以上。Kling を回していない間は静止画に寄りを付けるだけ）")
    more = {}
    if not short:
        cuts = s.get("cuts", [])
        more["カード連続"] = card_runs(cuts)
        ng += [f"文字カードの連続：{x}（{CARD_RUN} カットまで。実画像・立ち絵で割る）" for x in more["カード連続"]]
        runs = jerky(v, w, h, sec)
        if runs is None:
            ng.append("動きを測れませんでした（ffmpeg で動画を読めない）")
        else:
            ids = cut_ids(work, cuts, [a + n / 2 for a, n in runs]) if runs else []
            more["カクつき"] = [f"{i}（{a}〜{a + n}秒）" for (a, n), i in zip(runs, ids)]
            msg = f"動きのカクつきが {len(runs)} か所（{JERK_SEC}秒以上続く所）：{'・'.join(more['カクつき'])}"
            if len(runs) >= 2:
                ng.append(msg + "。止め絵を小数ピクセルの寄りにして組み直す（still_move_v1.py）")
            elif runs:
                note.append(msg)
    res = {"種類": "short" if short else "long", "動画": os.path.basename(v), "形": f"{w}x{h}", "秒": round(sec, 1), "LUFS": lufs,
           **more, "NG": ng, "注意": note, "合格": not ng}
    json.dump(res, open(os.path.join(work, "_gate_video.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"完成動画ゲート：{res['種類']}・{w}x{h}・{sec:.1f}秒・{lufs} LUFS／NG {len(ng)}件・注意 {len(note)}件")
    for x in ng:
        print("  NG", x)
    for x in note:
        print("  注意", x)
    sys.exit(0 if not ng else 1)


if __name__ == "__main__":
    main()
