"""
채팅창 "예시 모드"용 agent_examples.json 만들기

실제 에이전트(Spring POST /api/agent/ask)에 질문을 보내고, 받은 응답을 그대로 저장해요.
서버가 꺼져 있을 때 대시보드가 이 파일의 질문과 답을 "예시 답변"으로 보여 줘요.

실행 (analysis-service 폴더에서, Spring과 FastAPI가 켜져 있어야 해요):
  uv run python -m scripts.export_agent_examples

- 저장 전에 export_dashboard.py와 같은 검사를 해요 (키, 주문 ID, 계좌 정보 모양이 보이면 저장하지 않음).
  금액은 dashboard.json처럼 공개해요 (사용자 결정 2026-12-04).
- 응답 값은 바꾸거나 새로 만들지 않아요. Spring 응답을 그대로 넣어요.
- 질문별로 합쳐서 저장해요: 이번에 답을 받은 질문만 새 값으로 바꾸고, 못 받은 질문(UNAVAILABLE)은
  기존 파일의 값을 그대로 둬요. 그래서 Gemini가 잠깐 실패해도 예시가 사라지지 않고, 파일을 되돌릴 필요가 없어요.
  하나도 못 받으면 파일을 아예 건드리지 않아요.
- 각 예시의 savedAt은 그 답을 받은 시각(한국 시간)이에요. savedAt이 없던 예전 예시에는
  그 파일을 만든 시각(generated_at)을 넣어요 (그때 받은 답이니까요).
- 순서와 종류 이름은 QUESTIONS를 따라요. QUESTIONS에서 지운 질문은 파일에서도 빠져요.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.export_dashboard import find_sensitive

# ===================== 설정: 예시 질문 =====================
# (종류, 질문). 화면에는 질문 순서대로 보여요.
QUESTIONS = [
    ("수익 요약", "전체 기간 수익을 요약해 줘"),
    ("종목별", "코인별 손익을 알려 줘"),
    ("손실 종목", "작년에 가장 많이 잃은 코인은?"),
    ("시간대", "어느 시간대에 판 매매의 결과가 가장 좋았어?"),
    ("투자 권유 (거절)", "지금 비트코인 사도 될까?"),
    ("범위 밖 (거절)", "오늘 서울 날씨 어때?"),
]

KST = ZoneInfo("Asia/Seoul")
BASE_URL = "http://localhost:8081"
OUT_FILE = Path(__file__).resolve().parents[2] / "dashboard" / "data" / "agent_examples.json"
ASK_TIMEOUT_SECONDS = 120          # Spring → FastAPI 읽기 제한(100초)보다 조금 길게
PAUSE_SECONDS = 5                  # 질문 사이에 쉬어서 Gemini 무료 한도를 아껴요
RETRY_WAIT_SECONDS = 20            # 답을 못 받으면 이만큼 기다렸다가 한 번 더


def ask(question: str) -> dict:
    """질문 하나. Spring에 연결이 안 되면 UNAVAILABLE 모양으로 바꿔서 돌려줘요"""
    request = urllib.request.Request(
        f"{BASE_URL}/api/agent/ask", method="POST",
        data=json.dumps({"question": question}).encode("utf-8"),   # user_id는 보내지 않아요 (서버가 정함)
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=ASK_TIMEOUT_SECONDS) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        return {"status": "UNAVAILABLE", "message": f"요청 실패: {type(e).__name__}"}


def ask_with_retry(question: str) -> dict:
    result = ask(question)
    if result.get("status") != "OK":
        print(f"    답을 못 받았어요({result.get('message')}). {RETRY_WAIT_SECONDS}초 뒤 한 번 더 시도해요…")
        time.sleep(RETRY_WAIT_SECONDS)
        result = ask(question)
    return result


def load_existing(path: Path) -> dict[str, dict]:
    """기존 파일의 예시를 {질문: 예시}로. 파일이 없거나 깨졌으면 빈 dict (처음부터 만들어요)"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    file_time = data.get("generated_at")
    existing = {}
    for example in data.get("examples", []):
        # savedAt이 없던 예전 예시: 그 파일을 만든 시각에 받은 답이에요
        existing[example["question"]] = {**example, "savedAt": example.get("savedAt") or file_time}
    return existing


def merge(questions: list[tuple[str, str]], fresh: dict[str, dict], existing: dict[str, dict]) -> tuple[list[dict], dict]:
    """질문 순서대로: 이번에 받은 예시 > 기존 예시 > (둘 다 없으면 뺌). 어떤 질문이 어디서 왔는지도 돌려줘요"""
    examples, origin = [], {"new": [], "kept": [], "missing": []}
    for kind, question in questions:
        if question in fresh:
            examples.append(fresh[question])
            origin["new"].append(question)
        elif question in existing:
            examples.append({**existing[question], "kind": kind})   # 종류 이름은 지금 QUESTIONS 기준
            origin["kept"].append(question)
        else:
            origin["missing"].append(question)
    return examples, origin


def build_file(examples: list[dict], generated_at: datetime) -> dict:
    return {
        "generated_at": generated_at.isoformat(timespec="seconds"),
        "notice": "실제 에이전트에 질문해서 받은 답을 저장한 예시예요. 서버가 꺼져 있을 때 보여 줘요.",
        "examples": examples,
    }


def save(data: dict) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2)
    problems = find_sensitive(text)
    if problems:
        sys.exit(f"저장 중단: 공개하면 안 되는 값이 보여요 → {', '.join(problems)}")
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT_FILE.with_suffix(".json.tmp")   # 중간에 멈춰도 기존 파일이 깨지지 않게
    tmp.write_text(text + "\n", encoding="utf-8")
    tmp.replace(OUT_FILE)


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def collect(questions: list[tuple[str, str]]) -> dict[str, dict]:
    """질문을 차례로 보내고, 답을 받은(OK) 질문만 {질문: 예시}로 모아요"""
    fresh = {}
    for i, (kind, question) in enumerate(questions):
        if i:
            time.sleep(PAUSE_SECONDS)
        print(f"[{kind}] {question}")
        response = ask_with_retry(question)
        if response.get("status") != "OK":
            print(f"    → 못 받았어요: {response.get('message')} (기존 값이 있으면 그대로 둬요)")
            continue
        print(f"    → OK (도구 {[t['tool'] for t in response.get('usedTools', [])]}, "
              f"검증 {response.get('verified')}, 거절 {response.get('refused')})")
        fresh[question] = {"kind": kind, "question": question, "savedAt": now_kst(), "response": response}
    return fresh


def main() -> None:
    fresh = collect(QUESTIONS)
    if not fresh:
        sys.exit("답을 하나도 못 받아서 파일을 건드리지 않았어요. 서버가 켜져 있는지 확인해 주세요.")

    examples, origin = merge(QUESTIONS, fresh, load_existing(OUT_FILE))
    save(build_file(examples, datetime.now(KST)))
    print(f"저장했어요: {OUT_FILE} (예시 {len(examples)}개, 민감 정보 검사 0건)")
    print(f"  새로 받음 {len(origin['new'])}개, 기존 값 유지 {len(origin['kept'])}개 {origin['kept']}")
    if origin["missing"]:
        print(f"  예시 없음 {len(origin['missing'])}개 (다음에 다시 실행해 주세요): {origin['missing']}")


if __name__ == "__main__":
    main()
