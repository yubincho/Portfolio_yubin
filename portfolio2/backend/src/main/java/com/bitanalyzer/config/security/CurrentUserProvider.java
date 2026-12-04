package com.bitanalyzer.config.security;


/**
 * 지금 요청한 사용자의 id를 알려주는 창구
 *
 * 지금은 고객이 한 명이라 설정값(agent.default-user-id)을 돌려준다.
 * 나중에 로그인을 붙이면 로그인 정보에서 꺼내는 구현으로 바꾸기만 하면 된다.
 * (에이전트, 통계 코드는 이 인터페이스만 보기 때문에 고칠 필요가 없다)
 */
public interface CurrentUserProvider {

    String currentUserId();
}
