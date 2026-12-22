# 見張り（設計書 §2「毎日（数字の見張り。12:07 JST）」・§4「見張り役どうしで見張る」・§5⑪）
#   python -X utf8 pipeline\watch.py job [spi] [psy] [--dry]
# ・psy（しずくの心理学）は 2026-10-26 は見るだけだった。2026-10-27 から毎日の制作に入れ、在庫・公開の見張りと明日の予約もする
#   （段階 stock_phase と公開の時刻 publish_time は、チャンネルの profile.json を先に見る）
# ・上げた動画の今の状態を YouTube から読み、history\<ch>\uploaded.json に書く（published・publish_at・missing）。
#   retired の付いた回（作り直して差し替えた古い版）は missing と同じ扱い
#   毎日の実行（run_daily.py）は published の付いていない本数を在庫として数える
# ・（2026-11-22 停止。COMMENTS_POST）公開された回には、チャンネルからコメントを1件入れる（説明文の1段落目＝LINE の案内とリンク。PR は付けない）。
#   入れたコメントが消された回が2本出たら、そのチャンネルはコメントをやめる（history\<ch>\watch.json の comments_off）
# ・数字：公開72時間後と7日後に、表示回数・クリック率・平均視聴率・登録・視聴維持のグラフを取り、history\<ch>\metrics.json に書く
#   表示1,000回以上でクリック率4%未満なら差し替える（72時間：タイトル2番目＋サムネB案／7日：タイトル3番目。1本2回まで）
#   クリック率は API で取れない（2026-10-28 に公式の指標の一覧で確かめた。Studio の画面だけ）。取れなかったことは watch.json に残す
#   その時、仕事ch（VIEWS_SWAP）は公開ページの再生回数で決める：同じ時点（72時間・7日）のほかの回の真ん中の7割に届かなければ差し替える
#   （比べるほかの回が2本に届かない間は差し替えない。本人「見ないから自動で」のため、Studio の「テストと比較」は待たない）
# ・型の後回し：同じ型の直近5本（7日後の数字がある回）の平均視聴率が30%未満なら history\<ch>\type_hold.json に書く（pick_neta.py が後ろに回す）
# ・在庫・公開の見張り：在庫が0本、26時間公開がない、明後日の公開予約がない（審査前。月曜はまだ無ければ Issue）
#   審査の後（STOCK_PHASE=post）は、明日の公開予約が無ければ在庫から1本を PUBLISH_TIME（無ければ 19:00）に予約する
#   （profile.json の publish_every_days が2以上のチャンネルは、前の公開からその日数があく日だけ。仕事chは 2026-11-08 から1日おき）
#   （profile.json の publish_weekdays があるチャンネルは、その曜日だけ。心理学chは 2026-11-08 から週3本＝水金日）
# ・予告ショート（history\<ch>\teasers.json。make_teaser_job.py が非公開で上げる）：長尺の公開の TEASER_AFTER 分後に公開を予約する（2026-10-28）
# ・見張り役どうしの見張り：毎日の実行が26時間ない、週報が8日ない → Issue。最後に heartbeat.json の watch を書き、HC_WATCH に合図
# ・種類ごとのチャンネル（アナザー日本紀。2026-10-29。profile.json の kinds）：ショートは1日に複数の枠（kinds.short.slots）、横動画は何日おき（every_days）の
#   決まった時刻に、在庫から1本ずつ予約する（schedule_tomorrow_kinds）。同じ日に横動画を2本入れない・手で上げた分の予約と同じ枠に入れない
#   （手で上げた記録は shorts_uploaded.json／long_uploaded.json。ustore.py が全部つなげて読む）。kinds の無いチャンネルは今までと同じ
# ・--dry：YouTube に書かない（コメント・差し替え・予約をしない）。読むのと記録だけ
import argparse, datetime, json, os, re, statistics, sys, traceback, urllib.error, urllib.parse
from channel_policy import RETIRED_CHANNELS
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notify import issue, ping, stale, jload, now, JST
from run_daily import hpath, jsave
from upload_job import api, API
import ustore
import day_slots  # 同じチャンネルの公開の間をあける枠（ショートどうしは6時間・横とは3時間）

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANA = "https://youtubeanalytics.googleapis.com/v2/reports"
CTR_LINE, IMP_LINE = 4.0, 1000
COMMENTS_POST = False  # 2026-11-22 本人の指示でコメントの自動投稿を全チャンネル止めた。戻す時は本人の指示があってから True にする
VIEWS_SWAP, VIEWS_LINE = {"job"}, 0.7  # クリック率が取れない時に、再生で差し替えを決めるチャンネルと線（ほかの回の真ん中の7割）
TEASER_AFTER = 190  # 長尺の公開から何分後に予告を出すか（19:00 の長尺なら 22:10）。2026-11-04 本人「動画と動画の間は時間を空けて」で 150（21:30。ショート20:10と80分）から変えた。前後3時間に何かあれば次の日（day_slots.py）
WATCH_ONLY = set()  # 在庫・予約を持たないチャンネル（手で作って、Claude が上げる）。psy は 2026-10-27、spi は 2026-10-29 に毎日の制作へ入れたので外した。
# spi（千年こよみ）は 2026-10-28 に見張りへ入れた（本人の指示）。手で作って上げるので、在庫0本・26時間公開なしの Issue と明日の予約はしない


def prof(ch, key, env, default):
    """チャンネルの profile.json の値（stock_phase・publish_time）を先に見る。無ければ設定値（STOCK_PHASE・PUBLISH_TIME）"""
    p = jload(os.path.join(ROOT, "channels", ch, "profile.json"), {})
    return p.get(key) or os.environ.get(env) or default


def get(ch, url):
    return json.load(api(ch, "GET", url, timeout=60))


def ts(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(JST) if s else None


def seconds(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    d, h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0, 0)
    return d * 86400 + h * 3600 + mi * 60 + s


def refresh(ch, up):
    """上げた動画の今の状態を読む。消えた動画は missing（在庫に数えない）"""
    ids = [e["video_id"] for e in up if e.get("video_id")]
    seen = {}
    for i in range(0, len(ids), 50):
        r = get(ch, f"{API}/videos?part=status,snippet,contentDetails,statistics&id={','.join(ids[i:i + 50])}")
        seen.update({it["id"]: it for it in r.get("items", [])})
    for e in up:
        it = seen.get(e.get("video_id"))
        if not it or e.get("retired"):  # retired＝作り直して差し替えた古い版（非公開のまま残す。在庫に数えない）
            e["missing"] = True
            continue
        e.pop("missing", None)
        st = it["status"]
        e["privacy_now"] = st.get("privacyStatus")
        e["publish_at"] = st.get("publishAt")
        e["seconds"] = seconds(it["contentDetails"].get("duration"))
        e["title_now"] = it["snippet"]["title"]
        e["synthetic_on"] = st.get("containsSyntheticMedia")
        e["views_now"] = int(it.get("statistics", {}).get("viewCount", 0))  # 公開ページの再生回数（アナリティクスより2〜3日早い）
        if st.get("privacyStatus") == "public" and not e.get("published"):
            e["published"] = True
            e["published_at"] = ts(it["snippet"].get("publishedAt")).isoformat(timespec="seconds")
    return seen


def comment(ch, e, state, dry):
    """公開された回にコメントを1件。7日間は残っているかを毎日確かめる
    公開の後に非公開へ戻した回（作り直す前の版など）は、コメントを入れられない（403）ので飛ばす（2026-10-25）
    2026-11-22 本人「コメントの自動投稿は止めてほしい」：全チャンネルで入れない（COMMENTS_POST）"""
    if not COMMENTS_POST:
        return
    if not e.get("published") or state.get("comments_off") or e.get("privacy_now") != "public":
        return
    if not e.get("comment_id"):
        if not e.get("comment") or dry:
            return
        body = {"snippet": {"videoId": e["video_id"], "topLevelComment": {"snippet": {"textOriginal": e["comment"]}}}}
        r = json.load(api(ch, "POST", f"{API}/commentThreads?part=snippet", body, timeout=60))
        e["comment_id"], e["comment_at"] = r["id"], now().isoformat(timespec="seconds")
        print(f"  コメントを入れました：{e['work']}")
        return
    if e.get("comment_gone") or now() - ts(e["comment_at"]) > datetime.timedelta(days=7):
        return
    if not get(ch, f"{API}/commentThreads?part=id&id={e['comment_id']}").get("items"):
        e["comment_gone"] = now().isoformat(timespec="seconds")
        gone = state.setdefault("comment_gone", [])
        gone.append(e["work"])
        if len(gone) >= 2:
            state["comments_off"] = now().isoformat(timespec="seconds")
            print("  リンクつきのコメントが2本消されたので、このチャンネルはコメントをやめます（概要欄の1行目だけにする）")


def report(ch, vid, start, metrics, dims=None):
    q = {"ids": "channel==MINE", "startDate": start, "endDate": now().date().isoformat(), "metrics": metrics,
         "filters": f"video=={vid}"}
    if dims:
        q["dimensions"] = dims
    r = get(ch, ANA + "?" + urllib.parse.urlencode(q))
    cols = [c["name"] for c in r.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in r.get("rows", [])]


def numbers(ch, e, state):
    start = e["published_at"][:10]
    row = (report(ch, e["video_id"], start, "views,averageViewPercentage,averageViewDuration,subscribersGained") or [{}])[0]
    try:
        imp = (report(ch, e["video_id"], start, "videoThumbnailImpressions,videoThumbnailImpressionsClickRate") or [{}])[0]
        row.update(impressions=imp.get("videoThumbnailImpressions"), ctr=imp.get("videoThumbnailImpressionsClickRate"))
        state["ctr_api"] = True
    except urllib.error.HTTPError as err:
        state["ctr_api"] = f"取れない（{err.code}）{now().date()}"
    curve = report(ch, e["video_id"], start, "audienceWatchRatio", "elapsedVideoTimeRatio")
    row["直す所"] = fixes(curve, e.get("seconds") or 0)
    return row


def fixes(curve, sec):
    """設計書 §2「離脱の位置から台本を直す規則」に当てはめる（視聴維持のグラフ＝経過の割合ごとの、見ている人の割合）"""
    if not curve or not sec:
        return []
    pts = sorted((c["elapsedVideoTimeRatio"], c["audienceWatchRatio"]) for c in curve)
    at = lambda x: min(pts, key=lambda p: abs(p[0] - x))[1]
    out = []
    if at(30 / sec) < 0.7:
        out.append("最初の30秒で30%以上が離脱 → つかみの型を変える（ネタ帳の次の3本で別の型のつかみ）")
    if at(60 / sec) < 0.5:
        out.append("1分の時点で残りが50%未満 → 前置きをさらに短くし、1文目から本編の場面に入る")
    mid = [(pts[i][0], pts[i - 1][1] - pts[i][1]) for i in range(1, len(pts)) if 0.1 <= pts[i][0] <= 0.8]
    if mid:
        x, drop = max(mid, key=lambda p: p[1])
        if drop >= 0.08:
            out.append(f"{x:.0%}あたりで急に落ちる（{drop:.0%}）→ その章を後ろに回し、クイズか山場を手前に置く")
    if at(0.8) > 0 and (at(0.8) - at(0.98)) / at(0.8) > 0.3:
        out.append("最後の2割で多く離脱 → 締めを短くする（振り返りを1文に）")
    return out


def swap(ch, e, n, dry):
    """差し替え n 回目（1：タイトル2番目＋サムネB案、2：タイトル3番目。サムネC案は週報で作る）"""
    titles = e.get("titles") or []
    if len(titles) <= n:
        return f"タイトル案が{n + 1}つ目まで無いので差し替えませんでした"
    if dry:
        return f"（--dry）差し替え{n}回目：{titles[n]}"
    it = get(ch, f"{API}/videos?part=snippet&id={e['video_id']}")["items"][0]
    sn = {k: it["snippet"][k] for k in ("title", "description", "categoryId", "defaultLanguage", "defaultAudioLanguage")
          if k in it["snippet"]}  # 送らなかった項目は消えるので、今の値をそのまま送り返す
    sn.update(title=titles[n], tags=it["snippet"].get("tags", []))
    api(ch, "PUT", f"{API}/videos?part=snippet", {"id": e["video_id"], "snippet": sn}, timeout=60)
    note = f"タイトルを「{titles[n]}」に"
    tb = os.path.join(ROOT, "channels", ch, "videos", e["work"], "thumb_b.jpg")
    rb = os.path.join(ROOT, "history", ch, "rethumb", e["work"], "thumb_b.jpg")  # 上げた後に作り直したサムネ（retitle_psy.py）があれば、そちらの B案
    tb = rb if os.path.exists(rb) else tb
    if n == 1 and os.path.exists(tb):
        api(ch, "POST", f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={e['video_id']}",
            open(tb, "rb").read(), {"Content-Type": "image/jpeg"}, timeout=120)
        note += "、サムネをB案に"
    elif n == 1:
        note += "（サムネB案のファイルが見つからないのでサムネはそのまま。週報に出す）"
    e.setdefault("swaps", []).append({"日時": now().isoformat(timespec="seconds"), "内容": note})
    return note


def watch_numbers(ch, up, state, metrics, dry):
    for e in up:
        if not e.get("published") or e.get("missing"):
            continue
        age = now() - ts(e["published_at"])
        m = metrics.setdefault(e["work"], {"type": e.get("type"), "video_id": e["video_id"]})
        if age >= datetime.timedelta(days=7) and "h72" not in m:
            m["h72"] = {"飛ばした": "見張りが72時間の時点で見られなかった（7日の数字だけ取る）"}
        for key, h in (("h72", 72), ("d7", 24 * 7)):
            if age >= datetime.timedelta(hours=h) and key not in m:
                m[key] = numbers(ch, e, state)
                m[key]["取った日"] = now().date().isoformat()
                row, n_sw = m[key], len(e.get("swaps", []))
                row["再生（公開ページ）"] = e.get("views_now")
                ctr, imp = row.get("ctr"), row.get("impressions") or 0
                if ctr is not None:
                    if imp < IMP_LINE or ctr >= CTR_LINE:
                        continue
                    why = f"クリック率 {ctr}%（表示 {imp}）"
                else:  # クリック率は API に無い（2026-10-28 に公式の指標の一覧で確かめた）。同じ時点のほかの回の再生と比べる
                    if ch not in VIEWS_SWAP or row["再生（公開ページ）"] is None:
                        continue
                    base = [x[key]["再生（公開ページ）"] for w, x in metrics.items()
                            if w != e["work"] and x.get(key, {}).get("再生（公開ページ）") is not None]
                    if len(base) < 2:
                        row["差し替えの判定"] = "比べるほかの回が2本に届かない"
                        continue
                    mid = statistics.median(base)
                    row["差し替えの判定"] = f"再生 {row['再生（公開ページ）']}・ほかの回の真ん中 {mid}"
                    if row["再生（公開ページ）"] >= mid * VIEWS_LINE:
                        continue
                    why = row["差し替えの判定"]
                if key == "h72" and n_sw == 0 or key == "d7" and n_sw < 2:
                    m[key]["差し替え"] = swap(ch, e, n_sw + 1, dry)
                    print(f"  {e['work']}：{why} → {m[key]['差し替え']}")


def type_hold(ch, metrics):
    by = {}
    for w, m in sorted(metrics.items()):
        if "d7" in m and m["d7"].get("averageViewPercentage") is not None:
            by.setdefault(m.get("type"), []).append(m["d7"]["averageViewPercentage"])
    hold = {t: round(sum(v[-5:]) / 5, 1) for t, v in by.items() if len(v) >= 5 and sum(v[-5:]) / 5 < 30}
    jsave(hpath(ch, "type_hold.json"), hold)
    return hold


def every(ch):
    """長尺の公開の間隔（日）。profile.json の publish_every_days（仕事chは 2026-10-27 から2＝1日おき）。無ければ毎日"""
    return int(prof(ch, "publish_every_days", "PUBLISH_EVERY_DAYS", 1))


def weekdays(ch):
    """長尺を出す曜日（0＝月〜6＝日）。profile.json の publish_weekdays（心理学chは 2026-11-08 から週3本）。無ければ毎日"""
    w = jload(os.path.join(ROOT, "channels", ch, "profile.json"), {}).get("publish_weekdays")
    return sorted(set(w)) if w else list(range(7))


def gap_days(ch):
    """公開と公開のあいだのいちばん長い間隔（日）。publish_every_days と、曜日の決まりの大きい方（見張りの時間に使う）"""
    w = weekdays(ch)
    return max(every(ch), max((w[(i + 1) % len(w)] - w[i]) % 7 or 7 for i in range(len(w))))


def schedule_tomorrow(ch, up, dry, tom=None):
    """審査の後だけ：明日の公開予約が無ければ、在庫から1本を予約する（軸の型を先に。設計書 §2）
    間隔が2日以上のチャンネルは、前の公開（予約を含む）から間隔があく日だけ入れる
    tom を渡すと、その日の枠を見る（--ahead で明日より先の日も予約する。文の「明日」はその日のこと）"""
    tom = tom or (now() + datetime.timedelta(days=1)).date()
    days = [d.date() for d in (ts(e.get("publish_at")) or ts(e.get("published_at")) for e in up if not e.get("missing")) if d]
    if tom.weekday() not in weekdays(ch):
        return None if tom in days else f"明日は公開しない曜日（{'月火水木金土日'[tom.weekday()]}）"
    if any(abs((tom - d).days) < every(ch) for d in days):
        return None if tom in days else f"明日は公開しない日（{every(ch)}日に1本）"
    axis = [t.strip() for t in (os.environ.get("AXIS_TYPES") or "").split(",") if t.strip()]
    pool = [e for e in up if not e.get("published") and not e.get("missing") and not e.get("publish_at")
            and e.get("privacy_now") == "private"]
    # 日付が中身に出る回（spi：pick_neta_spi.py が history/<ch>/pub_plan.json に公開日 pub_date と出してよい期間 window を書く）は、
    # 公開日より前には出さず、期間を過ぎたら出さない。公開日がちょうど明日の回を先にする（2026-10-29）
    plan = jload(hpath(ch, "pub_plan.json"), {})
    pp = lambda e: plan.get(e.get("work")) or {}
    t = tom.isoformat()
    pool = [e for e in pool if not pp(e).get("pub_date") or pp(e)["pub_date"] <= t <= (pp(e).get("window") or [t, t])[1]]
    if not pool:
        return "在庫が無いので明日の予約を入れられません（日付のある回は、公開日の前と期間の後には入れない）"
    pool.sort(key=lambda e: (pp(e).get("pub_date") != t, (pp(e).get("window") or ["", "9999"])[1],
                             0 if (e.get("type") or "")[:1] in axis or e.get("type") in axis else 1, e.get("uploaded_at", "")))
    e = pool[0]
    hh, mm = prof(ch, "publish_time", "PUBLISH_TIME", "19:00").split(":")
    at = datetime.datetime.combine(tom, datetime.time(int(hh), int(mm)), JST)
    # 手元で作っている回のために空けておく枠（profile.json の reserved_slots。種類ごとのチャンネルと同じ。spi 002 酉の市 2026-10-29）
    if f"{tom.isoformat()}T{hh}:{mm}" in (jload(os.path.join(ROOT, "channels", ch, "profile.json"), {}).get("reserved_slots") or []):
        return f"明日 {hh}:{mm} は手元で作っている回のために空けてある枠（profile.json の reserved_slots）"
    long = ustore.kind_of(e) == "long"
    same = day_slots.same_day_longs(ch, at, skip_vid=e["video_id"]) if long else []
    if same:  # 横は同じ日に1本まで（2026-12-02）。--ahead と --book は、次の日の判定へ進む
        return f"{e['work']} は予約しません（{tom:%m/%d} には横がもうあります：{same[0][1]} {same[0][0]:%H:%M}。day_slots.py）"
    hits = day_slots.near(ch, at, skip_vid=e["video_id"], long=long)
    if hits and not long:  # ショートは、ほかのショートと6時間・横と3時間あかなければ入れない（2026-11-28）
        return f"{e['work']} は予約しません（{hits[0][1]} {hits[0][0]:%m/%d %H:%M} と近すぎます。day_slots.py）"
    warn = "".join(f"（注意：{w} {t:%m/%d %H:%M} と3時間あいていません。day_slots.py）" for t, w in hits[:1])
    if dry:
        return f"（--dry）{e['work']} を {at.isoformat()} に予約する{warn}"
    st = {"privacyStatus": "private", "publishAt": at.isoformat(), "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
              "embeddable": True, "publicStatsViewable": True}  # 送らないと予約の時にオフに戻る（2026-10-28 002 で起きた）
    api(ch, "PUT", f"{API}/videos?part=status", {"id": e["video_id"], "status": st}, timeout=60)
    day_slots.remember(ch, e["video_id"], at, long)
    e["publish_at"] = at.isoformat()
    return f"{e['work']} を {at.strftime('%m/%d %H:%M')} に予約しました{warn}"


HOLD_RELEASE = datetime.timedelta(hours=14)  # 取っておいた枠は、公開の14時間前（前の日の 18:07 の実行）になっても回が無ければ、ほかの在庫に返す


def win_days(x):
    """公開の窓（publish_from〜publish_until）の日の並び。窓が無い・読めない時は空"""
    try:
        lo = datetime.date.fromisoformat(x["publish_from"])
        hi = datetime.date.fromisoformat(x.get("publish_until") or x["publish_from"])
    except (KeyError, TypeError, ValueError):
        return []
    return [lo + datetime.timedelta(days=i) for i in range(max(0, min((hi - lo).days, 13)) + 1)]


def held_slots(ch, live, skip=()):
    """公開する日が決まっているネタ（ネタ帳.json の rows の publish_from〜publish_until）のために取っておく枠 {"2026-12-30T07:00": "N031"}。
    2026-12-22 本人「年越しそばの回が大晦日に間に合うようにして」：見張りは7日先まで在庫を詰めるので、取っておかないと窓の日の枠が先に埋まる。
    その回がもう予約・公開されていれば取らない（skip はこの実行で予約した分）。公開まで HOLD_RELEASE を切った枠は返す"""
    out = {}
    for r in jload(os.path.join(ROOT, "channels", ch, "ネタ帳.json"), {}).get("rows") or []:
        if not r.get("publish_from") or r.get("id") in skip:
            continue
        if any(e.get("neta_id") == r["id"] and (e.get("publish_at") or e.get("published")) for e in live):
            continue
        for d in win_days(r):
            at = day_slots.at_of(d, r.get("publish_time") or "07:00")
            if at - now() > HOLD_RELEASE:
                out.setdefault(at.strftime("%Y-%m-%dT%H:%M"), r["id"])
    return out


def schedule_tomorrow_kinds(ch, up, dry, tom=None):
    """種類ごとのチャンネル：明日の公開の枠のうち、予約が入っていない枠に、種類ごとの在庫から1本ずつ予約する。
    ・枠：kinds.<種類>.slots（日本時間 "18:00" の並び）。ショートは在庫が extra_min_stock 本以上たまっている日だけ extra_slot（昼）も使う
    ・横動画：every_days 日おき（前の公開・予約から every_days 日あく日だけ）。同じ日に横動画は1本まで
    ・start_date より前の日には入れない（手で作った回が先に予約している期間を空けるため）。reserved_slots（"2026-11-01T18:00"）には入れない
    ・手で上げた分も含めて、もう予約が入っている時刻には入れない"""
    ks = jload(os.path.join(ROOT, "channels", ch, "profile.json"), {}).get("kinds") or {}
    pf = jload(os.path.join(ROOT, "channels", ch, "profile.json"), {})
    tom = tom or (now() + datetime.timedelta(days=1)).date()
    live = [e for e in up if not e.get("missing") and not e.get("retired")]
    taken = {t.strftime("%Y-%m-%dT%H:%M") for t in (ts(e.get("publish_at")) or ts(e.get("published_at")) for e in live) if t}
    taken |= set(pf.get("reserved_slots") or [])
    rows = day_slots.booked(ch) if ch in day_slots.PLAN else None
    new_ats = []  # この実行で入れた予約（記録への書き込みは後なので、間をあける判定に足す）
    out = []
    dry_done = set()  # --dry で「予約する」と出した、公開の窓つきの回（取っておく枠の判定に使う）
    for kind, kc in ks.items():
        if kc.get("start_date") and tom.isoformat() < kc["start_date"]:
            out.append(f"{kind}：{kc['start_date']} より前なので入れない")
            continue
        if tom.weekday() not in (kc.get("weekdays") or range(7)):
            out.append(f"{kind}：明日は公開しない曜日")
            continue
        every = int(kc.get("every_days") or 1)
        days = [t.date() for t in (ts(e.get("publish_at")) or ts(e.get("published_at")) for e in live if ustore.kind_of(e) == kind) if t]
        if every > 1 and any(abs((tom - d).days) < every for d in days):
            out.append(f"{kind}：明日は公開しない日（{every}日に1本）")
            continue
        pool = [e for e in live if ustore.kind_of(e) == kind and not e.get("published") and not e.get("publish_at")
                and e.get("privacy_now") == "private"]
        pool.sort(key=lambda e: e.get("uploaded_at", ""))

        def put(e, at):
            if dry:
                out.append(f"（--dry）{e['work']} を {at.isoformat()} に予約する")
                dry_done.add(e.get("neta_id"))
            else:
                st = {"privacyStatus": "private", "publishAt": at.isoformat(), "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
                      "embeddable": True, "publicStatsViewable": True}  # 送らないと予約の時にオフに戻る（2026-10-28 002 で起きた）
                api(ch, "PUT", f"{API}/videos?part=status", {"id": e["video_id"], "status": st}, timeout=60)
                day_slots.remember(ch, e["video_id"], at, kind == "long")
                e["publish_at"] = at.isoformat()
                out.append(f"{e['work']} を {at.strftime('%m/%d %H:%M')} に予約しました")
            taken.add(at.strftime("%Y-%m-%dT%H:%M"))
            new_ats.append((at, kind == "long"))

        hold = {}
        if kind == "short" and rows is not None:
            # 公開する日が決まっている回（記録の publish_from〜publish_until。upload_nihongi_auto.py がネタ帳から写す）：窓の日までは予約しない。
            # 窓の日は、取っておいた枠 → その日のほかの枠 → 窓の最後の日だけ 6〜21時の毎時、の順に、間（6時間・横と3時間）があく最初の時刻へ入れる。
            # 窓を過ぎても入れられなかった回は、ふつうの在庫に戻る（2026-12-22）
            wait = [e for e in pool if win_days(e) and tom <= win_days(e)[-1]]
            pool = [e for e in pool if e not in wait]
            for e in wait:
                days_ = win_days(e)
                if tom not in days_:
                    continue
                hms = [e.get("publish_time") or "07:00"] + day_slots.short_times(ch, tom, rows=rows)
                if tom == days_[-1]:
                    hms += [f"{h:02d}:00" for h in range(6, 22)]
                for x in dict.fromkeys(hms):
                    at = day_slots.at_of(tom, x)
                    if f"{tom.isoformat()}T{x}" not in taken and at - now() > datetime.timedelta(hours=1) \
                            and day_slots.gap_ok(ch, at, extra=new_ats, rows=rows):
                        put(e, at)
                        break
                else:
                    out.append(f"{kind}：{e['work']}（公開の窓 {days_[0]}〜{days_[-1]}）は {tom} に入れられる時刻が無い")
            hold = held_slots(ch, live, skip=dry_done)
        slots = list(kc.get("slots") or [prof(ch, "publish_time", "PUBLISH_TIME", "19:00")])
        extra = kc.get("extra_slot")
        if kind == "short" and rows is not None:
            # 2026-11-04〜 本人「1日2本なら昼と夜、3本なら朝昼夜」：ショートの枠は day_slots.py の PLAN（横の日と無い日で変わる）
            slots = day_slots.short_times(ch, tom, rows=rows)
            extra = day_slots.PLAN[ch].get("extra_on" if day_slots.long_day(ch, tom, rows) else "extra_off")
        free = [x for x in slots if f"{tom.isoformat()}T{x}" not in taken]
        kept = [x for x in free if f"{tom.isoformat()}T{x}" in hold]
        if kept:
            out.append(f"{kind}：{tom} {'・'.join(kept)} は {'・'.join(hold[f'{tom.isoformat()}T{x}'] for x in kept)} の回のために取っておく")
            free = [x for x in free if x not in kept]
        if extra and extra not in free and f"{tom.isoformat()}T{extra}" not in taken and f"{tom.isoformat()}T{extra}" not in hold \
                and len(pool) - len(free) >= int(kc.get("extra_min_stock") or 99):
            free.insert(0, extra)  # 在庫があふれそうな日だけ、枠を1つ足す
        if kind == "long" and free:  # 横は同じ日に1本まで（2026-12-02）。手で上げた分・もう片方の機械の分（YouTube）も数える
            same = day_slots.same_day_longs(ch, day_slots.at_of(tom, free[0]), extra=new_ats)
            if same:
                out.append(f"{kind}：同じ日に横がもうあるので入れない（{same[0][1]} {same[0][0]:%m/%d %H:%M}）")
                continue
            free = free[:1]
        if rows is not None:
            ok = [x for x in free if day_slots.gap_ok(ch, day_slots.at_of(tom, x), extra=new_ats, rows=rows, long=kind == "long")]
            if kind != "long":
                if len(ok) < len(free):
                    out.append(f"{kind}：{'・'.join(x for x in free if x not in ok)} は近くに別の公開があるので入れない（ショートどうしは6時間・横とは3時間）")
                free = ok
            elif len(ok) < len(free):
                out.append(f"{kind}：注意 {'・'.join(x for x in free if x not in ok)} は前後3時間に別の公開があります（横は時刻を動かさない）")
        if not free:
            out.append(f"{kind}：明日の枠は全部入っている")
            continue
        if not pool:
            out.append(f"{kind}：在庫が無いので明日の予約を入れられません")
            continue
        for x in free:
            if not pool:
                out.append(f"{kind}：{x} の枠は在庫が足りず空き")
                break
            e = pool.pop(0)
            hh, mm = x.split(":")
            at = datetime.datetime.combine(tom, datetime.time(int(hh), int(mm)), JST)
            # この種類の中で先に入れた予約とも比べる（上の ok は入れる前の判定）
            if kind != "long" and rows is not None and not day_slots.gap_ok(ch, at, extra=new_ats, rows=rows):
                pool.insert(0, e)
                out.append(f"{kind}：{x} は、いま入れた予約と近すぎるので入れない")
                continue
            put(e, at)
    return "／".join(out) or None


def schedule_teasers(ch, up, dry):
    """予告の公開を、長尺の公開（予約を含む）の TEASER_AFTER 分後に予約する。
    その時刻がもう過ぎた（30分を切った）時は、次の日の同じ時刻にする。予告どうしは同じ日に重ねない"""
    p = hpath(ch, "teasers.json")
    tz = jload(p, {})
    by = {e.get("video_id"): e for e in up if not e.get("missing")}
    used = {ts(t["publish_at"]).date() for t in tz.values() if t.get("publish_at")}
    new_ats = []
    out = []
    for w, t in tz.items():
        e = by.get(t.get("long_id"))
        base = e and (ts(e.get("publish_at")) or ts(e.get("published_at")))
        if t.get("publish_at") or not base:
            continue
        at = (base + datetime.timedelta(minutes=TEASER_AFTER)).replace(second=0, microsecond=0)
        while at < now() + datetime.timedelta(minutes=30) or at.date() in used \
                or not day_slots.gap_ok(ch, at, skip_vid=t.get("video_id"), extra=new_ats):
            at += datetime.timedelta(days=1)  # 予告はショート。ほかのショートと6時間・横と3時間あかなければ次の日（day_slots.py）
        used.add(at.date())
        new_ats.append(at)
        if dry:
            out.append(f"（--dry）{w} の予告を {at.strftime('%m/%d %H:%M')} に予約する")
            continue
        st = {"privacyStatus": "private", "publishAt": at.isoformat(), "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
              "embeddable": True, "publicStatsViewable": True}  # 送らないと予約の時にオフに戻る（2026-10-28 002 で起きた）
        try:
            api(ch, "PUT", f"{API}/videos?part=status", {"id": t["video_id"], "status": st}, timeout=60)
        except urllib.error.HTTPError as err:  # 予告が予約できなくても、本編の見張りは止めない
            t["予約の失敗"] = f"{err.code} {now().isoformat(timespec='seconds')}"
            out.append(f"{w} の予告を予約できませんでした（{err.code}）")
            continue
        day_slots.remember(ch, t["video_id"], at)
        t["publish_at"] = at.isoformat()
        out.append(f"{w} の予告を {at.strftime('%m/%d %H:%M')} に予約しました")
    if tz and not dry:
        jsave(p, tz)
    return out or None


def move(spec, dry):
    """予約を指定の時刻へ移す（本人の指示で、決まりの枠や期間の外に出す時。手で動かす見張りの move 入力）。
    spec＝「チャンネル:作業フォルダの名前@2026-10-30T18:00」（日本時間）。2026-10-30 本人「10月30日に横動画載せて」"""
    ch, rest = spec.split(":", 1)
    if ch in RETIRED_CHANNELS:
        print(f"{ch}: 自動運用を停止しています")
        return
    work, when = rest.rsplit("@", 1)
    at = datetime.datetime.fromisoformat(when).replace(tzinfo=JST)
    if at <= now() + datetime.timedelta(minutes=30):
        raise SystemExit(f"{spec}：30分より先の時刻にしてください")
    up = ustore.load(ch)
    e = next((x for x in up if x.get("work") == work and not x.get("missing")), None)
    if not e or e.get("published"):
        raise SystemExit(f"{spec}：上げた回に無いか、もう公開されています")
    long = ustore.kind_of(e) == "long"
    if long:  # 手で移す時も、横は同じ日に1本まで（2026-12-02）
        day_slots.check_long_day(ch, at, skip_vid=e["video_id"])
    if not long:  # 手で移す時も、ショートは6時間あける（2026-11-28）
        day_slots.check(ch, at, skip_vid=e["video_id"])
    for t, w in day_slots.near(ch, at, skip_vid=e["video_id"], long=long)[:1]:
        print(f"（注意）{w}（{t:%m/%d %H:%M}）と3時間あいていません。day_slots.py")
    if dry:
        print(f"（--dry）{ch} {work} を {at.isoformat()} へ移す（今は {e.get('publish_at')}）")
        return
    st = {"privacyStatus": "private", "publishAt": at.isoformat(), "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
          "embeddable": True, "publicStatsViewable": True}  # 送らないと予約の時にオフに戻る（2026-10-28 002 で起きた）
    api(ch, "PUT", f"{API}/videos?part=status", {"id": e["video_id"], "status": st}, timeout=60)
    day_slots.remember(ch, e["video_id"], at, long)
    print(f"{ch} {work} の予約を {e.get('publish_at')} → {at.isoformat()} に移しました")
    e["publish_at"] = at.isoformat()
    ustore.save(ch, up)


def book(spec, dry, days=21):
    """上げたばかりの回に、すぐ公開の予約を入れる（spi 2026-10-30。予告・切り出しのショートは本編の公開の日が要るので、見張りの 12:07 を待たない。
    絵はアップの後に消すので、ショートは本編と同じ実行の中でしか作れない）。spec＝「チャンネル:作業フォルダの名前」。
    明日から近い日へ順に、見張りと同じ決まり（schedule_tomorrow：曜日・公開日と期間・空けておく枠）で在庫を予約し、この回に入ったら止める。
    days 日先まで入らなければ、予約なしのまま（見張りが後で入れる。ショートは solo だけになる）"""
    ch, work = spec.split(":", 1)
    if ch in RETIRED_CHANNELS:
        print(f"{ch}: 自動運用を停止しています")
        return
    up = ustore.load(ch)
    me = lambda: next((e for e in up if e.get("work") == work and not e.get("missing")), None)
    try:
        refresh(ch, up)
        if not me():
            raise SystemExit(f"{spec}：上げた回の記録にありません")
        for i in range(1, days + 1):
            if me().get("publish_at") or me().get("published"):
                break
            d = (now() + datetime.timedelta(days=i)).date()
            r = schedule_tomorrow(ch, up, dry, d)
            if r and ("しました" in r or "--dry" in r):
                print(f"{d:%m/%d}：{r}")
    finally:
        ustore.save(ch, up)
    print(f"{work}：" + (f"{me().get('publish_at')} に予約が入っています" if me().get("publish_at") else f"{days}日先までに入れられる日がありませんでした（予約なし）"))


def watch_channel(ch, dry, ahead=1):
    if ch in RETIRED_CHANNELS:
        return
    st_p, me_p = hpath(ch, "watch.json"), hpath(ch, "metrics.json")
    up, state, metrics = ustore.load(ch), jload(st_p, {}), jload(me_p, {})  # 記録が複数のファイルに分かれているチャンネルは、つなげて読む
    if not isinstance(metrics, dict):
        # 日本紀・おきぬの metrics.json は、手で作った頃の stats_<ch>.py が書く一覧の形。読むだけにして、見張りの数字は別のファイルに書く
        # （一覧のまま setdefault して落ち、明日の予約の手前で止まっていた。2026-10-29）
        me_p = hpath(ch, "metrics_auto.json")
        metrics = jload(me_p, {})
    KS = jload(os.path.join(ROOT, "channels", ch, "profile.json"), {}).get("kinds")
    when = now().strftime("%m/%d %H:%M")
    if not up:
        print(f"{ch}：まだ上げた動画がありません")
        return
    try:
        refresh(ch, up)
        for e in up:
            try:
                comment(ch, e, state, dry)
            except urllib.error.HTTPError as err:  # コメントで断られても、数字と明日の予約は止めない
                e["comment_error"] = f"{err.code} {now().isoformat(timespec='seconds')}"
                print(f"  コメントを入れられませんでした（{err.code}）：{e['work']}")
        watch_numbers(ch, up, state, metrics, dry)
        state["type_hold"] = type_hold(ch, metrics)
        if prof(ch, "stock_phase", "STOCK_PHASE", "pre") == "post" and ch not in WATCH_ONLY:
            sched = schedule_tomorrow_kinds if KS else schedule_tomorrow
            state["予約"] = sched(ch, up, dry)
            # 明日より先の日も、近い日から順に予約する（2026-10-30 本人「予約しておいて」。上げた回が予約なしのまま司令室に並ばないように）
            later = []
            for i in range(1, ahead):
                d = (now() + datetime.timedelta(days=1 + i)).date()
                r = sched(ch, up, dry, d)
                later += [f"{d:%m/%d}：{x}" for x in (r or "").split("／") if "しました" in x or "--dry" in x]
            state["先の予約"] = later or None
            state["予告の予約"] = schedule_teasers(ch, up, dry)
    finally:  # 途中で落ちても、読めた分は残す
        ustore.save(ch, up)
        jsave(me_p, metrics)
    live = [e for e in up if not e.get("missing")]
    started = any(e.get("published") or e.get("publish_at") for e in live)  # 公開を始めた後だけ、公開の見張りをする
    n_stock = sum(1 for e in live if not e.get("published"))
    state.update(在庫=n_stock, 最後の見張り=now().isoformat(timespec="seconds"))
    if started and ch not in WATCH_ONLY and KS:
        # 種類ごとのチャンネル：在庫0・公開が止まっている・明後日の予約が無い、を種類ごとに見る（横動画は every_days 日おきなので間隔が長い）
        for k, kc in KS.items():
            if kc.get("make") is False:  # 作るのをやめた種類（2026-11-22 日本紀のショート）。作り置きは予約して出し切るが、在庫0・公開の間隔・予約なしの Issue は出さない
                continue
            lk = [e for e in live if ustore.kind_of(e) == k]
            ns = sum(1 for e in lk if not e.get("published"))
            if ns == 0 and kc.get("start_date", "") <= now().date().isoformat():
                issue(f"【止まりました】{ch}：{k}の在庫が0本", f"{when} {k} の在庫（上げて、まだ公開していない動画）が0本です")
            every_k = int(kc.get("every_days") or 1)
            lastk = max((ts(e["published_at"]) for e in lk if e.get("published_at")), default=None)
            gapk = 26 + 24 * (every_k - 1)
            if lastk and now() - lastk > datetime.timedelta(hours=gapk) and kc.get("start_date", "") <= now().date().isoformat():
                issue(f"【止まりました】{ch}：{k}が{gapk}時間公開がない", f"{when} 最後の{k}の公開：{lastk.strftime('%m/%d %H:%M')}")
            day2 = (now() + datetime.timedelta(days=2)).date()
            span2 = {day2 + datetime.timedelta(days=i) for i in range(every_k)}
            has2k = any(ts(e.get("publish_at")) and ts(e["publish_at"]).date() in span2 for e in lk)
            state.setdefault("明後日の予約", {})
            if not isinstance(state["明後日の予約"], dict):
                state["明後日の予約"] = {}
            state["明後日の予約"][k] = "あり" if has2k else f"なし（{day2}）"
            if not has2k and now().weekday() == 0 and kc.get("start_date", "") <= now().date().isoformat():
                issue(f"【止まりました】{ch}：{k}の明後日の公開予約がない", f"{when} {day2} に公開予定の{k}がありません")
    elif started and ch not in WATCH_ONLY:
        if n_stock == 0:
            issue(f"【止まりました】{ch}：在庫が0本", f"{when} 在庫（上げて、まだ公開していない動画）が0本です")
        last = max((ts(e["published_at"]) for e in live if e.get("published_at")), default=None)
        gap = 26 + 24 * (gap_days(ch) - 1)  # 1日おきのチャンネル・休みの曜日の次は50時間
        if last and now() - last > datetime.timedelta(hours=gap):
            issue(f"【止まりました】{ch}：{gap}時間公開がない", f"{when} 最後の公開：{last.strftime('%m/%d %H:%M')}")
        day2 = (now() + datetime.timedelta(days=2)).date()
        span = {day2 + datetime.timedelta(days=i) for i in range(gap_days(ch))}  # 1日おき・休みの曜日なら明後日か、その次の日にあればよい
        has2 = any(ts(e.get("publish_at")) and ts(e["publish_at"]).date() in span for e in live)
        state["明後日の予約"] = "あり" if has2 else f"なし（{day2}）"
        if not has2 and now().weekday() == 0:
            issue(f"【止まりました】{ch}：明後日の公開予約がない", f"{when} {day2} に公開予定の動画がありません。週報の「今週やること」の予約をしてください")
    off = [e["work"] for e in live if e.get("published") and e.get("synthetic_on") is False]
    state["AIの申告がオフ"] = off  # 週報の「今週やること」に出す（設計書 §5⑪）
    jsave(st_p, state)
    print(f"{ch}：在庫 {n_stock}本・公開済み {sum(1 for e in live if e.get('published'))}本・コメントをやめた {bool(state.get('comments_off'))}")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("chs", nargs="+", choices=["job", "spi", "psy", "nihongi", "okinu"])
    a.add_argument("--dry", action="store_true")
    a.add_argument("--ahead", type=int, default=1, help="明日から何日先まで予約するか（1＝明日だけ）")
    a.add_argument("--move", default="", help="予約を移す「ch:作業フォルダ@YYYY-MM-DDTHH:MM」（空白で区切って複数）")
    a.add_argument("--book", default="", help="上げたばかりの回だけ予約して終える「ch:作業フォルダ」（run_daily.py が本編を上げた直後に使う）")
    a = a.parse_args()
    os.environ["TZ"] = "Asia/Tokyo"
    if a.book:
        book(a.book, a.dry)
        return
    channels = [ch for ch in a.chs if ch not in RETIRED_CHANNELS]
    if not channels and not a.move:
        print("対象チャンネルの自動運用を停止しています")
        return
    hb_p = os.path.join(ROOT, "history", "heartbeat.json")
    when = now().strftime("%m/%d %H:%M")
    failed = False
    for spec in a.move.split():  # 見張りの前に移す（空いた枠に、このあと見張りが在庫を入れられるように）
        move(spec, a.dry)
    for ch in channels:
        try:
            watch_channel(ch, a.dry, a.ahead)
        except SystemExit as e:  # ログインが切れた（yt_auth.py が止めた）など
            failed = True
            issue(f"【止まりました】{ch}：YouTube のログインが切れた", f"{when} 見張り：{e}")
        except Exception as e:
            failed = True
            issue(f"【止まりました】{ch}：見張りで止まりました", f"{when} {type(e).__name__}：{e}\n{traceback.format_exc()[-600:]}")
        hb = jload(hb_p, {})
        if hb.get(f"daily_{ch}") and stale(hb, f"daily_{ch}", 26):
            issue(f"【止まりました】{ch}：毎日の実行が26時間ない", f"{when} 最後の毎日の実行：{hb.get(f'daily_{ch}')}")
    hb = jload(hb_p, {})
    if hb.get("weekly") and stale(hb, "weekly", 24 * 8):
        issue("【止まりました】週報：8日動いていません", f"{when} 最後の週報：{hb.get('weekly')}")
    hb["watch"] = now().isoformat(timespec="seconds")
    jsave(hb_p, hb)
    ping("HC_WATCH", "/fail" if failed else "")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
