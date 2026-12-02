# -*- coding: utf-8 -*-
"""Sequence tự động: gửi email theo lịch, tạo việc kết bạn LinkedIn, đọc reply qua Gmail, báo cáo tuần."""
import datetime as dt
import email
import imaplib
import json
import re
import smtplib
import time
from email.message import EmailMessage
from email.utils import make_msgid

import pandas as pd

import core
import store
from config import get

GMAIL = get("GMAIL_ADDRESS")
GMAIL_PW = get("GMAIL_APP_PASSWORD")

DEFAULT_EMAIL = """Hi {ten},

Bich here from High Five (www.highfive.global) — we help all tech talents connect with global companies.

We're hiring a {vi_tri} for our client, and your background as {chuc_danh} looks like a strong match.

Quick details:
- Location / work mode: …
- Salary: …
- Contract: …
- Interview rounds: …

Open to a quick chat?"""
DEFAULT_CONNECT = ("Hi {ten}, Bich here from High Five — we connect tech talents with global companies. "
                   "I'm hiring a {vi_tri} and your profile stood out. Would love to connect!")
DEFAULT_FU1 = "Hi {ten}, just bumping this up in case it got buried. Would you be open to a quick 10-minute chat this week?"
DEFAULT_FU2 = ("Hi {ten}, one more thing worth sharing: this {vi_tri} role offers a strong package and an international team. "
               "If you're open to exploring, I can send the full details. Would that be helpful?")
DEFAULT_FU3 = ("Hi {ten}, I'll close the loop for now. If the timing isn't right, happy to keep you in mind for future roles — "
               "and if you know someone who might be a fit, I'd really appreciate an intro. Best, Bich")

# 4 bước như Juicebox. Bước 1 gồm 2 kênh: kết bạn LinkedIn + email giới thiệu.
STEP_NAMES = {1: "Bước 1 – Giới thiệu", 2: "Bước 2 – Nhắc lại", 3: "Bước 3 – Điểm hấp dẫn", 4: "Bước 4 – Chào kết thúc"}


def default_sequence(role, ai=None):
    ai = ai or {}
    return [
        {"step": 1, "day": 0, "channel": "linkedin", "when": "always", "subject": "",
         "body": (ai.get("connect") or DEFAULT_CONNECT)[:290]},
        {"step": 1, "day": 0, "channel": "email", "when": "has_email",
         "subject": ai.get("subject") or f"{role} opportunity – High Five", "body": ai.get("email") or DEFAULT_EMAIL},
        {"step": 2, "day": 3, "channel": "email", "when": "has_email", "subject": "", "body": ai.get("fu1") or DEFAULT_FU1},
        {"step": 3, "day": 7, "channel": "email", "when": "has_email", "subject": "", "body": ai.get("fu2") or DEFAULT_FU2},
        {"step": 4, "day": 14, "channel": "email", "when": "has_email", "subject": "", "body": ai.get("fu3") or DEFAULT_FU3},
    ]


class _Safe(dict):
    def __missing__(self, k):
        return "{" + k + "}"


def fill(tpl, row, role):
    name = str(row.get("name") or "").replace("*", "").strip()
    first = name.split()[0] if name else "there"
    title = str(row.get("title") or "").split(" – ")[0] or "an engineer"
    return (tpl or "").format_map(_Safe(ten=first, chuc_danh=title, vi_tri=role))


def first_email(row):
    return next((e.strip() for e in str(row.get("email") or "").split(",") if core.good_email(e.strip())), "")


def send_email(to, subject, body, reply_to_id=None):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = GMAIL, to, subject
    mid = make_msgid(domain=GMAIL.split("@")[-1] if GMAIL else "highfive.global")
    msg["Message-ID"] = mid
    if reply_to_id:
        msg["In-Reply-To"] = reply_to_id
        msg["References"] = reply_to_id
    msg.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as srv:
        srv.login(GMAIL, GMAIL_PW)
        srv.send_message(msg)
    return mid


# ------------------------------------------------------------ chạy sequence --
def run_due(say=print, max_send=20, sleep=2):
    """Xử lý các bước đến hạn. Email: gửi luôn. LinkedIn: tạo việc trong danh sách 'Việc hôm nay'."""
    now = store.now()
    df = store.get_cands(stages=store.ACTIVE_STAGES)
    if df.empty:
        return {"sent": 0, "tasks": 0}
    df = df[(df["seq_active"] == True) & (df["next_at"].notna())]  # noqa: E712
    df = df[pd.to_datetime(df["next_at"]) <= now]
    cap = int(store.get_setting("max_email_day") or 40)
    sent_today = store.count_events_today("email_sent")
    sent = tasks = 0
    jobs = {}
    for _, row in df.iterrows():
        jid = int(row["job_id"])
        if jid not in jobs:
            jobs[jid] = store.get_job(jid)
        job = jobs[jid]
        if not job or job["status"] != "open":
            continue
        seq = job["seq"] or default_sequence(job["name"])
        role = (job["crit"].get("titles") or [job["name"]])[0]
        step_i = int(row["next_step"] or 0)
        cid = int(row["id"])
        changed = {}
        emailed = False
        while step_i < len(seq):
            st = seq[step_i]
            due = pd.to_datetime(row["approved_at"] or now) + pd.Timedelta(days=int(st.get("day", 0)))
            if due > now:
                break
            to = first_email(row)
            if st.get("when") == "has_email" and not to:
                step_i += 1
                continue
            if st.get("when") == "no_email" and to:
                step_i += 1
                continue
            if st["channel"] == "email":
                if not (GMAIL and GMAIL_PW and to):
                    step_i += 1
                    continue
                if sent_today >= cap or sent >= max_send:
                    break
                first = not row["first_msgid"]
                subj = fill(st.get("subject") or "", row, role) if first else ("Re: " + (row["subject"] or role))
                try:
                    mid = send_email(to, subj, fill(st["body"], row, role),
                                     None if first else row["first_msgid"])
                except Exception as e:
                    say(f"⚠️ Gửi email cho {row['name']} lỗi: {e}")
                    break
                if first:
                    changed.update(first_msgid=mid, subject=subj)
                    row["first_msgid"], row["subject"] = mid, subj
                store.log(jid, cid, "email_sent", "email", int(st.get("step") or step_i + 1), {"to": to, "followup": not first})
                sent += 1
                sent_today += 1
                time.sleep(sleep)
                step_i += 1
                emailed = True
                break                                  # mỗi lần chạy tối đa 1 email / người (không dồn email)
            elif st["channel"] == "linkedin":
                if "linkedin.com/in/" in str(row["link"] or ""):
                    changed.update(task=fill(st["body"], row, role)[:300], task_at=now)
                    store.log(jid, cid, "li_task", "linkedin", int(st.get("step") or step_i + 1))
                    tasks += 1
            step_i += 1
        nxt = None
        base = pd.to_datetime(row["approved_at"] or now)
        if step_i < len(seq):
            nxt = (base + pd.Timedelta(days=int(seq[step_i].get("day", 0)))).to_pydatetime()
            if emailed:                            # 2 email liên tiếp cách nhau ít nhất 2 ngày
                nxt = max(nxt, now + dt.timedelta(days=2))
            if nxt <= now:                         # bị chặn (hết hạn mức/lỗi) -> thử lại sau 1 giờ
                nxt = now + dt.timedelta(hours=1)
        acted = bool(changed) or step_i != int(row["next_step"] or 0)
        upd = dict(next_step=step_i, next_at=nxt, seq_active=step_i < len(seq), **changed)
        if acted and row["stage"] == "Đã duyệt" and (changed.get("task") or changed.get("first_msgid")):
            upd["stage"] = "Đang liên hệ"
        store.update_cand(cid, **upd)
    say(f"📧 Đã gửi {sent} email · 🔗 {tasks} việc kết bạn LinkedIn mới")
    return {"sent": sent, "tasks": tasks}


def done_task(cid, sent=True):
    df = store.get_cands(ids=[cid])
    if df.empty:
        return
    row = df.iloc[0]
    store.update_cand(cid, task=None)
    store.log(int(row["job_id"]), cid, "connect_sent" if sent else "li_skipped", "linkedin")


# ------------------------------------------------------------- đọc reply -----
def _body(msg):
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get("Content-Disposition"):
                return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "ignore")
        return ""
    return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "ignore")


def classify_reply(text):
    if not core.GEMINI_KEY:
        low = text.lower()
        if re.search(r"not interested|no thanks|không quan tâm|unsubscribe|remove me|not looking", low):
            return "Không quan tâm", "Từ chối"
        if re.search(r"interested|sure|yes|let'?s|happy to|available|cv|resume|quan tâm|ok\b", low):
            return "Quan tâm", "Có vẻ quan tâm"
        return "Đã reply", ""
    try:
        r = core.gemini(f"""Phân loại email trả lời của ứng viên với lời mời tuyển dụng.
Trả JSON {{"label": "interested" | "not_interested" | "other", "tom_tat": "tóm tắt tiếng Việt tối đa 15 từ"}}
EMAIL: {text[:2000]}""")
        lab = {"interested": "Quan tâm", "not_interested": "Không quan tâm"}.get(r.get("label"), "Đã reply")
        return lab, r.get("tom_tat", "")
    except Exception:
        return "Đã reply", ""


def check_replies(say=print):
    if not (GMAIL and GMAIL_PW):
        return 0
    df = store.get_cands(stages=["Đang liên hệ", "Đã duyệt"])
    df = df[df["first_msgid"].fillna("") != ""]
    if df.empty:
        return 0
    n = 0
    m = imaplib.IMAP4_SSL("imap.gmail.com")
    try:
        m.login(GMAIL, GMAIL_PW)
        m.select("INBOX", readonly=True)
        for _, row in df.iterrows():
            to = first_email(row)
            since = pd.to_datetime(row["approved_at"] or store.now()).strftime("%d-%b-%Y")
            typ, data = m.search(None, f'(FROM "{to}" SINCE {since})')
            ids = data[0].split() if typ == "OK" and data and data[0] else []
            if ids:
                typ, msgdata = m.fetch(ids[-1], "(RFC822)")
                msg = email.message_from_bytes(msgdata[0][1])
                text = re.split(r"\n(On .+wrote:|-----Original Message-----)", _body(msg))[0].strip()
                stage, summ = classify_reply(text)
                store.update_cand(int(row["id"]), reply_text=text[:3000], ai_note=summ or row["ai_note"],
                                  seq_active=False, task=None)
                store.log(int(row["job_id"]), int(row["id"]), "replied", "email", meta={"summary": summ})
                if stage != "Đã reply":
                    store.set_stage(int(row["id"]), stage, summ, by="ai")
                else:
                    store.update_cand(int(row["id"]), stage="Đã reply")
                n += 1
        # email bị trả về (sai địa chỉ)
        typ, data = m.search(None, f'(FROM "mailer-daemon" SINCE {(dt.date.today() - dt.timedelta(days=14)).strftime("%d-%b-%Y")})')
        for i in (data[0].split() if typ == "OK" and data and data[0] else [])[-30:]:
            typ, msgdata = m.fetch(i, "(RFC822)")
            body = str(email.message_from_bytes(msgdata[0][1]))
            for _, row in df.iterrows():
                to = first_email(row)
                if to and to in body:
                    rest = ", ".join(e for e in str(row["email"]).split(", ") if e != to)
                    store.update_cand(int(row["id"]), email=rest, contact_src=f"{row['contact_src']} · email lỗi")
                    store.log(int(row["job_id"]), int(row["id"]), "bounced", "email", meta={"email": to})
    finally:
        try:
            m.logout()
        except Exception:
            pass
    say(f"📥 {n} ứng viên mới trả lời")
    return n


# ---------------------------------------------------------------- báo cáo ----
FUNNEL = [("found", "Tìm được"), ("approved", "Đã duyệt"), ("contacted", "Đã liên hệ"), ("replied", "Đã reply"),
          ("interested", "Quan tâm (OK)"), ("called", "Đã gọi"), ("submitted", "Gửi hồ sơ KH"), ("interview", "Phỏng vấn"), ("offer", "Offer"), ("hired", "Nhận việc")]


def week_range(offset=1):
    """offset=1: tuần trước (thứ 2 → chủ nhật, giờ VN). Trả về (start_utc, end_utc, nhãn)."""
    today = (dt.datetime.utcnow() + store.VN).date()
    monday = today - dt.timedelta(days=today.weekday()) - dt.timedelta(weeks=offset)
    start = dt.datetime.combine(monday, dt.time()) - store.VN
    end = start + dt.timedelta(days=7)
    return start, end, f"{monday:%d/%m} – {monday + dt.timedelta(days=6):%d/%m/%Y}"


def job_report(job_id, start, end):
    ev = store.events_df(job_id)
    ev["at"] = pd.to_datetime(ev["at"])
    week = ev[(ev["at"] >= start) & (ev["at"] < end)]
    c = store.get_cands(job_id)

    def count(e, t):
        if t == "found":
            return int(sum(json.loads(m or "{}").get("n", 0) for m in e[e["type"] == "found"]["meta"]))
        if t == "contacted":
            return e[e["type"].isin(["email_sent", "connect_sent"])]["cand_id"].nunique()
        return e[e["type"] == t]["cand_id"].nunique()
    rows = [{"Bước": label, "Tuần này": count(week, t), "Tổng từ đầu": count(ev, t)} for t, label in FUNNEL]
    f = pd.DataFrame(rows)

    def rate(a, b, col):
        x, y = f.loc[f["Bước"] == a, col].iloc[0], f.loc[f["Bước"] == b, col].iloc[0]
        return f"{(x / y * 100):.0f}%" if y else "–"
    rates = {"Tỉ lệ reply (reply / liên hệ)": rate("Đã reply", "Đã liên hệ", "Tổng từ đầu"),
             "Tỉ lệ quan tâm (OK / reply)": rate("Quan tâm (OK)", "Đã reply", "Tổng từ đầu"),
             "Tỉ lệ được gọi (gọi / OK)": rate("Đã gọi", "Quan tâm (OK)", "Tổng từ đầu"),
             "Tỉ lệ gửi KH (gửi / đã gọi)": rate("Gửi hồ sơ KH", "Đã gọi", "Tổng từ đầu"),
             "Tỉ lệ phỏng vấn (PV / gửi KH)": rate("Phỏng vấn", "Gửi hồ sơ KH", "Tổng từ đầu"),
             "Tỉ lệ offer (offer / PV)": rate("Offer", "Phỏng vấn", "Tổng từ đầu"),
             "Tỉ lệ duyệt (duyệt / tìm được)": rate("Đã duyệt", "Tìm được", "Tổng từ đầu")}
    # theo kênh
    sent_mail = ev[ev["type"] == "email_sent"]["cand_id"].dropna().unique()
    sent_li = ev[ev["type"] == "connect_sent"]["cand_id"].dropna().unique()
    replied = set(ev[ev["type"].isin(["replied", "interested"])]["cand_id"].dropna())
    by_channel = pd.DataFrame([
        {"Kênh": "Email", "Đã liên hệ": len(sent_mail), "Reply/quan tâm": len(replied & set(sent_mail))},
        {"Kênh": "LinkedIn kết bạn", "Đã liên hệ": len(sent_li), "Reply/quan tâm": len(replied & set(sent_li))}])
    # theo nguồn
    if not c.empty:
        good = c["stage"].isin(["Quan tâm", "Đã gọi", "Đã gửi KH", "Phỏng vấn", "Offer", "Nhận việc"])
        by_source = c.assign(ok=good, duyet=~c["stage"].isin(["Mới", "Không hợp"])).groupby("source").agg(
            **{"Tìm được": ("id", "count"), "Được duyệt": ("duyet", "sum"), "Quan tâm trở lên": ("ok", "sum")}
        ).reset_index().rename(columns={"source": "Nguồn"})
        by_stage = c["stage"].value_counts().reindex(store.STAGES, fill_value=0).reset_index()
        by_stage.columns = ["Giai đoạn", "Số người"]
        reasons = c[c["stage"] == "Không hợp"]["reason"].fillna("").replace("", pd.NA).dropna().value_counts().head(5)
    else:
        by_source = pd.DataFrame(columns=["Nguồn", "Tìm được", "Được duyệt", "Quan tâm trở lên"])
        by_stage = pd.DataFrame(columns=["Giai đoạn", "Số người"])
        reasons = pd.Series(dtype=int)
    # thời gian trả lời
    t_reply = ""
    first_sent = ev[ev["type"].isin(["email_sent", "connect_sent"])].groupby("cand_id")["at"].min()
    first_rep = ev[ev["type"] == "replied"].groupby("cand_id")["at"].min()
    both = pd.concat([first_sent, first_rep], axis=1, keys=["s", "r"]).dropna()
    if len(both):
        t_reply = f"{((both['r'] - both['s']).dt.total_seconds().median() / 3600):.0f} giờ"
    # bước nào được reply
    step_reply = ""
    sent_steps = ev[ev["type"] == "email_sent"][["cand_id", "step", "at"]]
    if len(sent_steps) and len(first_rep):
        last_step = []
        for cid, rat in first_rep.items():
            s = sent_steps[(sent_steps["cand_id"] == cid) & (sent_steps["at"] <= rat)]
            if len(s):
                last_step.append(int(s.sort_values("at")["step"].iloc[-1]))
        if last_step:
            step_reply = ", ".join(f"bước {k}: {v} người" for k, v in pd.Series(last_step).value_counts().sort_index().items())
    people = c[c["stage"].isin(["Quan tâm", "Đã gọi", "Đã gửi KH", "Phỏng vấn", "Offer", "Nhận việc"])][["name", "title", "stage", "link",
                                                                                   "email", "phone"]] if not c.empty else c
    target = int(store.get_setting("target_week") or 4)
    sub_week = int(f.loc[f["Bước"] == "Gửi hồ sơ KH", "Tuần này"].iloc[0])
    plan = pipeline_plan(job_id, target)
    return {"target": target, "submitted_week": sub_week, "plan": plan, "funnel": f, "rates": rates, "by_channel": by_channel, "by_source": by_source, "by_stage": by_stage,
            "reasons": reasons, "t_reply": t_reply, "step_reply": step_reply, "people": people}


def pipeline_plan(job_id, target):
    """Tính ngược từ MỤC TIÊU HỒ SƠ GỬI KHÁCH: cần gọi bao nhiêu → quan tâm bao nhiêu → reply bao nhiêu → liên hệ bao nhiêu.
    Tỉ lệ lấy từ Cài đặt (bạn tự nhập, VD gọi 4 người gửi được 1 = 25%); khi đủ dữ liệu thật thì app tự dùng số thật."""
    r = {k: int(store.get_setting(f"rate_{k}") or 1) / 100 for k in ["reply", "interest", "call", "submit"]}
    ev = store.events_df()

    def n(types, e=ev):
        return e[e["type"].isin(types)]["cand_id"].nunique()
    contacted, replied = n(["email_sent", "connect_sent"]), n(["replied", "interested", "called", "submitted"])
    interested, called, submitted = (n(["interested", "called", "submitted"]), n(["called", "submitted"]),
                                     n(["submitted"]))
    own = []
    if contacted >= 40 and replied >= 5:
        r["reply"] = max(replied / contacted, 0.02); own.append("reply")
    if replied >= 8:
        r["interest"] = max(interested / replied, 0.05); own.append("quan tâm")
    if interested >= 8:
        r["call"] = max(called / interested, 0.1); own.append("gọi")
    if called >= 8:
        r["submit"] = max(submitted / called, 0.05); own.append("gửi KH")
    need_call = int(round(target / r["submit"]))
    need_int = int(round(need_call / r["call"]))
    need_reply = int(round(need_int / r["interest"]))
    need_contact = int(round(need_reply / r["reply"]))
    start, _, _ = week_range(0)
    e = ev[(ev["job_id"] == job_id) & (pd.to_datetime(ev["at"]) >= start)]
    done = {"contact": n(["email_sent", "connect_sent"], e), "reply": n(["replied", "interested"], e),
            "interest": n(["interested"], e), "call": n(["called"], e), "submit": n(["submitted"], e)}
    chain = [("Gửi KH", target, done["submit"]), ("Gọi/screen", need_call, done["call"]),
             ("Quan tâm", need_int, done["interest"]), ("Reply", need_reply, done["reply"]),
             ("Liên hệ", need_contact, done["contact"])]
    return {"rates": r, "own_rates": own, "need_contact": need_contact, "chain": chain,
            "contacted_this_week": done["contact"], "submitted_this_week": done["submit"],
            "approve_more": max(0, need_contact - done["contact"])}


def chain_text(p):
    return " ← ".join(f"{name} {need}" for name, need, _ in p["chain"])


def ai_analysis(job, rep):
    data = {"muc_tieu_ho_so_gui_KH_moi_tuan": rep["target"], "da_gui_tuan_nay": rep["submitted_week"],
            "ke_hoach": rep["plan"], "job": job["name"], "funnel": rep["funnel"].to_dict("records"), "rates": rep["rates"],
            "kenh": rep["by_channel"].to_dict("records"), "nguon": rep["by_source"].to_dict("records"),
            "ly_do_bo": rep["reasons"].to_dict(), "thoi_gian_reply": rep["t_reply"], "buoc_reply": rep["step_reply"],
            "tieu_chi": job["crit"]}
    if not core.GEMINI_KEY:
        tips = []
        f = rep["funnel"].set_index("Bước")["Tổng từ đầu"]
        if f.get("Đã liên hệ", 0) < 20:
            tips.append("Số người được liên hệ còn ít: hãy duyệt thêm ứng viên để sequence chạy.")
        if f.get("Đã liên hệ", 0) and f.get("Đã reply", 0) / max(f.get("Đã liên hệ", 1), 1) < 0.1:
            tips.append("Tỉ lệ reply dưới 10%: thử đổi tiêu đề/đoạn mở đầu email, hoặc nêu lương rõ hơn.")
        return "\n".join(f"- {t}" for t in tips) or "- Chưa đủ dữ liệu để phân tích. Thêm GEMINI_API_KEY để có phân tích chi tiết."
    try:
        r = core.gemini(f"""Bạn là trưởng nhóm headhunt. Phân tích số liệu tuyển dụng tuần của một job, viết tiếng Việt, dễ hiểu.
Mục tiêu của recruiter: gửi đủ số hồ sơ cho khách mỗi tuần (muc_tieu_ho_so_gui_KH_moi_tuan). Đánh giá đạt/chưa đạt trước tiên.
Trả JSON {{"phan_tich": "markdown 150-250 từ gồm: Đạt mục tiêu chưa; Tình hình chung; Điểm nghẽn ở bước nào và vì sao;
Kênh/nguồn nào hiệu quả; 3-5 việc cụ thể nên làm tuần tới (ví dụ chỉnh tiêu chí, đổi tin nhắn, tăng số duyệt)"}}
SỐ LIỆU: {json.dumps(data, ensure_ascii=False, default=str)}""")
        return r.get("phan_tich", "")
    except Exception as e:
        return f"(AI lỗi: {e})"


def report_html(offset=1):
    start, end, label = week_range(offset)
    parts = [f"<h2>Báo cáo tuyển dụng tuần {label}</h2>"]
    for j in store.list_jobs("open"):
        job = store.get_job(j["id"])
        rep = job_report(j["id"], start, end)
        parts.append(f"<h3>{job['name']}</h3>")
        ok = "✅ Đạt" if rep["submitted_week"] >= rep["target"] else "⚠️ Chưa đạt"
        parts.append(f"<p><b>{ok} mục tiêu:</b> {rep['submitted_week']}/{rep['target']} hồ sơ gửi khách trong tuần. "
                     f"Kế hoạch ngược: {chain_text(rep['plan'])} người/tuần.</p>")
        parts.append(rep["funnel"].to_html(index=False))
        parts.append("<p>" + " · ".join(f"<b>{k}</b>: {v}" for k, v in rep["rates"].items()) + "</p>")
        if rep["t_reply"]:
            parts.append(f"<p>Thời gian trả lời trung bình: {rep['t_reply']}</p>")
        parts.append("<h4>Nhận xét</h4><pre style='white-space:pre-wrap;font-family:inherit'>" +
                     ai_analysis(job, rep) + "</pre>")
        if len(rep["people"]):
            parts.append("<h4>Ứng viên quan tâm trở lên</h4>" + rep["people"].to_html(index=False))
    return label, "\n".join(parts)


def send_report(offset=1, to=None):
    to = to or store.get_setting("report_to") or GMAIL
    label, html = report_html(offset)
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = GMAIL, to, f"[High Five] Báo cáo tuyển dụng tuần {label}"
    msg.set_content("Mở email ở chế độ HTML để xem báo cáo.")
    msg.add_alternative(f"<html><body style='font-family:Arial,sans-serif'>{html}</body></html>", subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as srv:
        srv.login(GMAIL, GMAIL_PW)
        srv.send_message(msg)
    store.set_setting("last_report", label)
    return label
