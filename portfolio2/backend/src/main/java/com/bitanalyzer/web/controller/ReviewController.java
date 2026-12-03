package com.bitanalyzer.web.controller;


import com.bitanalyzer.dto.ReviewDto;
import com.bitanalyzer.service.ReviewService;
import lombok.RequiredArgsConstructor;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDate;

/**
 * AI 매매 리뷰 API
 *
 * 예) /api/review?from=2026-01-01&to=2026-06-30 (둘 다 생략하면 전체 기간)
 * LLM을 부르기 때문에 수십 초가 걸릴 수 있다.
 */
@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class ReviewController {

    private final ReviewService reviewService;

    @GetMapping("/review")
    public ReviewDto.Result review(@RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate from,
                                   @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate to) {
        return reviewService.review(from, to);
    }
}
