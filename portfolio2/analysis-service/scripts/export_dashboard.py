"""
대시보드용 data.json 내보내기

Spring API(8081)를 불러서 PERIODS에 적힌 기간(지금은 최근 1년, 전체)의 통계와 AI 리뷰를
portfolio2/dashboard/data/dashboard.json 한 파일로 저장해요.
대시보드(정적 HTML)는 이 파일만 읽어요. 그래서 방문자는 LLM 응답을 기다리지 않아요.

실행 (analysis-service 폴더에서, Spring과 FastAPI가 켜져 있어야 해요):
  uv run python -m scripts.export_dashboard                 ← 통계 + 리뷰 (기간마다 리뷰 1개, 실패하면 1번 재시도)
  uv run python -m scripts.export_dashboard --skip-review   ← 통계만 빨리. 리뷰는 기존 파일의 것을 그대로 둬요
                                                              (리뷰 기간이 지금 기간과 다르면 "stale": true)
  uv run python -m scripts.export_dashboard --only-review all   ← 통계는 그대로 두고 그 기간 리뷰만 다시 (1번만 시도)
                                                              Gemini가 한가할 때 실패한 리뷰만 다시 만들 때 써요

저장이 끝나면 index.html의 CSS·JS 주소 ?v= 버전도 갱신해요 (scripts/stamp_assets.py, 파일 내용 지문).

리뷰를 새로 못 만들면(UNAVAILABLE) 기존 파일의 OK 리뷰를 지우지 않고 남겨요. 대신 "stale": true와
"staleReason": "KEPT_AFTER_FAILURE"를 붙여서 화면에 "예전 분석이에요"로 보여요.

새 라이브러리 없이 파이썬 기본 기능(urllib)만 써요.
"""

import argparse
import calendar
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.stamp_assets import stamp_index

# ===================== 설정: 내보낼 기간 =====================
# (키, 화면 이름, 몇 개월 전부터). None이면 전체 기간.
# 기간을 늘리려면 여기에 한 줄만 추가하면 돼요. 예) ("6m", "최근 6개월", 6)
# 리뷰도 기간마다 하나씩 만들어서, 기간이 늘면 Gemini 호출도 늘어요.
PERIODS = [
    ("1y", "최근 1년", 12),
    ("all", "전체", None),
]
# ============================================================

KST = ZoneInfo("Asia/Seoul")
DEFAULT_BASE_URL = "http://localhost:8081"
OUT_FILE = Path(__file__).resolve().parents[2] / "dashboard" / "data" / "dashboard.json"

STATS_TIMEOUT_SECONDS = 30
# Spring이 FastAPI를 최대 100초 기다리므로, 그보다 조금 길게 기다려요
REVIEW_TIMEOUT_SECONDS = 120
# Gemini 무료 사용량이 한꺼번에 몰리지 않게 리뷰 사이에 쉬는 시간
REVIEW_PAUSE_SECONDS = 5
# 리뷰가 UNAVAILABLE이면 이만큼 쉬었다가 한 번만 다시 시도
REVIEW_RETRY_WAIT_SECONDS = 20

NOTICES = [
    "손익은 평균 단가(이동평균법)로 계산해서 빗썸 앱의 숫자와 다를 수 있어요.",
    "외부에서 입금한 코인은 원가를 몰라서 손익 계산에서 뺐어요.",
    "개인 매매 기록을 돌아보는 자료이며, 투자 권유가 아니에요.",
]

# 공개 파일에 들어가면 안 되는 것들. 하나라도 보이면 저장하지 않고 멈춰요.
SENSITIVE_PATTERNS = {
    "UUID(주문 ID 모양)": re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"),
    "빗썸 주문 ID 모양": re.compile(r"\bC\d{15,}\b"),
    "Google API 키 모양": re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    "API 키 모양(sk-)": re.compile(r"\bsk-[0-9A-Za-z]{16,}"),
    "JWT 모양": re.compile(r"eyJ[0-9A-Za-z_\-]+\.[0-9A-Za-z_\-]+\.[0-9A-Za-z_\-]+"),
    "민감한 키 이름": re.compile(r'"(uuid|orderId|order_id|accessKey|access_key|secretKey|secret_key|password|account\w*|token)"\s*:',
                            re.IGNORECASE),
}


# ---------- 날짜 ----------

def months_ago(day: date, months: int) -> date:
    """n개월 전 같은 날. 그 달에 그 날짜가 없으면 말일로 (예: 3월 31일의 1개월 전 → 2월 28일)"""
    total = day.year * 12 + (day.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def period_range(today: date, months: int | None) -> tuple[date | None, date]:
    """양 끝 포함 기간. 전체 기간은 from을 비워서 Spring 기본값(처음부터)을 써요"""
    return (None if months is None else months_ago(today, months)), today


# ---------- HTTP ----------

def get_json(base_url: str, path: str, params: dict, timeout: int):
    query = urllib.parse.urlencode({k: v.isoformat() for k, v in params.items() if v is not None})
    url = f"{base_url}{path}" + (f"?{query}" if query else "")
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_review(base_url: str, params: dict) -> dict:
    """리뷰 한 번 요청. Spring은 실패해도 200 + status=UNAVAILABLE을 주지만,
    Spring 자체에 연결이 안 되는 경우도 같은 모양으로 바꿔서 돌려줘요."""
    try:
        return get_json(base_url, "/api/review", params, REVIEW_TIMEOUT_SECONDS)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        return {"status": "UNAVAILABLE", "review": None, "message": f"리뷰 요청 실패: {type(e).__name__}"}


def review_with_retry(base_url: str, params: dict) -> dict:
    result = fetch_review(base_url, params)
    if result.get("status") == "UNAVAILABLE":
        print(f"    리뷰를 만들 수 없어요({result.get('message')}). {REVIEW_RETRY_WAIT_SECONDS}초 뒤 한 번 더 시도해요…")
        time.sleep(REVIEW_RETRY_WAIT_SECONDS)
        result = fetch_review(base_url, params)
    return result


# ---------- 검사 / 저장 ----------

def find_sensitive(text: str) -> list[str]:
    return [name for name, pattern in SENSITIVE_PATTERNS.items() if pattern.search(text)]


def mark_stale(review: dict, period_from: str, period_to: str) -> dict:
    """리뷰가 만들어진 기간이 지금 통계 기간과 다르면 "stale": true.
    화면에서 "이전 기간 기준 리뷰"라고 안내할 때 써요.
    기간 정보가 없는 리뷰(SKIPPED, 연결 실패)는 비교할 수 없어서 false로 둬요."""
    review = dict(review)
    if review.get("staleReason") == STALE_KEPT:
        return review   # 실패해서 남긴 리뷰는 기간이 같아도 계속 stale
    if "from" in review and "to" in review:
        review["stale"] = (review["from"], review["to"]) != (period_from, period_to)
    else:
        review["stale"] = False
    if review["stale"]:
        review["staleReason"] = STALE_PERIOD
    else:
        review.pop("staleReason", None)
    return review


def prompt_versions(periods: list[dict]) -> list[str]:
    return sorted({p["review"]["promptVersion"] for p in periods
                   if p["review"] and p["review"].get("promptVersion")})


def circuit_state(base_url: str) -> str:
    """Spring 서킷 브레이커 상태 (CLOSED / OPEN / HALF_OPEN). 못 읽으면 "알 수 없음" """
    try:
        data = get_json(base_url, "/actuator/circuitbreakers", {}, STATS_TIMEOUT_SECONDS)
        return data["circuitBreakers"]["analysisService"]["state"]
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError):
        return "알 수 없음"


def only_review(base_url: str, keys: list[str]) -> None:
    """통계는 기존 파일 그대로 두고, 고른 기간의 리뷰만 한 번씩 다시 만들어요. 실패하면 그 자리에서 멈춰요"""
    data = load_previous_data()
    if not data:
        sys.exit(f"{OUT_FILE}이 없어요. 먼저 전체 내보내기를 한 번 해 주세요.")
    by_key = {p["key"]: p for p in data["periods"]}
    unknown = [k for k in keys if k not in by_key]
    if unknown:
        sys.exit(f"없는 기간이에요: {', '.join(unknown)} (가능: {', '.join(by_key)})")

    state = circuit_state(base_url)
    print(f"서킷 브레이커 상태: {state}")
    if state == "OPEN":
        sys.exit("서킷이 OPEN이라 FastAPI를 부르지 않아요. 30초쯤 뒤에 다시 실행해 주세요. 파일은 그대로예요.")

    for i, key in enumerate(keys):
        period = by_key[key]
        if i > 0:
            time.sleep(REVIEW_PAUSE_SECONDS)
        print(f"{period['label']} 리뷰 다시 만드는 중… ({period['from']} ~ {period['to']})")
        params = {"from": date.fromisoformat(period["from"]), "to": date.fromisoformat(period["to"])}
        new = fetch_review(base_url, params)   # 다시 시도하지 않아요 (Gemini가 바쁠 때 더 부르지 않게)
        if new.get("status") not in NEW_REVIEW_USABLE:
            sys.exit(f"    → {new.get('status')} ({new.get('message')}). 여기서 멈춰요. 파일은 그대로예요.")
        period["review"] = mark_stale(new, period["from"], period["to"])
        print(f"    → {new.get('status')}")

    data["meta"]["promptVersions"] = prompt_versions(data["periods"])
    save(data)   # 통계·generatedAt은 그대로 (통계를 다시 받지 않았으니까)
    print(f"\n저장 완료: {OUT_FILE}")


# stale 이유: 화면 안내 문구를 고를 때 써요
STALE_PERIOD = "PERIOD"                    # 리뷰 기간이 지금 통계 기간과 달라요 (--skip-review 뒤 기간이 바뀜)
STALE_KEPT = "KEPT_AFTER_FAILURE"         # 새 리뷰를 못 만들어서 예전 리뷰를 남겼어요
NEW_REVIEW_USABLE = {"OK", "NO_TRADES"}   # 이 상태면 새 결과를 그대로 써요


def load_previous_data() -> dict | None:
    if not OUT_FILE.exists():
        return None
    return json.loads(OUT_FILE.read_text(encoding="utf-8"))


def load_previous_reviews() -> dict:
    """기존 파일의 기간별 리뷰 (--skip-review, 새 리뷰 실패 때 남길 리뷰)"""
    previous = load_previous_data()
    if not previous:
        return {}
    return {p["key"]: p.get("review") for p in previous.get("periods", [])}


def choose_review(new: dict, previous: dict | None) -> dict:
    """새 리뷰를 쓸지, 예전 리뷰를 남길지.
    새 리뷰가 OK/NO_TRADES면 새 것. 못 만들었으면(UNAVAILABLE 등) 예전 OK 리뷰를 남기고 stale로 표시해요.
    (data.json은 정적 파일이라, 한 번 실패했다고 잘 만들어 둔 리뷰를 지우면 화면이 비어요)"""
    if new.get("status") in NEW_REVIEW_USABLE:
        return new
    if previous and previous.get("status") == "OK" and previous.get("review"):
        kept = dict(previous)
        kept["stale"] = True
        kept["staleReason"] = STALE_KEPT
        return kept
    return new


def save(data: dict) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2)
    problems = find_sensitive(text)
    if problems:
        sys.exit(f"저장 중단: 공개하면 안 되는 값이 보여요 → {', '.join(problems)}")

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT_FILE.with_suffix(".json.tmp")   # 중간에 멈춰도 기존 파일이 깨지지 않게 임시 파일에 먼저 써요
    tmp.write_text(text + "\n", encoding="utf-8")
    tmp.replace(OUT_FILE)
    # 배포할 때마다 export를 돌리니, 여기서 같이 갱신하면 ?v=를 손으로 바꿀 일이 없어요
    if stamp_index():
        print("index.html의 CSS·JS ?v= 버전을 갱신했어요.")


# ---------- 메인 ----------

def main() -> None:
    parser = argparse.ArgumentParser(description="대시보드 data.json 내보내기")
    parser.add_argument("--skip-review", action="store_true", help="리뷰를 새로 만들지 않고 기존 파일의 리뷰를 유지")
    parser.add_argument("--only-review", nargs="+", metavar="KEY",
                        help=f"통계는 그대로 두고 이 기간의 리뷰만 다시 만들기 (가능: {', '.join(k for k, _, _ in PERIODS)})")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help=f"Spring 주소 (기본 {DEFAULT_BASE_URL})")
    args = parser.parse_args()
    if args.only_review:
        if args.skip_review:
            sys.exit("--only-review와 --skip-review는 같이 쓸 수 없어요.")
        only_review(args.base_url, args.only_review)
        return

    today = datetime.now(KST).date()
    total = len(PERIODS)
    previous_reviews = load_previous_reviews()

    try:
        positions = get_json(args.base_url, "/api/positions", {}, STATS_TIMEOUT_SECONDS)
    except urllib.error.URLError as e:
        sys.exit(f"Spring({args.base_url})에 연결할 수 없어요. 서버가 켜져 있는지 확인해 주세요. ({e.reason})")

    periods = []
    for i, (key, label, months) in enumerate(PERIODS, start=1):
        start, end = period_range(today, months)
        params = {"from": start, "to": end}

        print(f"{i}/{total} {label} 통계 불러오는 중…")
        stats = get_json(args.base_url, "/api/dashboard", params, STATS_TIMEOUT_SECONDS)

        if args.skip_review:
            review = previous_reviews.get(key) or {"status": "SKIPPED", "review": None,
                                                   "message": "리뷰를 만들지 않았어요."}
        else:
            if i > 1:
                time.sleep(REVIEW_PAUSE_SECONDS)
            print(f"{i}/{total} {label} 리뷰 생성 중…")
            # "전체"는 from을 비워서 보내므로, Spring이 정한 실제 기간(첫 거래일~)을 리뷰에도 그대로 써요.
            # 그래야 통계와 리뷰의 기간이 같아져서 stale로 잘못 표시되지 않아요.
            review_params = {"from": date.fromisoformat(stats["from"]), "to": date.fromisoformat(stats["to"])}
            new_review = review_with_retry(args.base_url, review_params)
            print(f"    → {new_review.get('status')}" + (f" ({new_review.get('message')})" if new_review.get("message") else ""))
            review = choose_review(new_review, previous_reviews.get(key))
            if review is not new_review:
                print(f"    → 새 리뷰를 못 만들어서 예전 리뷰({review.get('generatedAt')})를 남기고 stale로 표시해요")

        review = mark_stale(review, stats["from"], stats["to"])
        if review.get("staleReason") == STALE_PERIOD:
            print(f"    → 기존 리뷰는 {review['from']} ~ {review['to']} 기준이에요 (stale)")

        periods.append({"key": key, "label": label, "from": stats["from"], "to": stats["to"],
                        "stats": stats, "review": review})

    data = {
        "meta": {
            "generatedAt": datetime.now(KST).isoformat(timespec="seconds"),
            "timezone": "Asia/Seoul",
            "pnlMethod": "평균 단가(이동평균법)",
            "promptVersions": prompt_versions(periods),
            "notices": NOTICES,
        },
        "positions": positions,
        "periods": periods,
    }
    save(data)

    print(f"\n저장 완료: {OUT_FILE}")
    for p in periods:
        print(f"  {p['label']:>4} {p['from']} ~ {p['to']} | 매도 {p['stats']['summary']['sellCount']}회 | 리뷰 {p['review']['status']}")


if __name__ == "__main__":
    main()
