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
