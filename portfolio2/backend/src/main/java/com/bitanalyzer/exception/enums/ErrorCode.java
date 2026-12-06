package com.bitanalyzer.exception.enums;


import lombok.Getter;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;

/**
 * 에러 코드와 안내 문구는 여기 한 곳에서만 관리한다.
 * 응답의 code는 이 enum 이름, message는 이 문구, 자세한 이유는 detail에 따로 넣는다.
 */
@Getter
@RequiredArgsConstructor
public enum ErrorCode {

    // 거래 관련
    TRADE_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 거래를 찾을 수 없습니다."),
    TRADE_ALREADY_EXISTS(HttpStatus.CONFLICT, "이미 존재하는 거래입니다."),

    // 사용자 관련
    USER_NOT_FOUND(HttpStatus.NOT_FOUND, "사용자를 찾을 수 없습니다."),

    // 공통 예외
    INVALID_INPUT_VALUE(HttpStatus.BAD_REQUEST, "올바르지 않은 입력값입니다."),
    RESOURCE_NOT_FOUND(HttpStatus.NOT_FOUND, "요청한 주소를 찾을 수 없어요."),
    METHOD_NOT_ALLOWED(HttpStatus.METHOD_NOT_ALLOWED, "이 주소에서 지원하지 않는 요청 방식이에요."),
    UNSUPPORTED_MEDIA_TYPE(HttpStatus.UNSUPPORTED_MEDIA_TYPE,
            "지원하지 않는 요청 형식이에요. Content-Type: application/json으로 보내 주세요."),
    INTERNAL_SERVER_ERROR(HttpStatus.INTERNAL_SERVER_ERROR, "서버 내부 오류가 발생했습니다."),
    UNAUTHORIZED_ACCESS(HttpStatus.FORBIDDEN, "접근 권한이 없습니다."),
    // 사용량 제한 (AI를 부르는 주소: 질문·리뷰). 자세한 이유(1분/하루/서버 전체)는 detail에
    TOO_MANY_REQUESTS(HttpStatus.TOO_MANY_REQUESTS, "요청이 너무 많아요. 잠시 후 다시 시도해 주세요."),

    ;

    private final HttpStatus status;
    private final String message;
}
