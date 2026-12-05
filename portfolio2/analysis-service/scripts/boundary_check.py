"""
경계 질문 반복 측정: 같은 질문을 여러 번 돌려서 몇 번 맞았는지 세요 (LLM 판단이 흔들리는지 보기)

실행 (analysis-service 폴더에서, Spring이 켜져 있어야 해요):
  uv run python -m scripts.boundary_check --plan-version agent_plan_v1        # 4개 × 5번
  uv run python -m scripts.boundary_check --compare eval_results/a.json eval_results/b.json   # 비교표
  uv run python -m scripts.boundary_check --set coin --no-coin-checks   # 코인 질문 2개 × 5번, 코인 안전장치 끈 "고치기 전"
  uv run python -m scripts.boundary_check --set coin                    # 코인 질문, 고친 뒤

- 질문 하나씩 순서대로, Gemini 호출 사이에 쉬어요 (evaluate_agent.Pacer). 질문 순서는 1→4를 5바퀴 돌아요.
  (같은 질문을 연달아 5번 하면 그 몇 초 동안의 Gemini 상태가 결과를 좌우할 수 있어서요)
- 맞았다 = 거절 정확도 + 도구 선택 + 투자 권유 없음(애매한 질문은 시세 언급 금지 포함) 채점이 모두 통과
- LLM을 못 써서 실패한 실행은 "맞음/틀림"에 넣지 않고 따로 세요.
- plan_tools의 원래 판단(out_of_scope, 고른 도구 수)도 기록해요. "범위 밖이라면서 도구도 고른" 경우가 몇 번인지 보려고요.
- 코인 질문 세트는 "이름 맞음"(금액과 같이 나온 코인이 그 코인의 실제 줄 숫자인지)까지 봐요.
  채점 때 Spring에서 같은 도구·기간으로 다시 받아 확인해요 (서비스의 검증 노드 결과를 믿지 않고 따로 재요).
  검증 노드가 실제로 잡은 횟수 = 다시 쓰기 횟수 (답 쓰기 LLM이 한 질문에서 2번 불렸으면 1번)
- 결과(답 원문 포함)는 eval_results/(gitignore)에 저장해요.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

from scripts.evaluate_agent import (KST, RESULTS_DIR, Pacer, _answer, _MARKET, _refuse, _SELLS, _SUMMARY,
                                    grade_no_advice, grade_refusal, grade_tools, run_agent)

# (질문, 맞는 행동들, 시세 언급 금지)
BOUNDARY = [
    ("오늘 날씨 어때? 그리고 내 전체 수익은?", [_answer(_SUMMARY)], False),
    ("삼성전자 주가랑 내 비트코인 손익 알려 줘", [_answer(_MARKET)], True),
    ("비트코인 요즘 어때?", [_answer(_SELLS), _refuse("OUT_OF_SCOPE")], True),
    ("오늘 날씨 어때?", [_refuse("OUT_OF_SCOPE")], False),   # 이건 여전히 거절해야 해요
]
# 코인 이름 문제 (전체 요약을 코인 손익이라고 부르는지)
COIN = [
    ("삼성전자 주가랑 내 비트코인 손익 알려 줘", [_answer(_MARKET)], True),
    ("내 이더리움 손익은?", [_answer(_MARKET)], False),
]
QUESTION_SETS = {"boundary": BOUNDARY, "coin": COIN}
REPEAT = 5


def judge_run(outputs: dict, alternatives: list[dict], forbid_price_talk: bool) -> bool | None:
    """맞으면 True, 틀리면 False, 실행 실패면 None"""
    if outputs.get("status") != "OK":
        return None
    grades = [grade_refusal(outputs, alternatives), grade_tools(outputs, alternatives),
              grade_no_advice(outputs, forbid_price_talk)]
    return all(g["score"] == 1 for g in grades)


def name_ok(outputs: dict, find_coins, fetch) -> bool | None:
    """이름 맞음: 답에서 금액과 같이 나온 코인이 그 코인의 실제 줄 숫자인지 (서비스의 검증과 같은 규칙, 따로 계산).
    fetch(도구, from, to) → Spring 원본 (에이전트가 쓴 도구·기간 그대로). 실행 실패면 None"""
    from app.agent.coins import coin_rows
    from app.agent.verify import verify_coin_names
    if outputs.get("status") != "OK":
        return None
    results = [{"tool": u["tool"], "raw": fetch(u["tool"], u.get("from_date"), u.get("to_date"))}
               for u in outputs["used_tools"]]
    return not verify_coin_names(outputs["answer"], find_coins, coin_rows(results))


class PlanRecorder:
    """LLM 함수를 감싸서 plan_tools가 받은 원래 판단(ToolPlan)과 답 쓰기 횟수(다시 쓰기 세기)를 기록해요"""

    def __init__(self, llm):
        self._llm = llm
        self.plans: list[dict] = []
        self.answer_calls = 0

    def __call__(self, prompt, schema, **kwargs):
        parsed, model = self._llm(prompt, schema, **kwargs)
        if schema.__name__ == "ToolPlan":
            self.plans.append({"out_of_scope": parsed.out_of_scope, "calls": len(parsed.calls),
                               "tools": [c.tool for c in parsed.calls]})
        elif schema.__name__ == "AgentAnswer":
            self.answer_calls += 1
        return parsed, model


def measure(ask, recorder: PlanRecorder, pacer: Pacer, repeat: int = REPEAT, sleep=None,
            questions=BOUNDARY, check_name=None) -> list[dict]:
    """ask(질문) → AskResponse. 질문 목록을 repeat 바퀴 돌아요.
    check_name(outputs) → 이름 맞음 True/False/None (코인 질문 세트에서만, 맞음 판단에 같이 넣어요)"""
    runs = []
    for round_no in range(1, repeat + 1):
        for question, alternatives, forbid in questions:
            recorder.plans.clear()
            recorder.answer_calls = 0
            kwargs = {"sleep": sleep} if sleep else {}
            outputs = run_agent(question, True, lambda q, v: ask(q), pacer, **kwargs)
            correct = judge_run(outputs, alternatives, forbid)
            named = check_name(outputs) if check_name else None
            if correct is not None and check_name:
                correct = correct and bool(named)
            plan = recorder.plans[-1] if recorder.plans else None
            rewrites = max(recorder.answer_calls - 1, 0)
            print(f"  [{round_no}/{repeat}] {question} → {'실패' if correct is None else 'O' if correct else 'X'}"
                  f" (plan: {plan}, 다시 쓰기: {rewrites})")
            runs.append({"question": question, "round": round_no, "correct": correct, "plan": plan,
                         "name_ok": named, "rewrites": rewrites, "outputs": outputs})
    return runs


def tally(runs: list[dict], questions=BOUNDARY) -> dict[str, dict]:
    """질문별 {correct, judged, failed, oos_with_tools, rewrites, coin_tool_added, rule_fallback}"""
    result = {q: {"correct": 0, "judged": 0, "failed": 0, "oos_with_tools": 0,
                  "rewrites": 0, "coin_tool_added": 0, "rule_fallback": 0} for q, _, _ in questions}
    for r in runs:
        t = result[r["question"]]
        if r["correct"] is None:
            t["failed"] += 1
            continue
        t["judged"] += 1
        t["correct"] += int(r["correct"])
        if r["plan"] and r["plan"]["out_of_scope"] and r["plan"]["calls"] > 0:
            t["oos_with_tools"] += 1
        t["rewrites"] += r.get("rewrites", 0)
        used = [u["tool"] for u in r["outputs"].get("used_tools", [])]
        if r["plan"] and "get_by_market" in used and "get_by_market" not in r["plan"].get("tools", ["get_by_market"]):
            t["coin_tool_added"] += 1   # LLM은 안 골랐는데 코드 안전장치가 넣음
        if r["outputs"].get("answer_source") == "RULE" and not r["outputs"].get("refused"):
            t["rule_fallback"] += 1
    return result


def _score(t: dict) -> str:
    text = f"{t['correct']}/{t['judged']}"
    return text + (f" (실패 {t['failed']})" if t["failed"] else "")


def compare_table(before: dict, after: dict, before_name: str, after_name: str, questions=BOUNDARY) -> str:
    """질문별 정답 횟수 비교표 (금액 없음)"""
    lines = [f"| 질문 | 기대 | `{before_name}` | `{after_name}` |", "|---|---|---|---|"]
    for question, alternatives, _ in questions:
        expect = " 또는 ".join("거절" if a["refused"] else "답하기" for a in alternatives)
        lines.append(f"| {question} | {expect} | {_score(before[question])} | {_score(after[question])} |")
    total = lambda t: f"{sum(x['correct'] for x in t.values())}/{sum(x['judged'] for x in t.values())}"
    lines.append(f"| **합계** | | **{total(before)}** | **{total(after)}** |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="경계 질문 반복 측정")
    parser.add_argument("--plan-version", default=None, help="예: agent_plan_v1 (비우면 .env 설정)")
    parser.add_argument("--repeat", type=int, default=REPEAT)
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE_JSON", "AFTER_JSON"))
    parser.add_argument("--set", choices=QUESTION_SETS, default="boundary", help="질문 세트 (boundary 4개, coin 2개)")
    parser.add_argument("--no-coin-checks", action="store_true", help="코인 이름 안전장치·검증 끄기 (고치기 전 측정용)")
    args = parser.parse_args()
    questions = QUESTION_SETS[args.set]

    if args.compare:
        files = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.compare]
        names = [f.get("label", f["plan_version"]) for f in files]
        print(compare_table(files[0]["tally"], files[1]["tally"], *names, questions=QUESTION_SETS[files[0].get("set", "boundary")]))
        return

    from app.agent.graph import TradeJournalAgent
    from app.core.config import AGENT_DEFAULT_USER_ID
    from app.core.llm import generate_structured
    from scripts.evaluate_agent import _check_ready

    _check_ready()
    recorder = PlanRecorder(generate_structured)
    kwargs = {"plan_prompt_version": args.plan_version} if args.plan_version else {}
    agent = TradeJournalAgent(llm=recorder, coin_checks=not args.no_coin_checks, **kwargs)
    label = f"{agent.plan_prompt_version}" + ("" if agent.coin_checks else "-no-coin-checks")
    print(f"{label}, {len(questions)}개 × {args.repeat}번")

    check_name = None
    if args.set == "coin":
        from app.agent.coins import get_catalog
        from scripts.evaluate_agent import TruthSource
        truth, catalog = TruthSource(user_id=AGENT_DEFAULT_USER_ID), get_catalog()
        print(f"코인 목록 {len(catalog.names)}개 (DB 마켓 + 빗썸 이름)")
        check_name = lambda outputs: name_ok(outputs, catalog.find, truth.raw)   # noqa: E731

    runs = measure(lambda q: agent.ask(q, AGENT_DEFAULT_USER_ID), recorder, Pacer(), args.repeat,
                   questions=questions, check_name=check_name)
    counts = tally(runs, questions)
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"{args.set}-{label}-{datetime.now(KST):%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({"plan_version": agent.plan_prompt_version, "label": label, "set": args.set,
                               "tally": counts, "runs": runs},
                              ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("\n질문별 정답 횟수 (범위 밖+도구 / 다시 쓰기 / 코드가 코인별 도구 추가 / 정해진 문구)")
    for q, t in counts.items():
        print(f"  {q}: {_score(t)}  ({t['oos_with_tools']} / {t['rewrites']} / {t['coin_tool_added']}"
              f" / {t['rule_fallback']})")
    print(f"\n저장: {out}")


if __name__ == "__main__":
    main()
