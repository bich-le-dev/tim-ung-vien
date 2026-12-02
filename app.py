# -*- coding: utf-8 -*-
"""
High Five – Trợ lý tuyển dụng của Bích (v4)
Dán JD → app tìm & xếp hạng → bạn duyệt nhanh → app tự chạy sequence → báo cáo tuần theo mục tiêu hồ sơ gửi khách.
"""
import io
import json

import pandas as pd
import streamlit as st

import config
import core
import outreach
import store

st.set_page_config(page_title="High Five – Tuyển dụng", page_icon="🎯", layout="wide")

# ------------------------------------------------------------- mật khẩu -----
PW = config.get("APP_PASSWORD")
if PW and st.session_state.get("ok") is not True:
    st.title("🎯 High Five – Tuyển dụng")
    if st.text_input("Mật khẩu", type="password") == PW:
        st.session_state.ok = True
        st.rerun()
    st.stop()

PAGES = ["🏠 Hôm nay", "🔎 Tìm & duyệt", "👥 Pipeline", "📊 Báo cáo tuần", "⚙️ Cài đặt"]
st.session_state.setdefault("page", PAGES[0])
page = st.sidebar.radio("Trang", PAGES, key="page")
st.sidebar.caption("Mục tiêu: " + store.get_setting("target_week") + " hồ sơ gửi khách / job / tuần")
if not config.has("DATABASE_URL"):
    st.sidebar.warning("Chưa có DATABASE_URL: dữ liệu có thể mất khi app khởi động lại. Xem hướng dẫn bước 4.")
GMAIL_OK = bool(outreach.GMAIL and outreach.GMAIL_PW)


def go(p, **kw):
    st.session_state.page = p
    for k, v in kw.items():
        st.session_state[k] = v


def job_picker(label="Job", allow_new=False, key="job_id"):
    if "pending_job" in st.session_state:
        st.session_state[key] = st.session_state.pop("pending_job")
    js = store.list_jobs("open")
    opts = ([0] if allow_new else []) + [j["id"] for j in js]
    names = {0: "➕ Job mới"} | {j["id"]: j["name"] for j in js}
    if not opts:
        return None
    if st.session_state.get(key) not in opts:
        st.session_state[key] = opts[0]
    return st.selectbox(label, opts, format_func=lambda i: names.get(i, i), key=key)


def fmt_vn(t):
    return "" if t is None or pd.isna(t) else (pd.to_datetime(t) + store.VN).strftime("%d/%m %H:%M")


def plan_line(job_id):
    p = outreach.pipeline_plan(job_id, int(store.get_setting("target_week") or 4))
    t = int(store.get_setting("target_week") or 4)
    return p, t


# ========================================================== 🏠 HÔM NAY =======
def page_today():
    st.title("🏠 Hôm nay")
    c1, c2 = st.columns([1, 3])
    if c1.button("▶️ Chạy ngay", type="primary", help="Gửi các email đến hạn, tạo việc LinkedIn, đọc reply mới"):
        with st.status("Đang chạy…", expanded=True) as s:
            outreach.run_due(say=st.write)
            try:
                outreach.check_replies(say=st.write)
            except Exception as e:
                st.write(f"⚠️ Không đọc được Gmail: {e}")
            s.update(label="Xong", state="complete")
    c2.caption("App tự chạy mỗi giờ (8h–18h) nếu bạn đã cài GitHub Actions. Nút này để chạy ngay lập tức."
               + ("" if GMAIL_OK else " · ⚠️ Chưa cài Gmail nên chưa gửi email/đọc reply được."))

    jobs = store.list_jobs("open")
    if not jobs:
        st.info("Chưa có job nào. Vào **🔎 Tìm & duyệt** để tạo job đầu tiên.")
        st.button("➕ Tạo job", on_click=go, args=(PAGES[1],), kwargs={"job_id": 0})
        return

    st.subheader("🎯 Tiến độ mục tiêu tuần này")
    for j in jobs:
        p, t = plan_line(j["id"])
        c = store.get_cands(j["id"])
        new_n = int((c["stage"] == "Mới").sum()) if not c.empty else 0
        with st.container(border=True):
            a, b, d, e, f = st.columns([3, 3, 2, 2, 2])
            a.markdown(f"**{j['name']}**")
            done = p["submitted_this_week"]
            a.progress(min(done / max(t, 1), 1.0), text=f"🎯 Hồ sơ gửi KH: {done}/{t}")
            b.caption("Kế hoạch tuần (cần / đã có)")
            b.markdown("  \n".join(f"{name}: **{have}/{need}**" for name, need, have in p["chain"]))
            d.metric("Chờ bạn duyệt", new_n)
            e.metric("Chờ gọi / gửi KH", int(c["stage"].isin(["Quan tâm", "Đã gọi"]).sum()) if not c.empty else 0)
            if p["approve_more"] > 0:
                f.warning(f"Cần duyệt thêm ~{p['approve_more']} người")
            else:
                f.success("Đủ số liên hệ")
            f.button("Duyệt →", key=f"go{j['id']}", on_click=go, args=(PAGES[1],), kwargs={"job_id": j["id"]})

    # ---- người cần xử lý (đã reply / quan tâm)
    act = store.get_cands(stages=["Đã reply", "Quan tâm", "Đã gọi"]).fillna("")
    st.subheader(f"💬 Cần bạn xử lý ({len(act)})")
    if act.empty:
        st.caption("Chưa có ai trả lời. Ai trả lời email sẽ hiện ở đây; người trả lời trên LinkedIn thì bạn chuyển "
                   "giai đoạn ở trang Pipeline.")
    names = {j["id"]: j["name"] for j in jobs}
    for _, r in act.iterrows():
        with st.container(border=True):
            st.markdown(f"**{r['name']}** · {r['title']} · _{names.get(r['job_id'], '')}_ · **{r['stage']}**")
            info = " · ".join(x for x in [r["email"] and f"📧 {r['email']}", r["phone"] and f"📞 {r['phone']}",
                                          r["ai_note"] and f"🤖 {r['ai_note']}"] if x)
            if info:
                st.write(info)
            if r["reply_text"]:
                with st.expander("Xem trả lời"):
                    st.text(r["reply_text"][:1500])
            b1, b2, b5, b3, b4 = st.columns(5)
            if r["link"]:
                b1.link_button("Mở profile", r["link"])
            cid = int(r["id"])
            if r["stage"] == "Đã reply" and b2.button("👍 Quan tâm", key=f"q{cid}"):
                store.set_stage(cid, "Quan tâm")
                st.rerun()
            if r["stage"] != "Đã gọi" and b5.button("📞 Đã gọi", key=f"g{cid}"):
                store.set_stage(cid, "Đã gọi")
                st.rerun()
            if b3.button("📤 Đã gửi KH", key=f"s{cid}", type="primary"):
                store.set_stage(cid, "Đã gửi KH")
                st.rerun()
            if b4.button("👎 Không hợp / không QT", key=f"n{cid}"):
                store.set_stage(cid, "Không quan tâm")
                st.rerun()

    # ---- việc kết bạn LinkedIn
    tasks = store.get_cands()
    tasks = tasks[tasks["task"].notna() & (tasks["task"].astype(str) != "")] if not tasks.empty else tasks
    cap = int(store.get_setting("max_connect_day") or 15)
    done_today = store.count_events_today("connect_sent")
    left = max(cap - done_today, 0)
    st.subheader(f"🔗 Kết bạn LinkedIn hôm nay: {done_today}/{cap} · còn chờ {len(tasks)}")
    st.caption("Mỗi người khoảng 10 giây: bấm copy lời nhắn → Mở profile → Connect → Add a note → dán → Send → quay lại bấm ✅. "
               "Giữ dưới mức này mỗi ngày để tài khoản an toàn. Nếu đã đủ 30.000 kết nối, LinkedIn sẽ không cho gửi "
               "lời mời mới – cần xoá bớt kết nối cũ trước.")
    if left == 0 and len(tasks):
        st.warning("Đã đủ số lời mời an toàn hôm nay. Phần còn lại để mai nhé.")
    for _, r in tasks.sort_values("score", ascending=False).head(left).iterrows():
        with st.container(border=True):
            st.markdown(f"**{r['name']}** · {r['title']} · _{names.get(r['job_id'], '')}_")
            st.code(r["task"], language=None)
            b1, b2, b3 = st.columns(3)
            b1.link_button("Mở profile", r["link"])
            if b2.button("✅ Đã gửi lời mời", key=f"c{r['id']}", type="primary"):
                outreach.done_task(int(r["id"]), True)
                st.rerun()
            if b3.button("⏭️ Bỏ qua", key=f"k{r['id']}"):
                outreach.done_task(int(r["id"]), False)
                st.rerun()


# ===================================================== 🔎 TÌM & DUYỆT ========
def examples_for(job_id):
    c = store.get_cands(job_id)
    if c.empty:
        return {}
    ok = c[~c["stage"].isin(["Mới", "Không hợp"])]["title"].dropna().tolist()[-10:]
    no = c[(c["stage"] == "Không hợp")][["title", "reason"]].fillna("").values.tolist()[-10:]
    return {"ok": ok, "no": no}


def do_search(job, say, opts):
    crit = job["crit"]
    notes_all = job["notes"] + "".join(f"\nYêu cầu chỉnh {i + 1}: {h}" for i, h in enumerate(job["history"]))
    mine = store.get_cands(job["id"])
    skip = set(mine[mine["stage"] != "Mới"]["key"]) | store.dnc_keys() if not mine.empty else store.dnc_keys()
    pool = store.get_cands()
    pool = pool[(pool["job_id"] != job["id"])] if not pool.empty else None
    df = core.run_search(crit, job["jd"], notes_all, opts, say=say, skip=frozenset(skip), pool=pool,
                         examples=examples_for(job["id"]))
    # chấm lại những người "Mới" cũ không xuất hiện lần này, theo tiêu chí mới
    old = mine[(mine["stage"] == "Mới") & (~mine["key"].isin(df["key"] if not df.empty else []))] if not mine.empty else mine
    if not old.empty:
        sc = old.apply(lambda r: core.rule_score(r, crit), axis=1, result_type="expand")
        old = old.assign(score=sc[0], skills_hit=sc[1], skills_miss=sc[2])
        if core.GEMINI_KEY:
            ai = core.ai_rank(old.sort_values("score", ascending=False), crit, job["jd"], notes_all,
                              examples_for(job["id"]), top=40)
            old["ai_score"] = [ai.get(str(k), (r, ""))[0] for k, r in zip(old["key"], old["ai_score"])]
            old["ai_note"] = [ai.get(str(k), (None, n))[1] for k, n in zip(old["key"], old["ai_note"])]
        store.save_candidates(job["id"], old)
    n = store.save_candidates(job["id"], df) if not df.empty else 0
    say(f"✅ Thêm {n} người mới vào danh sách chờ duyệt")


def page_search():
    st.title("🔎 Tìm & duyệt")
    jid = job_picker("Chọn job", allow_new=True)
    with st.expander("⚙️ Tuỳ chọn tìm kiếm", expanded=False):
        o1, o2, o3 = st.columns(3)
        opts = {"target": o1.slider("Số người mỗi lần tìm", 20, 200, 60),
                "budget": o2.slider("Lượt Google tối đa", 10, 100, 30),
                "github": o3.checkbox("GitHub (dev)", True), "ai_top": 60}

    if not jid:   # ---------- job mới
        jd = st.text_area("JD", height=220, key="new_jd", placeholder="Dán mô tả công việc…")
        notes = st.text_area("Ghi chú của bạn", height=110, key="new_notes",
                             placeholder="VD: Ưu tiên Indonesia, từng học ở Úc, không lấy freelancer. Lương 3-4k USD, remote.")
        if st.button("🚀 Tạo job & tìm người", type="primary", disabled=not jd.strip()):
            with st.status("Đang làm việc…", expanded=True) as s:
                st.write("📖 Đọc JD và ghi chú…")
                crit, name = core.understand(jd, notes)
                role = crit["titles"][0] if crit["titles"] else name
                st.write(f"✅ {name} · Bắt buộc: {', '.join(crit['must']) or '—'} · Quốc gia: {', '.join(crit['countries'])}")
                st.write("✍️ Soạn sequence tin nhắn theo mẫu của bạn…")
                seq = outreach.default_sequence(role, core.ai_messages(jd, notes, role))
                new_id = store.create_job(name or role, jd, notes, crit, seq)
                do_search(store.get_job(new_id), st.write, opts)
                s.update(label="Xong – xem danh sách bên dưới", state="complete", expanded=False)
            st.session_state.pending_job = new_id
            st.rerun()
        return

    job = store.get_job(jid)
    p, t = plan_line(jid)
    m1, m2, m3 = st.columns([1, 3, 1])
    m1.metric("🎯 Hồ sơ gửi KH tuần này", f"{p['submitted_this_week']}/{t}")
    m2.markdown("**Kế hoạch ngược tuần này** (cần → đã có)  \n" +
                " ← ".join(f"{name} **{need}** ({have})" for name, need, have in p["chain"]))
    m2.caption("Tính từ tỉ lệ trong Cài đặt" + (f"; đang dùng số thật của bạn cho: {', '.join(p['own_rates'])}"
                                                if p["own_rates"] else "") + ".")
    m3.metric("Nên duyệt thêm", p["approve_more"])

    with st.expander("📝 JD, ghi chú & tiêu chí"):
        jd = st.text_area("JD", job["jd"], height=160, key=f"jd{jid}")
        notes = st.text_area("Ghi chú", job["notes"], height=80, key=f"nt{jid}")
        c = job["crit"]
        e1, e2 = st.columns(2)
        ti = e1.text_input("Chức danh", ", ".join(c["titles"]), key=f"ti{jid}")
        mu = e1.text_input("Bắt buộc (/ = hoặc)", ", ".join(c["must"]), key=f"mu{jid}")
        ni = e1.text_input("Điểm cộng", ", ".join(c["nice"] + c["extra"]), key=f"ni{jid}")
        ex = e2.text_input("Loại trừ", ", ".join(c["exclude"]), key=f"ex{jid}")
        co = e2.multiselect("Quốc gia", list(core.COUNTRIES), c["countries"], key=f"co{jid}")
        if job["history"]:
            st.caption("Các yêu cầu chỉnh đã áp dụng: " + " → ".join(job["history"]))
        if st.button("💾 Lưu"):
            sp = lambda s: [x.strip() for x in s.split(",") if x.strip()]
            store.update_job(jid, jd=jd, notes=notes, crit=core.normalize_crit(
                {"titles": sp(ti), "must": sp(mu), "nice": sp(ni), "extra": [], "exclude": sp(ex), "countries": co}))
            st.success("Đã lưu")

    b1, b2 = st.columns([1, 3])
    if b1.button("🔄 Tìm thêm người", type="primary"):
        with st.status("Đang tìm…", expanded=True) as s:
            do_search(job, st.write, opts)
            s.update(label="Xong", state="complete", expanded=False)
        st.rerun()

    fb = b2.text_input("✏️ Kết quả chưa đúng ý? Gõ yêu cầu rồi Enter",
                       placeholder="VD: Phải có Kafka. Không lấy outsourcing. Chỉ lấy ở Jakarta.", key=f"fb{jid}")
    if fb and st.session_state.get(f"fb_done{jid}") != fb:
        st.session_state[f"fb_done{jid}"] = fb
        with st.status("Đang chỉnh tiêu chí và tìm lại…", expanded=True) as s:
            crit = core.refine(job["crit"], fb, job["jd"])
            store.update_job(jid, crit=crit, history=job["history"] + [fb])
            job = store.get_job(jid)
            st.write(f"✅ Tiêu chí mới · Bắt buộc: {', '.join(crit['must'])} · Quốc gia: {', '.join(crit['countries'])}")
            do_search(job, st.write, opts)
            s.update(label="Xong", state="complete", expanded=False)
        st.rerun()

    # ---------- danh sách chờ duyệt
    df = store.get_cands(jid, stages=["Mới"])
    st.subheader(f"Chờ duyệt: {len(df)} người")
    if df.empty:
        st.info("Không còn ai chờ duyệt. Bấm **Tìm thêm người**.")
        return
    df["main"] = df["ai_score"].fillna(df["score"])
    df = df.sort_values("main", ascending=False)
    f1, f2, f3 = st.columns(3)
    only_good = f1.toggle("Chỉ người ≥ 70 điểm", value=(df["main"] >= 70).sum() >= 10)
    pretick = f2.toggle("Tick sẵn người ≥ 80 điểm", value=False, help="Bạn chỉ cần xem lướt và bỏ tick người không ưng")
    show_n = f3.selectbox("Hiện", [20, 50, 100, 500], index=1)
    view = df[df["main"] >= 70] if only_good else df
    view = view.head(show_n)
    tbl = pd.DataFrame({
        "Duyệt": view["main"].ge(80) & pretick, "Bỏ": False, "Lý do bỏ": "",
        "Điểm": view["main"].round(0), "Nhận xét AI": view["ai_note"].fillna(""), "Tên": view["name"],
        "Chức danh": view["title"], "Địa điểm": view["location"], "Link": view["link"],
        "Có kỹ năng": view["skills_hit"], "Chưa thấy": view["skills_miss"], "Nguồn": view["source"],
        "Liên hệ": (view["email"].fillna("") + " " + view["phone"].fillna("")).str.strip(),
        "Mô tả": view["descr"], "id": view["id"]})
    ed = st.data_editor(tbl, hide_index=True, width="stretch", key=f"rev{jid}_{len(df)}_{pretick}",
                        disabled=[c for c in tbl.columns if c not in ("Duyệt", "Bỏ", "Lý do bỏ")],
                        column_config={"Duyệt": st.column_config.CheckboxColumn("✅ Duyệt"),
                                       "Bỏ": st.column_config.CheckboxColumn("❌ Bỏ"),
                                       "Lý do bỏ": st.column_config.TextColumn("Lý do bỏ (giúp AI học)"),
                                       "Điểm": st.column_config.ProgressColumn("Điểm", min_value=0, max_value=100, format="%d"),
                                       "Link": st.column_config.LinkColumn("Link"), "id": None,
                                       "Mô tả": st.column_config.TextColumn("Mô tả", width="large")})
    ok_ids = ed.loc[ed["Duyệt"], "id"].astype(int).tolist()
    no = ed[ed["Bỏ"]]
    st.caption("Duyệt = app tự tra email/SĐT và chạy sequence 4 bước (ngày 0 kết bạn LinkedIn + email, ngày 3, 7, 14 email). "
               "Lý do bỏ giúp AI chấm những người sau chính xác hơn.")
    if st.button(f"Xác nhận: duyệt {len(ok_ids)} · bỏ {len(no)}", type="primary", disabled=not (ok_ids or len(no))):
        with st.status("Đang xử lý…", expanded=True) as s:
            store.reject(no["id"].astype(int).tolist(), dict(zip(no["id"].astype(int), no["Lý do bỏ"])))
            if ok_ids:
                if store.get_setting("auto_enrich") == "1":
                    rows = store.get_cands(ids=ok_ids)
                    bar = st.progress(0.0, text="Tra email/SĐT…")
                    for i, (_, r) in enumerate(rows.iterrows()):
                        bar.progress((i + 1) / len(rows), text=f"Tra liên hệ: {r['name']}")
                        try:
                            store.update_cand(int(r["id"]), **core.enrich_contact(r.to_dict()))
                        except Exception:
                            pass
                store.approve(ok_ids)
                outreach.run_due(say=st.write)
            s.update(label="Xong", state="complete", expanded=False)
        st.rerun()


# ========================================================== 👥 PIPELINE ======
def page_pipeline():
    st.title("👥 Pipeline")
    jid = job_picker("Job")
    if not jid:
        st.info("Chưa có job.")
        return
    c = store.get_cands(jid)
    c = c[c["stage"] != "Mới"] if not c.empty else c
    counts = c["stage"].value_counts() if not c.empty else pd.Series(dtype=int)
    cols = st.columns(len(store.STAGES) - 1)
    for col, sname in zip(cols, store.STAGES[1:]):
        col.metric(sname, int(counts.get(sname, 0)))
    if c.empty:
        st.info("Chưa có ứng viên nào được duyệt.")
        return
    stages = st.multiselect("Lọc giai đoạn", store.STAGES[1:], default=[s for s in store.STAGES[1:]
                                                                       if s not in ("Không hợp",)])
    v = c[c["stage"].isin(stages)].copy()
    for col in ["email", "phone", "contact_src", "ai_note", "reason", "link", "title", "name"]:
        v[col] = v[col].fillna("")
    tbl = pd.DataFrame({"Giai đoạn": v["stage"], "Tên": v["name"], "Chức danh": v["title"], "Link": v["link"],
                        "Email": v["email"], "SĐT": v["phone"], "Nguồn liên hệ": v["contact_src"],
                        "Bước tiếp": [f"bước {int(n) + 1} lúc {fmt_vn(a)}" if s else "" for n, a, s in
                                      zip(v["next_step"].fillna(0), v["next_at"], v["seq_active"].fillna(False))],
                        "Nhận xét": v["ai_note"], "Ghi chú/lý do": v["reason"], "id": v["id"]})
    ed = st.data_editor(tbl, hide_index=True, width="stretch", key=f"pl{jid}_{st.session_state.get('plv', 0)}",
                        disabled=[x for x in tbl.columns if x not in ("Giai đoạn", "Email", "SĐT", "Ghi chú/lý do")],
                        column_config={"Giai đoạn": st.column_config.SelectboxColumn("Giai đoạn", options=store.STAGES[1:]),
                                       "Link": st.column_config.LinkColumn("Link"), "id": None})
    if st.button("💾 Lưu thay đổi", type="primary"):
        n = 0
        for (_, a), (_, b) in zip(tbl.iterrows(), ed.iterrows()):
            cid = int(a["id"])
            if a["Giai đoạn"] != b["Giai đoạn"]:
                store.set_stage(cid, b["Giai đoạn"], b["Ghi chú/lý do"] or "")
                n += 1
            if (a["Email"], a["SĐT"], a["Ghi chú/lý do"]) != (b["Email"], b["SĐT"], b["Ghi chú/lý do"]):
                store.update_cand(cid, email=b["Email"] or "", phone=b["SĐT"] or "", reason=b["Ghi chú/lý do"] or "")
                n += 1
        st.session_state.plv = st.session_state.get("plv", 0) + 1
        st.toast(f"Đã lưu {n} thay đổi")
        st.rerun()
    st.caption("Đổi giai đoạn ở cột đầu (VD: Đã gửi KH, Phỏng vấn, Offer) rồi bấm Lưu – báo cáo tuần lấy số liệu từ đây. "
               "Chuyển sang giai đoạn khác 'Đã duyệt/Đang liên hệ' sẽ dừng sequence của người đó.")
    buf = io.BytesIO()
    ed.drop(columns="id").to_excel(buf, index=False)
    st.download_button("⬇️ Tải Excel", buf.getvalue(), "pipeline.xlsx")


# ========================================================== 📊 BÁO CÁO =======
def page_report():
    st.title("📊 Báo cáo tuần")
    jid = job_picker("Job")
    if not jid:
        st.info("Chưa có job.")
        return
    wk = st.radio("Tuần", [0, 1, 2, 3], index=1, horizontal=True,
                  format_func=lambda i: {0: "Tuần này", 1: "Tuần trước"}.get(i, f"{i} tuần trước"))
    start, end, label = outreach.week_range(wk)
    job = store.get_job(jid)
    rep = outreach.job_report(jid, start, end)
    st.subheader(f"{job['name']} · {label}")
    ok = rep["submitted_week"] >= rep["target"]
    (st.success if ok else st.warning)(
        f"{'✅ Đạt' if ok else '⚠️ Chưa đạt'} mục tiêu: **{rep['submitted_week']}/{rep['target']}** hồ sơ gửi khách. "
        f"Kế hoạch ngược mỗi tuần: {outreach.chain_text(rep['plan'])} người.")
    f = rep["funnel"]
    a, b = st.columns([3, 2])
    a.bar_chart(f.set_index("Bước")[["Tuần này", "Tổng từ đầu"]], horizontal=True, stack=False)
    b.dataframe(f, hide_index=True, width="stretch")
    st.markdown("**Tỉ lệ chuyển đổi (từ đầu)**")
    rc = st.columns(len(rep["rates"]))
    for col, (k, v) in zip(rc, rep["rates"].items()):
        col.metric(k, v)
    x1, x2 = st.columns(2)
    x1.markdown("**Theo kênh**")
    x1.dataframe(rep["by_channel"], hide_index=True, width="stretch")
    x2.markdown("**Theo nguồn ứng viên**")
    x2.dataframe(rep["by_source"], hide_index=True, width="stretch")
    if rep["t_reply"] or rep["step_reply"]:
        st.caption(f"Thời gian trả lời trung bình: {rep['t_reply'] or '–'} · Reply sau: {rep['step_reply'] or '–'}")
    if len(rep["reasons"]):
        st.markdown("**Lý do bỏ ứng viên nhiều nhất**")
        st.dataframe(rep["reasons"].rename("Số lần"), width="stretch")
    st.markdown("**Ứng viên quan tâm trở lên**")
    st.dataframe(rep["people"], hide_index=True, width="stretch",
                 column_config={"link": st.column_config.LinkColumn("link")})
    if st.button("🤖 AI phân tích & đề xuất tuần tới", type="primary"):
        with st.spinner("Đang phân tích…"):
            st.markdown(outreach.ai_analysis(job, rep))
    c1, c2 = st.columns(2)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        f.to_excel(w, sheet_name="Pheu", index=False)
        pd.DataFrame(rep["rates"].items(), columns=["Chỉ số", "Giá trị"]).to_excel(w, sheet_name="Ti le", index=False)
        rep["by_channel"].to_excel(w, sheet_name="Kenh", index=False)
        rep["by_source"].to_excel(w, sheet_name="Nguon", index=False)
        rep["people"].to_excel(w, sheet_name="Ung vien", index=False)
    c1.download_button("⬇️ Tải báo cáo Excel", buf.getvalue(), f"bao_cao_{jid}.xlsx")
    if GMAIL_OK and c2.button("📧 Gửi báo cáo tất cả job vào email của tôi"):
        with st.spinner("Đang gửi…"):
            outreach.send_report(wk)
        st.success("Đã gửi")


# =========================================================== ⚙️ CÀI ĐẶT ======
def page_settings():
    st.title("⚙️ Cài đặt")
    st.subheader("Kết nối")
    st.dataframe(pd.DataFrame([{"": "✅" if config.has(k) else "—", "Kết nối": n, "Dùng để": d, "Tên key": k}
                               for k, n, d in config.INTEGRATIONS]), hide_index=True, width="stretch")
    st.subheader("Mục tiêu & giới hạn")
    a, b, c, d = st.columns(4)
    tw = a.number_input("Hồ sơ gửi KH / job / tuần", 1, 20, int(store.get_setting("target_week")))
    me = b.number_input("Email tối đa / ngày", 5, 200, int(store.get_setting("max_email_day")))
    mc = c.number_input("Lời mời LinkedIn / ngày", 5, 40, int(store.get_setting("max_connect_day")),
                        help="An toàn: 15–20/ngày, dưới 100/tuần")
    ae = d.checkbox("Tự tra email/SĐT khi duyệt", store.get_setting("auto_enrich") == "1")
    st.markdown("**Tỉ lệ chuyển đổi của bạn** – dùng để tính ngược số người cần liên hệ. "
                "Khi đủ dữ liệu thật, app tự dùng số thật.")
    r1, r2, r3, r4 = st.columns(4)
    rr = r1.number_input("% reply / liên hệ", 1, 100, int(store.get_setting("rate_reply")))
    ri = r2.number_input("% quan tâm / reply", 1, 100, int(store.get_setting("rate_interest")))
    rc = r3.number_input("% được gọi / quan tâm", 1, 100, int(store.get_setting("rate_call")))
    rs = r4.number_input("% gửi KH / đã gọi", 1, 100, int(store.get_setting("rate_submit")),
                         help="VD: gọi 4 người, 1 người ok gửi khách = 25%")
    rt = st.text_input("Gửi báo cáo tuần tới email", store.get_setting("report_to") or outreach.GMAIL)
    if st.button("💾 Lưu cài đặt"):
        for k, v in [("target_week", tw), ("max_email_day", me), ("max_connect_day", mc),
                     ("auto_enrich", "1" if ae else "0"), ("report_to", rt), ("rate_reply", rr),
                     ("rate_interest", ri), ("rate_call", rc), ("rate_submit", rs)]:
            store.set_setting(k, v)
        st.success("Đã lưu")

    st.subheader("Sequence tin nhắn theo job")
    jid = job_picker("Job", key="seq_job")
    if not jid:
        return
    job = store.get_job(jid)
    role = (job["crit"].get("titles") or [job["name"]])[0]
    seq = pd.DataFrame(job["seq"] or outreach.default_sequence(role))
    st.caption("Sequence 4 bước: 1) ngày 0 kết bạn LinkedIn + email giới thiệu · 2) ngày 3 nhắc lại · "
               "3) ngày 7 nêu điểm hấp dẫn · 4) ngày 14 chào kết thúc. Ai trả lời là dừng ngay. "
               "Biến: {ten} = tên, {chuc_danh} = chức danh ứng viên, {vi_tri} = vị trí. "
               "Khi gửi: email đầu dùng Tiêu đề; email nhắc lại tự trả lời trong cùng chuỗi (Re:). "
               "Áp dụng: always = mọi người, has_email = người có email, no_email = người chưa có email.")
    ed = st.data_editor(seq, num_rows="dynamic", width="stretch", key=f"seq{jid}",
                        column_config={"step": st.column_config.NumberColumn("Bước", min_value=1, max_value=4),
                                       "day": st.column_config.NumberColumn("Ngày", min_value=0, max_value=60),
                                       "channel": st.column_config.SelectboxColumn("Kênh", options=["email", "linkedin"]),
                                       "when": st.column_config.SelectboxColumn("Áp dụng", options=["always", "has_email", "no_email"]),
                                       "subject": "Tiêu đề", "body": st.column_config.TextColumn("Nội dung", width="large")})
    s1, s2, s3 = st.columns(3)
    if s1.button("💾 Lưu sequence"):
        store.update_job(jid, seq=ed.fillna("").to_dict("records"))
        st.success("Đã lưu")
    if s2.button("🤖 AI viết lại từ JD"):
        with st.spinner("Đang viết…"):
            store.update_job(jid, seq=outreach.default_sequence(role, core.ai_messages(job["jd"], job["notes"], role)))
        st.rerun()
    if s3.button("📁 Đóng job này"):
        store.update_job(jid, status="closed")
        st.rerun()


{"🏠 Hôm nay": page_today, "🔎 Tìm & duyệt": page_search, "👥 Pipeline": page_pipeline,
 "📊 Báo cáo tuần": page_report, "⚙️ Cài đặt": page_settings}[page]()
