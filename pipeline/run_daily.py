# 司令塔（設計書 §2・§4）：1チャンネル分の毎日の制作を、①ネタ〜⑫記録まで順に動かす
#   python -X utf8 pipeline\run_daily.py <ch> [--count auto|1|2] [--no-upload] [--resume]
# ・段ごとに history\<ch>\status.json を書く。失敗した回は、次の実行（08:07 のやり直し）でその段から続ける
# ・止める決まり：PAUSED=true／固定データのハッシュが合わない／MONTHLY_CAP_YEN が無い（クラウドの時）か今月の累計が届いた
#   止めた日も在庫で公開はつながる。止めた理由は history\<ch>\last_run.json に書き、通知の段（notify.py）が Issue にする
# ・何本作るか：在庫（非公開で上げて、まだ公開していない本数）が目標より少なければ2本、そうでなければ1本（設計書 §2 の表）
#   審査の前と後は、設定値 STOCK_PHASE（pre／post。無ければ pre）で切り替える
# ・台本ゲートで落ちたら書き直しは2回まで。絵ゲートで使い回しが15%を超えた（終了コード2）・完成品ゲートで落ちた回は、その回を止める
# ・お金：各段が表示した見積もりの円を拾い、補正係数（COST_FACTOR。無ければ1.5）を掛けて history\<ch>\cost.json に月ごとに足す
# ・Gemini の1日の回数の上限（各段の終了コード 75）で止まった時は、失敗に数えず「待ち」にする。上限が戻った後の 17:37 の枠（retry）で続きから作る
# ・時間の枠：GitHub Actions は1回5時間まで。RUN_BUDGET_MIN（無ければ260分）を超えそうな段は区切って「途中」にし、次の実行で続きから作る。
#   Lovart の無料モードは1枚十数分かかり、絵だけで数時間になるため（2026-10-24）。「途中」は失敗に数えず、Issue にもしない
# ・3回続けて失敗した回は飛ばす。ただし最後の失敗の後に道具（pipeline の .py）が変わっていれば、直したとみなして0から数え直す（2026-10-27）
# ・詰まった時の決まり（2026-10-29 本人「エラーが起きた場合の対処もあらかじめ決めておく」「詰まりを取ろう」）：
#   1. 絵・動く絵が時間の枠で終わらない →「途中」にして次の実行で続ける（前と同じ）
#   2. 同じ段が2回続けて「途中」になり、在庫が目標より少ない → 残りを Lovart の速いモードで作る（lovart_boost.py。その日の上限の分だけ・
#      絵は半額の 23:00〜04:00 だけ・速いモードは1回45分まで・終わったら必ず無料モードに戻す）。上限で足りない分は無料で続ける。
#      クレジットの失効前（〜2026-11-16）は、在庫が目標より少なければ「途中」を待たず、昼も最初から使う（2026-10-31 本人）
#   3. 動く絵は、無料の実行3回でも終わらなければ残りを静止画のまま進める（make_motion_psy.py。前と同じ）
#   4. 作り始めて72時間たっても上がらない回は飛ばして次のネタへ（Issue。作業フォルダは残すので、あとで続きから作れる）
#      Lovart がクレジット不足で PC の Codex の絵を待っている回だけは168時間まで待つ（2026-11-13。飛ばして次のネタを作っても同じ絵の段で
#      止まり、台本と声を作っては捨てることになった：psy・spi は 11/07 の週に0本）。5回続けて届かなければ通知の段が Issue にする
#   5. 在庫が2本以下になったら、02:07 の実行の通知で Issue にする（notify.py）
#   6. 完成動画ゲートで落ちたのが画面（絵の中の読める文字・崩れた絵）だけなら、そのカットの絵を作り直して組み立て直す（2回まで。bad_frame_cuts）。
#      心理学ch 004 が、組み立てまで済んだ18分の回を、看板の英語1枚で止めた（2026-10-29）。前の絵は images/_video_gate_old/ に残す
#   7. 完成動画ゲートで落ちたのが「8分未満」だけで、足りないのが5%以内なら、カットの間（gap。0.6秒まで）を広げて1回だけ組み直す
#      （千年こよみ 003 が7.7分で止まった。2026-10-29。声の速さは変えない。組み立ての道具が --gap を受ける時だけ）
#   8. サムネの点検で落ちたのが「字の面積30%未満」なら、字の組み方だけを変えて作り直す（fix_thumb.py。2回まで）。
#      おきぬ 102・日本紀 L101 が、完成動画まで通った後にここで止まり、手で直すまで次へ進まなかった（2026-10-31）
#   9. 台本ゲートの不合格で止まるのが2回続いた回は、作業フォルダを残して次のネタへ進む（gate_fails）。tries は道具が変わると0に戻るので、
#      道具の更新が続く日は同じネタの書き直しが終わらなかった（2026-10-31。1回の実行で最大5往復）
#   10. 書き直しても最初の30秒が7点に届かなければ、機械の点検を通った版のうち最高点の版を使う。6点以上なら止めずに進み、5点以下だけ止める（keep_best・use_best）。
#      「続きを見たくなるか」の不合格58回のうち45回が6点で、1点差で回が止まっていた（2026-11-01 本人が検品の基準を変えると決めた）
#   11. サムネの字は作る前に意味の点検（check_thumb_text.py）を通す。NG なら fix_thumb.py --reason で直す（2回まで）。直らなくても止めない
#      （2026-11-04 本人「サムネのテキストが日本語的に意味わからなかったり、文脈が繋がってないことが多いから変える」）
#   12. 動く絵を Lovart がクレジット不足で断っていて、静止画のままでは完成動画ゲートの「動く絵」で落ちる回は、落とさずに「途中」で待つ
#      （motion_wait。2026-11-14：nihongi のショートが台本・声・絵まで作っては完成動画ゲートで3回落ち、S119〜S121 を続けて捨てていた）
# ・--no-upload：手元で試す時。アップの段の手前で止める（status は upload の前で止まったまま残る）
# ・種類ごとに作るチャンネル（2026-10-29 アナザー日本紀から。profile.json の "kinds"：{"short": {...}, "long": {...}}）：
#   ショート中心のチャンネルは、1日に何本ものショートと、2日に1本の横動画を作る。そこで run_daily に「種類ごとの繰り返し」を足した
#   （別の入口を作らなかった理由：台本→声→絵→動く絵→ゲート→組み立て→アップ→記録の段・途中から続ける仕組み・時間の枠・お金・詰まりの決まりを
#   そのまま使いたいため。入口を分けると全部を写すことになり、直した時に片方だけ古くなる）。
#   ・種類ごとに kinds.<種類>.tools（段の道具。書いた段が profile.json の tools より先）・stock_goal（[目標, この本数以下なら make_max 本]）・make_max
#   ・作り途中の回は種類ごとに history/<ch>/status_<種類>.json（ショートが詰まっても横動画の続きは止まらず、横動画が詰まってもショートは作れる）
#   ・在庫は種類ごとに数える（ustore.kind_of）。pick には --kind <種類> を渡す。kinds の無いチャンネル（job・psy・spi）は今までと同じ動き
import argparse, datetime, hashlib, json, os, re, subprocess, sys, time, wave
from channel_policy import RETIRED_CHANNELS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = [sys.executable, "-X", "utf8"]
JST = datetime.timezone(datetime.timedelta(hours=9))
T0 = time.time()
BUDGET = float(os.environ.get("RUN_BUDGET_MIN") or 260) * 60
STOCK_GOAL = {"pre": (9, 8), "post": (2, 1)}  # (在庫の目標, この本数以下なら2本作る)
HOOK_MIN = 6  # 書き直しても7点に届かない時に、止めずに進める最初の30秒の点
BEST = ("script.json", "facts.json", "gate_script.json")


def now():
    return datetime.datetime.now(JST)


def hpath(ch, name):
    os.makedirs(os.path.join(ROOT, "history", ch), exist_ok=True)
    return os.path.join(ROOT, "history", ch, name)


def jload(p, default):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def jsave(p, d):
    tmp = p + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def heartbeat(ch):
    p = os.path.join(ROOT, "history", "heartbeat.json")
    hb = jload(p, {})
    hb[f"daily_{ch}"] = now().isoformat(timespec="seconds")
    jsave(p, hb)


def verify_checksums():
    """ハッシュは Windows の手元（改行 CRLF）で取った物。クラウド（Linux）は git が改行を LF にして取り出すので、
    改行だけの違いは同じ中身とみなす。.gitignore で git に入れていないファイル（スピの元資料など）はクラウドに無いので数えない（2026-10-25）"""
    sha = lambda b: hashlib.sha256(b).hexdigest()
    bad = []
    for rel, h in jload(os.path.join(ROOT, "data", "checksums.json"), {}).items():
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            if subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT).returncode != 0:
                bad.append(f"{rel}（無い）")
            continue
        b = open(p, "rb").read()
        lf = b.replace(b"\r\n", b"\n")
        if h not in (sha(b), sha(lf), sha(lf.replace(b"\n", b"\r\n"))):
            bad.append(f"{rel}（中身が違う）")
    return bad


def code_ver():
    """道具（pipeline の .py）の中身の版。失敗の後に直して push されたかを見分ける（改行の違いは同じとみなす）"""
    h = hashlib.sha256()
    d = os.path.join(ROOT, "pipeline")
    for name in sorted(os.listdir(d)):
        if name.endswith(".py"):
            h.update(name.encode() + open(os.path.join(d, name), "rb").read().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def profile(ch):
    return jload(os.path.join(ROOT, "channels", ch, "profile.json"), {})


def neta_rows(ch):
    """ネタ帳.json の行。job・psy は行の配列、spi・nihongi・okinu は {"rows": [...]} の形（配列のつもりで読むと、nihongi が毎回 AttributeError で止まった。2026-10-31）"""
    book = jload(os.path.join(ROOT, "channels", ch, "ネタ帳.json"), [])
    return book.get("rows", []) if isinstance(book, dict) else book


def kinds(ch):
    """種類ごとに作るチャンネルの設定（profile.json の kinds）。無ければ None（今までの動き）"""
    return profile(ch).get("kinds") or None


def status_path(ch, kind=None):
    return hpath(ch, f"status_{kind}.json" if kind else "status.json")


def tool(ch, stage, default, kind=None):
    """段の道具。profile.json の tools に書いた段はその道具（null はその段を飛ばす＝None）。書いていない段は仕事チャンネルと同じ道具
    （2026-10-27 心理学chを毎日の制作に入れた時に足した）。kind を渡すと、kinds.<kind>.tools に書いた段が先"""
    pf = profile(ch)
    kt = ((pf.get("kinds") or {}).get(kind) or {}).get("tools") or {} if kind else {}
    if stage in kt:
        return kt[stage]
    t = pf.get("tools") or {}
    return t[stage] if stage in t else default


def month_cost(ch):
    return jload(hpath(ch, "cost.json"), {}).get(now().strftime("%Y-%m"), 0.0)


def add_cost(ch, work, stage, yen):
    if not yen:
        return
    f = float(os.environ.get("COST_FACTOR") or 1.5)
    p = hpath(ch, "cost.json")
    c = jload(p, {})
    m = now().strftime("%Y-%m")
    c[m] = round(c.get(m, 0.0) + yen * f, 1)
    c.setdefault("_明細", []).append({"日時": now().isoformat(timespec="seconds"), "回": os.path.basename(work), "段": stage,
                                     "見積もり円": round(yen, 1), "補正係数": f})
    jsave(p, c)


def yen_in(text):
    """各段が表示した見積もりの円だけを拾う（台本の中の金額は拾わない）"""
    n = 0.0
    for line in text.splitlines():
        m = re.search(r"(?:Gemini[^\n]*?約|見積もり約|'見積もり_円': )([\d.]+)", line)
        if m:
            n += float(m.group(1))
    return n


def stock(ch, kind=None):
    """在庫＝上げて、まだ公開していない本数。kind を渡すと、その種類（short／long）だけ数える
    公開の予約の時刻（publish_at）を過ぎた回も公開済みとして数えない。読むだけの記録（ustore.py の uploaded_files_ro）は
    見張りが published を書き戻さないので、10/28 に公開した日本紀・おきぬの横動画が在庫に残り、おきぬの横動画を作っていなかった（2026-10-29）"""
    import ustore
    up = ustore.load(ch)
    t = now()

    def gone(x):
        try:
            return datetime.datetime.fromisoformat(x["publish_at"].replace("Z", "+00:00")) <= t
        except (KeyError, AttributeError, TypeError, ValueError):
            return False
    return sum(1 for x in up if not x.get("published") and not x.get("missing") and not x.get("retired") and not gone(x)
               and (not kind or ustore.kind_of(x) == kind))  # published・missing は見張り（watch.py）が書く


def stock_goal(ch, kind=None):
    """(在庫の目標, この本数以下なら多く作る)。profile.json の stock_goal が先、無ければ stock_phase か設定値 STOCK_PHASE（pre／post）。
    kind を渡すと kinds.<kind>.stock_goal が先"""
    prof = profile(ch)
    kg = ((prof.get("kinds") or {}).get(kind) or {}).get("stock_goal") if kind else None
    if kg:
        return tuple(kg)
    phase = prof.get("stock_phase") or os.environ.get("STOCK_PHASE") or "pre"
    return tuple(prof.get("stock_goal") or STOCK_GOAL.get(phase, STOCK_GOAL["pre"]))


class Stop(Exception):
    pass


class Wait(Stop):
    """Gemini の1日の回数の上限（終了コード 75）。失敗ではないので、3回で飛ばす数に入れない。17:37 の枠で続きから作る"""


class Busy(Wait):
    """時間の枠の中で終わらなかった（絵の順番待ちなど）。失敗ではない。次の実行で続きから作る"""


def left():
    return T0 + BUDGET - time.time()


def run(work, stage, args, ch, ok=(0,), timeout=4 * 3600, env=None):
    log = os.path.join(work, "_run.log")
    t0 = time.time()
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n### {now().isoformat(timespec='seconds')} {stage}: {' '.join(args)}\n")
    try:
        r = subprocess.run(PY + [os.path.join(ROOT, "pipeline", args[0])] + args[1:], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=max(60, min(timeout, left())),
                           env={**os.environ, **(env or {})})
    except subprocess.TimeoutExpired:
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"\n（時間の枠で区切った・{(time.time() - t0) / 60:.1f}分）\n")
        raise Busy(f"{stage} が時間の枠の中で終わりませんでした。次の実行で続きから作ります")
    out = r.stdout + "\n" + r.stderr
    with open(log, "a", encoding="utf-8") as f:
        f.write(out + f"\n（終了コード {r.returncode}・{(time.time() - t0) / 60:.1f}分）\n")
    if stage != "write":
        add_cost(ch, work, stage, yen_in(r.stdout))
    tail = "\n".join(x for x in out.strip().splitlines()[-20:])  # クラウドのログで落ちた理由まで読めるように（2026-10-25 に4行から増やした）
    print(f"[{stage}] 終了コード {r.returncode}・{(time.time() - t0) / 60:.1f}分\n{tail}", flush=True)
    if "OAuth token revoked" in out or "Failed to authenticate" in out or "disabled Claude subscription access" in out:
        # 台本の失敗ではない。前は「台本ゲートで3回不合格」と出て失敗の数に入り、その回を飛ばすおそれがあった（2026-10-30 全チャンネルで起きた）
        raise Wait(f"{stage} で Claude のログインが切れています（GitHub の Secrets の CLAUDE_CODE_OAUTH_TOKEN を入れ直すと、次の実行で続きから作ります）")
    # 「You've hit your org's monthly spend limit」も拾う（2026-11-07 psy/spi/nihongi で取りこぼし、台本ゲートの不合格に数えていた）
    m = re.search(r"You've hit your [^\n]*?limit[^\n]*|usage limit reached[^\n]*", out)
    if m:
        # Claude の利用枠の上限も台本の失敗ではない。前は「台本ゲートで5回不合格」と数えられ、その回を捨てて次の回も同じく空振りした（nihongi 2026-11-02）
        raise Wait(f"{stage} で Claude の利用枠の上限に届きました（{m.group(0).strip()[:80]}）。枠が戻った後の実行で続きから作ります")
    if r.returncode == 75:
        raise Wait(f"{stage} で Gemini の1日の回数の上限に届きました。上限が戻る 17:37 の実行で続きから作ります")
    if r.returncode == 76:  # 材料待ち（日本紀の横動画の元にするショートがまだ無い時）・ネタ切れ（pick_neta*.py。2026-11-17）。失敗ではない
        raise Wait(f"{stage}：{out.strip().splitlines()[-1]}")
    if r.returncode not in ok:
        raise Stop(f"{stage} で止まりました（終了コード {r.returncode}）：{tail[-300:]}")
    return r


def record_weekly_decisions(ch, work_name, applied):
    """採用した台本の週次決定IDを、既存の改善ログの同じ回に足す"""
    if not isinstance(applied, dict):
        return
    id_pattern = rf"W[0-9]{{8}}-{re.escape(ch)}-[0-9]+"
    markers = [f"週次の決定：{i} {status}" for i, status in applied.items()
               if re.fullmatch(id_pattern, i) and status in ("入れた", "入れない")]
    if not markers:
        return
    path = hpath(ch, "改善ログ.md")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    else:
        lines = ["# 改善ログ", ""]
    for i in range(len(lines) - 1, -1, -1):
        fields = lines[i].split("｜")
        if len(fields) >= 3 and fields[0].startswith("- ") and fields[1] == work_name:
            fields = [part for part in fields if not part.startswith("週次の決定：")]
            lines[i] = "｜".join(fields + markers)
            break
    else:
        lines.append("｜".join([f"- {now():%Y-%m-%d}", work_name, *markers]))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)


def record(ch, work):
    s = jload(os.path.join(work, "script.json"), {})
    n = jload(os.path.join(work, "neta.json"), {})
    f = jload(os.path.join(work, "facts.json"), {})
    up = jload(os.path.join(work, "uploaded.json"), {})
    chp = os.path.join(work, "chapters.txt")
    keep = ("hook_type", "sub_copy", "line_copy", "name_copy", "title", "titles", "thumb_text", "thumb_kind", "competitor_note", "learn_note")
    rec = {"work": os.path.basename(work), "type": n.get("type") or s.get("type"), "frame": n.get("frame") or s.get("frame"),
           "neta_id": n.get("id"), "jobs": n.get("jobs") or (f.get("順位") if isinstance(f.get("順位"), dict) else {}).get("年収", []),  # 型D の順位は説の並び（list）
           "made": now().date().isoformat(), **{k: s.get(k) for k in keep}, "chapters": open(chp, encoding="utf-8").read().splitlines() if os.path.exists(chp) else [],
           "video_id": up.get("video_id"), "回した理由": n.get("回した理由")}
    rec.update({k: n.get(k) for k in ("kind", "no", "企画", "distort", "era", "fact_main", "from_short") if n.get(k) is not None})  # アナザー日本紀：種類・番号・企画・ずらし方・時代・「へえ」の主役の史実
    if isinstance(f.get("studies"), list):  # 心理学ch：使った研究（次の回の書き手が同じ研究を中心にしないように）
        rec["studies"] = [x.get("cite") for x in f["studies"]]
    g = jload(os.path.join(work, "gate_script.json"), {}).get("続きを見たくなるか") or {}
    if isinstance(g.get("最初の30秒"), dict):  # 台本ゲートの点（いちばん早い数字。learn_job.py が毎日の学びに使う。作業フォルダは git に入らないのでここに残す）
        ch_pts = sorted(g.get("章") or [], key=lambda c: c.get("点", 10))
        rec["台本ゲートの点"] = {"最初の30秒": g["最初の30秒"].get("点"), "章": [c.get("点") for c in g.get("章") or []],
                            "山場": (g.get("山場") or {}).get("点"),
                            "低い所の直すなら": [str(x.get("直すなら", ""))[:120] for x in [g["最初の30秒"]] + ch_pts[:2] if x.get("点", 10) < 8]}
    c = jload(os.path.join(work, "gate_script.json"), {}).get("押したくなるか") or {}
    if isinstance(c.get("タイトル"), dict):  # 仕事ch（2026-10-29）：タイトル1案目とサムネの字の点（記録だけ）。学びで72時間後の数字と並べ、当たるかを見る
        rec["押したくなるかの点"] = {"タイトル": c["タイトル"].get("点"), "サムネ": (c.get("サムネ") or {}).get("点")}
    if s.get("short"):  # 心理学ch：ショートを上げられたか（週報が数える）
        rec["short_video_id"] = jload(os.path.join(work, "short", "uploaded.json"), {}).get("video_id") or "上げられなかった"
    sr = jload(os.path.join(work, "shorts_result.json"), {})
    if sr:  # 千年こよみ：本編から作ったショート（shorts_spi.py。名前ごとに video_id か、上げなかった理由）
        rec["shorts"] = {k: v.get("video_id") or v.get("結果") for k, v in sr.items()}
    p = hpath(ch, "produced.json")
    h = jload(p, [])
    if not any(x["work"] == rec["work"] for x in h):
        jsave(p, h + [rec])
    if rec["video_id"] and ch in ("nihongi", "okinu") and s.get("format") == "long":
        record_weekly_decisions(ch, rec["work"], s.get("週次の決定"))
    # 台本ゲートの「似すぎ」が次の回から比べられるように、セリフだけを git に入る所へ残す（videos\ は git に入れない）
    os.makedirs(os.path.join(ROOT, "history", ch, "scripts"), exist_ok=True)
    hs = {"cuts": [{"id": c.get("id"), "narration": c.get("narration", "")} for c in s.get("cuts", [])]}
    if s.get("banner"):  # アナザー日本紀：題・帯・hook も残す（次の回が同じ言葉を使わないため）
        hs.update({"kind": s.get("format"), "title": s.get("title"), "banner": s.get("banner"), "hook": (s.get("cuts") or [{}])[0].get("hook")})
    jsave(os.path.join(ROOT, "history", ch, "scripts", rec["work"] + ".json"), hs)


def heal_uploaded(ch):
    """記録の commit が落ちた回は、上げたのに history に載らない。在庫を少なく数え、続きの回は二重アップ防止で止まる（2026-11-01）
    作業フォルダの uploaded.json（actions/cache で引き継ぐ）から戻す。古い回は手で消した動画かもしれないので、14日以内だけ"""
    import glob
    import ustore
    up = ustore.load(ch)
    have = {e.get("work") for e in up}
    since = (now() - datetime.timedelta(days=14)).isoformat()
    add = []
    for f in sorted(glob.glob(os.path.join(ROOT, "channels", ch, "videos", "*", "uploaded.json"))):
        r = jload(f, {})
        if r.get("video_id") and r.get("work") and r["work"] not in have and r.get("uploaded_at", "") >= since:
            add.append((os.path.dirname(f), r))
    if add:
        ustore.save(ch, up + [r for _, r in add])
        for work, r in add:
            record(ch, work)
            print(f"記録を戻しました：{r['work']}（{r['video_id']}）", flush=True)


def already_up(ch, st):
    """作り途中の回が、もう YouTube に上がっているなら video_id を返す。記録の commit が落ちると status だけ「上げる前」で残り、
    台本から作り直しては二重アップ防止で止まり続けた（2026-10-31 日本紀 S102_n015。作り直しで題が変わった回は別の動画として上がった）"""
    import ustore
    if not st.get("work") or st.get("redo") or "upload" in st.get("done", []):  # redo＝人が作り直しを頼んだ回
        return None
    name = os.path.basename(st["work"])
    return next((e["video_id"] for e in ustore.load(ch) if e.get("work") == name and e.get("video_id")
                 and not e.get("retired") and not e.get("missing")), None)


def clean_work(ch, work):
    """クラウドで上げ終えた回の大きいファイルを、次の実行に引き継がない（動画は YouTube にある）"""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    import shutil
    shutil.rmtree(wip_dir(ch, work), ignore_errors=True)  # 作り途中の控えも要らない（台本は record が history/<ch>/scripts に残す）
    if not os.path.isdir(work):
        return
    for d in ("images", "voice", "_build", "short", "teaser") + tuple(x for x in os.listdir(work) if re.fullmatch(r"short_\d+", x)):
        shutil.rmtree(os.path.join(work, d), ignore_errors=True)  # short_2 …＝心理学chの2本目からのショート（2026-10-29）
    for x in os.listdir(work):  # 作業フォルダの直下の動画（long.mp4・アナザー日本紀の short.mp4 と _1440p の写し）
        if x.endswith(".mp4") and os.path.isfile(os.path.join(work, x)):
            os.remove(os.path.join(work, x))


def opening_point(g):
    """gate_script.json の最初の30秒の点。機械の点検（形・似すぎ・直近の回との回し方）が落ちている版は -1（最高点の版の候補にしない）"""
    pt = (g.get("続きを見たくなるか") or {}).get("最初の30秒")
    if not isinstance(pt, dict) or any(k != "続きを見たくなるか" and isinstance(v, dict) and v.get("合格") is False for k, v in g.items()):
        return -1
    if pt.get("1文目で得る物が分かる") is False:  # 2026-11-05：1文目で得る物が分からない版は、点が高くても不合格の線（6）より上にしない
        return min(pt.get("点", -1), 6)
    return pt.get("点", -1)


def keep_best(work, best):
    """今の版の点が今までの最高より高ければ、_best/ に控える（書き直しで点が下がることがあるため）。最高点を返す"""
    import shutil
    pt = opening_point(jload(os.path.join(work, "gate_script.json"), {}))
    if pt <= best:
        return best
    d = os.path.join(work, "_best")
    os.makedirs(d, exist_ok=True)
    for x in BEST:
        if os.path.exists(os.path.join(work, x)):
            shutil.copyfile(os.path.join(work, x), os.path.join(d, x))
    return pt


def use_best(work, best):
    """控えた最高点の版を作業フォルダへ戻す。record() がこの版の点を記録する"""
    import shutil
    for x in BEST:
        if os.path.exists(os.path.join(work, "_best", x)):
            shutil.copyfile(os.path.join(work, "_best", x), os.path.join(work, x))
    print(f"台本ゲート：最初の30秒が7点に届かなかったので、{best}点の版で進めます（詰まった時の決まり10）", flush=True)


def apply_fixes(ch, work, st):
    """台本ゲートを通った後に人が見つけた直し（channels\\<ch>\\fixes\\<作業フォルダ名>.json）を、アップの前に script.json へ入れる（2026-10-28）
    titles（3案）・thumb・short_title を置き換え、drop_lines_with の言葉がある行を概要欄（本編・ショート）から除く"""
    fp = os.path.join(ROOT, "channels", ch, "fixes", os.path.basename(work) + ".json")
    sp = os.path.join(work, "script.json")
    if not os.path.exists(fp) or not os.path.exists(sp) or "upload" in st.get("done", []) or st.get("fixed"):
        return
    fx, s = jload(fp, {}), jload(sp, {})
    if fx.get("titles"):
        s["titles"], s["title"] = fx["titles"], fx["titles"][0]
    if fx.get("thumb"):
        s["thumb"] = fx["thumb"]
    if fx.get("short_title") and s.get("short"):
        s["short"]["title"] = fx["short_title"]
    drop = lambda t: "\n".join(x for x in t.split("\n") if not any(w in x for w in fx.get("drop_lines_with", [])))
    s["desc"] = drop(s.get("desc", ""))
    if s.get("short"):
        s["short"]["desc"] = drop(s["short"].get("desc", ""))
    jsave(sp, s)
    st["done"] = [d for d in st.get("done", []) if d not in ("thumb", "short")]  # 字が変わったのでサムネとショートは作り直す
    st["fixed"] = True
    print(f"直し（{os.path.relpath(fp, ROOT)}）を script.json に入れました", flush=True)


def redo(ch, work, st):
    """作り途中の回を台本からやり直す（status.json に "redo": "<ネタの id>" を手で入れた時。2026-10-29 手順書 v4.0 の型に替えた psy 005 のため）
    neta.json と _run.log だけ残し、題はネタ帳.json の今の行に合わせる。台本・声・絵などは消す（声の段は同じカット番号の音声があると使い回すため）"""
    import shutil
    np_ = os.path.join(work, "neta.json")
    neta = jload(np_, {}) or jload(os.path.join(wip_dir(ch, work), "neta.json"), {})  # 作業フォルダが消えていても、控えのネタ（kind・no も入る）で作り直す
    nid = neta.get("id") or st["redo"]
    row = next((r for r in neta_rows(ch) if r.get("id") == nid), None)
    if row:
        neta = {**neta, **row} if neta else {**row, "type": row.get("area"), "frame": row.get("area"), "made": now().date().isoformat()}
    if not neta:
        raise Stop(f"やり直しの回のネタが分かりません（neta.json もネタ帳の行 {nid} も無い）")
    os.makedirs(work, exist_ok=True)
    for x in os.listdir(work):
        if x not in ("neta.json", "_run.log"):
            p = os.path.join(work, x)
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    jsave(np_, neta)
    print(f"■ {os.path.basename(work)} を台本からやり直します（題：{neta.get('title')}）", flush=True)
    return {"work": work, "done": ["pick"], "started": now().isoformat(timespec="seconds"), "tries": 0,
            "redone": {"日時": now().isoformat(timespec="seconds"), "前の済み": st.get("done", [])}}


WIP = ("neta.json", "script.json", "facts.json", "images/_lovart.json", "images/_motion.json")


def wip_dir(ch, work):
    return hpath(ch, os.path.join("wip", os.path.basename(work)))


def wip_save(ch, work):
    """作り途中の回の小さい控え（台本・ネタ・研究・Lovart に頼んだ会話の番号）を history に写す（記録の commit で残る）。
    作業フォルダ（キャッシュ）が消えても、台本はそのまま、絵と動く絵は Lovart から受け取り直せる（2026-10-30 psy 005 で絵162枚が消えた）"""
    import shutil
    if not os.path.isdir(work):
        return
    for x in WIP:
        src = os.path.join(work, x)
        if os.path.exists(src):
            dst = os.path.join(wip_dir(ch, work), x)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)


def wip_restore(ch, work, st):
    """作業フォルダが消えた回を、history の控えから戻す。台本があれば台本ゲートの次（声）から続け、絵と動く絵は Lovart から受け取り直す。
    控えが無ければ None（同じネタで台本から作り直す）"""
    import shutil
    d = wip_dir(ch, work)
    length_pending = st.get("short_rewrite") and "gate_script" not in st.get("done", [])
    if not os.path.exists(os.path.join(d, "script.json")) or ("gate_script" not in st.get("done", []) and not length_pending):
        return None
    for x in WIP:
        if os.path.exists(os.path.join(d, x)):
            os.makedirs(os.path.dirname(os.path.join(work, x)), exist_ok=True)
            shutil.copyfile(os.path.join(d, x), os.path.join(work, x))
    if length_pending:
        return st.copy()
    print(f"作業フォルダ {os.path.basename(work)} が消えていたので、history の控えから台本を戻しました。声から作り直し、絵と動く絵は Lovart から受け取り直します", flush=True)
    return {**st, "done": ["pick", "write", "gate_script"], "tries": 0,
            "restored": {"日時": now().isoformat(timespec="seconds"), "前の済み": st.get("done", [])}}


NO_CREDIT = "enough Lovart credits"  # Lovart の断りの文（make_images_lovart.no_credit と同じ文）。動く絵の記録 images/_motion.json の理由に入る


def codex_wait(ch, work):
    """Lovart がクレジット不足で、PC の Codex の絵を待っている回か（images/_lovart.json の理由で見る。作業フォルダが無ければ history の控え）。
    動く絵を断られて待っている回（images/_motion.json。make_one の motion_wait）も同じく長く待つ（2026-11-14）"""
    for d in (work, wip_dir(ch, work)):
        lg = jload(os.path.join(d, "images", "_lovart.json"), {})
        if any(isinstance(v, dict) and "クレジットが足りない" in (v.get("理由") or "") for v in lg.values()):
            return True
        mg = jload(os.path.join(d, "images", "_motion.json"), {})
        if any(isinstance(v, dict) and NO_CREDIT in (v.get("理由") or "") for v in mg.values()):
            return True
    return False


PARK_DAYS = 21  # 後回しにした回は、公開の予定日がこの日数以内に来たら戻す


def unpark(ch, kind=None):
    """後回しにした回（history/<ch>/parked.json に status.json の中身を手で移した回）のうち、公開の予定日（pub_plan.json）が
    PARK_DAYS 日以内に来た回を1つ戻す。遠い日の回が台本ゲートで止まって、その間の近い空き枠の回が作られない時に使う
    （spi 005 事始め 12/04 が止まり、11/02〜11/11 の枠が空いていた。2026-10-30 本人「その間の横動画は？」）
    pub_plan.json が無いチャンネル（psy）は、予定日を見ずに parked.json の先頭から1つ戻す（2026-11-13。絵ができている
    作り途中の回を、新しいネタより先に作るため）"""
    pp = hpath(ch, f"parked_{kind}.json" if kind else "parked.json")
    parked = jload(pp, [])
    plan = jload(hpath(ch, "pub_plan.json"), None)
    lim = (now() + datetime.timedelta(days=PARK_DAYS)).date().isoformat()
    for i, st in enumerate(parked):
        pub = ((plan or {}).get(os.path.basename(st.get("work", ""))) or {}).get("pub_date") or ""
        if plan is None or (pub and pub <= lim):
            parked.pop(i)
            jsave(pp, parked)
            print(f"後回しにしていた {os.path.basename(st['work'])}（公開 {pub or '予定日なし'}）の続きを作ります", flush=True)
            return {**st, "started": now().isoformat(timespec="seconds")}  # 72時間で飛ばす決まりは、戻した時から数える
    return {}


def bad_frame_cuts(work):
    """完成動画ゲート（_gate_video.json）で落ちたのが画面だけの時、落ちた画面の秒からカットを引き、{絵のカットの id: 作り直しの英語の指示} を返す。
    秒は組み立てが残した _build/<id>_v.wav（ショートは _build_short/<id>_v.wav）の長さを足して決める。
    長さ・声の大きさ・無音・動く絵の不合格が混じる時、カットが引けない時、図やカードのカットの時は {}（絵の作り直しでは直らない）"""
    g = jload(os.path.join(work, "_gate_video.json"), {})
    bad = g.get("不合格") or []
    if not bad or not all(b.startswith("画面") for b in bad):
        return {}
    s = jload(os.path.join(work, "script.json"), {})
    cuts = s.get("cuts", [])
    is_short = s.get("format") == "short" and os.path.isdir(os.path.join(work, "_build_short"))
    bdir, altdir = ("_build_short", "_build") if is_short else ("_build", "_build_short")
    by_id, spans, t = {c.get("id"): c for c in cuts}, [], 0.0
    for c in cuts:
        p = os.path.join(work, bdir, c["id"] + "_v.wav")
        if not os.path.exists(p):
            p = os.path.join(work, altdir, c["id"] + "_v.wav")
        if not os.path.exists(p):
            if not c.get("narration"):
                continue
            return {}
        with wave.open(p) as w:
            d = w.getnframes() / w.getframerate()
        spans.append((t, t + d, c))
        t += d
    out = {}
    for x in g.get("画面", []):
        if x.get("合格"):
            continue
        c = next((c for a, b, c in spans if a <= x.get("秒", -1) < b), None)
        while c and c.get("same_as") and c["same_as"] in by_id and c["same_as"] != c["id"]:
            c = by_id[c["same_as"]]
        if not c or c.get("card") or c.get("chart") or not os.path.exists(os.path.join(work, "images", c["id"] + ".png")):
            return {}
        q = x.get("問題", "") + (x.get("見直し") or {}).get("問題", "")
        out[c["id"]] = ("Absolutely no readable text anywhere: no signs, shop names, letters, numbers or logos (leave signboards blank)."
                        if re.search(r"文字|ロゴ|看板|英語|ブランド|店名", q) else
                        "Redraw the scene cleanly: natural hands, faces, bodies and objects, nothing deformed, no readable text.")
    return out


def swap_bad_frames(work, fixes):
    """完成動画ゲートで落ちた絵（fixes の id）のファイルを、すぐ前（無ければすぐ後）の合格の絵で上書きする。{落ちた id: 借りた id}。
    元の絵は images/_video_gate_old/ に残す。same_as でたどるカット・ショートの from も同じファイルを読むので、まとめて直る"""
    import shutil
    img, old = os.path.join(work, "images"), os.path.join(work, "images", "_video_gate_old")
    cuts = [c for c in jload(os.path.join(work, "script.json"), {}).get("cuts", [])
            if c.get("narration") and not c.get("card") and not c.get("chart") and not c.get("same_as")]
    ids = [c["id"] for c in cuts]
    ok = lambda i: i not in fixes and os.path.exists(os.path.join(img, i + ".png"))
    out = {}
    for bad in fixes:
        if bad not in ids:
            continue
        need_mp4 = os.path.exists(os.path.join(img, bad + ".mp4"))
        ok_for = lambda i: ok(i) and (not need_mp4 or os.path.exists(os.path.join(img, i + ".mp4")))
        k = ids.index(bad)
        near = next((ids[j] for j in list(range(k - 1, -1, -1)) + list(range(k + 1, len(ids))) if ok_for(ids[j])), None)
        if not near:
            continue
        os.makedirs(old, exist_ok=True)
        for ext in (".png", ".mp4"):
            p = os.path.join(img, bad + ext)
            if os.path.exists(p):
                os.replace(p, os.path.join(old, bad + ext))
            if os.path.exists(os.path.join(img, near + ext)):
                shutil.copyfile(os.path.join(img, near + ext), p)
        out[bad] = near
    return out


class RewriteShort(Exception):
    """完成動画の尺超過から、同じ回の台本ゲートへ戻る。"""


def queue_short_rewrite(ch, work, st, sp, seconds, script):
    from nihongi_common import SHORT_MIN_CHARS, SHORT_MAX_CHARS, short_chars

    chars = short_chars(script)
    target = max(SHORT_MIN_CHARS, min(SHORT_MAX_CHARS, int(chars * 55 / seconds)))
    st["short_rewrite"] = {
        "target": target,
        "reason": (f"完成動画は{seconds:.1f}秒で上限59.5秒より{seconds - 59.5:.1f}秒長い。"
                   f"通常の声の速さで今の{chars}字から{max(0, chars - target)}字削り、最大{target}字にする。"
                   "冒頭の問い・史実と作り話の区別・結末と締めは残し、中盤の重複や説明を縮める。"),
    }
    st["done"] = ["pick"]
    for key in ("tempo_fast", "busy", "images_back", "video_lost", "video_redo",
                "video_redo_ids", "video_redo_sent", "video_swapped", "build_gap"):
        st.pop(key, None)
    wip_save(ch, work)
    jsave(sp, st)
    print(f"■ 台本から組み直す（1回だけ）：{st['short_rewrite']['reason']}", flush=True)
    raise RewriteShort


def rewrite_short(ch, work, st, writer):
    import shutil
    from nihongi_common import SHORT_MAX_CHARS, short_chars

    # 同じカット番号でも、古い声・字幕・絵・完成動画は使い回さない。
    for name in os.listdir(work):
        if name in ("neta.json", "script.json") or name.endswith(".log"):
            continue
        path = os.path.join(work, name)
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    for name in ("images/_lovart.json", "images/_motion.json", "facts.json"):
        path = os.path.join(wip_dir(ch, work), name)
        if os.path.exists(path):
            os.remove(path)
    retry = st["short_rewrite"]
    jsave(os.path.join(work, "gate_script.json"),
          {"完成動画の尺": {"合格": False, "直す所": retry["reason"]}})
    run(work, "write", [writer, work, "--ch", ch, "--fix"], ch, ok=(0, 1))
    script_path = os.path.join(work, "script.json")
    script = jload(script_path, {})
    # 字数の線は台本ゲートと同じ上限（書き手は数字をぴったりには守れないので、target は書き手への頼みだけにして、止めるのは上限を超えた時）
    if not script.get("cuts") or short_chars(script) > max(retry["target"], SHORT_MAX_CHARS):
        st["short_rewrite_failed"] = True
        raise Stop(f"尺の書き直しで台本が{SHORT_MAX_CHARS}字以内になりませんでした")


def make_one(ch, st, upload, kind=None):
    try:
        return _make_one(ch, st, upload, kind)
    except RewriteShort:
        return _make_one(ch, jload(status_path(ch, kind), {}), upload, kind, continuing=True)


def _make_one(ch, st, upload, kind, continuing=False):
    """1本作る。st は status.json の中身（続きから始める時は work と done が入っている）。kind＝種類（kinds のあるチャンネルだけ）"""
    sp = status_path(ch, kind)
    KIND = kind  # boost() の引数 kind（images／motion）と区別するため
    KS = kinds(ch) or {}
    T = lambda stage, default: tool(ch, stage, default, KIND)  # 種類ごとの道具（kind が None なら今までと同じ）
    if not st.get("work"):
        r = run(ROOT, "pick", [T("pick", "pick_neta.py"), ch] + (["--kind", kind] if kind else []), ch)
        work = r.stdout.strip().splitlines()[-1].strip()
        if not os.path.isdir(work):
            raise Stop(f"ネタの段で作業フォルダが分かりません：{work}")
        st = {"work": work, "done": ["pick"], "started": now().isoformat(timespec="seconds"), "tries": 0}
        jsave(sp, st)
    work = st["work"]
    if not os.path.isdir(work) and "upload" not in st.get("done", []):
        restored = wip_restore(ch, work, st)
        if restored:
            st = restored
            jsave(sp, st)
    if not os.path.isdir(work) and "upload" not in st.get("done", []):
        # 作業フォルダが消えた（引き継ぎの保存が落ちた・古い保存がキャッシュの10GBの枠から押し出された。2026-10-30 psy 005 で、絵162枚を作った後に起きた）。
        # 同じネタで台本からやり直す（redo）。ネタの id は、フォルダ名（番号_id の英数字）とネタ帳.json の id を合わせて探す
        tail = re.sub(r"^\d+_", "", os.path.basename(work))
        slug = lambda r: re.sub(r"[^0-9a-z_]", "", str(r.get("id", "")).lower())
        kept = jload(os.path.join(wip_dir(ch, work), "neta.json"), {})  # 控えのネタが先（ネタ補充.json の行はネタ帳に無い）
        row = kept if kept.get("id") else next((r for r in neta_rows(ch) if slug(r) == tail or slug(r).endswith("_" + tail)), None)
        if not row:
            raise Stop(f"作業フォルダ {os.path.basename(work)} が消えていて、ネタ帳にも同じネタの行がありません（status.json の work を消すと、次のネタから作ります）")
        print(f"作業フォルダ {os.path.basename(work)} が消えていたので、同じネタ（{row['id']}）で台本から作り直します", flush=True)
        st["redo"] = row["id"]
    if st.get("redo") and "upload" not in st.get("done", []):
        st = redo(ch, work, st)
        jsave(sp, st)
    apply_fixes(ch, work, st)
    if not continuing:
        st["tries"] = st.get("tries", 0) + 1
    st["code"] = code_ver()
    print(f"■ {ch}{'/' + kind if kind else ''}：{os.path.basename(work)}（{st['tries']}回目・済み {st['done']}）", flush=True)

    def step(name, fn):
        if name in st["done"]:
            return
        if left() < 20 * 60:
            raise Busy(f"時間の枠の残りが20分を切ったので、{name} の前で区切りました。次の実行で続きから作ります")
        st["stage"] = name
        jsave(sp, st)
        try:
            fn()
        finally:  # 時間切れで止まった段も、そこまでに頼んだ絵の会話の番号を控える
            wip_save(ch, work)
        st["done"].append(name)
        st["updated"] = now().isoformat(timespec="seconds")
        jsave(sp, st)

    def write_and_gate():
        w_py, g_py = T("write", "write_script.py"), T("gate_script", "gate_script.py")
        n_fix = int(profile(ch).get("gate_rewrites") or 2)  # 書き直しの回数（profile.json。無ければ2回。心理学chは 2026-10-29 から4回）
        if st.get("short_rewrite"):
            if st.get("short_rewrite_failed"):
                raise Stop("尺の書き直しで台本が指定の字数に収まりませんでした")
            n_fix = 0  # 短くした台本も通常のゲートにかける
            if "write" not in st["done"] or not os.path.exists(os.path.join(work, "script.json")):
                try:
                    rewrite_short(ch, work, st, w_py)
                finally:
                    wip_save(ch, work)
                    jsave(sp, st)
                if "write" not in st["done"]:
                    st["done"].append("write")
                jsave(sp, st)
        best = -1
        for i in range(1 + n_fix):  # 1回目＋書き直し
            # 続きから再開した時、done に write があっても script.json が無ければ書き直す（2026-11-04。無いまま進むと
            # gate_script が落ち、--fix も gate_script.json が無くて落ち、「台本ゲートで n 回不合格」の空振りになった：job・psy 11-02）
            if i == 0 and ("write" not in st["done"] or not os.path.exists(os.path.join(work, "script.json"))):
                run(work, "write", [w_py, work, "--ch", ch], ch, ok=(0, 1))
                if "write" not in st["done"]:
                    st["done"].append("write")
                jsave(sp, st)
            elif i > 0:
                # 台本か点検の結果が無い時（書く段が台本を残さずに終わった時など）は、書き直しではなく最初から書く（write_script_*.py は5本あり、どれも --fix で gate_script.json を開く）
                fresh = not all(os.path.exists(os.path.join(work, f)) for f in ("script.json", "gate_script.json"))
                run(work, "write", [w_py, work, "--ch", ch] + ([] if fresh else ["--fix"]), ch, ok=(0, 1))
            r = run(work, "gate_script", [g_py, work, "--ch", ch], ch, ok=(0, 1))
            if r.returncode == 0:
                return
            best = keep_best(work, best)
        if best >= HOOK_MIN:  # 詰まった時の決まり10
            use_best(work, best)
            return
        st["gate_fails"] = st.get("gate_fails", 0) + 1  # 詰まった時の決まり9
        jsave(sp, st)
        raise Stop(f"台本ゲートで{1 + n_fix}回不合格（書き直し{n_fix}回でも直らない）。その回は止め、在庫で公開をつなぐ")

    step("gate_script", write_and_gate)
    # 声は profile.json の tts_engine で選ぶ（2026-10-24 から仕事チャンネルは VOICEVOX）
    voice_py = T("voice", None) or ("make_voice_vv.py" if profile(ch).get("tts_engine") == "voicevox" else "make_voice_job.py")
    # profile の tools.voice に書いた道具（アナザー日本紀：人物ごとの声）は <作業フォルダ> --ch の形。ふだんの2つは make の引数が先
    step("voice", lambda: run(work, "voice", [voice_py, work, "--ch", ch] if T("voice", None) else [voice_py, "make", work, "--ch", ch], ch))
    import importlib.util
    if voice_py == "make_voice_vv.py" and os.path.exists(os.path.join(ROOT, "pipeline", "yomi_auto.py")) and importlib.util.find_spec("sudachipy"):
        # 読みの機械点検（2026-10-28 本人の指摘。スキル references/16 の7）：辞書（Sudachi）と声の読みの食い違いを voice/_yomi_auto.json に残す。
        # 食い違いがあっても止めない（終了コード1も通す）。次の reading の段が、食い違いを目印にして Gemini に確かめさせる
        step("yomi", lambda: run(work, "yomi", ["yomi_auto.py", work, "--ch", ch], ch, ok=(0, 1)))
    if voice_py == "make_voice_vv.py":  # 読み違い（数字・単位・職業名など）を読みの文字で探し、見つかったカットは読みを書いて作り直す
        step("reading", lambda: run(work, "reading", ["check_reading_vv.py", work, "--ch", ch, "--fix"], ch))

    def busy(kind, msg):
        """「途中」の回数を数えてから区切る（2回続いたら、次の実行で速いモードを使う）"""
        st.setdefault("busy", {})[kind] = st.get("busy", {}).get(kind, 0) + 1
        jsave(sp, st)
        raise Busy(f"{msg}（{st['busy'][kind]}回目）")

    def boost(kind, ids, script, extra):
        """詰まった時の決まり2：同じ段が2回続けて「途中」で、在庫が目標より少なければ、残りを速いモードで作る（上の説明）。
        extra は環境変数を返す関数（23:00 まで待った後の残り時間で決めるため）"""
        if KIND == "short" or (KIND and KS.get(KIND, {}).get("no_boost")):
            return
        import lovart_boost as lb
        if not ids or st.get("busy", {}).get(kind, 0) < lb.boost_after() or stock(ch, KIND) >= stock_goal(ch, KIND)[0]:
            return
        if kind == "images" and not lb.night():
            t = now()
            if t.hour == 22 and t.minute >= 30 and left() > 120 * 60:
                time.sleep((60 - t.minute) * 60 - t.second + 5)  # 22:47 の実行は 23:00 まで待つ
            elif not lb.expiring():
                print(f"絵の速いモードは半額の 23:00〜04:00 だけ使う（今は {t:%H:%M}）", flush=True)
                return
        n = int(lb.left_today(ch) // lb.unit("image" if kind == "images" else "video"))
        if n < 1 or left() < 60 * 60:
            print(f"速いモードは使わない（今日の残り {lb.left_today(ch)} クレジット・時間の枠の残り {left() / 60:.0f}分）", flush=True)
            return
        pick = ids[:n]
        print(f"■ 詰まりを取る：{kind} の残り {len(ids)} のうち {len(pick)} を速いモードで作る（今日の残り {lb.left_today(ch)} クレジット）", flush=True)
        with lb.fast_mode():
            run(work, kind + "_boost", [script, work, "--boost", "--only", ",".join(pick)], ch, ok=(0, 1), env=extra())

    def images():
        s = jload(os.path.join(work, "script.json"), {})
        missing = lambda: [c["id"] for c in s.get("cuts", []) if c.get("image") and not c.get("same_as") and not c.get("chart")
                           and not os.path.exists(os.path.join(work, "images", c["id"] + ".png"))]
        boost("images", missing(), T("images", "make_images_lovart.py"), lambda: {"LOVART_WAIT_MAX": str(int(min(45 * 60, left() - 50 * 60)))})
        # 待つ上限を時間の枠に合わせる（区切っても、頼んだ絵は次の実行で受け取る）
        run(work, "images", [T("images", "make_images_lovart.py"), work, "--par", "6"], ch, ok=(0, 1),
            env={"LOVART_WAIT_MAX": str(int(max(300, left() - 15 * 60)))})
        lg = jload(os.path.join(work, "images", "_lovart.json"), {})
        rest = [i for i in missing() if lg.get(i, {}).get("状態") == "待ち" or lg.get(i, {}).get("回", 0) < 2]
        if rest and any("クレジットが足りない" in (lg.get(i, {}).get("理由") or "") for i in rest):
            # 「PC の Codex」の字は notify.py が見る（5回続いたら Issue）
            busy("images", f"絵がまだ途中（残り{len(rest)}枚。Lovart はクレジット不足で頼めないので、PC の Codex が作る絵を待っています）。次の実行で受け取ります")
        if rest:
            busy("images", f"絵がまだ途中（残り{len(rest)}枚。Lovart の無料モードは1枚十数分）。次の実行で続きから作ります")
    step("images", images)
    def motion():  # 絵の一部を数秒の動画にする（心理学ch。無料の時だけ。終わらない分は3回の実行まで続きを待つ。できなくても止めない）
        s = jload(os.path.join(work, "script.json"), {})
        ids = [c["id"] for c in s.get("cuts", []) if c.get("motion") and not c.get("same_as") and not c.get("card")
               and os.path.exists(os.path.join(work, "images", c["id"] + ".png"))
               and not os.path.exists(os.path.join(work, "images", c["id"] + ".mp4"))]
        boost("motion", ids, T("motion", None), lambda: {"MOTION_DEADLINE": str(int(time.time() + 30 * 60))})
        r = run(work, "motion", [T("motion", None), work], ch, ok=(0, 3),
                env={"MOTION_DEADLINE": str(int(time.time() + max(0, left() - 75 * 60)))})
        if r.returncode == 3:
            busy("motion", "動く絵がまだ途中（Lovart の無料モードの順番待ち）。次の実行で続きから作ります")
        motion_wait()

    def motion_wait():
        """動く絵を Lovart がクレジット不足で断っていて、静止画のままでは完成動画ゲートの「動く絵」で落ちる回は、落とさずに待つ（2026-11-14）。
        前は静止画のまま組み立て、完成動画ゲートで3回落ちて回を飛ばし、次のネタも同じ所で落ちた（nihongi のショート S119〜S121。
        台本・声・絵を作っては捨てた）。断られたカットは次の実行で頼み直せるよう、回数を0に戻す（理由は残す＝codex_wait が見る）。
        ゲートの道具が --motion-only を受けない時（終了コード2）と、動く絵が足りている時（0）は今までどおり進む。失敗に数えず、Issue にもしない（途中）"""
        mp = os.path.join(work, "images", "_motion.json")
        lg = jload(mp, {})
        no = [i for i, v in lg.items() if isinstance(v, dict) and v.get("状態") == "失敗" and NO_CREDIT in (v.get("理由") or "")]
        if not no:
            return
        if run(work, "motion_check", [T("gate_video", "gate_video.py"), work, "--motion-only"], ch, ok=(0, 1, 2)).returncode != 1:
            return
        for i in no:
            lg[i]["回"] = 0
        lg["_runs"] = 0
        jsave(mp, lg)
        st["done"] = [d for d in st["done"] if d not in ("motion", "build")]
        jsave(sp, st)
        raise Busy("動く絵を Lovart がクレジット不足で頼めず、静止画のままでは完成動画ゲートを通らないので待ちます。クレジットが戻った後の実行で続きから作ります")
    if T("motion", None):
        step("motion", motion)
    if T("charts", "make_charts_job.py"):
        step("charts", lambda: run(work, "charts", [T("charts", "make_charts_job.py"), work], ch))

    def codex_ready():
        """2026-11-07：絵の段へ戻すのは1回だけだが、PC の Codex（make_images_codex.py）が足りない絵を release に置いた後なら、
        もう一度戻して受け取る（Lovart が0の間、okinu S113・nihongi S114 が「まだ絵が無いカット」で止まり続けたため）"""
        try:
            import urllib.request
            import make_images_lovart as ML
        except Exception:
            return False
        if not ML.CODEX_URL:
            return False
        s = jload(os.path.join(work, "script.json"), {})
        for c in s.get("cuts", []):
            if not c.get("image") or c.get("same_as") or c.get("chart") or os.path.exists(os.path.join(work, "images", c["id"] + ".png")):
                continue
            try:
                urllib.request.urlopen(ML.CODEX_URL + ML.codex_name(ch, work, c), timeout=30).close()
                return True
            except Exception:
                continue
        return False

    def images_back():
        """絵が足りないのに「絵の段は済み」のままだと、同じ所で毎回止まる（2026-10-30 nihongi L101 は J05・J06 が待ちのまま、okinu 101 は D01 が
        Lovart のエラーで2回失敗したまま止まり続けた）。絵の段へ1回だけ戻す。失敗の印は消して頼み直し、待ちの絵は受け取り直す"""
        if st.get("images_back") and not codex_ready():
            return
        st["images_back"] = True
        lp = os.path.join(work, "images", "_lovart.json")
        lg = jload(lp, {})
        for i in [i for i, v in lg.items() if isinstance(v, dict) and v.get("状態") == "失敗"]:
            lg.pop(i)
        jsave(lp, lg)
        st["done"] = [d for d in st["done"] if d not in ("images", "motion", "gate_images")]
        st.get("busy", {}).pop("images", None)
        jsave(sp, st)
        raise Busy("絵が足りないカットがあるので、絵の段へ戻しました。次の実行で受け取り直します")

    def gate_images():
        r = run(work, "gate_images", ["gate_images.py", work, "--fix"], ch, ok=(0, 1, 2))
        if r.returncode == 2:
            raise Stop("絵の使い回しが15%を超えました（絵ゲート）。その回は止め、在庫で公開をつなぐ")
        if r.returncode == 1:
            if "まだ絵が無いカット" in r.stdout:
                images_back()
            raise Stop("絵ゲートの不合格が残りました（images\\_gate.json）")
    step("gate_images", gate_images)
    def build_args():  # 長さの足りない回は、カットの間を広げて組み直す（決まり7。build_gap は status に残す）
        return [T("build", "build_long_job.py"), work] + (["--gap", str(st["build_gap"])] if st.get("build_gap") else [])
    def restore_real():
        """実画像（real）のカットは台本から image を外して png だけを置くので、作業フォルダが作り直されて png が消えると「絵がないカット」で
        毎回止まる（2026-11-19 nihongi L111 が8カットで止まり続けた）。絵の段へ戻す前に、real の検索語で取り直す。1枚でも置けたら True"""
        sp2 = os.path.join(work, "script.json")
        s = jload(sp2, {})
        missing = [c for c in s.get("cuts", [])
                   if c.get("real") and not c.get("image") and not c.get("same_as")
                   and not os.path.exists(os.path.join(work, "images", c["id"] + ".png"))]
        if not missing:
            return False
        try:
            import real_images
        except Exception:
            return False
        size = (1080, 1920) if s.get("format") == "short" else (1920, 1080)
        avoid, placed, fallback = set(), False, False
        for c in missing:
            try:
                src = real_images.place(work, c, size, avoid)
            except Exception:
                src = None
            if src:
                avoid.add(src["題"])
                c["real_src"] = src
                placed = True
            elif c.get("image_en"):
                c["image"] = c["image_en"]
                c.pop("real_src", None)
                fallback = True
        if placed or fallback:
            jsave(sp2, s)
        return placed and not fallback

    def build():
        if restore_real():
            print("■ 消えていた実画像を取り直してから組み立てます", flush=True)
        try:
            run(work, "build", build_args(), ch)
        except Stop as e:
            msg = str(e)
            if "絵がないカット" in msg or re.search(r"絵 images/\S+ がありません", msg):
                if restore_real():
                    print("■ 消えていた実画像を取り直したので、組み直す", flush=True)
                    run(work, "build", build_args(), ch)
                    return
                images_back()
            raise
    step("build", build)

    def stretch_gap():
        """完成動画ゲートの不合格が「8分未満」だけで、足りないのが5%以内なら、カットの間（gap）を広げた値を返す（声の速さは変えない）。
        組み立ての道具が --gap を受けない・広げても 0.6秒を超える時は None"""
        g = jload(os.path.join(work, "_gate_video.json"), {})
        bad, sec = g.get("不合格") or [], g.get("長さ秒") or 0
        src = open(os.path.join(ROOT, "pipeline", T("build", "build_long_job.py")), encoding="utf-8").read()
        if not bad or not all(b.startswith("長さが") for b in bad) or "--gap" not in src or not sec or sec < 480 * 0.95:
            return None
        n = sum(1 for c in jload(os.path.join(work, "script.json"), {}).get("cuts", []) if c.get("narration"))
        base = st.get("build_gap") or (profile(ch).get("build") or {}).get("gap", 0.25)
        gap = round(base + (495 - sec) / max(1, n), 2)  # 8分15秒を目指す
        return gap if gap <= 0.6 else None

    def redo_cuts(fixes):
        """完成動画ゲートで落ちた画面のカットの絵を作り直し、絵ゲート→動く絵→組み立てをやり直す（詰まった時の決まり6）。
        前の絵は images/_video_gate_old/ に残す。絵が時間の枠で終わらなければ「途中」にして、次の実行で続きから受け取る"""
        img, old = os.path.join(work, "images"), os.path.join(work, "images", "_video_gate_old")
        first = not st.get("video_redo_sent")  # 続きから受け取る2回目以降は、動かさず・頼み直さない（作り直した絵を古い方へ動かさないため）
        if first:
            os.makedirs(old, exist_ok=True)
            for i in fixes:
                for ext in (".png", ".mp4"):
                    if os.path.exists(os.path.join(img, i + ext)):
                        os.replace(os.path.join(img, i + ext), os.path.join(old, i + ext))
            st["video_redo_sent"] = True
            jsave(sp, st)
        run(work, "images", [T("images", "make_images_lovart.py"), work, "--only", ",".join(fixes)]
            + (sum((["--fix", f"{i}={x}"] for i, x in fixes.items()), []) if first else []), ch, ok=(0, 1),
            env={"LOVART_WAIT_MAX": str(int(max(300, left() - 30 * 60)))})
        if [i for i in fixes if not os.path.exists(os.path.join(img, i + ".png"))]:
            busy("images", "完成動画ゲートで落ちた絵の作り直しがまだ途中。次の実行で続きから受け取ります")
        r = run(work, "gate_images", ["gate_images.py", work, "--fix", "--only", ",".join(fixes)], ch, ok=(0, 1, 2))
        if r.returncode:
            raise Stop("完成動画ゲートで落ちた絵を作り直したが、絵ゲートで不合格のまま（images\\_gate.json）")
        moved = [i for i in fixes if os.path.exists(os.path.join(old, i + ".mp4"))]
        if moved and T("motion", None):  # 動く絵だったカットは動く絵も作り直す。終わらなければ静止画のまま進める（決まり3と同じ）
            run(work, "motion", [T("motion", None), work, "--only", ",".join(moved)], ch, ok=(0, 3),
                env={"MOTION_DEADLINE": str(int(time.time() + max(0, min(40 * 60, left() - 60 * 60))))})
        run(work, "build", build_args(), ch)

    def gate_video():
        g_py = T("gate_video", "gate_video.py")
        while True:
            if st.get("video_redo_ids"):
                redo_cuts(st["video_redo_ids"])
                st.pop("video_redo_ids"), st.pop("video_redo_sent", None)
                jsave(sp, st)
            r = run(work, "gate_video", [g_py, work], ch, ok=(0, 1))
            if r.returncode == 0:
                return
            if "動画がありません" in r.stdout + r.stderr and not st.get("video_lost"):
                # 組み立ては済みなのに動画が作業フォルダに無い時は、組み直す（2026-10-30 nihongi S101 が同じ所で毎回止まった）
                st["video_lost"] = True
                jsave(sp, st)
                print("■ 完成動画が作業フォルダに無いので、組み直す（1回だけ）", flush=True)
                try:
                    run(work, "build", build_args(), ch)
                except Stop as e:
                    if "がありません" not in str(e):
                        raise
                    st["done"] = ["pick", "write", "gate_script"]  # 声も絵も無い時は、台本ゲートの次から作り直す（まだ上げていない回だけがここへ来る）
                    jsave(sp, st)
                    raise Busy("作業フォルダの声や絵も無いので、声から作り直します。次の実行で続けます")
                continue
            gap = None if st.get("build_gap") else stretch_gap()
            if gap:
                st["build_gap"] = gap
                jsave(sp, st)
                print(f"■ 完成動画ゲート：8分にわずかに足りないので、カットの間を {gap} 秒にして組み直す（1回だけ）", flush=True)
                run(work, "build", build_args(), ch)
                continue
            g0 = jload(os.path.join(work, "_gate_video.json"), {})
            sec0, bad0 = g0.get("長さ秒") or 0, g0.get("不合格") or []
            if ch == "nihongi" and KIND == "short" and sec0 > 66 and not st.get("short_rewrite"):
                sc2 = jload(os.path.join(work, "script.json"), {})
                if sc2.get("format") == "short":
                    queue_short_rewrite(ch, work, st, sp, sec0, sc2)
            if ch == "nihongi" and KIND == "short" and sec0 > 66 and st.get("short_rewrite"):
                raise Stop(f"gate_video で止まりました（台本を短くした後も {sec0}秒。ショートは59.5秒以内）")
            if (not st.get("tempo_fast") and 59.5 < sec0 <= 66 and bad0 and all(b.startswith("長さ") for b in bad0)
                    and jload(os.path.join(work, "script.json"), {}).get("format") == "short"):
                # ショートが60秒の枠をわずかに超えた時は、声の速さを上げて組み直す（1回だけ。2026-11-19 nihongi S126 が60.6秒で止まり続けた）
                sc2 = jload(os.path.join(work, "script.json"), {})
                sc2["tempo"] = round(float(sc2.get("tempo") or 1.35) * sec0 / 58.5, 3)
                jsave(os.path.join(work, "script.json"), sc2)
                st["tempo_fast"] = sc2["tempo"]
                jsave(sp, st)
                print(f"■ 完成動画ゲート：ショートが{sec0}秒で長いので、声の速さを {sc2['tempo']} にして組み直す（1回だけ）", flush=True)
                run(work, "build", build_args(), ch)
                continue
            fixes = bad_frame_cuts(work)
            if fixes and not st.get("video_swapped") and len(fixes) <= 6:
                # 2026-10-29：絵1枚の看板の字で 004 が約10時間止まった（描き直しも無料の順番待ちで、また字が出た）。
                # まず落ちた絵を前のカットの絵に差し替えて、待たずに組み直す。それでも落ちた時だけ、下の描き直しへ
                st["video_swapped"] = swap_bad_frames(work, fixes)
                jsave(sp, st)
                if st["video_swapped"]:
                    print(f"■ 完成動画ゲートで落ちた絵を、近くのカットの絵に差し替えて組み直す：{st['video_swapped']}", flush=True)
                    run(work, "build", build_args(), ch)
                    continue
            if not fixes or st.get("video_redo", 0) >= 2:
                if T("motion", None):
                    motion_wait()  # 動く絵を断られたまま組み立てた回は、捨てずに動く絵の段へ戻して待つ
                raise Stop(f"gate_video で止まりました（終了コード 1）：{r.stdout.strip()[-300:]}")
            st["video_redo"] = st.get("video_redo", 0) + 1
            st["video_redo_ids"] = fixes
            print(f"■ 完成動画ゲートで落ちた画面のカット {list(fixes)} の絵を作り直す（{st['video_redo']}回目・2回まで）", flush=True)
            jsave(sp, st)
    step("gate_video", gate_video)

    def check_text():
        """サムネの字の意味の点検（詰まった時の決まり11）。NG なら fix_thumb --reason で直す（2回まで）。直らなくても止めない"""
        if not os.path.exists(os.path.join(ROOT, "pipeline", "check_thumb_text.py")):
            return
        for i in range(3):
            try:
                r = run(work, "thumb_text", ["check_thumb_text.py", work, "--ch", ch], ch, ok=(0, 1))
            except Stop as e:
                print(f"【メモ】サムネの字の点検が動きませんでした（作るのは続けます）：{str(e)[:300]}", flush=True)
                return
            if r.returncode == 0:
                return
            j = jload(os.path.join(work, "check_thumb_text.json"), {})
            why = "／".join(x for x in sum((v.get("ng", []) + [(v.get("llm") or {}).get("fix_hint", "")]
                                           for v in j.get("variants", [])), []) + j.get("ng", []) if x)
            if i == 2:
                print(f"【メモ】サムネの字の点検で NG が残りました（作るのは続けます）：{why[:300]}", flush=True)
                return
            print(f"■ サムネの字が意味の点検で NG なので直す（{i + 1}回目・2回まで）：{why[:200]}", flush=True)
            try:
                f = run(work, "thumb_fix", ["fix_thumb.py", work, "--reason", why[:500]], ch, ok=(0, 1))
            except Stop as e:
                print(f"【メモ】サムネの字の直しが動きませんでした（作るのは続けます）：{str(e)[:300]}", flush=True)
                return
            if f.returncode:
                print("【メモ】サムネの字を直せませんでした（作るのは続けます）", flush=True)
                return

    def thumb():
        check_text()  # 直した字で作るので、script.json はこの後に読む
        s = jload(os.path.join(work, "script.json"), {})
        args = [T("thumb", "make_thumb_job.py"), work, "--check"]
        if s.get("thumb_bg"):
            args[2:2] = ["--bg", s["thumb_bg"]]
        for i in range(3):  # 詰まった時の決まり8
            try:
                run(work, "thumb", args, ch)
                return
            except Wait:
                raise
            except Stop as e:
                moji = "サムネの文字の決まり" in str(e)  # psy：字数11〜17字・黄色1語の外れ（2026-11-18 psy 013 が23字で止まり続けた）
                if i == 2 or ("面積30%未満" not in str(e) and not moji):
                    raise
                print(f"■ サムネの字が少ない／決まりの外なので、字の組み方を変えて作り直す（{i + 1}回目・2回まで）", flush=True)
                run(work, "thumb_fix", ["fix_thumb.py", work] + (["--reason", str(e)[:500]] if moji else []), ch)
    if T("thumb", "make_thumb_job.py"):  # null＝この種類はサムネを作らない（アナザー日本紀のショート。ショートは動画の中の1コマが表紙）
        step("thumb", thumb)
    def short(name, args):  # ショート（心理学ch。2026-10-27）。作れなくても本編は止めない（その回はショート無しで先へ進む。理由は _run.log）
        try:
            run(work, name, args, ch)
        except Wait:
            raise
        except Stop as e:
            print(f"【メモ】{name} で止まりました（本編は続けます）：{str(e)[:300]}", flush=True)
    # 長尺の予告ショート（profile.json の tools の teaser。仕事ch 2026-10-28）。long.mp4 と _build はアップの後に消すので、ここで作る（short の定義より後に置く。前に置いて 2026-10-30 に NameError で止まった）
    if T("teaser", None):
        step("teaser", lambda: short("teaser", [T("teaser", None), "make", work]))
    if T("short", None):
        step("short", lambda: short("short", [T("short", None), work]))
    if not upload:
        print("（--no-upload なので、アップの手前で止めました）")
        return st
    step("upload", lambda: run(work, "upload", [T("upload", "upload_job.py"), work, "--channel", ch, "--privacy", "private"], ch))
    if T("short_upload", None) and os.path.exists(os.path.join(work, "short", "short.mp4")):
        step("short_upload", lambda: short("short_upload", [T("short_upload", None), work]))
    if T("teaser", None) and os.path.exists(os.path.join(work, "teaser", "teaser.mp4")):  # 非公開で上げる。公開の予約は見張り
        step("teaser_upload", lambda: short("teaser_upload", [T("teaser", None), "upload", work, "--ch", ch, "--go"]))
    # 千年こよみ（2026-10-30）：上げた本編にすぐ公開の予約を入れ（watch.py --book）、本編から縦のショートを書いて作って上げる（shorts_spi.py）。
    # 予告・切り出しのショートは本編の公開の日が要り、本編の絵はこの後に消すので、見張りを待たずにここで回す。どちらも落ちても本編は止めない
    if T("book", None):
        step("book", lambda: short("book", [T("book", None), ch, "--book", f"{ch}:{os.path.basename(work)}"]))
    if T("shorts", None):
        step("shorts", lambda: short("shorts", [T("shorts", None), work]))
    step("record", lambda: record(ch, work))
    clean_work(ch, work)
    return st


def main():
    a = argparse.ArgumentParser()
    a.add_argument("ch", choices=["job", "spi", "psy", "nihongi", "okinu"])
    a.add_argument("--count", default="auto")
    a.add_argument("--no-upload", action="store_true")
    a.add_argument("--kind", default="", help="kinds のあるチャンネルで、この種類だけ作る（short／long）")
    a.add_argument("--slot", default="first", choices=["first", "retry", "late"], help="retry＝08:07・late＝17:37 のやり直し。今日の 02:07 が成功していれば何もしない")
    a = a.parse_args()
    if a.ch in RETIRED_CHANNELS:
        print(f"{a.ch}: 自動運用を停止しています")
        return
    os.environ["TZ"] = "Asia/Tokyo"
    ch = a.ch
    cloud = os.environ.get("GITHUB_ACTIONS") == "true"
    res = {"ch": ch, "started": now().isoformat(timespec="seconds"), "made": [], "stopped": None}
    cur = {"sp": hpath(ch, "status.json")}  # いま作っている回の status ファイル（種類ごとに別。止まった時にその回の失敗の数を戻す）

    def stop_note(e):
        """止まった理由が順番待ち・回数の上限なら「待ち」「途中」の印を付け、その回の失敗の数を戻す"""
        if isinstance(e, Wait):
            res["待ち"] = True
            if isinstance(e, Busy):
                res["途中"] = True
            st = jload(cur["sp"], {})
            if st.get("tries"):
                st["tries"] -= 1  # 回数の上限で止まったのは、その回の失敗ではない
                jsave(cur["sp"], st)
    lp = hpath(ch, "last_run.json")
    last = jload(lp, {})
    heal_uploaded(ch)
    # 作り途中の回（時間切れで落ちた回。status.json に work が残る）がある時は、やり直しの枠でも続きを作る（2026-10-28）
    KS = kinds(ch)  # 種類ごとに作るチャンネル（アナザー日本紀）。無ければ None＝今までの動き
    kinds_run = [k for k in (KS or {}) if not a.kind or k == a.kind]
    if a.kind and KS and a.kind not in KS:
        sys.exit(f"【止まりました】{ch} の profile.json の kinds に {a.kind} がありません")
    in_progress = any(jload(status_path(ch, k), {}).get("work") for k in (kinds_run if KS else [None]))
    if a.slot != "first" and last.get("started", "")[:10] == now().date().isoformat() and not last.get("stopped") \
            and not in_progress:
        print("今日の分はもう作れています（やり直しは不要）")
        return
    try:
        if (os.environ.get("PAUSED") or "").lower() == "true":
            res["stopped"] = "PAUSED が true なので作りませんでした（公開は在庫で続く）"
            return
        bad = verify_checksums()
        if bad:
            raise Stop("固定データのハッシュが合いません：" + "、".join(bad[:5]))
        cap = os.environ.get("MONTHLY_CAP_YEN")
        if cloud and not cap:
            raise Stop("MONTHLY_CAP_YEN（制作費の月の上限）が入っていないので、新しく作りませんでした")
        if cap and month_cost(ch) >= float(cap):
            raise Stop(f"今月の制作費の累計 {month_cost(ch):.0f}円 が上限 {cap}円 に届いたので、新しく作りませんでした")
        # 在庫の目標（profile.json の stock_goal：[目標, この本数以下なら2本]。無ければ stock_phase か STOCK_PHASE。stock_goal() の説明）
        goal, two_at = stock_goal(ch)
        n_stock = stock(ch)
        res["在庫"] = n_stock
        n = int(a.count) if a.count.isdigit() else (2 if n_stock <= two_at else 1)
        # 種類ごとのチャンネル：種類ごとの在庫で、作る本数を決める（make_max 本まで。在庫が目標に届いていて作り途中の回も無ければ作らない）
        jobs = [(None, n)]
        if KS:
            jobs = []
            res["在庫"] = {}
            for k in kinds_run:
                g, t2 = stock_goal(ch, k)
                ns = stock(ch, k)
                res["在庫"][k] = ns
                mx = int((KS[k].get("make_max")) or 2)
                nk = int(a.count) if a.count.isdigit() else (0 if ns >= g else (mx if ns <= t2 else 1))
                if nk == 0 and jload(status_path(ch, k), {}).get("work"):
                    nk = 1  # 作り途中の回は、在庫が目標に届いていても最後まで作る
                if KS[k].get("make") is False:  # 作るのをやめた種類（2026-11-22 日本紀のショート。本人「ショートは廃止でいい」）。作り途中の回も作らない
                    nk = 0
                jobs.append((k, nk))
            res["作る本数"] = {k or "-": nk for k, nk in jobs}
        # 長尺を毎日は出さないチャンネル（profile.json の publish_every_days＝仕事chは 2026-11-08 から1日おき・publish_weekdays＝心理学chは週3本・千年こよみは週1本）は、
        # 在庫が目標に届いていて作り途中の回も無ければ作らない（毎日作ると在庫がたまり続けるため。空いた時間はショートに回す）
        pf = jload(os.path.join(ROOT, "channels", ch, "profile.json"), {})
        if not KS and not a.count.isdigit() and (int(pf.get("publish_every_days") or 1) > 1 or len(pf.get("publish_weekdays") or range(7)) < 7) \
                and n_stock >= goal and not jload(hpath(ch, "status.json"), {}).get("work"):
            n = 0
            jobs = [(None, 0)]  # 2026-11-17：n だけ0にしても下の繰り返し（jobs）には入らず、「作らなかった理由」を書いた回も制作に入っていた（job 11-10・spi 11-02／05／06）
            res["作らなかった理由"] = f"在庫が{n_stock}本で目標の{goal}本に届いている（長尺は毎日ではない）"
        stops = []  # 種類ごとのチャンネルで、種類ごとに止まった理由
        for kind, n in jobs:
          sp = status_path(ch, kind)
          try:
            for i in range(n):
              cur["sp"] = sp
              st = jload(sp, {})
              if st.get("work") and "record" in st.get("done", []):
                  st = {}
              if st.get("work") and os.path.basename(st["work"]) in (profile(ch).get("drop_works") or []):
                  # 作り方が変わる前の回を、続きから作らない（profile.json の drop_works）。作業の控えは消さない（2026-10-30 okinu の順位の型より前の 101）
                  print(f"{os.path.basename(st['work'])} は作らない回なので、次のネタへ進みます", flush=True)
                  st = {}
              vid = already_up(ch, st)
              if vid:
                  print(f"{os.path.basename(st['work'])} はもう上がっている（{vid}）ので、作り直さずに次のネタへ進みます", flush=True)
                  clean_work(ch, st["work"])
                  st = {}
                  jsave(sp, st)
              if not st.get("work"):
                  st = unpark(ch, kind) or st
              if st.get("tries") and st.get("code") != code_ver():
                  print(f"前の失敗の後に道具が直っているので、{os.path.basename(st['work'])} の失敗の数を0から数え直します", flush=True)
                  st["tries"] = 0  # 直した後も前の3回で飛ばすと、出来上がり寸前の回を捨てる（006 がそうなった。2026-10-26）
              if st.get("tries", 0) >= 3 or st.get("gate_fails", 0) >= 2:
                  res.setdefault("飛ばした回", []).append(st["work"])
                  st = {}  # 3回続けて失敗した回・台本ゲートで2回止まった回は飛ばして次のネタへ（週報に出す）
              if st.get("work") and st.get("started") and "upload" not in st.get("done", []) \
                      and now() - datetime.datetime.fromisoformat(st["started"]) > datetime.timedelta(hours=168 if codex_wait(ch, st["work"]) else 72):
                  # 詰まった時の決まり4：72時間（PC の Codex の絵を待っている回は168時間）たっても上がらない回は飛ばす（通知の段が Issue にする。作業フォルダは消さない）
                  res.setdefault("長く止まって飛ばした回", []).append(f"{os.path.basename(st['work'])}（{st.get('stage')} の段・{st['started'][:16]} から）")
                  res.setdefault("飛ばした回", []).append(st["work"])
                  st = {}
              if cap and month_cost(ch) >= float(cap):
                  raise Stop(f"今月の制作費の累計が上限 {cap}円 に届いたので、{i}本で止めました")
              st = make_one(ch, st, not a.no_upload, kind)
              if not a.no_upload:
                  res["made"].append(os.path.basename(st["work"]))
                  jsave(sp, {})
              else:
                  break
          except Stop as e:
            if not KS:
                raise
            # 種類ごとのチャンネル：1つの種類で止まっても、次の種類は作る。ショートの絵の順番待ちや台本ゲートで止まると、
            # その後ろの横動画（日本紀 L101・おきぬの横動画）に一度も手が付かなかった（2026-10-29）
            cur["sp"] = sp
            stop_note(e)
            stops.append((kind, e))
            print("【止まりました】", f"{kind}：{e}", flush=True)
        if stops:
            res["stopped"] = "／".join(f"{e}（{k}）" for k, e in stops)
            # 全部が順番待ち・回数の上限の時だけ「待ち」「途中」（1つでも本当の失敗があれば Issue にする。notify.py）
            if not all(isinstance(e, Wait) for _, e in stops):
                res.pop("待ち", None)
            if not all(isinstance(e, Busy) for _, e in stops):
                res.pop("途中", None)
    except Stop as e:
        res["stopped"] = str(e)
        stop_note(e)
        print("【止まりました】", e, flush=True)
    except subprocess.TimeoutExpired as e:
        res["stopped"] = f"時間切れ：{e.cmd[2] if len(e.cmd) > 2 else e.cmd}"
    except Exception as e:
        # 2026-11-17：想定外のエラーも、止まった理由を last_run.json に残してから落とす。前は stopped が空のまま保存され、
        # やり直しの枠（08:07・17:37）が「今日の分はもう作れています」で飛ばし、通知の段も Issue にしなかった
        res["stopped"] = f"想定外のエラー（{type(e).__name__}）：{str(e)[:300]}"
        raise
    finally:
        res["ended"] = now().isoformat(timespec="seconds")
        res["今月の制作費_円"] = month_cost(ch)
        jsave(lp, res)
        heartbeat(ch)
        print(json.dumps(res, ensure_ascii=False))
    # 「途中」「待ち」は失敗ではない（Issue の判断は notify.py が last_run を見る）。前は GitHub の画面で全部失敗に見え、本当の失敗と見分けられなかった（2026-10-31）
    sys.exit(1 if res["stopped"] and not res["stopped"].startswith("PAUSED") and not res.get("待ち") and not res.get("途中") else 0)


if __name__ == "__main__":
    main()
