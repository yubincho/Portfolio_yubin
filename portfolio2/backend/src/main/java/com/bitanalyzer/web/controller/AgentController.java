package com.bitanalyzer.web.controller;


import com.bitanalyzer.dto.AgentDto;
import com.bitanalyzer.service.AgentService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 매매 일지 Q&A 에이전트 API (대시보드 채팅창이 부른다)
 *
 * POST /api/agent/ask  {"question": "최근 3개월 코인별 손익은?"}
 * 빈 질문, 500자 넘는 질문은 400. LLM을 부르기 때문에 수십 초가 걸릴 수 있다.
 */
@RestController
@RequestMapping("/api/agent")
@RequiredArgsConstructor
public class AgentController {

    private final AgentService agentService;

    @PostMapping("/ask")
    public AgentDto.Result ask(@Valid @RequestBody AgentDto.AskRequest request) {
        return agentService.ask(request.question());
    }
}
