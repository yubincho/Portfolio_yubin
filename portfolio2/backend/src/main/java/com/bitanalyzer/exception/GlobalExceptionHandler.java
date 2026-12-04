package com.bitanalyzer.exception;


import com.bitanalyzer.exception.enums.ErrorCode;
import com.fasterxml.jackson.databind.JsonMappingException;
import jakarta.validation.ConstraintViolationException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.MissingRequestHeaderException;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.NoHandlerFoundException;
import org.springframework.web.servlet.resource.NoResourceFoundException;

import java.util.Map;
import java.util.TreeMap;
import java.util.stream.Collectors;

/**
 * 에러를 HTTP 상태 코드와 한국어 안내로 바꾸는 곳
 *
 * - 요청이 잘못됨(깨진 JSON, 빠진 값, 형식이 틀린 날짜·숫자, 검증 실패) → 400
 * - 없는 주소 → 404, 지원하지 않는 HTTP 메서드 → 405, 지원하지 않는 Content-Type → 415
 * - ResponseStatusException → 던질 때 정한 상태 코드 그대로
 * - 그 밖의 예상 못 한 에러만 500
 *
 * 보안: 응답에는 내부 정보(스택 트레이스, SQL, 클래스 이름, 라이브러리 에러 문장)를 넣지 않는다.
 *       자세한 내용은 로그에만 남긴다. 4xx는 고객 실수라 warn 한 줄, 500만 error + 스택 트레이스.
 */
@Slf4j
@RestControllerAdvice
public class GlobalExceptionHandler {

    static final String MSG_BAD_JSON = "요청 내용(JSON)을 읽을 수 없어요. 형식을 확인해 주세요.";
    static final String MSG_NOT_FOUND = "요청한 주소를 찾을 수 없어요.";
    static final String MSG_METHOD_NOT_ALLOWED = "이 주소에서 지원하지 않는 요청 방식이에요.";
    static final String MSG_UNSUPPORTED_MEDIA_TYPE = "지원하지 않는 요청 형식이에요. Content-Type: application/json으로 보내 주세요.";

    /** 커스텀 예외 (BitAnalyzerException): ErrorCode에 정한 상태 코드와 문구 */
    @ExceptionHandler(BitAnalyzerException.class)
    public ResponseEntity<ErrorResponse> handleBitAnalyzerException(BitAnalyzerException e) {
        HttpStatus status = e.getErrorCode().getStatus();
        if (status.is5xxServerError()) {
            log.error("BitAnalyzerException 발생: {}", e.getErrorCode(), e);
        } else {
            log.warn("BitAnalyzerException 발생: {} | {}", e.getErrorCode(), e.getDetailMessage());
        }
        return respond(status, e.getErrorCode().name(), e.getErrorCode().getMessage(), e.getDetailMessage());
    }

    // ---------- 400: 요청이 잘못됨 ----------

    /** @Valid 검증 실패 (요청 본문). 예) 질문이 비어 있음, 500자 초과 */
    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ErrorResponse> handleValidation(MethodArgumentNotValidException e) {
        // 필드 이름 순서를 고정해서 응답이 매번 같게
        Map<String, String> errors = new TreeMap<>();
        e.getBindingResult().getFieldErrors().forEach(error ->
                errors.putIfAbsent(error.getField(), error.getDefaultMessage()));
        log.warn("검증 실패: {}", errors);
        return badRequest(errors.toString());
    }

    /** 메서드 파라미터 검증 실패 (@RequestParam 등에 붙은 검증) */
    @ExceptionHandler(HandlerMethodValidationException.class)
    public ResponseEntity<ErrorResponse> handleMethodValidation(HandlerMethodValidationException e) {
        String detail = e.getAllErrors().stream()
                .map(error -> error.getDefaultMessage())
                .collect(Collectors.joining(", "));
        log.warn("파라미터 검증 실패: {}", detail);
        return badRequest(detail);
    }

    @ExceptionHandler(ConstraintViolationException.class)
    public ResponseEntity<ErrorResponse> handleConstraintViolation(ConstraintViolationException e) {
        String detail = e.getConstraintViolations().stream()
                .map(v -> v.getMessage())
                .collect(Collectors.joining(", "));
        log.warn("검증 실패: {}", detail);
        return badRequest(detail);
    }

    /**
     * 본문을 읽을 수 없음: 깨진 JSON, 본문 없음, 형식이 틀린 날짜·숫자(예: "2025-13-01", "abc")
     * Jackson 에러 문장에는 Java 클래스 이름이 들어 있어서, 어느 필드인지만 알려 준다.
     */
    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ErrorResponse> handleNotReadable(HttpMessageNotReadableException e) {
        log.warn("요청 본문 읽기 실패: {}", e.getMostSpecificCause().getClass().getSimpleName());
        String field = fieldPath(e.getCause());
        return badRequest(field == null ? MSG_BAD_JSON : "'" + field + "' 값의 형식이 올바르지 않아요.");
    }

    /** 주소 뒤 값의 형식이 틀림. 예) ?from=2025-13-01, ?from=abc */
    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public ResponseEntity<ErrorResponse> handleTypeMismatch(MethodArgumentTypeMismatchException e) {
        log.warn("파라미터 형식 오류: {}", e.getName());
        return badRequest("'" + e.getName() + "' 값의 형식이 올바르지 않아요.");
    }

    /** 꼭 필요한 값이 빠짐. 예) 필수 ?from= 이 없음 */
    @ExceptionHandler(MissingServletRequestParameterException.class)
    public ResponseEntity<ErrorResponse> handleMissingParameter(MissingServletRequestParameterException e) {
        log.warn("필수 파라미터 없음: {}", e.getParameterName());
        return badRequest("'" + e.getParameterName() + "' 값이 필요해요.");
    }

    @ExceptionHandler(MissingRequestHeaderException.class)
    public ResponseEntity<ErrorResponse> handleMissingHeader(MissingRequestHeaderException e) {
        log.warn("필수 헤더 없음: {}", e.getHeaderName());
        return badRequest("'" + e.getHeaderName() + "' 헤더가 필요해요.");
    }

    // ---------- 404, 405, 415 ----------

    @ExceptionHandler({NoResourceFoundException.class, NoHandlerFoundException.class})
    public ResponseEntity<ErrorResponse> handleNotFound(Exception e) {
        log.warn("없는 주소: {}", e.getMessage());
        return respond(HttpStatus.NOT_FOUND, "NOT_FOUND", MSG_NOT_FOUND, null);
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    public ResponseEntity<ErrorResponse> handleMethodNotAllowed(HttpRequestMethodNotSupportedException e) {
        log.warn("지원하지 않는 메서드: {}", e.getMethod());
        String allowed = e.getSupportedHttpMethods() == null ? null
                : "가능한 방식: " + e.getSupportedHttpMethods().stream().map(Object::toString).sorted()
                        .collect(Collectors.joining(", "));
        return ResponseEntity.status(HttpStatus.METHOD_NOT_ALLOWED)
                .headers(e.getHeaders())   // Allow 헤더 (어떤 메서드가 되는지)
                .body(body(HttpStatus.METHOD_NOT_ALLOWED, "METHOD_NOT_ALLOWED", MSG_METHOD_NOT_ALLOWED, allowed));
    }

    @ExceptionHandler(HttpMediaTypeNotSupportedException.class)
    public ResponseEntity<ErrorResponse> handleUnsupportedMediaType(HttpMediaTypeNotSupportedException e) {
        log.warn("지원하지 않는 Content-Type: {}", e.getContentType());
        return respond(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "UNSUPPORTED_MEDIA_TYPE", MSG_UNSUPPORTED_MEDIA_TYPE, null);
    }

    // ---------- 코드에서 상태를 정해 던진 예외 ----------

    /** 예) new ResponseStatusException(BAD_REQUEST, "from은 to보다 늦을 수 없어요") → 400 그대로 */
    @ExceptionHandler(ResponseStatusException.class)
    public ResponseEntity<ErrorResponse> handleResponseStatus(ResponseStatusException e) {
        HttpStatusCode code = e.getStatusCode();
        HttpStatus status = HttpStatus.resolve(code.value());
        if (code.is5xxServerError()) {
            log.error("ResponseStatusException {}", code.value(), e);
        } else {
            log.warn("ResponseStatusException {}: {}", code.value(), e.getReason());
        }
        String name = status != null ? status.name() : String.valueOf(code.value());
        String message = e.getReason() != null ? e.getReason()
                : status != null ? status.getReasonPhrase() : "요청을 처리할 수 없어요.";
        return ResponseEntity.status(code).body(body(code, name, message, null));
    }

    // ---------- 500: 예상 못 한 에러 ----------

    /** 응답에는 내부 정보를 넣지 않는다 (e.getMessage()에 SQL, 클래스 이름이 들어 있을 수 있음). 로그에만 남김 */
    @ExceptionHandler(Exception.class)
    public ResponseEntity<ErrorResponse> handleGlobalException(Exception e) {
        log.error("Unhandled Exception 발생", e);
        return respond(HttpStatus.INTERNAL_SERVER_ERROR, ErrorCode.INTERNAL_SERVER_ERROR.name(),
                ErrorCode.INTERNAL_SERVER_ERROR.getMessage(), null);
    }

    // ---------- 도우미 ----------

    private static ResponseEntity<ErrorResponse> badRequest(String detail) {
        return respond(HttpStatus.BAD_REQUEST, ErrorCode.INVALID_INPUT_VALUE.name(),
                ErrorCode.INVALID_INPUT_VALUE.getMessage(), detail);
    }

    private static ResponseEntity<ErrorResponse> respond(HttpStatus status, String code, String message, String detail) {
        return ResponseEntity.status(status).body(body(status, code, message, detail));
    }

    private static ErrorResponse body(HttpStatusCode status, String code, String message, String detail) {
        return ErrorResponse.builder()
                .status(status.value())
                .code(code)
                .message(message)
                .detail(detail)
                .build();
    }

    /** Jackson 에러에서 문제가 된 필드 이름만 꺼낸다. 예) "question", "tools[0].fromDate". 모르면 null */
    private static String fieldPath(Throwable cause) {
        if (!(cause instanceof JsonMappingException jme) || jme.getPath().isEmpty()) {
            return null;
        }
        StringBuilder path = new StringBuilder();
        for (JsonMappingException.Reference ref : jme.getPath()) {
            if (ref.getFieldName() != null) {
                if (!path.isEmpty()) path.append('.');
                path.append(ref.getFieldName());
            } else if (ref.getIndex() >= 0) {
                path.append('[').append(ref.getIndex()).append(']');
            }
        }
        return path.isEmpty() ? null : path.toString();
    }
}
