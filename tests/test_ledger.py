import sqlite3

import pytest

from app import ledger


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Use a throw-away database so tests never touch data/openkhata.db."""
    monkeypatch.setattr(ledger, "DB_PATH", tmp_path / "test.db")
    ledger.init_db()


def _balance(name):
    customers = {c["name"].lower(): c for c in ledger.get_all_customers()}
    return customers[name.lower()]["balance"]


def test_credit_then_payment_updates_balance():
    ledger.add_transaction("Ramesh", "credit", 500)
    ledger.add_transaction("Ramesh", "payment", 200)
    assert _balance("Ramesh") == 300


def test_customer_names_are_case_insensitive():
    ledger.add_transaction("Ramesh", "credit", 100)
    ledger.add_transaction("ramesh", "credit", 50)
    customers = ledger.get_all_customers()
    assert len(customers) == 1
    assert customers[0]["balance"] == 150


def test_rejects_zero_negative_and_non_integer_amounts():
    for bad in (0, -5, 10.5, "100"):
        with pytest.raises(ValueError):
            ledger.add_transaction("Ramesh", "credit", bad)


def test_rejects_unknown_transaction_type():
    with pytest.raises(ValueError):
        ledger.add_transaction("Ramesh", "refund", 100)


def test_rejects_empty_customer_name():
    with pytest.raises(ValueError):
        ledger.add_transaction("   ", "credit", 100)


def test_phone_can_be_saved_and_cleared():
    ledger.add_transaction("Ramesh", "credit", 100)
    cid = ledger.get_all_customers()[0]["id"]
    ledger.update_customer_phone(cid, " 98765 43210 ")
    assert ledger.get_all_customers()[0]["phone"] == "98765 43210"
    ledger.update_customer_phone(cid, "")
    assert ledger.get_all_customers()[0]["phone"] is None


def test_history_lists_newest_first():
    ledger.add_transaction("Ramesh", "credit", 100)
    ledger.add_transaction("Ramesh", "payment", 40)
    cid = ledger.get_all_customers()[0]["id"]
    history = ledger.get_customer_transactions(cid)
    assert [t["transaction_type"] for t in history] == ["payment", "credit"]


def test_database_constraint_rejects_zero_and_negative_amounts():
    cid = ledger.get_or_create_customer("Ramesh")
    with ledger.get_connection() as conn:
        for bad in (0, -10):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO transactions (customer_id, transaction_type, amount_inr)
                    VALUES (?, 'credit', ?)
                    """,
                    (cid, bad),
                )


def test_decimal_and_bool_amounts_are_rejected():
    for bad in (10.5, 10.0, True, False):
        with pytest.raises(ValueError):
            ledger.add_transaction("Ramesh", "credit", bad)


def test_two_customers_with_same_name_share_one_record():
    first_id = ledger.get_or_create_customer("Ramesh")
    second_id = ledger.get_or_create_customer("  ramesh  ")
    assert first_id == second_id
    assert len(ledger.get_all_customers()) == 1

    with ledger.get_connection() as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO customers (name) VALUES (?)", ("RAMESH",))


def test_very_large_amount_updates_balance_accurately():
    ledger.add_transaction("Ramesh", "credit", 10_000_000)
    ledger.add_transaction("Ramesh", "payment", 2_500_000)
    assert _balance("Ramesh") == 7_500_000


def test_duplicate_submit_does_not_double_count_balance():
    first_tx = ledger.add_transaction(
        "Ramesh",
        "credit",
        500,
        idempotency_key="quick:submit-1",
    )
    second_tx = ledger.add_transaction(
        "Ramesh",
        "credit",
        500,
        idempotency_key="quick:submit-1",
    )
    assert first_tx == second_tx
    assert _balance("Ramesh") == 500

    # A distinct submission with the same amount still counts.
    third_tx = ledger.add_transaction(
        "Ramesh",
        "credit",
        500,
        idempotency_key="quick:submit-2",
    )
    assert third_tx != first_tx
    assert _balance("Ramesh") == 1000


def test_mixed_credit_and_payment_balance_is_correct():
    ledger.add_transaction("Sita", "credit", 500)
    ledger.add_transaction("Sita", "payment", 200)
    ledger.add_transaction("Sita", "credit", 350)
    ledger.add_transaction("Sita", "payment", 100)
    cid = ledger.get_or_create_customer("Sita")
    assert ledger.get_customer_balance(cid) == 550
    assert _balance("Sita") == 550

    ledger.add_transaction("Sita", "payment", 700)
    assert ledger.get_customer_balance(cid) == -150
    assert _balance("Sita") == -150
