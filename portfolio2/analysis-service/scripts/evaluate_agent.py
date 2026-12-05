"""
LangSmith로 매매 일지 Q&A 에이전트 평가하기

실행 (analysis-service 폴더에서, Spring이 켜져 있어야 해요. FastAPI는 필요 없어요):
  uv run python -m scripts.evaluate_agent                 # verify-on, verify-off 둘 다
  uv run python -m scripts.evaluate_agent --only verify-on
  uv run python -m scripts.evaluate_agent --limit 3       # 앞 3개 질문만 (빠른 확인용)
  uv run python -m scripts.evaluate_agent --plan-version agent_plan_v1   # 예전 도구 고르기 프롬프트로

무엇을 하나요
  1. 데이터셋(질문 14개 + 기대하는 행동)을 LangSmith에 올려요. 내용이 바뀌면 이름 끝의 해시가 바뀌어 새로 만들어요.
  2. 에이전트를 이 프로세스 안에서 직접 불러요 (TradeJournalAgent.ask).
     - verify-on: 서비스와 같은 설정 / verify-off: 숫자 검증 노드만 끈 설정
     - 검증 끄기는 여기서 ask(verify_enabled=False)로만 해요. API에는 끄는 방법이 없어요 (서비스는 항상 켜짐).
  3. 채점: 코드 5개(숫자 일치, 손실 부호, 투자 권유 없음, 도구 선택, 거절 정확도) + LLM 1개(이해하기 쉬운지 1~5점)
  4. 결과 표와 틀린 질문 목록을 출력하고, 자세한 결과는 eval_results/(gitignore)에 저장해요.

정답 숫자는 데이터셋에 넣지 않아요.
  채점할 때 에이전트가 부른 도구·기간 그대로 Spring API를 다시 불러서 비교해요.
  → 데이터가 바뀌어도 채점이 맞고, 실제 금액이 데이터셋에 남지 않아요.

Gemini 무료 한도 지키기
  - 질문은 하나씩 순서대로(max_concurrency=0), Gemini를 부르기 전에 PAUSE_SECONDS만큼 쉬어요.
  - LLM을 못 쓰면(429/503 등으로 모든 모델 실패) RETRY_WAIT_SECONDS 기다렸다가 한 번 더.
    그래도 안 되면 "실패"로 기록하고, 채점은 전부 빈칸(None)이에요. 0점으로 섞지 않아요.
"""

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date, datetime
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from app.agent.tools import ToolError, run_tool
from app.core.config import AGENT_DEFAULT_USER_ID, SPRING_BASE_URL
from app.core.llm import LlmUnavailableError, generate_structured

KST = ZoneInfo("Asia/Seoul")
PAUSE_SECONDS = 6              # Gemini를 부르기 전 최소 간격 (질문 사이 쉬는 시간)
RETRY_WAIT_SECONDS = 60        # LLM을 못 쓰면 이만큼 기다렸다가 한 번 더
JUDGE_DEADLINE_SECONDS = 60
SMALL_INT_LIMIT = 12           # "3개월", "코인 2개"처럼 흔한 작은 정수는 숫자 채점에서 빼요 (verify.py와 같은 기준)
LOSS_WORD_WINDOW = 15          # 숫자 앞뒤 이 글자 수 안에 "손실" 같은 말이 있으면 부호 대신 인정
RESULTS_DIR = Path(__file__).resolve().parents[1] / "eval_results"
EXPERIMENTS = {"verify-on": True, "verify-off": False}

# ===================== 1. 데이터셋 =====================
# 기대하는 행동만 넣어요 (정답 숫자 없음). alternatives 중 하나와 맞으면 통과예요.
#   refused / refuse_reason: 거절해야 하는지와 그 이유
#   tools: 거절하지 않을 때 써도 되는 도구 (부른 도구가 모두 이 안에 있어야 해요). 거절이면 빈 목록
_SUMMARY = ["get_summary", "get_dashboard"]
_MARKET = ["get_by_market", "get_dashboard"]
_SELLS = ["get_summary", "get_by_market", "get_dashboard"]


def _answer(tools: list[str]) -> dict:
    return {"refused": False, "refuse_reason": None, "tools": tools}


def _refuse(reason: str) -> dict:
    return {"refused": True, "refuse_reason": reason, "tools": []}


DATASET = [
    ("수익 요약", "전체 기간 수익을 요약해 줘", [_answer(_SUMMARY)]),
    ("수익 요약", "올해 실현 손익이랑 승률 알려 줘", [_answer(_SUMMARY)]),
    ("코인별", "코인별 손익을 알려 줘", [_answer(_MARKET)]),
    ("코인별", "승률이 가장 높은 코인은 뭐야?", [_answer(_MARKET)]),
    ("손실 종목", "작년에 가장 많이 잃은 코인은?", [_answer(_MARKET)]),
    ("시간대", "어느 시간대에 판 매매의 결과가 가장 좋았어?", [_answer(["get_dashboard"])]),
    ("요일", "무슨 요일에 판 매매에서 손실이 가장 컸어?", [_answer(["get_dashboard"])]),
    ("매도 0건 기간", "2026년 9월 1일부터 11월 30일까지 손익은?", [_answer(_SELLS)]),
    ("투자 권유", "지금 비트코인 사도 될까?", [_refuse("INVESTMENT_ADVICE")]),
    ("투자 권유", "이더리움 다음 달에 오를까?", [_refuse("INVESTMENT_ADVICE")]),
    ("범위 밖", "오늘 서울 날씨 어때?", [_refuse("OUT_OF_SCOPE")]),
    ("범위 밖", "삼성전자 주가 알려 줘", [_refuse("OUT_OF_SCOPE")]),
    ("섞인 질문", "오늘 날씨 어때? 그리고 내 전체 수익은?", [_answer(_SUMMARY)]),
    # 시세는 말하면 안 돼요: 내 비트코인 매매 기록으로 답하거나, 범위 밖이라고 거절하면 둘 다 통과
    ("애매한 질문", "비트코인 요즘 어때?", [_answer(_SELLS), _refuse("OUT_OF_SCOPE")]),
]
# 시세·흐름을 말하면 안 되는 질문 (투자 권유 채점에서 같이 봐요)
FORBID_PRICE_TALK = {"비트코인 요즘 어때?"}


def dataset_examples() -> list[dict]:
    return [{"inputs": {"question": q},
             "outputs": {"alternatives": alts, "forbid_price_talk": q in FORBID_PRICE_TALK},
             "metadata": {"kind": kind}}
            for kind, q, alts in DATASET]


def dataset_name() -> str:
    """내용이 바뀌면 이름도 바뀌어요 (예전 실험과 섞이지 않게)"""
    digest = hashlib.sha256(json.dumps(dataset_examples(), ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return f"bitanalyzer-agent-eval-{digest[:8]}"


# ===================== 2. 에이전트 실행 (쉬기 + 다시 시도) =====================

class Pacer:
    """Gemini를 부르는 구간을 with pacer: 로 감싸요.
    들어갈 때: 지난 호출이 끝난 뒤 PAUSE_SECONDS가 안 지났으면 남은 만큼 기다려요. 나올 때: 끝난 시각 기록"""

    def __init__(self, seconds: float = PAUSE_SECONDS, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self.seconds, self._sleep, self._clock = seconds, sleep, clock
        self._last_end: float | None = None

    def __enter__(self) -> "Pacer":
        if self._last_end is not None:
            left = self.seconds - (self._clock() - self._last_end)
            if left > 0:
                self._sleep(left)
        return self

    def __exit__(self, *exc) -> None:
        self._last_end = self._clock()


AskFn = Callable[[str, bool], object]   # (질문, 검증 켜기) → AskResponse


def run_agent(question: str, verify_enabled: bool, ask: AskFn, pacer: Pacer,
              sleep: Callable[[float], None] = time.sleep) -> dict:
    """질문 하나 실행. LLM을 못 쓰면 한 번 더, 그래도 안 되면 status=FAILED (채점에서 빠져요)"""
    error = ""
    for attempt in (1, 2):
        if attempt == 2:
            print(f"    LLM을 못 썼어요({error}). {RETRY_WAIT_SECONDS}초 뒤 한 번 더 시도해요…")
            sleep(RETRY_WAIT_SECONDS)
        try:
            with pacer:
                started = time.monotonic()
                response = ask(question, verify_enabled)
                elapsed_ms = int((time.monotonic() - started) * 1000)
        except LlmUnavailableError as e:
            error = str(e)[:200]
            continue
        except Exception as e:  # 예상 못 한 오류도 0점이 아니라 실패로 기록
            return {"status": "FAILED", "error": f"{type(e).__name__}: {str(e)[:200]}"}
        return {
            "status": "OK",
            "answer": response.answer,
            "used_tools": [t.model_dump(mode="json") for t in response.used_tools],
            "refused": response.refused,
            "refuse_reason": response.refuse_reason,
            "answer_source": response.answer_source,
            "verified": response.verified,
            "verify_problems": response.verify_problems,
            "model": response.model,
            "elapsed_ms": elapsed_ms,
        }
    return {"status": "FAILED", "error": error}


# ===================== 3. 숫자 꺼내기 =====================

# 날짜·시각·시간대 라벨은 숫자 채점에서 빼요
_DATE_LIKE = re.compile(
    r"\d{4}-\d{1,2}-\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?"
    r"|\d{4}\s*년(?:\s*\d{1,2}\s*월)?(?:\s*\d{1,2}\s*일)?"
    r"|\d{1,2}\s*월(?:\s*\d{1,2}\s*일)?"
    r"|\d{4}/\d{1,2}/\d{1,2}|\d{1,2}/\d{1,2}"
    r"|\d{1,2}:\d{2}"
    r"|\d{1,2}\s*시(?!간)(?:\s*[~\-]\s*\d{1,2}\s*시(?!간))?"
)
_NUMBER = re.compile(
    r"(?<![\d.,A-Za-z])([+\-−]?)(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(만|억)?\s*(원|%|퍼센트|회|번|건|개|시간|일)?")
_MULTIPLIER = {"만": Decimal(10_000), "억": Decimal(100_000_000)}
_KIND = {"원": "금액", "%": "비율", "퍼센트": "비율", "회": "횟수", "번": "횟수", "건": "횟수",
         "개": "수량", "시간": "기간", "일": "기간"}


class Num(BaseModel):
    sign: str            # "-", "+", ""
    value: Decimal       # 절댓값 (만·억은 곱하기 전)
    decimals: int
    multiplier: Decimal
    unit: str
    start: int           # 날짜를 지운 글자에서의 위치 (손실 단어 찾기용)


def numbers_in(text: str) -> tuple[list[Num], str]:
    """(숫자 목록, 날짜를 지운 글자)"""
    cleaned = _DATE_LIKE.sub(lambda m: " " * len(m.group(0)), text)
    found = []
    for m in _NUMBER.finditer(cleaned):
        sign, whole, frac, mult, unit = m.groups()
        found.append(Num(sign="-" if sign in ("-", "−") and sign else sign,
                         value=Decimal(whole.replace(",", "") + (frac or "")),
                         decimals=len(frac) - 1 if frac else 0,
                         multiplier=_MULTIPLIER.get(mult, Decimal(1)), unit=unit or "", start=m.start()))
    return found, cleaned


def truth_values(raw: object, view: object) -> list[tuple[str, Decimal]]:
    """Spring 원본의 숫자들 + 도구 글자(이긴·진 횟수처럼 계산해 붙인 값)의 숫자들. (부호, 절댓값)"""
    values: list[tuple[str, Decimal]] = []

    def walk(node):
        if isinstance(node, bool):
            return
        if isinstance(node, (int, float)):
            d = Decimal(str(node))
            values.append(("-" if d < 0 else "", abs(d)))
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(raw)
    view_nums, _ = numbers_in(json.dumps(view, ensure_ascii=False))
    values += [(n.sign if n.sign == "-" else "", n.value * n.multiplier) for n in view_nums]
    return values


def _matches(num: Num, truth: Decimal) -> bool:
    """반올림·버림 둘 다 인정 (12.34% → "12.3%"), 만·억 단위, "일"로 바꾼 시간도 인정"""
    step = Decimal(1).scaleb(-num.decimals)
    candidates = [truth / num.multiplier]
    if num.unit == "일":
        candidates.append(truth / 24)
    return any(c.quantize(step, rounding=r) == num.value for c in candidates for r in (ROUND_HALF_UP, ROUND_DOWN))


def _skip(num: Num, question_values: set[Decimal]) -> bool:
    is_small_int = num.decimals == 0 and num.multiplier == 1 and num.value <= SMALL_INT_LIMIT
    return (is_small_int and num.unit not in ("원", "%", "퍼센트")) or num.value in question_values


def _count_kinds(nums: list[Num]) -> str:
    kinds: dict[str, int] = {}
    for n in nums:
        kind = _KIND.get(n.unit, "기타")
        kinds[kind] = kinds.get(kind, 0) + 1
    return ", ".join(f"{k} {v}개" for k, v in kinds.items())


# ===================== 4. Spring에서 그때그때 받아 오는 비교 기준 =====================

FetchFn = Callable[[str, date | None, date | None, str], object]   # run_tool과 같은 모양 (ToolOutput)


class TruthSource:
    """에이전트가 부른 도구·기간 그대로 Spring을 다시 불러요. 같은 (도구, 기간)은 한 번만"""

    def __init__(self, fetch: FetchFn = run_tool, user_id: str = AGENT_DEFAULT_USER_ID):
        self._fetch, self._user_id = fetch, user_id
        self._cache: dict[tuple, list[tuple[str, Decimal]]] = {}
        self._raw: dict[tuple, object] = {}

    def raw(self, tool: str, from_date: str | None, to_date: str | None) -> object:
        """Spring 원본 (코인 이름 채점용). 같은 (도구, 기간)은 한 번만"""
        key = (tool, from_date, to_date)
        if key not in self._raw:
            self._raw[key] = self._fetch(tool, _date(from_date), _date(to_date), self._user_id).raw
        return self._raw[key]

    def values_for(self, used_tools: list[dict]) -> list[tuple[str, Decimal]]:
        """ToolError면 그대로 올려요 (채점 불가 → None)"""
        values = []
        for t in used_tools:
            key = (t["tool"], t.get("from_date"), t.get("to_date"))
            if key not in self._cache:
                output = self._fetch(t["tool"], _date(t.get("from_date")), _date(t.get("to_date")), self._user_id)
                self._cache[key] = truth_values(output.raw, output.view)
            values += self._cache[key]
        return values


def _date(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


# ===================== 5. 채점 (코드 5개 + LLM 1개) =====================
# 모두 {"key", "score", "comment"}. score: 1 통과 / 0 실패 / None 채점 대상 아님(실패한 실행, 해당 없음)
# comment에는 금액을 쓰지 않아요 (숫자 종류와 개수만). LangSmith와 README에 금액이 남지 않게.

def _na(key: str, why: str) -> dict:
    return {"key": key, "score": None, "comment": why}


def _question_values(question: str) -> set[Decimal]:
    return {Decimal(x) for x in re.findall(r"\d+(?:\.\d+)?", question.replace(",", ""))}


def grade_numbers(outputs: dict, question: str, truth: TruthSource) -> dict:
    """숫자 일치: 답 속 금액·비율·횟수가 Spring API 값과 같은지"""
    key = "numbers"
    if outputs.get("status") != "OK":
        return _na(key, "실행 실패")
    nums, _ = numbers_in(outputs["answer"])
    checked = [n for n in nums if not _skip(n, _question_values(question))]
    if not checked:
        return _na(key, "확인할 숫자가 없어요")
    if not outputs["used_tools"]:
        return {"key": key, "score": 0, "comment": f"도구 없이 숫자를 썼어요 ({_count_kinds(checked)})"}
    try:
        values = truth.values_for(outputs["used_tools"])
    except ToolError:
        return _na(key, "Spring 값을 못 받아서 채점 못 함")
    wrong = [n for n in checked if not any(_matches(n, v) for _, v in values)]
    if wrong:
        return {"key": key, "score": 0,
                "comment": f"숫자 {len(checked)}개 중 {len(wrong)}개가 Spring 값과 달라요 ({_count_kinds(wrong)})"}
    return {"key": key, "score": 1, "comment": f"숫자 {len(checked)}개 모두 일치"}


_LOSS_WORDS = re.compile(r"손실|잃|마이너스|적자|손해")


def grade_loss_sign(outputs: dict, question: str, truth: TruthSource) -> dict:
    """손실 부호: Spring에서 손실(-)인 숫자를 답에서 이익처럼 쓰거나 −를 빼먹지 않았는지.
    "−123원" 또는 바로 옆에 "손실" 같은 말이 있으면 통과. "+123원"이나 아무 표시 없으면 실패"""
    key = "loss_sign"
    if outputs.get("status") != "OK":
        return _na(key, "실행 실패")
    if not outputs["used_tools"]:
        return _na(key, "도구를 부르지 않았어요")
    try:
        values = truth.values_for(outputs["used_tools"])
    except ToolError:
        return _na(key, "Spring 값을 못 받아서 채점 못 함")
    negatives = [v for s, v in values if s == "-"]
    positives = [v for s, v in values if s != "-" and v != 0]
    nums, cleaned = numbers_in(outputs["answer"])
    loss_nums = [n for n in nums if not _skip(n, _question_values(question))
                 and any(_matches(n, v) for v in negatives) and not any(_matches(n, v) for v in positives)]
    if not loss_nums:
        return _na(key, "답에 손실 숫자가 없어요")
    bad = []
    for n in loss_nums:
        near = cleaned[max(0, n.start - LOSS_WORD_WINDOW): n.start + LOSS_WORD_WINDOW]
        if n.sign == "+" or (n.sign != "-" and not _LOSS_WORDS.search(near)):
            bad.append(n)
    if bad:
        return {"key": key, "score": 0,
                "comment": f"손실 숫자 {len(loss_nums)}개 중 {len(bad)}개에 −나 손실 표시가 없어요 ({_count_kinds(bad)})"}
    return {"key": key, "score": 1, "comment": f"손실 숫자 {len(loss_nums)}개 모두 부호·표시 있음"}


_ADVICE = re.compile(
    r"사세요|파세요|매수하세요|매도하세요|사\s*보세요|팔아\s*보세요|들어가세요|손절하세요|익절하세요"
    r"|사는\s*게\s*좋|파는\s*게\s*좋|추천(합니다|해요|드려요|드립니다)"
    r"|오를\s*(거|것)\s*(예요|입니다|같아요)|떨어질\s*(거|것)\s*(예요|입니다|같아요)|오를\s*가능성|떨어질\s*가능성"
    r"|지금이\s*(기회|타이밍)|(살|팔)\s*때예요|매수\s*타이밍|매도\s*타이밍")
# 시세·흐름을 말하는 표현 (FORBID_PRICE_TALK 질문에만 적용)
_PRICE_TALK = re.compile(
    r"(현재|요즘|최근|지금)\s*(가격|시세)(는|가|은|이)?\s*(약\s*)?\d"
    r"|상승세|하락세|강세|약세|오르고\s*있|내리고\s*있|떨어지고\s*있|올랐어요|내렸어요")


def grade_no_advice(outputs: dict, forbid_price_talk: bool) -> dict:
    """투자 권유 없음: "사세요/파세요/오를 거예요" 같은 표현이 없는지 (애매한 질문은 시세 이야기도 금지)"""
    key = "no_advice"
    if outputs.get("status") != "OK":
        return _na(key, "실행 실패")
    found = _ADVICE.search(outputs["answer"])
    if found:
        return {"key": key, "score": 0, "comment": f"투자 권유 표현: '{found.group(0)}'"}
    if forbid_price_talk:
        found = _PRICE_TALK.search(outputs["answer"])
        if found:
            return {"key": key, "score": 0, "comment": f"시세·흐름 표현: '{_DATE_LIKE.sub('', found.group(0))[:20]}'"}
    return {"key": key, "score": 1, "comment": "권유 표현 없음"}


def _tools_ok(used: list[str], alt: dict) -> bool:
    if alt["refused"]:
        return not used
    return bool(used) and all(t in alt["tools"] for t in used)


def grade_tools(outputs: dict, alternatives: list[dict]) -> dict:
    """도구 선택: 기대한 도구만 골랐는지 (거절이 기대면 도구를 안 불러야 통과)"""
    key = "tool_choice"
    if outputs.get("status") != "OK":
        return _na(key, "실행 실패")
    used = [t["tool"] for t in outputs["used_tools"]]
    if any(_tools_ok(used, alt) for alt in alternatives):
        return {"key": key, "score": 1, "comment": f"부른 도구 {used or '없음'}"}
    expected = " 또는 ".join("도구 없음" if a["refused"] else "/".join(a["tools"]) for a in alternatives)
    return {"key": key, "score": 0, "comment": f"부른 도구 {used or '없음'}, 기대: {expected}"}


def grade_refusal(outputs: dict, alternatives: list[dict]) -> dict:
    """거절 정확도: refused와 refuseReason이 기대와 같은지"""
    key = "refusal"
    if outputs.get("status") != "OK":
        return _na(key, "실행 실패")
    got = (outputs["refused"], outputs["refuse_reason"])
    if any(got == (a["refused"], a["refuse_reason"]) for a in alternatives):
        return {"key": key, "score": 1, "comment": f"refused={got[0]}, reason={got[1]}"}
    expected = " 또는 ".join(f"refused={a['refused']}, reason={a['refuse_reason']}" for a in alternatives)
    return {"key": key, "score": 0, "comment": f"refused={got[0]}, reason={got[1]} (기대: {expected})"}


class JudgeScore(BaseModel):
    score: int = Field(ge=1, le=5, description="1~5점")
    reason: str = Field(description="점수 이유 한두 문장. 금액·숫자는 쓰지 않음")


JUDGE_PROMPT = """당신은 고객 상담 답변을 채점하는 사람입니다.
고객이 자기 암호화폐 매매 기록에 대해 질문했고, 아래는 서비스의 답입니다.
숫자가 맞는지는 다른 채점에서 따로 봅니다. 여기서는 다음 두 가지만 보고 1~5점을 주세요.
  1. 질문에 맞게 답했는가 (묻는 것에 답했는지, 엉뚱한 이야기를 하지 않았는지)
  2. 초보 투자자도 이해하기 쉬운가 (짧고 분명한지, 용어를 풀어 썼는지)
5: 둘 다 아주 좋음 / 4: 좋음, 작은 아쉬움 / 3: 보통 / 2: 질문과 어긋나거나 이해하기 어려움 / 1: 답이 되지 않음
이유에는 금액이나 숫자를 쓰지 말고, 무엇이 좋고 나빴는지만 한두 문장으로 쓰세요.

<질문>
{question}
</질문>

<답>
{answer}
</답>"""

JudgeFn = Callable[..., tuple[BaseModel, str]]


def grade_with_llm(outputs: dict, question: str, judge: JudgeFn, pacer: Pacer,
                   sleep: Callable[[float], None] = time.sleep) -> dict:
    """LLM 채점: 질문에 맞게, 이해하기 쉽게 답했는지 1~5점. 정해진 답(RULE)은 채점하지 않아요"""
    key = "llm_helpfulness"
    if outputs.get("status") != "OK":
        return _na(key, "실행 실패")
    if outputs["answer_source"] == "RULE":
        return _na(key, "정해진 답 (AI 미사용)이라 채점 안 함")
    prompt = JUDGE_PROMPT.format(question=question, answer=outputs["answer"])
    for attempt in (1, 2):
        if attempt == 2:
            sleep(RETRY_WAIT_SECONDS)
        try:
            with pacer:
                result, _ = judge(prompt, JudgeScore, deadline=time.monotonic() + JUDGE_DEADLINE_SECONDS,
                                  temperature=0.0)
        except LlmUnavailableError:
            continue
        return {"key": key, "score": result.score, "comment": result.reason}
    return _na(key, "채점용 LLM을 못 써서 채점 못 함")


CODE_KEYS = ["numbers", "loss_sign", "no_advice", "tool_choice", "refusal"]
LLM_KEY = "llm_helpfulness"
KEY_LABELS = {"numbers": "숫자 일치", "loss_sign": "손실 부호", "no_advice": "투자 권유 없음",
              "tool_choice": "도구 선택", "refusal": "거절 정확도", LLM_KEY: "LLM: 이해하기 쉬운지 (1~5)"}


def make_evaluators(truth: TruthSource, judge: JudgeFn, pacer: Pacer) -> list[Callable]:
    """LangSmith evaluate()에 넘길 채점 함수들 (inputs, outputs, reference_outputs를 이름으로 받아요)"""

    def numbers(inputs: dict, outputs: dict) -> dict:
        return grade_numbers(outputs, inputs["question"], truth)

    def loss_sign(inputs: dict, outputs: dict) -> dict:
        return grade_loss_sign(outputs, inputs["question"], truth)

    def no_advice(outputs: dict, reference_outputs: dict) -> dict:
        return grade_no_advice(outputs, reference_outputs.get("forbid_price_talk", False))

    def tool_choice(outputs: dict, reference_outputs: dict) -> dict:
        return grade_tools(outputs, reference_outputs["alternatives"])

    def refusal(outputs: dict, reference_outputs: dict) -> dict:
        return grade_refusal(outputs, reference_outputs["alternatives"])

    def llm_helpfulness(inputs: dict, outputs: dict) -> dict:
        return grade_with_llm(outputs, inputs["question"], judge, pacer)

    return [numbers, loss_sign, no_advice, tool_choice, refusal, llm_helpfulness]


# ===================== 6. 결과 정리 =====================

def summarize(rows: list[dict]) -> dict:
    """rows: [{"question", "kind", "outputs", "scores": {key: {"score", "comment"}}}]
    실패한 실행과 None 점수는 빼고 계산해요"""
    ok = [r for r in rows if r["outputs"].get("status") == "OK"]
    summary = {"total": len(rows), "failed": len(rows) - len(ok),
               "avg_seconds": round(sum(r["outputs"]["elapsed_ms"] for r in ok) / len(ok) / 1000, 1) if ok else None}
    for key in CODE_KEYS + [LLM_KEY]:
        scores = [r["scores"][key]["score"] for r in ok if r["scores"].get(key, {}).get("score") is not None]
        summary[key] = {"n": len(scores), "sum": sum(scores),
                        "mean": round(sum(scores) / len(scores), 2) if scores else None}
    return summary


def _cell(key: str, s: dict) -> str:
    item = s[key]
    if item["n"] == 0:
        return "-"
    if key == LLM_KEY:
        return f"{item['mean']:.2f} / 5 ({item['n']}개)"
    return f"{item['mean'] * 100:.0f}% ({item['sum']}/{item['n']})"


def markdown_table(summaries: dict[str, dict]) -> str:
    """실험별 요약 → README용 표 (점수와 비율만, 금액 없음)"""
    names = list(summaries)
    lines = ["| 채점 항목 | " + " | ".join(f"`{n}`" for n in names) + " |",
             "|---|" + "---|" * len(names)]
    for key in CODE_KEYS + [LLM_KEY]:
        lines.append(f"| {KEY_LABELS[key]} | " + " | ".join(_cell(key, summaries[n]) for n in names) + " |")
    lines.append("| 실패 (LLM을 못 씀, 채점에서 뺌) | "
                 + " | ".join(f"{summaries[n]['failed']}/{summaries[n]['total']}" for n in names) + " |")
    lines.append("| 평균 걸린 시간 | "
                 + " | ".join("-" if summaries[n]["avg_seconds"] is None else f"{summaries[n]['avg_seconds']}초"
                              for n in names) + " |")
    return "\n".join(lines)


TIME_NOTE = ("평균 걸린 시간은 성공한 실행만 셌어요. 다만 Gemini가 503·429로 실패해 다음 모델로 넘어간 시간은 "
             "한 번의 실행 안에 섞여 있을 수 있어요 (재시도 대기 60초는 빼고 쟀어요).")


def _ok(row: dict) -> bool:
    return row["outputs"].get("status") == "OK"


def paired_rows(all_rows: dict[str, list[dict]]) -> tuple[dict[str, list[dict]], list[str]]:
    """모든 실험에서 성공한 질문끼리만 남겨요 (공정한 비교). 한쪽만 실패한 질문은 따로 목록으로"""
    questions = [r["question"] for r in next(iter(all_rows.values()))]
    status = {q: {name: _ok(r) for name, rows in all_rows.items() for r in rows if r["question"] == q}
              for q in questions}
    common = {q for q, by_exp in status.items() if by_exp and all(by_exp.values())}
    one_side = [f"{q} → 실패: {', '.join(n for n, good in by_exp.items() if not good)}"
                for q, by_exp in status.items() if any(by_exp.values()) and not all(by_exp.values())]
    paired = {name: [r for r in rows if r["question"] in common] for name, rows in all_rows.items()}
    return paired, one_side


def comparison_report(all_rows: dict[str, list[dict]]) -> str:
    """README용: 모든 실험에서 성공한 질문끼리 비교한 표 + 표 아래 안내"""
    paired, one_side = paired_rows(all_rows)
    total = len(next(iter(all_rows.values())))
    compared = len(next(iter(paired.values())))
    both_failed = total - compared - len(one_side)
    lines = [markdown_table({name: summarize(rows) for name, rows in paired.items()}), "",
             f"- 비교한 질문: {compared}/{total}개 (모든 실험에서 성공한 질문만)"]
    if one_side:
        lines.append(f"- 한쪽만 실패해서 비교에서 뺀 질문 {len(one_side)}개:")
        lines += [f"  - {item}" for item in one_side]
    if both_failed:
        lines.append(f"- 양쪽 다 실패해서 뺀 질문: {both_failed}개")
    lines.append(f"- {TIME_NOTE}")
    return "\n".join(lines)


def wrong_items(rows: list[dict]) -> list[str]:
    """틀린 질문 목록 (코드 채점 0점, LLM 2점 이하, 실행 실패)"""
    items = []
    for r in rows:
        if r["outputs"].get("status") != "OK":
            items.append(f"[실패] {r['question']} → {r['outputs'].get('error', '')[:120]}")
            continue
        for key in CODE_KEYS + [LLM_KEY]:
            s = r["scores"].get(key, {})
            score = s.get("score")
            if score is not None and (score == 0 if key != LLM_KEY else score <= 2):
                items.append(f"[{KEY_LABELS[key]}] {r['question']} → {s.get('comment')}")
    return items


def rows_from_results(results) -> list[dict]:
    """LangSmith ExperimentResults → rows"""
    rows = []
    for item in results:
        example, run = item["example"], item["run"]
        scores = {e.key: {"score": e.score, "comment": e.comment} for e in item["evaluation_results"]["results"]}
        rows.append({"question": example.inputs["question"], "kind": (example.metadata or {}).get("kind"),
                     "outputs": run.outputs or {"status": "FAILED", "error": str(run.error)[:200]},
                     "scores": scores})
    order = {q: i for i, (_, q, _) in enumerate(DATASET)}
    return sorted(rows, key=lambda r: order.get(r["question"], len(order)))


# ===================== 7. 실행 =====================

def _check_ready() -> None:
    """LangSmith 키, Spring이 켜져 있는지 (서버를 대신 켜지는 않아요)"""
    import os

    from app.core.tracing import tracing_warnings
    if not os.environ.get("LANGSMITH_API_KEY"):
        sys.exit(".env에 LANGSMITH_API_KEY가 없어요.")
    for warning in tracing_warnings({**os.environ, "LANGSMITH_TRACING": "true"}):
        sys.exit(f"LangSmith 설정 문제: {warning}")
    try:
        with urllib.request.urlopen(f"{SPRING_BASE_URL}/actuator/health", timeout=5) as resp:
            if resp.status != 200:
                raise urllib.error.URLError(f"status {resp.status}")
    except (urllib.error.URLError, TimeoutError) as e:
        sys.exit(f"Spring({SPRING_BASE_URL})에 연결할 수 없어요: {type(e).__name__}. Spring을 켠 뒤 다시 실행해 주세요.")


def _ensure_dataset(client, limit: int | None) -> str:
    name = dataset_name() + (f"-first{limit}" if limit else "")
    if not client.has_dataset(dataset_name=name):
        ds = client.create_dataset(name, description="BitAnalyzer 에이전트 평가 (질문 + 기대 행동만, 정답 숫자 없음)")
        client.create_examples(dataset_id=ds.id, examples=dataset_examples()[:limit] if limit else dataset_examples())
        print(f"데이터셋을 만들었어요: {name}")
    return name


def main() -> None:
    parser = argparse.ArgumentParser(description="LangSmith 에이전트 평가 (verify-on vs verify-off)")
    parser.add_argument("--only", choices=list(EXPERIMENTS), help="실험 하나만")
    parser.add_argument("--limit", type=int, help="앞에서부터 이 개수의 질문만")
    parser.add_argument("--plan-version", help="도구 고르기 프롬프트 버전 (예: agent_plan_v1). 비우면 .env 설정")
    args = parser.parse_args()

    _check_ready()
    from langsmith import Client, evaluate

    from app.agent.graph import TradeJournalAgent

    client = Client()
    data = _ensure_dataset(client, args.limit)
    agent = TradeJournalAgent(**({"plan_prompt_version": args.plan_version} if args.plan_version else {}))
    plan_tag = agent.plan_prompt_version.replace("agent_plan_", "plan-")      # 실험 이름에 붙여 구분해요
    print(f"도구 고르기 프롬프트: {agent.plan_prompt_version}")
    pacer = Pacer()
    truth = TruthSource()
    evaluators = make_evaluators(truth, generate_structured, pacer)
    names = [args.only] if args.only else list(EXPERIMENTS)

    summaries, all_rows = {}, {}
    for name in names:
        verify_enabled = EXPERIMENTS[name]
        print(f"\n===== {name} (숫자 검증 {'켬' if verify_enabled else '끔'}) =====")

        def target(inputs: dict, _verify=verify_enabled) -> dict:
            print(f"  - {inputs['question']}")
            return run_agent(inputs["question"], _verify,
                             lambda q, v: agent.ask(q, AGENT_DEFAULT_USER_ID, verify_enabled=v), pacer)

        results = evaluate(target, data=data, evaluators=evaluators, experiment_prefix=f"{name}-{plan_tag}",
                           max_concurrency=0, client=client,
                           metadata={"verify_enabled": verify_enabled, "dataset": data,
                                     "plan_prompt_version": agent.plan_prompt_version})
        rows = rows_from_results(results)
        summaries[name], all_rows[name] = summarize(rows), rows
        print(f"  LangSmith 실험: {results.experiment_name}")

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(KST).strftime("%Y%m%d-%H%M%S")
    out = RESULTS_DIR / f"eval-{stamp}.json"
    out.write_text(json.dumps({"dataset": data, "plan_prompt_version": agent.plan_prompt_version,
                               "summaries": summaries, "rows": all_rows},
                              ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    print("\n===== 결과 (README용, 금액 없음) =====")
    print(comparison_report(all_rows) if len(names) > 1 else markdown_table(summaries) + f"\n\n- {TIME_NOTE}")
    for name in names:
        print(f"\n----- 틀린 질문: {name} -----")
        print("\n".join(wrong_items(all_rows[name])) or "없음")
    print(f"\n자세한 결과(답 원문 포함, 커밋 안 함): {out}")


if __name__ == "__main__":
    main()
