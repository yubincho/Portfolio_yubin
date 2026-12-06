"""
로컬 DB → 배포 DB(Neon) 옮기기 (배포된 서버가 읽을 표만)

언제: 빗썸 수집·손익 계산이 끝난 뒤 (로컬에서 Spring을 한 번 켜서 동기화가 끝난 다음)
어디서: analysis-service 폴더

  1) 미리 보기 (Neon에 아무것도 안 써요. 옮길 줄 수만 보여 줘요)
     uv run python -m scripts.migrate_to_neon --dry-run

  2) 옮기기 (Neon "주인" 계정 연결 문자열은 환경 변수로만 넣어요. 파일·명령 기록에 남기지 않게)
     PowerShell:  $env:NEON_DATABASE_URL = "<Neon 연결 문자열>"
                  uv run python -m scripts.migrate_to_neon
     끝나면 창을 닫거나:  Remove-Item Env:NEON_DATABASE_URL

옮기는 표 (Neon에서는 매번 지우고 다시 만들어요 = 기존 데이터는 지우고 다시 넣기)
  - trade_sell     매도 1건 = 1줄. 주문 ID(sell_order_uuid) 칸은 만들지만 비워 둬요 (Spring 엔티티가 그 칸을 알아서)
  - trade_cycle    투자 1번(0개 → 다 팔 때까지) = 1줄
  - market_list    거래한 마켓 이름만 (KRW-BTC). FastAPI 코인 이름 찾기용. 주문 ID·금액 없음
  - excluded_sell  손익에서 빠진 매도(입금 코인)의 시각만. "가장 최근 매도는 ○월 ○일" 안내용
  옮기지 않는 표: bithumb_order(원본 주문·주문 ID·원본 JSON), bithumb_withdraw(출금 주소 등), users, temp 표들

읽기 전용 계정: 배포 서버는 Neon에서도 SELECT만 되는 계정(기본 analyst)으로만 접속해요.
  그 계정은 사용자가 Neon SQL Editor에서 직접 만들어요 (deploy/neon_readonly_role.sql).
  이 스크립트는 그 계정이 있으면 4개 표에 SELECT 권한만 줘요.

비밀번호·연결 문자열은 화면에 출력하지 않아요. 호스트 이름도 앞부분만 보여 줘요.
"""

import argparse
import os
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.core.config import DB_CONFIG

TARGET_URL_ENV = "NEON_DATABASE_URL"
READER_ROLE_ENV = "NEON_READER_ROLE"
DEFAULT_READER_ROLE = "analyst"
# 로컬 DB를 실수로 지우지 않게, 이런 주소로는 옮기지 않아요
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0", ""}
# 어떤 표에서도 옮기면 안 되는 칸 (주문 ID, 원본 JSON, 계좌·주소)
SENSITIVE_COLUMNS = {"sell_order_uuid", "order_uuid", "raw_json", "uuid", "address", "secondary_address", "txid"}


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[tuple[str, str], ...]          # (칸 이름, Neon에서의 타입)
    empty_columns: tuple[str, ...] = ()           # 칸은 만들지만 값은 옮기지 않는 칸 (NULL)
    order_by: str = ""
    indexes: tuple[tuple[str, str], ...] = field(default_factory=tuple)   # (인덱스 이름, 칸)

    @property
    def copy_columns(self) -> list[str]:
        return [name for name, _ in self.columns if name not in self.empty_columns]


# 칸 타입은 로컬 DB(Hibernate가 만든 표)와 같게 맞췄어요
TABLES = (
    Table(
        name="trade_sell",
        columns=(
            ("id", "bigint PRIMARY KEY"),
            ("market", "varchar(255)"),
            ("sell_order_uuid", "varchar(255)"),   # 비워 둠 (주문 ID)
            ("cycle_no", "integer"),
            ("quantity", "numeric(30,8)"),
            ("avg_buy_price", "numeric(30,2)"),
            ("sell_price", "numeric(30,2)"),
            ("cost_amount", "numeric(30,2)"),
            ("sell_amount", "numeric(30,2)"),
            ("fee_krw", "numeric(30,2)"),
            ("realized_pnl", "numeric(30,2)"),
            ("return_rate", "numeric(12,6)"),
            ("sold_at", "timestamptz"),
            ("win", "boolean"),
        ),
        empty_columns=("sell_order_uuid",),
        order_by="id",
        indexes=(("idx_trade_sell_market", "market"), ("idx_trade_sell_sold_at", "sold_at")),
    ),
    Table(
        name="trade_cycle",
        columns=(
            ("id", "bigint PRIMARY KEY"),
            ("market", "varchar(255)"),
            ("cycle_no", "integer"),
            ("started_at", "timestamptz"),
            ("ended_at", "timestamptz"),
            ("hold_seconds", "bigint"),
            ("buy_count", "integer"),
            ("sell_count", "integer"),
            ("withdraw_count", "integer"),
            ("withdrawn_quantity", "numeric(30,8)"),
            ("total_buy_amount", "numeric(30,2)"),
            ("total_sell_amount", "numeric(30,2)"),
            ("realized_pnl", "numeric(30,2)"),
            ("return_rate", "numeric(12,6)"),
            ("remaining_quantity", "numeric(30,8)"),
            ("avg_buy_price", "numeric(30,2)"),
            ("closed", "boolean"),
            ("win", "boolean"),
        ),
        order_by="id",
        indexes=(("idx_trade_cycle_market", "market"),),
    ),
    Table(name="market_list", columns=(("market", "varchar(255) PRIMARY KEY"),), order_by="market"),
    Table(name="excluded_sell", columns=(("sold_at", "timestamptz NOT NULL"),), order_by="sold_at",
          indexes=(("idx_excluded_sell_sold_at", "sold_at"),)),
)


# ---------- 순수 함수 (DB 없이 테스트) ----------

def check_no_sensitive_columns(tables=TABLES) -> None:
    """옮기는 칸에 주문 ID 같은 칸이 섞이면 멈춰요 (나중에 칸을 추가하다 실수해도 막히게)"""
    for t in tables:
        leaked = SENSITIVE_COLUMNS & set(t.copy_columns)
        if leaked:
            raise ValueError(f"{t.name}에서 옮기면 안 되는 칸이 있어요: {sorted(leaked)}")


def create_table_sql(t: Table) -> list[str]:
    cols = ", ".join(f"{name} {typ}" for name, typ in t.columns)
    sqls = [f"DROP TABLE IF EXISTS {t.name}", f"CREATE TABLE {t.name} ({cols})"]
    sqls += [f"CREATE INDEX {idx} ON {t.name} ({col})" for idx, col in t.indexes]
    return sqls


def select_sql(t: Table) -> str:
    order = f" ORDER BY {t.order_by}" if t.order_by else ""
    return f"SELECT {', '.join(t.copy_columns)} FROM {t.name}{order}"


def insert_sql(t: Table) -> str:
    return f"INSERT INTO {t.name} ({', '.join(t.copy_columns)}) VALUES %s"


def prepare_target_url(url: str) -> str:
    """Neon 주소 확인: postgres 주소인지, 로컬이 아닌지. 암호화 연결(sslmode=require)을 꼭 붙여요"""
    url = (url or "").strip()
    parts = urlsplit(url)
    if parts.scheme not in ("postgres", "postgresql"):
        raise ValueError(f"{TARGET_URL_ENV}가 postgresql://로 시작하는 연결 문자열이 아니에요")
    if (parts.hostname or "") in LOCAL_HOSTS:
        raise ValueError("옮길 곳이 로컬 DB예요. 로컬 데이터를 지우지 않게 멈췄어요 (Neon 주소를 넣어 주세요)")
    query = dict(parse_qsl(parts.query))
    if query.get("sslmode") not in ("require", "verify-ca", "verify-full"):
        query["sslmode"] = "require"
    return urlunsplit(parts._replace(query=urlencode(query)))


def masked_host(url: str) -> str:
    """화면에는 호스트 앞부분만 (ep-cool-name-123456 → ep-cool…)"""
    host = urlsplit(url).hostname or "?"
    return host[:7] + "…"


def checksum(rows: list[tuple], column_index: int | None) -> Decimal | None:
    """옮긴 뒤 비교용 합계 (예: 실현 손익 합)"""
    if column_index is None:
        return None
    return sum((r[column_index] or Decimal(0) for r in rows), Decimal(0))


# ---------- DB 작업 ----------

def read_local() -> dict[str, list[tuple]]:
    import psycopg2
    try:
        conn = psycopg2.connect(**DB_CONFIG)
    except psycopg2.Error as e:
        sys.exit(f"로컬 DB에 연결하지 못했어요 (.env의 DB_* 확인): {type(e).__name__}")
    data = {}
    with conn, conn.cursor() as cur:
        for t in TABLES:
            try:
                cur.execute(select_sql(t))
            except psycopg2.Error as e:
                sys.exit(f"로컬 DB에서 {t.name}을 읽지 못했어요: {type(e).__name__}\n"
                         "market_list·excluded_sell 뷰는 로컬 Spring을 한 번 켜면 만들어져요 (LocalViewInitializer).")
            data[t.name] = cur.fetchall()
    conn.close()
    return data


def write_target(url: str, data: dict[str, list[tuple]], reader_role: str) -> None:
    import psycopg2
    from psycopg2 import sql
    from psycopg2.extras import execute_values

    conn = psycopg2.connect(url, connect_timeout=15)
    try:
        with conn, conn.cursor() as cur:   # 한 번에 (중간에 실패하면 Neon은 옮기기 전 그대로)
            for t in TABLES:
                for statement in create_table_sql(t):
                    cur.execute(statement)
                if data[t.name]:
                    execute_values(cur, insert_sql(t), data[t.name], page_size=500)
            grant_reader(cur, sql, reader_role)
    finally:
        conn.close()


def grant_reader(cur, sql, reader_role: str) -> None:
    cur.execute("SELECT count(*) FROM pg_roles WHERE rolname = %s", (reader_role,))
    if cur.fetchone()[0] == 0:
        print(f"! 읽기 전용 계정 '{reader_role}'이 Neon에 없어요. deploy/neon_readonly_role.sql로 만든 뒤 "
              "이 스크립트를 다시 돌리면 권한을 줘요.")
        return
    cur.execute("SELECT current_user")
    if cur.fetchone()[0] == reader_role:
        print(f"! 지금 접속한 계정이 읽기 전용 계정('{reader_role}')이에요. Neon 주인 계정으로 옮겨 주세요.")
        return
    role = sql.Identifier(reader_role)
    cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
    tables = sql.SQL(", ").join(sql.Identifier(t.name) for t in TABLES)
    cur.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(tables, role))
    # Neon 화면(Console)에서 만든 계정은 neon_superuser 멤버라 쓰기도 돼요 → SQL로 만든 계정을 써야 해요
    cur.execute("SELECT pg_has_role(%s, 'neon_superuser', 'member') "
                "FROM pg_roles WHERE rolname = 'neon_superuser'", (reader_role,))
    row = cur.fetchone()
    if row and row[0]:
        print(f"! '{reader_role}'이 neon_superuser 멤버라 쓰기 권한도 있어요. "
              "Neon 화면이 아니라 SQL(deploy/neon_readonly_role.sql)로 만든 계정을 써 주세요.")
    else:
        print(f"✓ '{reader_role}'에 4개 표 SELECT 권한을 줬어요")


def verify(url: str, data: dict[str, list[tuple]]) -> bool:
    """옮긴 뒤 Neon에서 다시 읽어 줄 수와 손익 합이 같은지 확인"""
    import psycopg2
    ok = True
    print(f"\n{'표':<14}{'로컬':>6}{'Neon':>6}  손익 합 비교")
    with psycopg2.connect(url, connect_timeout=15) as conn, conn.cursor() as cur:
        for t in TABLES:
            cur.execute(f"SELECT count(*) FROM {t.name}")
            neon_count = cur.fetchone()[0]
            pnl_note = ""
            if "realized_pnl" in t.copy_columns:
                cur.execute(f"SELECT COALESCE(SUM(realized_pnl), 0) FROM {t.name}")
                neon_sum = cur.fetchone()[0]
                local_sum = checksum(data[t.name], t.copy_columns.index("realized_pnl"))
                same = neon_sum == local_sum
                ok &= same
                pnl_note = "같음" if same else f"다름 (로컬 {local_sum} / Neon {neon_sum})"
            same_count = neon_count == len(data[t.name])
            ok &= same_count
            print(f"{t.name:<14}{len(data[t.name]):>6}{neon_count:>6}  {pnl_note}{'' if same_count else '  ← 줄 수 다름'}")
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description="로컬 DB → Neon 옮기기 (배포 서버가 읽을 표만)")
    parser.add_argument("--dry-run", action="store_true", help="Neon에 쓰지 않고 옮길 줄 수만 보여 줘요")
    parser.add_argument("--yes", action="store_true", help="확인 질문 없이 바로 옮겨요")
    args = parser.parse_args()

    check_no_sensitive_columns()
    data = read_local()
    print("로컬에서 읽은 줄 수:", ", ".join(f"{name} {len(rows)}" for name, rows in data.items()))
    if args.dry_run:
        print("미리 보기라 Neon에는 쓰지 않았어요.")
        return

    try:
        url = prepare_target_url(os.environ.get(TARGET_URL_ENV, ""))
    except ValueError as e:
        sys.exit(f"{e}\n예) PowerShell: $env:{TARGET_URL_ENV} = \"<Neon 연결 문자열>\"")
    reader_role = os.environ.get(READER_ROLE_ENV, DEFAULT_READER_ROLE).strip()

    print(f"옮길 곳: Neon ({masked_host(url)}). 4개 표를 지우고 다시 만들어요.")
    if not args.yes and input("계속하려면 yes를 입력해 주세요: ").strip().lower() != "yes":
        sys.exit("멈췄어요. Neon은 그대로예요.")

    import psycopg2
    try:
        write_target(url, data, reader_role)
    except psycopg2.Error as e:
        # 오류 문구에 연결 정보가 섞일 수 있어서 종류만 보여 줘요
        sys.exit(f"Neon에 쓰지 못했어요 ({type(e).__name__}). Neon은 옮기기 전 그대로예요.")
    if verify(url, data):
        print("\n✓ 다 옮겼어요. 줄 수와 손익 합이 로컬과 같아요.")
    else:
        sys.exit("\n✗ 로컬과 Neon 숫자가 달라요. 위 표를 확인해 주세요.")


if __name__ == "__main__":
    main()
