# -*- coding: utf-8 -*-
"""Kho dữ liệu: jobs, ứng viên, sự kiện (để làm báo cáo), danh sách không liên hệ, cài đặt.
Dùng Neon Postgres nếu có DATABASE_URL, không thì SQLite (chỉ hợp khi chạy trên máy)."""
import datetime as dt
import json

import pandas as pd
from sqlalchemy import (Boolean, Column, DateTime, Float, Integer, MetaData, String, Table, Text,
                        UniqueConstraint, and_, create_engine, func, insert, select, update)

from config import get

STAGES = ["Mới", "Đã duyệt", "Đang liên hệ", "Đã reply", "Quan tâm", "Đã gọi", "Đã gửi KH", "Phỏng vấn", "Offer", "Nhận việc",
          "Không quan tâm", "Không hợp"]
ACTIVE_STAGES = ["Đã duyệt", "Đang liên hệ"]
VN = dt.timedelta(hours=7)


def now():
    return dt.datetime.utcnow().replace(microsecond=0)


def _url():
    u = get("DATABASE_URL")
    if not u:
        return "sqlite:///talent.db"
    if u.startswith("postgres://"):
        u = "postgresql://" + u[len("postgres://"):]
    if u.startswith("postgresql://"):
        u = "postgresql+psycopg://" + u[len("postgresql://"):]
    return u


IS_SQLITE = _url().startswith("sqlite")
engine = create_engine(_url(), pool_pre_ping=True, future=True)
md = MetaData()

jobs = Table("jobs", md,
             Column("id", Integer, primary_key=True),
             Column("name", String(200)),
             Column("jd", Text, default=""),
             Column("notes", Text, default=""),
             Column("crit", Text, default="{}"),
             Column("history", Text, default="[]"),
             Column("seq", Text, default=""),
             Column("status", String(20), default="open"),
             Column("created_at", DateTime, default=now))

cands = Table("candidates", md,
              Column("id", Integer, primary_key=True),
              Column("job_id", Integer, index=True),
              Column("key", String(300)),
              Column("source", String(60), default=""),
              Column("name", Text, default=""),
              Column("title", Text, default=""),
              Column("location", Text, default=""),
              Column("link", String(400), default=""),
              Column("email", Text, default=""),
              Column("phone", Text, default=""),
              Column("descr", Text, default=""),
              Column("skills_hit", Text, default=""),
              Column("skills_miss", Text, default=""),
              Column("score", Float, default=0),
              Column("ai_score", Float),
              Column("ai_note", Text, default=""),
              Column("stage", String(40), default="Mới"),
              Column("reason", Text, default=""),
              Column("contact_src", Text, default=""),
              Column("apollo_id", String(80), default=""),
              Column("seq_active", Boolean, default=False),
              Column("next_step", Integer, default=0),
              Column("next_at", DateTime),
              Column("approved_at", DateTime),
              Column("first_msgid", String(300), default=""),
              Column("subject", Text, default=""),
              Column("task", Text),
              Column("task_at", DateTime),
              Column("reply_text", Text, default=""),
              Column("created_at", DateTime, default=now),
              Column("updated_at", DateTime, default=now),
              UniqueConstraint("job_id", "key", name="uq_job_key"))

events = Table("events", md,
               Column("id", Integer, primary_key=True),
               Column("job_id", Integer, index=True),
               Column("cand_id", Integer, index=True),
               Column("type", String(40), index=True),
               Column("channel", String(20), default=""),
               Column("step", Integer),
               Column("at", DateTime, default=now, index=True),
               Column("meta", Text, default=""))

dnc = Table("dnc", md,
            Column("id", Integer, primary_key=True),
            Column("key", String(300), unique=True),
            Column("reason", Text, default=""),
            Column("at", DateTime, default=now))

settings = Table("settings", md,
                 Column("k", String(80), primary_key=True),
                 Column("v", Text, default=""))

md.create_all(engine)

CAND_COLS = [c.name for c in cands.columns]


# ------------------------------------------------------------- cài đặt -------
DEFAULT_SETTINGS = {"max_email_day": "40", "max_connect_day": "15", "auto_enrich": "1", "report_to": "",
                    "target_week": "4", "rate_reply": "20", "rate_interest": "50", "rate_call": "80",
                    "rate_submit": "25"}


def get_setting(k):
    with engine.begin() as c:
        r = c.execute(select(settings.c.v).where(settings.c.k == k)).scalar()
    return r if r is not None else DEFAULT_SETTINGS.get(k, "")


def set_setting(k, v):
    with engine.begin() as c:
        if c.execute(select(settings.c.k).where(settings.c.k == k)).first():
            c.execute(update(settings).where(settings.c.k == k).values(v=str(v)))
        else:
            c.execute(insert(settings).values(k=k, v=str(v)))


# ---------------------------------------------------------------- jobs -------
def create_job(name, jd, notes, crit, seq):
    with engine.begin() as c:
        r = c.execute(insert(jobs).values(name=name, jd=jd, notes=notes, crit=json.dumps(crit, ensure_ascii=False),
                                          seq=json.dumps(seq, ensure_ascii=False), history="[]", status="open",
                                          created_at=now()))
        return r.inserted_primary_key[0]


def list_jobs(status="open"):
    q = select(jobs).order_by(jobs.c.id.desc())
    if status:
        q = q.where(jobs.c.status == status)
    with engine.begin() as c:
        return [dict(r._mapping) for r in c.execute(q)]


def get_job(job_id):
    with engine.begin() as c:
        r = c.execute(select(jobs).where(jobs.c.id == job_id)).first()
    if not r:
        return None
    j = dict(r._mapping)
    j["crit"] = json.loads(j["crit"] or "{}")
    j["history"] = json.loads(j["history"] or "[]")
    j["seq"] = json.loads(j["seq"]) if j["seq"] else []
    return j


def update_job(job_id, **kw):
    for k in ("crit", "history", "seq"):
        if k in kw and not isinstance(kw[k], str):
            kw[k] = json.dumps(kw[k], ensure_ascii=False)
    with engine.begin() as c:
        c.execute(update(jobs).where(jobs.c.id == job_id).values(**kw))


# ----------------------------------------------------------- ứng viên --------
def log(job_id, cand_id, type_, channel="", step=None, meta="", at=None):
    with engine.begin() as c:
        c.execute(insert(events).values(job_id=job_id, cand_id=cand_id, type=type_, channel=channel, step=step,
                                        meta=meta if isinstance(meta, str) else json.dumps(meta, ensure_ascii=False),
                                        at=at or now()))


def existing_keys(job_id=None):
    q = select(cands.c.key)
    if job_id:
        q = q.where(cands.c.job_id == job_id)
    with engine.begin() as c:
        return {r[0] for r in c.execute(q)}


def dnc_keys():
    with engine.begin() as c:
        return {r[0] for r in c.execute(select(dnc.c.key))}


def add_dnc(keys, reason=""):
    have = dnc_keys()
    with engine.begin() as c:
        for k in keys:
            if k and k not in have:
                c.execute(insert(dnc).values(key=k, reason=reason, at=now()))


def save_candidates(job_id, df):
    """Thêm người mới (bỏ qua người đã có trong job), cập nhật điểm người đã có ở stage Mới. Trả về số người mới."""
    have = existing_keys(job_id)
    new = 0
    with engine.begin() as c:
        for r in df.to_dict("records"):
            vals = {k: r.get(k) for k in CAND_COLS if k in r and k not in ("id", "job_id", "created_at")}
            for k, v in list(vals.items()):
                if isinstance(v, float) and pd.isna(v):
                    vals[k] = None
            vals["updated_at"] = now()
            if r["key"] in have:
                keep = {k: vals[k] for k in ("score", "ai_score", "ai_note", "skills_hit", "skills_miss", "descr")
                        if k in vals}
                c.execute(update(cands).where(and_(cands.c.job_id == job_id, cands.c.key == r["key"],
                                                   cands.c.stage == "Mới")).values(**keep))
            else:
                vals.update(job_id=job_id, stage="Mới", created_at=now())
                c.execute(insert(cands).values(**vals))
                new += 1
    if new:
        log(job_id, None, "found", meta={"n": new})
    return new


def get_cands(job_id=None, stages=None, ids=None):
    q = select(cands)
    if job_id:
        q = q.where(cands.c.job_id == job_id)
    if stages:
        q = q.where(cands.c.stage.in_(stages))
    if ids:
        q = q.where(cands.c.id.in_(list(ids)))
    with engine.begin() as c:
        return pd.DataFrame([dict(r._mapping) for r in c.execute(q)], columns=CAND_COLS)


def update_cand(cid, **kw):
    kw["updated_at"] = now()
    with engine.begin() as c:
        c.execute(update(cands).where(cands.c.id == cid).values(**kw))


EVENT_OF_STAGE = {"Đã reply": "replied", "Quan tâm": "interested", "Đã gọi": "called", "Đã gửi KH": "submitted", "Phỏng vấn": "interview", "Offer": "offer",
                  "Nhận việc": "hired", "Không quan tâm": "not_interested", "Không hợp": "rejected",
                  "Đã duyệt": "approved"}


def set_stage(cid, stage, reason="", by="user"):
    df = get_cands(ids=[cid])
    if df.empty:
        return
    row = df.iloc[0]
    if row["stage"] == stage:
        return
    kw = {"stage": stage}
    if reason:
        kw["reason"] = reason
    if stage not in ACTIVE_STAGES:
        kw["seq_active"] = False
        kw["task"] = None
    update_cand(cid, **kw)
    log(int(row["job_id"]), cid, EVENT_OF_STAGE.get(stage, "stage"), meta={"stage": stage, "reason": reason, "by": by})


def approve(cids):
    for cid in cids:
        df = get_cands(ids=[cid])
        if df.empty:
            continue
        update_cand(cid, stage="Đã duyệt", seq_active=True, next_step=0, next_at=now(), approved_at=now())
        log(int(df.iloc[0]["job_id"]), cid, "approved", meta={"source": df.iloc[0]["source"]})


def reject(cids, reasons=None):
    reasons = reasons or {}
    for cid in cids:
        set_stage(cid, "Không hợp", reasons.get(cid, ""))


def events_df(job_id=None, start=None, end=None):
    q = select(events)
    if job_id:
        q = q.where(events.c.job_id == job_id)
    if start:
        q = q.where(events.c.at >= start)
    if end:
        q = q.where(events.c.at < end)
    with engine.begin() as c:
        return pd.DataFrame([dict(r._mapping) for r in c.execute(q)],
                            columns=["id", "job_id", "cand_id", "type", "channel", "step", "at", "meta"])


def count_events_today(type_):
    start = (dt.datetime.utcnow() + VN).replace(hour=0, minute=0, second=0, microsecond=0) - VN
    with engine.begin() as c:
        return c.execute(select(func.count()).select_from(events).where(
            and_(events.c.type == type_, events.c.at >= start))).scalar() or 0
