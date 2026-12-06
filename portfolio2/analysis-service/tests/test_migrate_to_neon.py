"""로컬 → Neon 옮기기 스크립트: DB 없이 확인할 수 있는 부분 (옮기는 칸, 주소 검사)"""

from decimal import Decimal

import pytest

from scripts import migrate_to_neon as m


def _table(name):
    return next(t for t in m.TABLES if t.name == name)


def test_moves_only_the_four_tables_the_servers_read():
    assert [t.name for t in m.TABLES] == ["trade_sell", "trade_cycle", "market_list", "excluded_sell"]


def test_order_id_column_is_created_but_never_copied():
    sell = _table("trade_sell")
    assert "sell_order_uuid" in m.create_table_sql(sell)[1]          # Spring 엔티티가 알아서 칸은 있어야 해요
    assert "sell_order_uuid" not in m.select_sql(sell)
    assert "sell_order_uuid" not in m.insert_sql(sell)


def test_market_list_and_excluded_sell_have_no_ids_or_amounts():
    assert _table("market_list").copy_columns == ["market"]
    assert _table("excluded_sell").copy_columns == ["sold_at"]


def test_sensitive_column_check_passes_for_current_tables():
    m.check_no_sensitive_columns()


def test_sensitive_column_check_stops_a_leak():
    leaky = m.Table(name="bad", columns=(("market", "text"), ("order_uuid", "text")))
    with pytest.raises(ValueError, match="order_uuid"):
        m.check_no_sensitive_columns((leaky,))


def test_tables_are_dropped_and_recreated_with_indexes():
    sqls = m.create_table_sql(_table("trade_sell"))
    assert sqls[0] == "DROP TABLE IF EXISTS trade_sell"
    assert sqls[1].startswith("CREATE TABLE trade_sell (id bigint PRIMARY KEY, market varchar(255)")
    assert "CREATE INDEX idx_trade_sell_sold_at ON trade_sell (sold_at)" in sqls


@pytest.mark.parametrize("url", [
    "postgresql://u:p@localhost:5432/dev",
    "postgresql://u:p@127.0.0.1/dev",
    "postgresql://u:p@/dev",
])
def test_refuses_local_database(url):
    with pytest.raises(ValueError, match="로컬"):
        m.prepare_target_url(url)


@pytest.mark.parametrize("url", ["", "mysql://u:p@ep-x.neon.tech/db", "ep-x.neon.tech"])
def test_refuses_non_postgres_url(url):
    with pytest.raises(ValueError, match="postgresql://"):
        m.prepare_target_url(url)


def test_adds_sslmode_require():
    url = m.prepare_target_url("postgresql://owner:pw@ep-cool-name-123.ap-southeast-1.aws.neon.tech/neondb")
    assert url.endswith("?sslmode=require")


def test_keeps_stricter_sslmode_and_other_options():
    url = m.prepare_target_url("postgres://o:p@ep-x.neon.tech/db?sslmode=verify-full&channel_binding=require")
    assert "sslmode=verify-full" in url and "channel_binding=require" in url


def test_weak_sslmode_is_upgraded():
    assert "sslmode=require" in m.prepare_target_url("postgresql://o:p@ep-x.neon.tech/db?sslmode=disable")


def test_masked_host_hides_most_of_the_address():
    shown = m.masked_host("postgresql://owner:secret@ep-cool-name-123456.neon.tech/neondb")
    assert shown == "ep-cool…"
    assert "secret" not in shown


def test_checksum_adds_realized_pnl_and_treats_null_as_zero():
    rows = [(1, Decimal("100.50")), (2, None), (3, Decimal("-20.25"))]
    assert m.checksum(rows, 1) == Decimal("80.25")
    assert m.checksum(rows, None) is None
