package com.bitanalyzer.config.ratelimit;

import com.bitanalyzer.exception.ErrorResponse;
import com.bitanalyzer.exception.enums.ErrorCode;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Set;

/**
 * AI를 부르는 주소에만 사용량 제한을 걸어요 (통계 API는 제한 없음).
 *   POST /api/agent/ask, GET /api/review
 * 넘으면 429 + ErrorResponse(code=TOO_MANY_REQUESTS, detail=어느 한도인지) + Retry-After(몇 초 뒤에 다시).
 *
 * 왜 필터인가요?
 *   컨트롤러에 들어가기 전에 막아야 FastAPI·Gemini를 아예 부르지 않아요.
 *   필터에서 난 일은 GlobalExceptionHandler까지 가지 않아서, 같은 모양(ErrorResponse)으로 여기서 직접 써요.
 *   SecurityConfig가 CORS 필터 "뒤"에 넣어서, 429에도 CORS 헤더가 붙어 브라우저가 문구를 읽을 수 있어요.
 *
 * IP는 어떻게 알아요?
 *   Render처럼 앞에 프록시(중계 서버)가 있으면 실제 접속 IP는 프록시 IP예요.
 *   그래서 clientIpHeader(예: X-Forwarded-For)의 "첫 번째 값"을 써요. 이 헤더는 사용자가 꾸밀 수도 있어서
 *   IP별 한도는 완벽하지 않아요. 대신 서버 전체 하루 한도는 IP와 상관없이 지켜져요 (SECURITY_GUIDE.md).
 */
@Slf4j
public class RateLimitFilter extends OncePerRequestFilter {

    /** "메서드 주소" 모양으로 적어요 */
    static final Set<String> LIMITED = Set.of("POST /api/agent/ask", "GET /api/review");

    private final RequestRateLimiter limiter;
    private final ObjectMapper objectMapper;
    private final String clientIpHeader;

    public RateLimitFilter(RequestRateLimiter limiter, ObjectMapper objectMapper, String clientIpHeader) {
        this.limiter = limiter;
        this.objectMapper = objectMapper;
        this.clientIpHeader = clientIpHeader == null ? "" : clientIpHeader.strip();
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return !LIMITED.contains(request.getMethod() + " " + request.getRequestURI());
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        RequestRateLimiter.Decision decision = limiter.tryAcquire(clientIp(request));
        if (decision.allowed()) {
            chain.doFilter(request, response);
            return;
        }
        log.warn("사용량 제한으로 거절: {} {} ({})", request.getMethod(), request.getRequestURI(), decision.reason());
        writeTooManyRequests(response, decision);
    }

    String clientIp(HttpServletRequest request) {
        if (!clientIpHeader.isEmpty()) {
            String forwarded = request.getHeader(clientIpHeader);
            if (forwarded != null && !forwarded.isBlank()) {
                return forwarded.split(",")[0].strip();
            }
        }
        return request.getRemoteAddr();
    }

    private void writeTooManyRequests(HttpServletResponse response, RequestRateLimiter.Decision decision) throws IOException {
        ErrorCode code = ErrorCode.TOO_MANY_REQUESTS;
        ErrorResponse body = ErrorResponse.builder()
                .status(code.getStatus().value())
                .code(code.name())
                .message(code.getMessage())
                .detail(decision.reason().describe(decision.limit()))
                .build();
        response.setStatus(code.getStatus().value());
        response.setHeader(HttpHeaders.RETRY_AFTER, String.valueOf(decision.retryAfterSeconds()));
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        objectMapper.writeValue(response.getWriter(), body);
    }
}
