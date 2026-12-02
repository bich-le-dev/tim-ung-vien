# -*- coding: utf-8 -*-
"""Đọc key/cài đặt: ưu tiên biến môi trường (GitHub Actions), sau đó Streamlit Secrets."""
import os


def get(key, default=""):
    v = os.environ.get(key)
    if v:
        return v
    try:
        import streamlit as st
        return st.secrets.get(key, default)
    except Exception:
        return default


def has(key):
    return bool(get(key))


INTEGRATIONS = [
    ("SERPER_API_KEY", "Google X-ray (LinkedIn)", "Bắt buộc – tìm profile qua Google"),
    ("GEMINI_API_KEY", "AI Gemini", "Rất nên có – hiểu JD/ghi chú, chấm điểm, viết tin, phân tích báo cáo"),
    ("DATABASE_URL", "Kho dữ liệu (Neon)", "Rất nên có – lưu job, ứng viên, sequence, báo cáo lâu dài"),
    ("GMAIL_ADDRESS", "Gmail", "Cho sequence email + đọc reply + nhận báo cáo tuần"),
    ("GMAIL_APP_PASSWORD", "Mật khẩu ứng dụng Gmail", "Đi cùng GMAIL_ADDRESS"),
    ("CONTACTOUT_API_KEY", "ContactOut", "Tuỳ chọn (trả phí) – email + SĐT từ link LinkedIn"),
    ("GITHUB_TOKEN", "GitHub", "Tuỳ chọn – tìm được nhiều developer hơn mỗi giờ"),
    ("APP_PASSWORD", "Mật khẩu app", "Tuỳ chọn – chặn người lạ dùng app"),
]
