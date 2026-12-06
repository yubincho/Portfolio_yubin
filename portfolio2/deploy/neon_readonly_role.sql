-- Neon에 "읽기 전용" 계정(analyst) 만들기
--
-- 어디서: Neon 콘솔 → 프로젝트 → SQL Editor (주인 계정으로 열려 있어요)
-- 왜 SQL로: Neon 화면(Roles 메뉴)에서 만든 계정은 neon_superuser 멤버가 돼서 쓰기도 할 수 있어요.
--          SQL로 만든 계정은 아무 권한이 없는 상태로 시작해서, 옮기기 스크립트가 SELECT만 줘요.
--
-- 비밀번호: 아래 <비밀번호> 자리에 직접 정한 값을 넣어 SQL Editor에서만 실행하세요.
--          이 파일에는 저장하지 마세요 (커밋 금지). Neon은 짧거나 쉬운 비밀번호를 거절해요 (12자 이상, 섞어서).

CREATE ROLE analyst WITH LOGIN PASSWORD '<비밀번호>';

-- 실수로 쓰기 쿼리가 와도 거절하게, 이 계정의 연결은 항상 "읽기 전용 거래"로 시작해요
ALTER ROLE analyst SET default_transaction_read_only = on;

-- 확인: false가 나와야 해요 (true면 쓰기 권한이 있는 계정이에요)
SELECT pg_has_role('analyst', 'neon_superuser', 'member') AS is_neon_superuser;

-- 표 권한(SELECT)은 옮기기 스크립트(analysis-service/scripts/migrate_to_neon.py)가 줘요.
-- 스크립트를 돌린 뒤 확인: 4개 표에 SELECT만 있어야 해요
-- SELECT table_name, privilege_type FROM information_schema.role_table_grants WHERE grantee = 'analyst';
