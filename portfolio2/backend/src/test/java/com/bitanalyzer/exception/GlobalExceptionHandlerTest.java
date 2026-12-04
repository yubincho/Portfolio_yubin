package com.bitanalyzer.exception;


import com.bitanalyzer.exception.enums.ErrorCode;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 에러 → 상태 코드 변환 확인 (Spring 서버·DB 없이, 가짜 컨트롤러 + GlobalExceptionHandler만 띄워서)
 *
 * 500 응답에 내부 정보(SQL, 클래스 이름, 스택 트레이스)가 들어가지 않는지도 확인한다.
 */
class GlobalExceptionHandlerTest {

    /** 실제 컨트롤러와 같은 모양(@Valid 본문, 날짜·숫자 파라미터)의 가짜 컨트롤러 */
    @RestController
    static class FakeController {

        record AskBody(@NotBlank(message = "질문을 입력해 주세요") @Size(max = 5, message = "5자 이내") String question,
                       LocalDate fromDate,
                       Integer count) {}

        @PostMapping("/fake/ask")
        String ask(@Valid @RequestBody AskBody body) {
            return "ok";
        }

        @GetMapping("/fake/stats")
        String stats(@RequestParam LocalDate from, @RequestParam(required = false) Integer limit) {
            return "ok";
        }

        @GetMapping("/fake/period")
        String period() {
            throw new BitAnalyzerException(ErrorCode.INVALID_INPUT_VALUE, "from은 to보다 늦을 수 없어요");
        }

        @GetMapping("/fake/conflict")
        String conflict() {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "이미 처리 중인 요청이에요");
        }

        @GetMapping("/fake/boom")
        String boom() {
            throw new IllegalStateException("SELECT * FROM bithumb_order WHERE uuid = ? at com.bitanalyzer.Secret");
        }
    }

    private MockMvc mockMvc;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.standaloneSetup(new FakeController())
                .setControllerAdvice(new GlobalExceptionHandler())
                .build();
    }

    // ---------- 400 ----------

    @Test
    void 깨진_JSON은_400() throws Exception {
        mockMvc.perform(post("/fake/ask").contentType(MediaType.APPLICATION_JSON).content("{\"question\": "))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_INPUT_VALUE"))
                .andExpect(jsonPath("$.detail").value(GlobalExceptionHandler.DETAIL_BAD_JSON));
    }

    @Test
    void 본문이_없으면_400() throws Exception {
        mockMvc.perform(post("/fake/ask").contentType(MediaType.APPLICATION_JSON))
                .andExpect(status().isBadRequest());
    }

    @Test
    void 빠진_필드는_검증_실패로_400() throws Exception {
        mockMvc.perform(post("/fake/ask").contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").value("{question=질문을 입력해 주세요}"));
    }

    @Test
    void 검증_실패는_400() throws Exception {
        mockMvc.perform(post("/fake/ask").contentType(MediaType.APPLICATION_JSON).content("{\"question\": \"너무 긴 질문이에요\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").value("{question=5자 이내}"));
    }

    @Test
    void 본문의_잘못된_날짜는_400이고_필드_이름만_알려_준다() throws Exception {
        MvcResult result = mockMvc.perform(post("/fake/ask").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"question\": \"질문\", \"fromDate\": \"2025-13-01\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").value("'fromDate' 값의 형식이 올바르지 않아요."))
                .andReturn();
        assertNoInternals(result);
    }

    @Test
    void 본문의_잘못된_숫자는_400() throws Exception {
        mockMvc.perform(post("/fake/ask").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"question\": \"질문\", \"count\": \"abc\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").value("'count' 값의 형식이 올바르지 않아요."));
    }

    @Test
    void 주소의_잘못된_날짜와_숫자는_400() throws Exception {
        mockMvc.perform(get("/fake/stats").param("from", "2025-13-01"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").value("'from' 값의 형식이 올바르지 않아요."));
        mockMvc.perform(get("/fake/stats").param("from", "2025-01-01").param("limit", "many"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").value("'limit' 값의 형식이 올바르지 않아요."));
    }

    @Test
    void 필수_파라미터가_없으면_400() throws Exception {
        mockMvc.perform(get("/fake/stats"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").value("'from' 값이 필요해요."));
    }

    // ---------- 404, 405, 415 ----------

    @Test
    void 없는_주소는_404() throws Exception {
        mockMvc.perform(get("/fake/nothing-here"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("RESOURCE_NOT_FOUND"))
                .andExpect(jsonPath("$.message").value(ErrorCode.RESOURCE_NOT_FOUND.getMessage()));
    }

    @Test
    void 지원하지_않는_메서드는_405와_Allow_헤더() throws Exception {
        mockMvc.perform(delete("/fake/ask"))
                .andExpect(status().isMethodNotAllowed())
                .andExpect(header().string("Allow", "POST"))
                .andExpect(jsonPath("$.code").value("METHOD_NOT_ALLOWED"));
    }

    @Test
    void JSON이_아닌_형식은_415() throws Exception {
        mockMvc.perform(post("/fake/ask").contentType(MediaType.TEXT_PLAIN).content("질문"))
                .andExpect(status().isUnsupportedMediaType())
                .andExpect(jsonPath("$.code").value("UNSUPPORTED_MEDIA_TYPE"));
    }

    // ---------- ResponseStatusException, 500 ----------

    @Test
    void 우리_코드의_BitAnalyzerException은_ErrorCode의_상태와_문구_detail에_이유() throws Exception {
        mockMvc.perform(get("/fake/period"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_INPUT_VALUE"))
                .andExpect(jsonPath("$.message").value(ErrorCode.INVALID_INPUT_VALUE.getMessage()))
                .andExpect(jsonPath("$.detail").value("from은 to보다 늦을 수 없어요"));
    }

    @Test
    void Spring이_던진_ResponseStatusException은_원래_상태_코드_그대로() throws Exception {
        mockMvc.perform(get("/fake/conflict"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("CONFLICT"))
                .andExpect(jsonPath("$.message").value("이미 처리 중인 요청이에요"));
    }

    @Test
    void 예상_못_한_에러는_500이고_내부_정보를_응답에_넣지_않는다() throws Exception {
        MvcResult result = mockMvc.perform(get("/fake/boom"))
                .andExpect(status().isInternalServerError())
                .andExpect(jsonPath("$.code").value("INTERNAL_SERVER_ERROR"))
                .andExpect(jsonPath("$.detail").doesNotExist())
                .andReturn();
        assertNoInternals(result);
    }

    private static void assertNoInternals(MvcResult result) throws Exception {
        String body = result.getResponse().getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
        assertThat(body).doesNotContain("SELECT", "bithumb_order", "com.bitanalyzer", "java.", "Exception", "at ");
    }
}
