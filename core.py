# -*- coding: utf-8 -*-
"""Bộ não tìm kiếm: hiểu JD, tìm đa nguồn, chấm điểm, AI, tra liên hệ nhiều tầng."""
import json
import re
from functools import lru_cache

import pandas as pd
import requests

from config import get

SERPER_KEY = get("SERPER_API_KEY")
GEMINI_KEY = get("GEMINI_API_KEY")
GITHUB_TOKEN = get("GITHUB_TOKEN")
CONTACTOUT_KEY = get("CONTACTOUT_API_KEY")
GEMINI_MODELS = list(dict.fromkeys([m for m in [get("GEMINI_MODEL"), "gemini-flash-latest",
                                                "gemini-2.5-flash", "gemini-2.0-flash"] if m]))
_state = {"gem_model": None}

COUNTRIES = {
    "Vietnam": {"gl": "vn", "cities": ["Ho Chi Minh City", "Hanoi", "Da Nang"],
                "alias": ["vietnam", "viet nam", "việt nam", "ho chi minh", "hồ chí minh", "hcmc", "saigon",
                          "sài gòn", "hanoi", "ha noi", "hà nội", "da nang", "đà nẵng"]},
    "Indonesia": {"gl": "id", "cities": ["Jakarta", "Bandung", "Surabaya", "Yogyakarta"],
                  "alias": ["indonesia", "jakarta", "bandung", "surabaya", "yogyakarta", "bali", "tangerang",
                            "bekasi"]},
    "Malaysia": {"gl": "my", "cities": ["Kuala Lumpur", "Selangor", "Penang", "Johor"],
                 "alias": ["malaysia", "kuala lumpur", "selangor", "penang", "johor", "cyberjaya",
                           "petaling jaya", "putrajaya"]},
    "Philippines": {"gl": "ph", "cities": ["Manila", "Makati", "Taguig", "Cebu"],
                    "alias": ["philippines", "manila", "makati", "taguig", "bgc", "cebu", "quezon city", "pasig"]},
    "Thailand": {"gl": "th", "cities": ["Bangkok", "Chiang Mai"], "alias": ["thailand", "bangkok", "chiang mai"]},
    "Singapore": {"gl": "sg", "cities": ["Singapore"], "alias": ["singapore"]},
}
DEFAULT_COUNTRIES = ["Vietnam", "Indonesia", "Malaysia", "Philippines", "Thailand"]
DEFAULT_EXCLUDE = ["intern", "internship", "fresher", "student", "recruiter", "talent acquisition"]

GH_LANG = {"go": "Go", "golang": "Go", "python": "Python", "java": "Java", "javascript": "JavaScript",
           "typescript": "TypeScript", "php": "PHP", "laravel": "PHP", "ruby": "Ruby", "ruby on rails": "Ruby",
           "rails": "Ruby", "c#": "C#", ".net": "C#", "c++": "C++", "kotlin": "Kotlin", "swift": "Swift",
           "rust": "Rust", "scala": "Scala", "flutter": "Dart", "dart": "Dart", "react": "JavaScript",
           "node.js": "JavaScript", "nodejs": "JavaScript", "vue": "Vue", "embedded": "C", "firmware": "C",
           "terraform": "HCL", "solidity": "Solidity", "elixir": "Elixir"}

SKILLS = ["java", "spring boot", "kotlin", "golang/go", "python", "django", "fastapi", "flask", "node.js/nodejs",
          "nestjs", "javascript", "typescript", "react/react.js/reactjs", "next.js/nextjs", "vue/vue.js", "angular",
          "php", "laravel", "ruby on rails/rails", "ruby", "c#", ".net/dotnet", "c++", "rust", "scala", "swift",
          "flutter", "react native", "android", "ios", "graphql", "microservices", "mysql",
          "postgresql/postgres", "mongodb", "redis", "elasticsearch", "kafka", "rabbitmq", "aws", "azure",
          "gcp/google cloud", "docker", "kubernetes/k8s", "terraform", "ansible", "jenkins", "ci/cd", "linux",
          "devops", "sre", "power bi", "tableau", "dax", "etl", "airflow", "spark", "databricks", "snowflake",
          "dbt", "machine learning", "deep learning", "pytorch", "tensorflow", "llm", "nlp", "computer vision",
          "embedded", "rtos", "firmware", "stm32", "esp32", "fpga", "d365/dynamics 365", "sap", "salesforce",
          "selenium", "cypress", "playwright", "automation testing", "blockchain", "solidity",
          "amazon seller central", "shopee", "lazada", "tiktok shop", "fintech", "sql"]
DOMAIN = {"fintech", "shopee", "lazada", "tiktok shop"}

ROLE_WORDS = (r"(?:engineer|developer|analyst|architect|manager|specialist|consultant|scientist|designer|"
              r"executive|administrator|tester|lead)")
TITLE_RE = re.compile(r"((?:[A-Za-z.#+/-]+\s){0,3}" + ROLE_WORDS + r")\b", re.I)
SENIORITY = re.compile(r"\b(senior|sr\.?|junior|jr\.?|mid|middle|lead|principal|staff|head of|chief|the|a|an|our|"
                       r"we|are|looking|for|hiring|job|title|position|role)\b", re.I)


# ------------------------------------------------------------- tiện ích ------
def term_re(t):
    return re.compile(r"(?<![a-z0-9])" + re.escape(t.lower()) + r"(?![a-z0-9+#])", re.I)


def has(text, alts):
    return any(term_re(a).search(text or "") for a in alts)


def quote(t):
    return f'"{t}"' if re.search(r"[\s.#+]", t) else t


def or_group(items):
    items = [quote(i) for i in items]
    return items[0] if len(items) == 1 else "(" + " OR ".join(items) + ")"


def detect_countries(text):
    low = f" {(text or '').lower()} "
    return [n for n, c in COUNTRIES.items() if any(a in low for a in c["alias"])]


def norm_url(u):
    u = (u or "").strip()
    if u and not u.startswith("http"):
        u = "https://" + u
    u = u.split("?")[0].split("#")[0].rstrip("/")
    u = re.sub(r"^https?://([a-z]{2,3}\.)?linkedin\.com", "https://www.linkedin.com", u, flags=re.I)
    return u.lower()


def split_terms(t):
    return [x.strip(" .-:") for x in re.split(r",|;|\bvà\b|\band\b|\bhoặc\b|\bor\b", t) if x.strip(" .-:")]


# ------------------------------------------------------------- hiểu JD -------
def heuristic_criteria(jd, notes):
    text = jd + "\n" + notes
    low = text.lower()
    lines = [l.strip() for l in jd.splitlines() if l.strip()]
    cand_lines = lines[:5] + [l for l in lines if re.match(r"(job\s*title|position|role|vị trí)\b", l, re.I)]
    titles = []
    for l in cand_lines:
        for m in TITLE_RE.finditer(l):
            t = re.sub(r"^((senior|sr\.?|junior|jr\.?|mid|middle|principal|staff|head of|chief|the|a|an|our|we|are|"
                       r"looking|for|hiring|job|title|position|role|current|experienced?|leading|lead of)\s+)+", "",
                       m.group(1).strip(), flags=re.I).strip(" -–:/")
            if re.search(r"\b(not required|years?|experience)\b", l, re.I) and l is not lines[0]:
                continue
            if 1 <= len(t.split()) <= 4 and t.lower() not in [x.lower() for x in titles]:
                titles.append(t.title() if t.islower() else t)
    tl = " ".join(titles).lower() + " " + low[:400]
    for key, extra in [("full stack", ["Full Stack Developer", "Fullstack Engineer"]),
                       ("fullstack", ["Full Stack Developer", "Fullstack Engineer"]),
                       ("backend", ["Backend Engineer", "Backend Developer"]),
                       ("back-end", ["Backend Engineer", "Backend Developer"]),
                       ("frontend", ["Frontend Engineer", "Frontend Developer"]),
                       ("devops", ["DevOps Engineer", "Site Reliability Engineer"]),
                       ("embedded", ["Embedded Engineer", "Firmware Engineer"]),
                       ("data engineer", ["Data Engineer"]),
                       ("business intelligence", ["BI Developer", "Power BI Developer", "BI Analyst"]),
                       ("business analyst", ["Business Analyst"]),
                       ("tech lead", ["Tech Lead", "Technical Lead", "Engineering Lead"])]:
        if key in tl:
            titles += [e for e in extra if e.lower() not in [x.lower() for x in titles]]
    if not titles and re.search(r"engineer|developer", low):
        titles = ["Software Engineer", "Software Developer"]
    req = re.search(r"(?:requirements?|qualifications?|must[- ]have|what you(?:'ll)? (?:need|bring)|you have|yêu cầu)"
                    r"(?P<body>.*?)"
                    r"(?:nice[- ]to[- ]have|preferred|bonus|good to have|benefits?|ưu tiên|quyền lợi|$)",
                    jd, re.I | re.S)
    req_text = req.group("body") if req and req.group("body").strip() else jd

    def found_in(t):
        hits = [(min(m.start() for a in s.split("/") for m in [term_re(a).search(t)] if m), s)
                for s in SKILLS if has(t, s.split("/"))]
        return [s for _, s in sorted(hits)]
    groups_ = []
    for line in req_text.splitlines():
        sk = [x for x in found_in(line) if x not in DOMAIN]
        if not sk:
            continue
        if len(sk) > 1 and re.search(r"\bor\b|\bhoặc\b|/|any of|one of", line, re.I):
            groups_.append("/".join(dict.fromkeys(a for x in sk for a in x.split("/"))))   # 1 nhóm "hoặc"
        else:
            groups_ += sk
    req_sk = list(dict.fromkeys(groups_))
    all_sk = found_in(jd)
    must = req_sk[:3] if req_sk else [x for x in all_sk if x not in DOMAIN][:2]
    in_must = {a for g in must for a in g.split("/")}
    nice = [s for s in all_sk if s not in must and not set(s.split("/")) <= in_must][:6]
    nice += [s for s in found_in(notes) if s not in must and s not in nice]
    excl = list(DEFAULT_EXCLUDE)
    for m in re.finditer(r"(?:không lấy|không|ko|loại|exclude|no)\s+([a-zA-Z][\w .-]{2,25})", notes, re.I):
        w = m.group(1).strip().split(",")[0].strip().lower()
        if w and w not in excl:
            excl.append(w)
    return {"titles": titles[:6], "must": must, "nice": nice, "exclude": excl,
            "countries": detect_countries(text) or DEFAULT_COUNTRIES, "extra": []}


def heuristic_refine(crit, fb):
    c = {k: list(v) for k, v in crit.items()}
    for sent in re.split(r"[.\n!]+", fb):
        sl = sent.lower().strip()
        m = re.search(r"(phải có|cần có|bắt buộc|must have|must|required?)\s*:?\s*(.+)", sl)
        if m:
            for t in split_terms(m.group(2)):
                sk = next((s for s in SKILLS if has(t, s.split("/"))), t)
                if sk not in c["must"]:
                    c["must"].append(sk)
                c["nice"] = [n for n in c["nice"] if n != sk]
            continue
        m = re.search(r"(không lấy|không cần|bỏ|loại|không|ko|exclude|no)\s+(người\s+)?(.+)", sl)
        if m:
            c["exclude"] += [t for t in split_terms(m.group(3)) if len(t) < 30 and t not in c["exclude"]]
            continue
        m = re.search(r"(chức danh|title|vị trí)\s*:?\s*(.+)", sent, re.I)
        if m:
            c["titles"] = split_terms(m.group(2))
            continue
        m = re.search(r"(ưu tiên|prefer|thêm|plus)\s*:?\s*(.+)", sl)
        if m:
            c["extra"] += [t for t in split_terms(m.group(2)) if t not in c["extra"] and not detect_countries(t)]
    cs = detect_countries(fb)
    if cs:
        c["countries"] = cs
    c["must"] = c["must"][:5]
    return c


def normalize_crit(c):
    out = {k: [str(x).strip() for x in (c.get(k) or []) if str(x).strip()]
           for k in ["titles", "must", "nice", "extra", "exclude", "countries", "companies"]}
    out["countries"] = [x for x in out["countries"] if x in COUNTRIES] or DEFAULT_COUNTRIES
    out["exclude"] = list(dict.fromkeys([x.lower() for x in out["exclude"]] + DEFAULT_EXCLUDE))
    return out


# ------------------------------------------------------------------- AI ------
def _vernum(name):
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
    return float(m.group(1)) if m else 0


def gemini_models():
    """Hỏi Google danh sách model đang hoạt động với key này, ưu tiên bản Flash mới nhất (ổn định)."""
    if _state.get("models"):
        return _state["models"]
    found = []
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", timeout=30,
                         params={"key": GEMINI_KEY, "pageSize": 200})
        r.raise_for_status()
        for m in r.json().get("models", []):
            n = m.get("name", "").split("/")[-1]
            if "generateContent" not in m.get("supportedGenerationMethods", []) or "flash" not in n:
                continue
            if any(x in n for x in ["tts", "live", "audio", "image", "embedding", "robotics", "omni", "exp",
                                    "thinking", "translate"]):
                continue
            found.append(n)
    except Exception as e:
        _state["last_error"] = f"Không lấy được danh sách model: {e}"
    stable = sorted([n for n in found if "preview" not in n and "lite" not in n], key=_vernum, reverse=True)[:2]
    lite = sorted([n for n in found if "preview" not in n and "lite" in n], key=_vernum, reverse=True)[:2]
    prev = sorted([n for n in found if "preview" in n], key=_vernum, reverse=True)
    _state["models"] = list(dict.fromkeys([m for m in GEMINI_MODELS[:1] if get("GEMINI_MODEL")] + stable + lite + prev
                                          + ["gemini-flash-latest", "gemini-2.5-flash"]))
    return _state["models"]


def _text_of(resp):
    parts = resp["candidates"][0]["content"]["parts"]
    txt = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    txt = re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip()
    return json.loads(txt)


def gemini(prompt):
    """Gọi Gemini nhanh: tối đa ~4 model, mỗi lần chờ tối đa 60 giây, model lỗi thì bỏ qua cho các lần sau."""
    import time
    last = None
    bad = _state.setdefault("bad_models", set())
    start = time.time()
    tried = 0
    for model in dict.fromkeys([_state["gem_model"]] + gemini_models()):
        if not model or model in bad:
            continue
        if tried >= 4 or time.time() - start > 120:
            break
        tried += 1
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              params={"key": GEMINI_KEY}, timeout=60,
                              json={"contents": [{"parts": [{"text": prompt}]}],
                                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2,
                                                         "thinkingConfig": {"thinkingBudget": 0}}})
        except requests.RequestException as e:
            last = f"{model}: không phản hồi ({e.__class__.__name__})"
            continue
        if r.status_code == 400 and "thinking" in r.text.lower():   # model không hỗ trợ tắt "suy nghĩ" -> gọi lại thường
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  params={"key": GEMINI_KEY}, timeout=60,
                                  json={"contents": [{"parts": [{"text": prompt}]}],
                                        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}})
            except requests.RequestException as e:
                last = f"{model}: không phản hồi ({e.__class__.__name__})"
                continue
        if r.status_code == 429:                                # hết lượt miễn phí của model này -> thử model khác
            last = f"{model}: hết lượt miễn phí (429)"
            time.sleep(2)
            continue
        if r.status_code >= 400:
            last = f"{model}: lỗi {r.status_code} {r.text[:200]}"
            if r.status_code in (400, 403, 404):                # model không dùng được -> bỏ hẳn
                bad.add(model)
            continue
        try:
            out = _text_of(r.json())
        except Exception as e:
            last = f"{model}: trả lời không đọc được ({e})"
            continue
        _state["gem_model"] = model
        _state["last_error"] = ""
        return out
    _state["last_error"] = last or "Không có model Gemini nào dùng được"
    raise RuntimeError(_state["last_error"])


def ai_status():
    """Dùng cho nút Kiểm tra AI."""
    if not GEMINI_KEY:
        return False, "Chưa có GEMINI_API_KEY"
    try:
        r = gemini('Trả JSON {"ok": true}')
        return bool(r.get("ok")), f"AI hoạt động · model {_state['gem_model']}"
    except Exception as e:
        return False, str(e)


def ai_more_companies(crit, n=15):
    try:
        r = gemini(f"""Liệt kê thêm {n} công ty KHÁC (không trùng danh sách đã có) ở {crit['countries']} nơi người làm
{crit['titles'][:3]} với kỹ năng {crit['must']} hay làm việc (startup, công ty tech, outsourcing lớn, ngân hàng số…).
Đã có: {crit.get('companies', [])}. Trả JSON {{"companies": ["..."]}} – tên ngắn như trên LinkedIn.""")
        have = {c.lower() for c in crit.get("companies", [])}
        return [c for c in r.get("companies", []) if c and c.lower() not in have][:n]
    except Exception:
        return []


def understand(jd, notes):
    if GEMINI_KEY:
        try:
            r = gemini(f"""Bạn là chuyên gia sourcing IT ở Đông Nam Á. Đọc JD và GHI CHÚ (ghi chú quan trọng hơn JD).
Trả JSON:
{{"job_name": "tên job ngắn, ví dụ 'Senior Golang Engineer – Fintech (ID)'",
 "titles": [4-7 chức danh tiếng Anh ứng viên phù hợp hay ghi trên LinkedIn, không kèm Senior/Junior],
 "must": [2-4 kỹ năng cốt lõi bắt buộc; mỗi mục "tên/tên khác", ví dụ "golang/go"],
 "nice": [tối đa 6 kỹ năng điểm cộng],
 "extra": [tối đa 4 từ khoá khác cần ưu tiên từ ghi chú],
 "exclude": [từ loại trừ, luôn gồm intern, fresher, student, recruiter],
 "countries": [chỉ chọn trong {list(COUNTRIES)}; rỗng nếu không nói],
 "companies": [12-20 công ty ở các quốc gia trên nơi ứng viên phù hợp hay làm (đối thủ, công ty cùng ngành/công nghệ,
               công ty tech lớn trong khu vực), tên ngắn như trên LinkedIn]}}
JD:
{jd[:8000]}
GHI CHÚ:
{notes[:2000]}""")
            return normalize_crit(r), r.get("job_name") or ""
        except Exception:
            pass
    c = heuristic_criteria(jd, notes)
    first = next((l.strip() for l in jd.splitlines() if l.strip()), "")
    return normalize_crit(c), (first[:60] if 3 <= len(first) <= 80 else (c["titles"][0] if c["titles"] else "Job mới"))


def refine(crit, feedback, jd):
    if GEMINI_KEY:
        try:
            r = gemini(f"""Bạn là chuyên gia sourcing. Sửa TIÊU CHÍ theo YÊU CẦU CHỈNH của recruiter (kết quả chưa đúng ý):
thêm/bớt chức danh, chuyển kỹ năng giữa must/nice, thêm từ loại trừ, đổi quốc gia (chỉ trong {list(COUNTRIES)}).
Giữ nguyên phần không được nhắc. must tối đa 4 mục dạng "tên/tên khác".
Nếu đổi quốc gia/ngành thì cập nhật luôn danh sách companies (12-20 công ty nơi ứng viên phù hợp hay làm).
Trả JSON các khoá: titles, must, nice, extra, exclude, countries, companies.
TIÊU CHÍ: {json.dumps(crit, ensure_ascii=False)}
YÊU CẦU CHỈNH: {feedback}
JD: {jd[:3000]}""")
            return normalize_crit({k: r.get(k, crit.get(k, [])) for k in crit})
        except Exception:
            pass
    return normalize_crit(heuristic_refine(crit, feedback))


def ai_rank(df, crit, jd, notes, examples, top=60):
    """examples: {'ok': [headline...], 'no': [(headline, lý do)...]} – học từ cách recruiter duyệt."""
    scores = {}
    if not GEMINI_KEY or df.empty:
        return scores
    rows = df.head(top)
    ex = ""
    if examples.get("ok") or examples.get("no"):
        ex = ("VÍ DỤ RECRUITER ĐÃ DUYỆT (hợp): " + json.dumps(examples.get("ok", [])[:10], ensure_ascii=False) +
              "\nVÍ DỤ RECRUITER ĐÃ BỎ (không hợp, kèm lý do): " +
              json.dumps(examples.get("no", [])[:10], ensure_ascii=False))
    for start in range(0, len(rows), 25):
        chunk = rows.iloc[start:start + 25]
        payload = [{"id": str(r["key"]), "ten": r["name"], "chuc_danh": r["title"], "mo_ta": str(r["descr"])[:400],
                    "dia_diem": r["location"], "nguon": r["source"]} for _, r in chunk.iterrows()]
        try:
            res = gemini(f"""Bạn là recruiter giỏi. Chấm mức phù hợp 0-100 của từng ứng viên với vị trí.
Tôn trọng GHI CHÚ (dòng càng sau càng quan trọng) và học theo VÍ DỤ duyệt/bỏ của recruiter nếu có.
RÕ RÀNG không đạt yêu cầu bắt buộc (sai quốc gia, sai vai trò, thiếu kỹ năng bắt buộc, thuộc nhóm bị loại) -> dưới 40.
Chỉ thiếu thông tin -> 50-65. Lý do tiếng Việt, tối đa 15 từ.
Trả JSON: [{{"id": "<id>", "diem": <0-100>, "ly_do": "..."}}]
JD: {jd[:3000]}
GHI CHÚ: {notes[-2500:]}
TIÊU CHÍ: {json.dumps(crit, ensure_ascii=False)}
{ex}
ỨNG VIÊN: {json.dumps(payload, ensure_ascii=False)}""")
            if isinstance(res, dict):
                res = res.get("items") or res.get("ung_vien") or next((v for v in res.values() if isinstance(v, list)), [])
            for x in res:
                scores[str(x["id"])] = (int(x.get("diem", 0)), x.get("ly_do", ""))
        except Exception as e:
            _state["last_error"] = str(e)
            continue
    return scores


def ai_messages(jd, notes, role):
    """Tạo sequence theo khung InMail của Bích."""
    if not GEMINI_KEY:
        return None
    try:
        return gemini(f"""Viết bộ tin nhắn tuyển dụng tiếng Anh cho vị trí "{role}". Giữ nguyên biến {{ten}} (tên) và {{chuc_danh}}.
1) "email": email đầu tiên, bắt đầu "Hi {{ten}},", câu thứ hai đúng nguyên văn:
"Bich here from High Five (www.highfive.global) — we help all tech talents connect with global companies."
rồi 1 đoạn 2 câu về công ty và vai trò (không nêu tên khách hàng nếu không được phép), rồi "Quick details:" gạch đầu dòng
(location/work mode, salary, contract, interview rounds, ghi chú như visa – chỉ ghi điều có trong JD/ghi chú),
kết thúc đúng "Open to a quick chat?".
2) "subject": tiêu đề email ngắn.
3) "connect": lời nhắn kết bạn LinkedIn DƯỚI 280 ký tự, bắt đầu "Hi {{ten}}," nhắc High Five và vai trò, thân thiện.
4) "fu1" (bước 2, ngày 3): nhắc lại ngắn 2-3 câu, thân thiện.
5) "fu2" (bước 3, ngày 7): góc khác – nêu 1-2 điểm hấp dẫn nhất của job (lương, remote, công nghệ, visa…), 3-4 câu.
6) "fu3" (bước 4, ngày 14): email chào kết thúc lịch sự, mời giới thiệu bạn bè phù hợp, mở đường cho cơ hội sau.
Trả JSON: {{"subject": "...", "email": "...", "connect": "...", "fu1": "...", "fu2": "...", "fu3": "..."}}
JD: {jd[:5000]}
GHI CHÚ: {notes[:1500]}""")
    except Exception:
        return None


# ------------------------------------------------------------ nguồn: Google --
@lru_cache(maxsize=4096)
def serper_search(query, gl, page):
    body = {"q": query, "num": 10, "page": page}
    if gl:
        body["gl"] = gl
    r = requests.post("https://google.serper.dev/search", json=body, timeout=30,
                      headers={"X-API-KEY": SERPER_KEY, "Content-Type": "application/json"})
    r.raise_for_status()
    return tuple(r.json().get("organic", []))


def parse_linkedin(item):
    link = item.get("link", "")
    if "linkedin.com/in/" not in link:
        return None
    raw = re.sub(r"\s*[|\-–]\s*LinkedIn.*$", "", item.get("title", ""), flags=re.I)
    parts = [p.strip() for p in re.split(r"\s+[-–|]\s+", raw) if p.strip()]
    snip = item.get("snippet", "")
    cs = detect_countries(raw + " " + snip)
    url = norm_url(link)
    return {"key": url, "source": "LinkedIn (Google)", "name": parts[0] if parts else "",
            "title": " – ".join(parts[1:]), "descr": snip, "location": cs[0] if cs else "", "link": url}


def build_tiers(c):
    must = [g.split("/") for g in c["must"]]
    excl = " ".join("-" + quote(x) for x in c["exclude"][:6])
    title_part = or_group(c["titles"]) if c["titles"] else ""

    def q(skills, loc):
        parts = ["site:linkedin.com/in", title_part, " ".join(or_group(g) for g in skills), quote(loc), excl]
        return " ".join(p for p in parts if p)
    comps = c.get("companies") or []
    tiers = [[], [], [], []]
    for cn in c["countries"]:
        gl = COUNTRIES[cn]["gl"]
        for loc in [cn] + COUNTRIES[cn]["cities"]:
            tiers[0].append((q(must, loc), gl))
            if len(must) > 1:
                tiers[2].append((q(must[:1], loc), gl))
            tiers[3].append((q([], loc), gl))
        # tầng "săn theo công ty": người đang/đã làm ở các công ty phù hợp (giống cách headhunter làm)
        for i in range(0, len(comps), 3):
            grp = or_group(comps[i:i + 3])
            parts = ["site:linkedin.com/in", title_part, grp, " ".join(or_group(g) for g in must[:1]), quote(cn), excl]
            tiers[1].append((" ".join(p for p in parts if p), gl))
    return [list(dict.fromkeys(t)) for t in tiers]


# ------------------------------------------------------------ nguồn: GitHub --
def gh_headers():
    h = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        h["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return h


@lru_cache(maxsize=512)
def github_search(query):
    r = requests.get("https://api.github.com/search/users", headers=gh_headers(), timeout=30,
                     params={"q": query, "per_page": 30, "sort": "followers"})
    r.raise_for_status()
    return tuple(u["login"] for u in r.json().get("items", []))


@lru_cache(maxsize=2048)
def github_user(login):
    r = requests.get(f"https://api.github.com/users/{login}", headers=gh_headers(), timeout=30)
    r.raise_for_status()
    return r.json()


def parse_github(u, lang):
    cs = detect_countries(u.get("location") or "")
    url = norm_url(u.get("html_url"))
    desc = " · ".join(x for x in [u.get("bio") or "", u.get("company") or "", f"Code chính: {lang}",
                                 f"{u.get('public_repos', 0)} repo, {u.get('followers', 0)} follower",
                                 "Đang tìm việc (hireable)" if u.get("hireable") else "", u.get("blog") or ""] if x)
    return {"key": url, "source": "GitHub", "name": u.get("name") or u.get("login"),
            "title": (u.get("bio") or "")[:120], "descr": desc,
            "location": cs[0] if cs else (u.get("location") or ""), "link": url, "email": u.get("email") or "",
            "contact_src": "GitHub" if u.get("email") else ""}


# ------------------------------------------------------- tra email / SĐT -----
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+|00)(?:84|62|60|63|66|65)[\s.-]?\d(?:[\s.-]?\d){7,10}"
                      r"|\b0\d{2,3}[\s.-]?\d{3}[\s.-]?\d{3,4}\b")
BAD_EMAIL = ("noreply", "no-reply", "example.", "sentry", "wixpress", "users.noreply", "@2x", ".png", ".jpg",
             "domain.com", "email.com", "yourname")


def good_email(e):
    return bool(e) and not any(b in e.lower() for b in BAD_EMAIL)


@lru_cache(maxsize=1024)
def gh_commit_emails(login):
    out = []
    try:
        repos = requests.get(f"https://api.github.com/users/{login}/repos", headers=gh_headers(), timeout=30,
                             params={"sort": "pushed", "per_page": 6, "type": "owner"}).json()
        for rp in [r for r in repos if isinstance(r, dict) and not r.get("fork")][:3]:
            cm = requests.get(f"https://api.github.com/repos/{login}/{rp['name']}/commits", headers=gh_headers(),
                              params={"author": login, "per_page": 5}, timeout=30).json()
            for c in cm if isinstance(cm, list) else []:
                e = ((c.get("commit") or {}).get("author") or {}).get("email", "")
                if good_email(e) and e not in out:
                    out.append(e)
            if out:
                break
    except Exception:
        pass
    return tuple(out)


@lru_cache(maxsize=1024)
def web_contacts(name, place):
    toks = [t.lower() for t in re.findall(r"\w{3,}", name)]
    if not toks or not SERPER_KEY:
        return (), (), ""
    q = f'"{name}" {quote(place) if place else ""} (email OR "@gmail.com" OR phone OR contact OR cv) -site:linkedin.com'
    emails, phones, src = [], [], ""
    for it in serper_search(q, "", 1):
        txt = f"{it.get('title', '')} {it.get('snippet', '')}"
        if sum(t in txt.lower() for t in toks) < min(2, len(toks)):
            continue
        for e in EMAIL_RE.findall(txt):
            if good_email(e) and e not in emails:
                emails.append(e)
                src = src or it.get("link", "")
        for p in PHONE_RE.findall(txt):
            p = re.sub(r"[\s.-]", " ", p).strip()
            if p not in phones:
                phones.append(p)
                src = src or it.get("link", "")
    return tuple(emails[:2]), tuple(phones[:2]), src


def _walk(o, emails, phones):
    if isinstance(o, dict):
        for k, v in o.items():
            if "phone" in k.lower() and isinstance(v, (str, list)):
                for p in (v if isinstance(v, list) else [v]):
                    if isinstance(p, str) and re.search(r"\d{7,}", re.sub(r"\D", "", p)):
                        phones.append(p)
            else:
                _walk(v, emails, phones)
    elif isinstance(o, list):
        for v in o:
            _walk(v, emails, phones)
    elif isinstance(o, str):
        emails += [e for e in EMAIL_RE.findall(o) if good_email(e)]


def contactout_enrich(linkedin_url):
    if not CONTACTOUT_KEY or "linkedin.com/in/" not in (linkedin_url or ""):
        return [], []
    r = requests.get("https://api.contactout.com/v1/people/linkedin", timeout=40,
                     params={"profile": linkedin_url, "include_phone": "true"},
                     headers={"authorization": "basic", "token": CONTACTOUT_KEY})
    r.raise_for_status()
    emails, phones = [], []
    _walk(r.json().get("profile") or {}, emails, phones)
    return list(dict.fromkeys(emails))[:3], list(dict.fromkeys(phones))[:2]


def enrich_contact(row, use_paid=True):
    """Tra liên hệ nhiều tầng: miễn phí trước (GitHub, trang web công khai), rồi ContactOut nếu có key."""
    emails = [e.strip() for e in str(row.get("email") or "").split(",") if e.strip()]
    phones = [p.strip() for p in str(row.get("phone") or "").split(",") if p.strip()]
    srcs = [s for s in str(row.get("contact_src") or "").split(" · ") if s]
    upd = {}
    link = str(row.get("link") or "")
    if "github.com/" in link:
        ge = [e for e in gh_commit_emails(link.rstrip("/").split("/")[-1]) if e not in emails]
        if ge:
            emails += ge
            srcs.append("GitHub")
    name = re.sub(r"[^\w\s.'-]", "", str(upd.get("name") or row.get("name") or "")).strip()
    if not emails and len(name.split()) >= 2 and "*" not in name:
        try:
            e2, p2, s2 = web_contacts(name, str(row.get("location") or ""))
            emails += [e for e in e2 if e not in emails]
            phones += [p for p in p2 if p not in phones]
            if s2:
                srcs.append(s2)
        except Exception:
            pass
    if use_paid and (not emails or not phones) and "linkedin.com/in/" in link:
        try:
            e3, p3 = contactout_enrich(link)
            emails += [e for e in e3 if e not in emails]
            phones += [p for p in p3 if p not in phones]
            if e3 or p3:
                srcs.append("ContactOut")
        except Exception:
            pass
    upd.update(email=", ".join(emails[:2]), phone=", ".join(phones[:2]),
               contact_src=" · ".join(dict.fromkeys(srcs)))
    return upd


# --------------------------------------------------------------- chấm điểm ---
def rule_score(row, c):
    text = " ".join(str(row.get(k, "") or "") for k in ["title", "descr"])
    must = [g.split("/") for g in c["must"]]
    nice = [g.split("/") for g in c["nice"] + c["extra"]]
    mh = [g[0] for g in must if has(text, g)]
    nh = [g[0] for g in nice if has(text, g)]
    xh = [x for x in c["exclude"] if has(text, [x])]
    title = str(row.get("title", "") or "")
    title_hit = any(term_re(t).search(title) for t in c["titles"]) or \
        any(t.lower().split()[0] in title.lower() for t in c["titles"] if t.split())
    s = (len(mh) / len(must) if must else 1) * 50 + (len(nh) / len(nice) if nice else 1) * 20
    s += 15 if title_hit else 0
    s += 15 if row.get("location") in c["countries"] else 0
    s += min(int(row.get("_seen", 1) or 1) - 1, 3) * 2
    s -= 25 * len(xh)
    return max(0, min(100, round(s))), ", ".join(mh), ", ".join(g[0] for g in must if g[0] not in mh)


# -------------------------------------------------------------- chạy tìm ----
def run_search(crit, jd, notes, opts, say=print, skip=frozenset(), pool=None, examples=None, used_q=None):
    """opts: target, budget, github. pool: DataFrame ứng viên từ các job khác (kho cũ)."""
    found = {}

    def add(rec):
        k = rec["key"]
        if k in skip:
            return
        if k in found:
            found[k]["_seen"] += 1
            if len(rec.get("descr", "")) > len(found[k].get("descr", "")):
                found[k]["descr"] = rec["descr"]
        else:
            rec["_seen"] = 1
            found[k] = rec

    target, budget = opts.get("target", 60), opts.get("budget", 30)
    if pool is not None and not pool.empty:
        n0 = len(found)
        for r in pool.fillna("").to_dict("records"):
            if r.get("stage") in ("Không hợp",):
                continue
            rec = {k: r.get(k, "") for k in ["key", "name", "title", "descr", "location", "link", "email", "phone",
                                             "contact_src"]}
            rec["source"] = "Kho của bạn"
            sc, _, _ = rule_score(rec, crit)
            if sc >= 60:
                add(rec)
        if len(found) > n0:
            say(f"📦 Kho cũ: {len(found) - n0} người hợp từ các job trước")
    used_q = used_q if used_q is not None else set()     # (câu, trang) đã chạy ở các lần trước
    used, errors = 0, 0

    def run_queries(qs, label=""):
        nonlocal used, errors
        if label:
            say(label + f" (đang có {len(found)} người mới)")
        for q, gl in qs:
            if len(found) >= target or used >= budget or errors >= 3:
                return
            for page in range(1, 6):
                if used >= budget or len(found) >= target:
                    return
                if f"{q}|{page}" in used_q:
                    continue
                used += 1
                try:
                    items = serper_search(q, gl, page)
                except Exception as e:
                    errors += 1
                    say(f"⚠️ Lỗi Google/Serper: {e}")
                    break
                used_q.add(f"{q}|{page}")
                for it in items:
                    rec = parse_linkedin(it)
                    if rec:
                        add(rec)
                if len(items) < 10:                            # hết kết quả -> đánh dấu các trang sau
                    used_q.update(f"{q}|{p}" for p in range(page + 1, 6))
                    break

    if SERPER_KEY:
        labels = ["", "🏢 Tìm theo công ty mục tiêu", "↘️ Nới tiêu chí: chỉ kỹ năng chính", "↘️ Nới tiêu chí: chỉ chức danh"]
        for level, tier in enumerate(build_tiers(crit)):
            if len(found) >= target or used >= budget:
                break
            run_queries(tier, labels[level])
        rounds = 0
        while len(found) < target and used < budget and GEMINI_KEY and rounds < 2:
            rounds += 1
            new = ai_more_companies(crit)
            if not new:
                break
            crit["companies"] = crit.get("companies", []) + new
            say(f"🧠 AI gợi ý thêm {len(new)} công ty mới: {', '.join(new[:6])}…")
            run_queries(build_tiers({**crit, "companies": new})[1])
        say(f"🔍 Google X-ray: {used} lượt mới · {len(found)} người MỚI")
    langs = sorted({GH_LANG[a.lower()] for g in crit["must"] for a in g.split("/") if a.lower() in GH_LANG})[:2]
    if opts.get("github", True) and langs:
        logins = []
        for cn in crit["countries"][:4]:
            for lang in langs:
                try:
                    logins += [(l, lang) for l in github_search(f'language:{quote(lang)} location:"{cn}" type:user')[:10]]
                except Exception:
                    break
        seen = set()
        logins = [(l, g) for l, g in logins if not (l in seen or seen.add(l))][:40 if GITHUB_TOKEN else 20]
        n0 = len(found)
        for login, lang in logins:
            try:
                add(parse_github(github_user(login), lang))
            except Exception:
                break
        say(f"🐙 GitHub: {len(found) - n0} developer")
    df = pd.DataFrame(found.values())
    if df.empty:
        return df
    for col in ["email", "phone", "contact_src", "link"]:
        if col not in df:
            df[col] = ""
        df[col] = df[col].fillna("")
    sc = df.apply(lambda r: rule_score(r, crit), axis=1, result_type="expand")
    df["score"], df["skills_hit"], df["skills_miss"] = sc[0], sc[1], sc[2]
    df = df.sort_values(["score", "_seen"], ascending=False).reset_index(drop=True)
    if GEMINI_KEY:
        say("🤖 AI đang chấm điểm…")
        ai = ai_rank(df, crit, jd, notes, examples or {}, top=opts.get("ai_top", 60))
        if not ai:
            say(f"⚠️ AI chưa chấm được điểm: {_state.get('last_error') or 'không rõ lỗi'}")
        else:
            say(f"✅ AI đã chấm {len(ai)} người (model {_state['gem_model']})")
        df["ai_score"] = [ai.get(str(k), (None, ""))[0] for k in df["key"]]
        df["ai_note"] = [ai.get(str(k), (None, ""))[1] for k in df["key"]]
    return df
