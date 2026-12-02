# -*- coding: utf-8 -*-
"""Chạy tự động theo lịch (GitHub Actions): gửi bước sequence đến hạn, đọc reply, gửi báo cáo tuần sáng thứ Hai."""
import datetime as dt
import os

import outreach
import store


def main():
    print("== Chạy sequence ==")
    outreach.run_due()
    print("== Kiểm tra reply ==")
    try:
        outreach.check_replies()
    except Exception as e:
        print("Lỗi đọc Gmail:", e)
    vn_now = dt.datetime.utcnow() + store.VN
    _, _, label = outreach.week_range(1)
    if (vn_now.weekday() == 0 and store.get_setting("last_report") != label) or os.environ.get("FORCE_REPORT"):
        if outreach.GMAIL and outreach.GMAIL_PW:
            print("== Gửi báo cáo tuần", outreach.send_report(1))


if __name__ == "__main__":
    main()
