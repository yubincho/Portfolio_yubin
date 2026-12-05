"""
경계 질문 반복 측정: 같은 질문을 여러 번 돌려서 몇 번 맞았는지 세요 (LLM 판단이 흔들리는지 보기)

실행 (analysis-service 폴더에서, Spring이 켜져 있어야 해요):
  uv run python -m scripts.boundary_check --plan-version agent_plan_v1        # 4개 × 5번
  uv run python -m scripts.boundary_check --compare eval_results/a.json eval_results/b.json   # 비교표

- 질문 하나씩 순서대로, Gemini 호출 사이에 쉬어요 (evaluate_agent.Pacer). 질문 순서는 1→4를 5바퀴 돌아요.
  (같은 질문을 연달아 5번 하면 그 몇 초 동안의 Gemini 상태가 결과를 좌우할 수 있어서요)
- 맞았다 = 거절 정확도 + 도구 선택 + 투자 권유 없음(애매한 질문은 시세 언급 금지 포함) 채점이 모두 통과
- LLM을 못 써서 실패한 실행은 "맞음/틀림"에 넣지 않고 따로 세요.
- plan_tools의 원래 판단(out_of_scope, 고른 도구 수)도 기록해요. "범위 밖이라면서 도구도 고른" 경우가 몇 번인지 보려고요.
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
REPEAT = 5


def judge_run(outputs: dict, alternatives: list[dict], forbid_price_talk: bool) -> bool | None:
    """맞으면 True, 틀리면 False, 실행 실패면 None"""
    if outputs.get("status") != "OK":
        return None
    grades = [grade_refusal(outputs, alternatives), grade_tools(outputs, alternatives),
              grade_no_advice(outputs, forbid_price_talk)]
    return all(g["score"] == 1 for g in grades)


class PlanRecorder:
    """LLM 함수를 감싸서 plan_tools가 받은 원래 판단(ToolPlan)을 기록해요"""

    def __init__(self, llm):
        self._llm = llm
        self.plans: list[dict] = []

    def __call__(self, prompt, schema, **kwargs):
        parsed, model = self._llm(prompt, schema, **kwargs)
        if schema.__name__ == "ToolPlan":
            self.plans.append({"out_of_scope": parsed.out_of_scope, "calls": len(parsed.calls)})
        return parsed, model


def measure(ask, recorder: PlanRecorder, pacer: Pacer, repeat: int = REPEAT, sleep=None) -> list[dict]:
    """ask(질문) → AskResponse. 질문 1→4를 repeat 바퀴 돌아요"""
    runs = []
    for round_no in range(1, repeat + 1):
        for question, alternatives, forbid in BOUNDARY:
            recorder.plans.clear()
            kwargs = {"sleep": sleep} if sleep else {}
            outputs = run_agent(question, True, lambda q, v: ask(q), pacer, **kwargs)
            correct = judge_run(outputs, alternatives, forbid)
            plan = recorder.plans[-1] if recorder.plans else None
            print(f"  [{round_no}/{repeat}] {question} → {'실패' if correct is None else 'O' if correct else 'X'}"
                  f" (plan: {plan})")
            runs.append({"question": question, "round": round_no, "correct": correct, "plan": plan,
                         "outputs": outputs})
    return runs


def tally(runs: list[dict]) -> dict[str, dict]:
    """질문별 {correct, judged, failed, oos_with_tools}"""
    result = {q: {"correct": 0, "judged": 0, "failed": 0, "oos_with_tools": 0} for q, _, _ in BOUNDARY}
    for r in runs:
        t = result[r["question"]]
        if r["correct"] is None:
            t["failed"] += 1
            continue
        t["judged"] += 1
        t["correct"] += int(r["correct"])
        if r["plan"] and r["plan"]["out_of_scope"] and r["plan"]["calls"] > 0:
            t["oos_with_tools"] += 1
    return result


def _score(t: dict) -> str:
    text = f"{t['correct']}/{t['judged']}"
    return text + (f" (실패 {t['failed']})" if t["failed"] else "")


def compare_table(before: dict, after: dict, before_name: str, after_name: str) -> str:
    """질문별 정답 횟수 비교표 (금액 없음)"""
    lines = [f"| 질문 | 기대 | `{before_name}` | `{after_name}` |", "|---|---|---|---|"]
    for question, alternatives, _ in BOUNDARY:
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
    args = parser.parse_args()

    if args.compare:
        files = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.compare]
        print(compare_table(files[0]["tally"], files[1]["tally"], files[0]["plan_version"], files[1]["plan_version"]))
        return

    from app.agent.graph import TradeJournalAgent
    from app.core.config import AGENT_DEFAULT_USER_ID
    from app.core.llm import generate_structured
    from scripts.evaluate_agent import _check_ready

    _check_ready()
    recorder = PlanRecorder(generate_structured)
    kwargs = {"plan_prompt_version": args.plan_version} if args.plan_version else {}
    agent = TradeJournalAgent(llm=recorder, **kwargs)
    print(f"plan 프롬프트: {agent.plan_prompt_version}, {len(BOUNDARY)}개 × {args.repeat}번")

    runs = measure(lambda q: agent.ask(q, AGENT_DEFAULT_USER_ID), recorder, Pacer(), args.repeat)
    counts = tally(runs)
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"boundary-{agent.plan_prompt_version}-{datetime.now(KST):%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({"plan_version": agent.plan_prompt_version, "tally": counts, "runs": runs},
                              ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("\n질문별 정답 횟수 (범위 밖이라면서 도구도 고른 횟수)")
    for q, t in counts.items():
        print(f"  {q}: {_score(t)}  (out_of_scope+도구: {t['oos_with_tools']})")
    print(f"\n저장: {out}")


if __name__ == "__main__":
    main()
