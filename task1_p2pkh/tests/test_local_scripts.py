"""Unit and negative tests for config, tx_helpers, and Task 1 P2PKH scripts."""

from __future__ import annotations

import json
import socket
import sys
from pathlib import Path
from typing import Any

import bitcoin
import pytest
import requests

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import config  # noqa: E402
import task1_keygen  # noqa: E402
import task1_spend  # noqa: E402
import task2_multisig_gen  # noqa: E402
import task2_multisig_spend  # noqa: E402
import tx_helpers  # noqa: E402


class DummyResponse:
    """Minimal HTTP response stub for requests mocking."""

    def __init__(self, status_code: int, text_body: str = "", json_body: Any = None) -> None:
        self.status_code = status_code
        self._text = text_body
        self._json = json_body

    @property
    def text(self) -> str:
        if self._text:
            return self._text
        if self._json is not None:
            return json.dumps(self._json)
        return ""

    def json(self) -> Any:
        if isinstance(self._json, Exception):
            raise self._json
        if self._json is None:
            return json.loads(self._text)
        return self._json


def _make_test_wallet(seed_byte: bytes) -> dict[str, str]:
    tx_helpers.ensure_testnet_params()
    from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress

    sk = CBitcoinSecret.from_secret_bytes(seed_byte * 32)
    addr = P2PKHBitcoinAddress.from_pubkey(sk.pub)
    return {
        "network": "testnet",
        "wif": str(sk),
        "pubkey_hex": sk.pub.hex(),
        "address": str(addr),
        "scriptPubKey_hex": addr.to_scriptPubKey().hex(),
    }


def test_config_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    assert config.NETWORK == "testnet"
    assert config.DEFAULT_TESTNET_APIS == (
        "https://mempool.space/testnet/api",
        "https://blockstream.info/testnet/api",
    )
    assert config.DUST_LIMIT_SAT == 546
    assert config.TASK1_DEFAULT_FEE_SAT == 500
    assert config.TASK2_DEFAULT_FEE_SAT == 1800

    monkeypatch.delenv("BITCOIN_API_BASE", raising=False)
    assert config.get_env_api_base() == ""
    monkeypatch.setenv("BITCOIN_API_BASE", "  https://mempool.space/testnet4/api  ")
    assert config.get_env_api_base() == "https://mempool.space/testnet4/api"


def test_validate_testnet_address_accepts_testnet_and_rejects_mainnet_and_invalid() -> None:
    tx_helpers.ensure_testnet_params()
    from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress

    secret = CBitcoinSecret.from_secret_bytes(b"\x11" * 32)
    testnet_p2pkh = str(P2PKHBitcoinAddress.from_pubkey(secret.pub))

    parsed = tx_helpers.validate_testnet_address(testnet_p2pkh)
    assert str(parsed) == testnet_p2pkh

    parsed_p2sh = tx_helpers.validate_testnet_address("2N3oefVeg6stiTb5Kh3ozCSkaqmx91FDbsm")
    assert str(parsed_p2sh) == "2N3oefVeg6stiTb5Kh3ozCSkaqmx91FDbsm"

    with pytest.raises(ValueError, match="Invalid Bitcoin Testnet address"):
        tx_helpers.validate_testnet_address("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa")

    with pytest.raises(ValueError, match="Invalid Bitcoin Testnet address"):
        tx_helpers.validate_testnet_address("not-an-address")

    with pytest.raises(ValueError, match="Invalid Bitcoin Testnet address"):
        tx_helpers.validate_testnet_address("   ")


def test_get_api_candidates_avoids_cross_network_fallback_when_env_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("BITCOIN_API_BASE", raising=False)
    defaults = tx_helpers.get_api_candidates()
    assert defaults == [
        "https://mempool.space/testnet/api",
        "https://blockstream.info/testnet/api",
    ]

    monkeypatch.setenv("BITCOIN_API_BASE", "https://mempool.space/testnet4/api/")
    assert tx_helpers.get_api_candidates() == ["https://mempool.space/testnet4/api"]

    assert tx_helpers.get_api_candidates("https://mempool.space/testnet/api/") == [
        "https://mempool.space/testnet/api"
    ]


def test_get_explorer_base_url_maps_api_endpoints() -> None:
    assert (
        tx_helpers.get_explorer_base_url("https://blockstream.info/testnet/api")
        == "https://blockstream.info/testnet"
    )
    assert (
        tx_helpers.get_explorer_base_url("https://mempool.space/testnet4/api/")
        == "https://mempool.space/testnet4"
    )


def test_sort_addrinfo_prefers_ipv4_before_ipv6() -> None:
    records = [
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:df6:7280::1", 443, 0, 0)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("103.165.192.203", 443)),
    ]
    sorted_records = tx_helpers.sort_addrinfo_ipv4_first(records)
    assert sorted_records[0][0] == socket.AF_INET
    assert sorted_records[1][0] == socket.AF_INET6


def test_configure_windows_openssl_is_safe_noop_on_non_windows() -> None:
    if sys.platform != "win32":
        assert tx_helpers.configure_windows_openssl() is None


def test_get_utxos_fallback_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BITCOIN_API_BASE", raising=False)
    calls: list[str] = []

    def fake_get_timeout(url: str, timeout: float = 15.0) -> DummyResponse:
        calls.append(url)
        if "mempool.space" in url:
            raise requests.Timeout("timed out")
        return DummyResponse(
            200,
            json_body=[
                {
                    "txid": "a" * 64,
                    "vout": 1,
                    "value": 50000,
                    "status": {"confirmed": True, "block_height": 123},
                }
            ],
        )

    monkeypatch.setattr(tx_helpers.requests, "get", fake_get_timeout)
    utxos = tx_helpers.get_utxos("mvWoREYAudcxXyvbFPgndgoCv3xzdMZV9B")
    assert len(calls) == 2
    assert utxos[0]["vout"] == 1
    assert utxos[0]["value"] == 50000

    # Empty response on primary falls back to secondary
    calls.clear()

    def fake_get_empty_first(url: str, timeout: float = 15.0) -> DummyResponse:
        calls.append(url)
        if "mempool.space" in url:
            return DummyResponse(200, json_body=[])
        return DummyResponse(
            200,
            json_body=[
                {
                    "txid": "d" * 64,
                    "vout": 0,
                    "value": 249846,
                    "status": {"confirmed": True, "block_height": 5381988},
                }
            ],
        )

    monkeypatch.setattr(tx_helpers.requests, "get", fake_get_empty_first)
    utxos2 = tx_helpers.get_utxos("mkjW4ZghLiZ19MBSnU96j3fqy61yUgJCSa")
    assert len(calls) == 2
    assert utxos2[0]["value"] == 249846

    # All endpoints empty returns []
    monkeypatch.setattr(
        tx_helpers.requests,
        "get",
        lambda url, timeout=15.0: DummyResponse(200, json_body=[]),
    )
    assert tx_helpers.get_utxos("mkjW4ZghLiZ19MBSnU96j3fqy61yUgJCSa") == []

    # Timeout with explicit BITCOIN_API_BASE raises BitcoinAPIError
    monkeypatch.setenv("BITCOIN_API_BASE", "https://mempool.space/testnet4/api")
    monkeypatch.setattr(
        tx_helpers.requests,
        "get",
        lambda url, timeout=15.0: (_ for _ in ()).throw(requests.Timeout("read timed out")),
    )
    with pytest.raises(tx_helpers.BitcoinAPIError, match="Failed to fetch UTXOs"):
        tx_helpers.get_utxos("mvWoREYAudcxXyvbFPgndgoCv3xzdMZV9B")


def test_get_tx_details_and_broadcast_tx(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BITCOIN_API_BASE", "https://blockstream.info/testnet/api")
    txid = "b" * 64

    monkeypatch.setattr(
        tx_helpers.requests,
        "get",
        lambda url, timeout=15.0: DummyResponse(200, json_body={"txid": txid, "fee": 500}),
    )
    details = tx_helpers.get_tx_details(txid)
    assert details["txid"] == txid
    assert details["fee"] == 500

    monkeypatch.setattr(
        tx_helpers.requests,
        "get",
        lambda url, timeout=15.0: DummyResponse(404, text_body="Transaction not found"),
    )
    with pytest.raises(tx_helpers.BitcoinAPIError, match="Transaction not found"):
        tx_helpers.get_tx_details(txid)

    expected_txid = "c" * 64
    captured: dict[str, Any] = {}

    def fake_post_ok(url: str, data: str, headers: dict[str, str], timeout: float = 15.0) -> DummyResponse:
        captured["url"] = url
        captured["data"] = data
        captured["headers"] = headers
        return DummyResponse(200, text_body=f"  {expected_txid}\n")

    monkeypatch.setattr(tx_helpers.requests, "post", fake_post_ok)
    src = _make_test_wallet(b"\x11")
    dst = _make_test_wallet(b"\x22")
    signed_tx = tx_helpers.create_signed_transaction(
        [tx_helpers.create_txin("a" * 64, 0)],
        [tx_helpers.create_txout(40_000, dst["address"])],
        [src["wif"]],
    )
    assert tx_helpers.broadcast_tx(signed_tx) == expected_txid
    assert captured["url"] == "https://blockstream.info/testnet/api/tx"
    assert captured["data"] == signed_tx.serialize().hex()
    assert captured["headers"]["Content-Type"] == "text/plain"

    monkeypatch.setattr(
        tx_helpers.requests,
        "post",
        lambda url, data, headers, timeout=15.0: DummyResponse(
            400, text_body='sendrawtransaction RPC error: {"code":-26,"message":"dust"}'
        ),
    )
    with pytest.raises(tx_helpers.BitcoinAPIError, match="dust"):
        tx_helpers.broadcast_tx("01000000")


def test_create_txin_and_create_txout_helpers() -> None:
    tx_helpers.ensure_testnet_params()
    from bitcoin.core import lx
    from bitcoin.wallet import CBitcoinAddress

    txid = "0123456789abcdef" * 4
    txin = tx_helpers.create_txin(txid, 2)
    assert txin.prevout.hash == lx(txid)
    assert txin.prevout.n == 2

    with pytest.raises(ValueError, match="Invalid TXID length"):
        tx_helpers.create_txin("abcd", 0)
    with pytest.raises(ValueError, match="output_index"):
        tx_helpers.create_txin(txid, -1)

    dst = _make_test_wallet(b"\x22")
    txout = tx_helpers.create_txout(25_000, dst["address"])
    assert txout.nValue == 25_000
    assert txout.scriptPubKey == CBitcoinAddress(dst["address"]).to_scriptPubKey()

    with pytest.raises(ValueError, match="positive integer"):
        tx_helpers.create_txout(0, dst["address"])
    with pytest.raises(ValueError, match="Invalid Bitcoin Testnet address"):
        tx_helpers.create_txout(10_000, "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa")


def test_create_signed_transaction_supports_p2pkh_and_p2sh_2of2() -> None:
    tx_helpers.ensure_testnet_params()
    from bitcoin.core.script import OP_2, OP_CHECKMULTISIG, CScript
    from bitcoin.core.scripteval import VerifyScript
    from bitcoin.wallet import CBitcoinSecret, P2SHBitcoinAddress

    src = _make_test_wallet(b"\x11")
    dst = _make_test_wallet(b"\x22")

    # P2PKH via create_signed_transaction
    p2pkh_tx = tx_helpers.create_signed_transaction(
        [tx_helpers.create_txin("a" * 64, 0)],
        [tx_helpers.create_txout(45_000, dst["address"])],
        [src["wif"]],
    )
    assert len(p2pkh_tx.vin) == 1
    assert len(p2pkh_tx.vout) == 1

    # P2SH 2-of-2 via create_signed_transaction
    sk1 = CBitcoinSecret.from_secret_bytes(b"\x33" * 32)
    sk2 = CBitcoinSecret.from_secret_bytes(b"\x44" * 32)
    redeem_script = CScript([OP_2, sk1.pub, sk2.pub, OP_2, OP_CHECKMULTISIG])
    p2sh_addr = P2SHBitcoinAddress.from_redeemScript(redeem_script)

    p2sh_tx = tx_helpers.create_signed_transaction(
        [tx_helpers.create_txin("b" * 64, 1)],
        [tx_helpers.create_txout(50_000, dst["address"])],
        [sk1, sk2],
        redeem_script=redeem_script,
    )
    VerifyScript(
        p2sh_tx.vin[0].scriptSig,
        p2sh_addr.to_scriptPubKey(),
        p2sh_tx,
        0,
        tx_helpers.VERIFY_FLAGS,
    )


def test_select_utxo_and_wallet_state_persistence(tmp_path: Path) -> None:
    utxos = [
        {"txid": "1" * 64, "vout": 0, "value": 80000, "status": {"confirmed": False}},
        {"txid": "2" * 64, "vout": 1, "value": 30000, "status": {"confirmed": True}},
        {"txid": "3" * 64, "vout": 0, "value": 50000, "status": {"confirmed": True}},
    ]
    assert tx_helpers.select_utxo(utxos, min_amount_sat=40000)["txid"] == "3" * 64
    assert tx_helpers.select_utxo(utxos, preferred_txid="2" * 64, preferred_vout=1)["value"] == 30000

    with pytest.raises(ValueError, match="No UTXO found"):
        tx_helpers.select_utxo([])
    with pytest.raises(ValueError, match="Insufficient UTXO"):
        tx_helpers.select_utxo(utxos, min_amount_sat=90000)

    state_path = tmp_path / "wallet_state.json"
    task1_payload = _make_test_wallet(b"\x11")
    tx_helpers.update_wallet_section("task1", task1_payload, state_path=state_path)
    assert tx_helpers.load_task1_wallet(state_path) == task1_payload

    with pytest.raises(FileExistsError):
        tx_helpers.update_wallet_section("task1", task1_payload, state_path=state_path, force=False)

    # Adding another section preserves task1
    tx_helpers.update_wallet_section("task2", {"address": "2N3oefVeg6stiTb5Kh3ozCSkaqmx91FDbsm"}, state_path=state_path)
    full_state = tx_helpers.load_wallet_state(state_path)
    assert full_state["task1"]["address"] == task1_payload["address"]
    assert full_state["task2"]["address"] == "2N3oefVeg6stiTb5Kh3ozCSkaqmx91FDbsm"


def test_task1_keygen_creates_valid_testnet_wallet_and_preserves_other_sections(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress

    state_path = tmp_path / "wallet_state.json"
    tx_helpers.update_wallet_section(
        "task2",
        {"address": "2N3oefVeg6stiTb5Kh3ozCSkaqmx91FDbsm"},
        state_path=state_path,
    )

    assert task1_keygen.main(["--wallet", str(state_path)]) == 0
    captured = capsys.readouterr()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    t1 = state["task1"]
    assert t1["network"] == "testnet"
    assert t1["address"][0] in ("m", "n")
    assert len(bytes.fromhex(t1["pubkey_hex"])) == 33
    assert t1["scriptPubKey_hex"].startswith("76a914")
    assert t1["scriptPubKey_hex"].endswith("88ac")
    assert t1["address"] in captured.out
    assert "faucet" in captured.out.lower()
    assert state["task2"]["address"] == "2N3oefVeg6stiTb5Kh3ozCSkaqmx91FDbsm"

    sk = CBitcoinSecret(t1["wif"])
    assert str(P2PKHBitcoinAddress.from_pubkey(sk.pub)) == t1["address"]

    # Refuses overwrite without --force
    assert task1_keygen.main(["--wallet", str(state_path)]) == 1
    assert json.loads(state_path.read_text(encoding="utf-8"))["task1"]["address"] == t1["address"]

    # --force overwrites task1 while preserving task2
    assert task1_keygen.main(["--wallet", str(state_path), "--force"]) == 0
    state_after = json.loads(state_path.read_text(encoding="utf-8"))
    assert state_after["task1"]["address"] != t1["address"]
    assert state_after["task2"]["address"] == "2N3oefVeg6stiTb5Kh3ozCSkaqmx91FDbsm"


def test_task1_spend_check_mode_summarizes_and_handles_empty_or_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state_path = tmp_path / "wallet_state.json"
    src = _make_test_wallet(b"\x11")
    tx_helpers.update_wallet_section("task1", src, state_path=state_path)

    sample_utxos = [
        {"txid": "a" * 64, "vout": 0, "value": 60000, "status": {"confirmed": True, "block_height": 2800001}},
        {"txid": "b" * 64, "vout": 2, "value": 40000, "status": {"confirmed": False}},
    ]
    monkeypatch.setattr(tx_helpers, "get_utxos", lambda addr, api_base=None: sample_utxos)
    monkeypatch.setattr(
        tx_helpers,
        "get_tx_details",
        lambda txid, api_base=None: {"txid": txid, "fee": 350, "size": 225},
    )

    summary = tx_helpers.check_balance(src["address"], include_details=True)
    assert summary["total_satoshi"] == 100000
    assert summary["confirmed_satoshi"] == 60000
    assert summary["unconfirmed_satoshi"] == 40000
    assert summary["utxos"][0]["details"]["fee"] == 350

    assert task1_spend.main(["--check", "--wallet", str(state_path)]) == 0
    out = capsys.readouterr().out
    assert "a" * 64 in out
    assert "60000" in out

    monkeypatch.setattr(tx_helpers, "get_utxos", lambda addr, api_base=None: [])
    assert task1_spend.main(["--check", "--wallet", str(state_path)]) == 1
    captured = capsys.readouterr()
    assert "no utxo" in (captured.out + captured.err).lower()

    def raise_api(*args: Any, **kwargs: Any):
        raise tx_helpers.BitcoinAPIError("timeout")

    monkeypatch.setattr(tx_helpers, "get_utxos", raise_api)
    assert task1_spend.main(["--check", "--wallet", str(state_path)]) == 1


def test_build_and_sign_p2pkh_tx_change_sweep_dust_and_validation() -> None:
    tx_helpers.ensure_testnet_params()
    from bitcoin.core import CMutableTransaction
    from bitcoin.core.scripteval import VerifyScript
    from bitcoin.wallet import P2PKHBitcoinAddress

    src = _make_test_wallet(b"\x11")
    dst = _make_test_wallet(b"\x22")

    # 1. With change
    built = task1_spend.build_and_sign_p2pkh_tx(
        wif=src["wif"],
        source_address=src["address"],
        utxo_txid="a" * 64,
        utxo_vout=0,
        utxo_value_sat=100_000,
        destination_address=dst["address"],
        amount_sat=40_000,
        fee_sat=500,
        sweep=False,
    )
    assert built["send_sat"] == 40_000
    assert built["change_sat"] == 59_500
    assert built["effective_fee_sat"] == 500
    assert built["dust_absorbed_sat"] == 0
    tx = CMutableTransaction.deserialize(bytes.fromhex(built["raw_tx_hex"]))
    assert len(tx.vout) == 2
    VerifyScript(
        tx.vin[0].scriptSig,
        P2PKHBitcoinAddress(src["address"]).to_scriptPubKey(),
        tx,
        0,
        tx_helpers.VERIFY_FLAGS,
    )

    # 2. Sweep
    swept = task1_spend.build_and_sign_p2pkh_tx(
        wif=src["wif"],
        source_address=src["address"],
        utxo_txid="b" * 64,
        utxo_vout=1,
        utxo_value_sat=100_000,
        destination_address=dst["address"],
        amount_sat=None,
        fee_sat=500,
        sweep=True,
    )
    assert swept["send_sat"] == 99_500
    assert swept["change_sat"] == 0
    assert len(CMutableTransaction.deserialize(bytes.fromhex(swept["raw_tx_hex"])).vout) == 1

    # 3. Dust remainder absorbed into fee
    absorbed = task1_spend.build_and_sign_p2pkh_tx(
        wif=src["wif"],
        source_address=src["address"],
        utxo_txid="c" * 64,
        utxo_vout=0,
        utxo_value_sat=10_000,
        destination_address=dst["address"],
        amount_sat=9_200,
        fee_sat=500,
        sweep=False,
    )
    assert absorbed["change_sat"] == 0
    assert absorbed["dust_absorbed_sat"] == 300
    assert absorbed["effective_fee_sat"] == 800
    assert len(CMutableTransaction.deserialize(bytes.fromhex(absorbed["raw_tx_hex"])).vout) == 1

    # 4. Rejections
    with pytest.raises(ValueError, match="Invalid Bitcoin Testnet address"):
        task1_spend.build_and_sign_p2pkh_tx(
            src["wif"], src["address"], "a" * 64, 0, 50_000,
            "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", 10_000, 500, False,
        )
    with pytest.raises(ValueError, match="dust"):
        task1_spend.build_and_sign_p2pkh_tx(
            src["wif"], src["address"], "a" * 64, 0, 50_000,
            dst["address"], 546, 500, False,
        )
    with pytest.raises(ValueError, match="Insufficient"):
        task1_spend.build_and_sign_p2pkh_tx(
            src["wif"], src["address"], "a" * 64, 0, 10_000,
            dst["address"], 9_800, 500, False,
        )
    with pytest.raises(ValueError, match="does not match"):
        task1_spend.build_and_sign_p2pkh_tx(
            dst["wif"], src["address"], "a" * 64, 0, 50_000,
            dst["address"], 10_000, 500, False,
        )


def test_verify_script_rejects_tampered_output_and_wrong_signature() -> None:
    tx_helpers.ensure_testnet_params()
    from bitcoin.core import CMutableTransaction, CMutableTxIn, CMutableTxOut
    from bitcoin.core.script import SIGHASH_ALL, CScript, SignatureHash
    from bitcoin.core.scripteval import SCRIPT_VERIFY_P2SH, VerifyScript, VerifyScriptError
    from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress

    src = _make_test_wallet(b"\x11")
    dst = _make_test_wallet(b"\x22")

    built = task1_spend.build_and_sign_p2pkh_tx(
        wif=src["wif"],
        source_address=src["address"],
        utxo_txid="d" * 64,
        utxo_vout=0,
        utxo_value_sat=50_000,
        destination_address=dst["address"],
        amount_sat=20_000,
        fee_sat=500,
    )

    tx = CMutableTransaction.from_tx(CMutableTransaction.deserialize(bytes.fromhex(built["raw_tx_hex"])))
    spk = P2PKHBitcoinAddress(src["address"]).to_scriptPubKey()
    tx.vout[0] = CMutableTxOut(20_001, tx.vout[0].scriptPubKey)
    with pytest.raises(VerifyScriptError):
        VerifyScript(tx.vin[0].scriptSig, spk, tx, 0, (SCRIPT_VERIFY_P2SH,))

    tx2 = CMutableTransaction.from_tx(CMutableTransaction.deserialize(bytes.fromhex(built["raw_tx_hex"])))
    wrong_sk = CBitcoinSecret(dst["wif"])
    sighash = SignatureHash(spk, tx2, 0, SIGHASH_ALL)
    bad_sig = wrong_sk.sign(sighash) + bytes([SIGHASH_ALL])
    tx2.vin[0] = CMutableTxIn(tx2.vin[0].prevout, CScript([bad_sig, CBitcoinSecret(src["wif"]).pub]))
    with pytest.raises(VerifyScriptError):
        VerifyScript(tx2.vin[0].scriptSig, spk, tx2, 0, (SCRIPT_VERIFY_P2SH,))


def test_task1_spend_cli_interactive_dry_run_and_live_broadcast(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _make_test_wallet(b"\x11")
    dst = _make_test_wallet(b"\x22")

    state_path = tmp_path / "wallet_state.json"
    log_path = tmp_path / "execution_log.txt"
    tx_helpers.update_wallet_section("task1", src, state_path=state_path)

    # Early invalid destination rejects before querying UTXOs
    utxo_called = {"count": 0}

    def fail_if_called(*args: Any, **kwargs: Any):
        utxo_called["count"] += 1
        return []

    monkeypatch.setattr(task1_spend, "get_utxos", fail_if_called)
    assert (
        task1_spend.main(
            ["--wallet", str(state_path), "--dest", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "--sweep"]
        )
        == 1
    )
    assert utxo_called["count"] == 0

    monkeypatch.setattr(
        task1_spend,
        "get_utxos",
        lambda addr, api_base=None: [
            {"txid": "e" * 64, "vout": 0, "value": 80_000, "status": {"confirmed": True}}
        ],
    )

    broadcast_calls: list[str] = []

    def fake_broadcast(tx_obj: Any, api_base: str | None = None) -> str:
        broadcast_calls.append(tx_obj.serialize().hex())
        return "f" * 64

    monkeypatch.setattr(task1_spend, "broadcast_tx", fake_broadcast)

    # Dry-run
    assert (
        task1_spend.main(
            [
                "--wallet", str(state_path),
                "--log-file", str(log_path),
                "--dest", dst["address"],
                "--amount", "30000",
                "--fee", "400",
                "--dry-run",
            ]
        )
        == 0
    )
    assert broadcast_calls == []
    assert "DRY RUN" in log_path.read_text(encoding="utf-8")

    # Live broadcast (--sweep)
    assert (
        task1_spend.main(
            [
                "--wallet", str(state_path),
                "--log-file", str(log_path),
                "--dest", dst["address"],
                "--sweep",
                "--fee", "500",
            ]
        )
        == 0
    )
    assert len(broadcast_calls) == 1
    out = capsys.readouterr().out
    assert "f" * 64 in out
    assert "/tx/" + "f" * 64 in out

    full_log = log_path.read_text(encoding="utf-8")
    assert "LIVE BROADCAST" in full_log
    assert "f" * 64 in full_log
    assert broadcast_calls[0] in full_log

    updated_state = json.loads(state_path.read_text(encoding="utf-8"))
    assert updated_state["task1"]["last_spend_txid"] == "f" * 64

    # Interactive mode
    answers = iter([dst["address"], "25000"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(
        task1_spend,
        "broadcast_tx",
        lambda tx_obj, api_base=None: "9" * 64,
    )
    assert task1_spend.main(["--wallet", str(state_path), "--log-file", str(log_path)]) == 0
    assert "9" * 64 in log_path.read_text(encoding="utf-8")


def test_load_task2_wallet_validates_fields_and_redeem_script_match(tmp_path: Path) -> None:
    tx_helpers.ensure_testnet_params()
    from bitcoin.core.script import OP_2, OP_CHECKMULTISIG, CScript
    from bitcoin.wallet import CBitcoinSecret, P2SHBitcoinAddress

    state_path = tmp_path / "wallet_state.json"
    sk1 = CBitcoinSecret.from_secret_bytes(b"\x31" * 32)
    sk2 = CBitcoinSecret.from_secret_bytes(b"\x32" * 32)
    sk3 = CBitcoinSecret.from_secret_bytes(b"\x33" * 32)
    redeem = CScript([OP_2, sk1.pub, sk2.pub, OP_2, OP_CHECKMULTISIG])
    addr = str(P2SHBitcoinAddress.from_redeemScript(redeem))

    valid_task2 = {
        "network": "testnet",
        "wif1": str(sk1),
        "wif2": str(sk2),
        "pubkey1_hex": sk1.pub.hex(),
        "pubkey2_hex": sk2.pub.hex(),
        "redeem_script_hex": redeem.hex(),
        "address": addr,
        "scriptPubKey_hex": P2SHBitcoinAddress(addr).to_scriptPubKey().hex(),
    }
    tx_helpers.update_wallet_section("task2", valid_task2, state_path=state_path)
    loaded = tx_helpers.load_task2_wallet(state_path)
    assert loaded["address"] == addr
    assert loaded["redeem_script_hex"] == redeem.hex()

    # Mismatched address vs redeem_script must raise ValueError
    tampered_addr = dict(valid_task2, address="2N3oefVeg6stiTb5Kh3ozCSkaqmx91FDbsm")
    tx_helpers.update_wallet_section("task2", tampered_addr, state_path=state_path, force=True)
    with pytest.raises(ValueError, match="redeem_script"):
        tx_helpers.load_task2_wallet(state_path)

    # Mismatched wif2 vs redeem_script must raise ValueError
    tampered_key = dict(valid_task2, wif2=str(sk3))
    tx_helpers.update_wallet_section("task2", tampered_key, state_path=state_path, force=True)
    with pytest.raises(ValueError, match="redeem_script"):
        tx_helpers.load_task2_wallet(state_path)


def test_task2_multisig_gen_creates_valid_2of2_p2sh_and_dest_preserving_task1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from bitcoin.core.script import OP_2, OP_CHECKMULTISIG, CScript
    from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress, P2SHBitcoinAddress

    state_path = tmp_path / "wallet_state.json"
    task1_seed = _make_test_wallet(b"\x11")
    tx_helpers.update_wallet_section("task1", task1_seed, state_path=state_path)

    assert task2_multisig_gen.main(["--wallet", str(state_path)]) == 0
    out = capsys.readouterr().out
    state = json.loads(state_path.read_text(encoding="utf-8"))

    assert state["task1"]["address"] == task1_seed["address"]
    t2 = state["task2"]
    dest = state["task2_dest"]

    assert t2["network"] == "testnet"
    assert t2["address"].startswith("2")
    assert t2["wif1"] != t2["wif2"]
    assert t2["scriptPubKey_hex"].startswith("a914") and t2["scriptPubKey_hex"].endswith("87")
    assert len(bytes.fromhex(t2["redeem_script_hex"])) == 71

    sk1 = CBitcoinSecret(t2["wif1"])
    sk2 = CBitcoinSecret(t2["wif2"])
    expected_redeem = CScript([OP_2, sk1.pub, sk2.pub, OP_2, OP_CHECKMULTISIG])
    assert t2["redeem_script_hex"] == expected_redeem.hex()
    assert str(P2SHBitcoinAddress.from_redeemScript(expected_redeem)) == t2["address"]

    assert dest["address"][0] in ("m", "n")
    assert str(P2PKHBitcoinAddress.from_pubkey(CBitcoinSecret(dest["wif"]).pub)) == dest["address"]
    assert t2["address"] in out
    assert t2["redeem_script_hex"] in out

    # Refuses overwrite without --force
    assert task2_multisig_gen.main(["--wallet", str(state_path)]) == 1
    assert json.loads(state_path.read_text(encoding="utf-8"))["task2"]["address"] == t2["address"]

    # --force rotates task2 and task2_dest while keeping task1 intact
    assert task2_multisig_gen.main(["--wallet", str(state_path), "--force"]) == 0
    rotated = json.loads(state_path.read_text(encoding="utf-8"))
    assert rotated["task1"]["address"] == task1_seed["address"]
    assert rotated["task2"]["address"] != t2["address"]
    assert rotated["task2_dest"]["address"] != dest["address"]


def _make_test_task2_state(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    state_path = tmp_path / "wallet_state.json"
    task2_multisig_gen.create_multisig_wallet(state_path=state_path)
    return state_path, json.loads(state_path.read_text(encoding="utf-8"))


def test_p2sh_2of2_verify_script_tc01_pass_and_tc02_tc03_tc04_tamper_fail(tmp_path: Path) -> None:
    tx_helpers.ensure_testnet_params()
    from bitcoin.core import CMutableTransaction, CMutableTxIn, CMutableTxOut, ValidationError
    from bitcoin.core.script import OP_0, OP_1, SIGHASH_ALL, CScript, SignatureHash
    from bitcoin.core.scripteval import ArgumentsInvalidError, VerifyScript, VerifyScriptError
    from bitcoin.wallet import CBitcoinSecret, P2SHBitcoinAddress

    _, state = _make_test_task2_state(tmp_path)
    t2 = state["task2"]
    dest = state["task2_dest"]

    # TC-01: Valid P2SH 2-of-2 spend with change + sweep + dust absorption
    built = task2_multisig_spend.build_and_sign_p2sh_tx(
        wif1=t2["wif1"],
        wif2=t2["wif2"],
        redeem_script_hex=t2["redeem_script_hex"],
        source_address=t2["address"],
        utxo_txid="a" * 64,
        utxo_vout=0,
        utxo_value_sat=50_000,
        destination_address=dest["address"],
        amount_sat=20_000,
        fee_sat=1_800,
        sweep=False,
    )
    assert built["send_sat"] == 20_000
    assert built["change_sat"] == 28_200
    assert built["effective_fee_sat"] == 1_800
    assert 290 <= built["tx_size_bytes"] <= 390

    tx = CMutableTransaction.from_tx(CMutableTransaction.deserialize(bytes.fromhex(built["raw_tx_hex"])))
    redeem = CScript(bytes.fromhex(t2["redeem_script_hex"]))
    p2sh_spk = P2SHBitcoinAddress(t2["address"]).to_scriptPubKey()
    VerifyScript(tx.vin[0].scriptSig, p2sh_spk, tx, 0, tx_helpers.VERIFY_FLAGS)

    # Sweep + dust absorption checks
    swept = task2_multisig_spend.build_and_sign_p2sh_tx(
        wif1=t2["wif1"],
        wif2=t2["wif2"],
        redeem_script_hex=t2["redeem_script_hex"],
        source_address=t2["address"],
        utxo_txid="b" * 64,
        utxo_vout=1,
        utxo_value_sat=50_000,
        destination_address=dest["address"],
        amount_sat=None,
        fee_sat=1_800,
        sweep=True,
    )
    assert swept["send_sat"] == 48_200
    assert swept["change_sat"] == 0
    assert len(CMutableTransaction.deserialize(bytes.fromhex(swept["raw_tx_hex"])).vout) == 1

    absorbed = task2_multisig_spend.build_and_sign_p2sh_tx(
        wif1=t2["wif1"],
        wif2=t2["wif2"],
        redeem_script_hex=t2["redeem_script_hex"],
        source_address=t2["address"],
        utxo_txid="c" * 64,
        utxo_vout=0,
        utxo_value_sat=20_000,
        destination_address=dest["address"],
        amount_sat=17_900,
        fee_sat=1_800,
        sweep=False,
    )
    assert absorbed["change_sat"] == 0
    assert absorbed["dust_absorbed_sat"] == 300
    assert absorbed["effective_fee_sat"] == 2_100

    sk1 = CBitcoinSecret(t2["wif1"])
    sk2 = CBitcoinSecret(t2["wif2"])
    sighash = SignatureHash(redeem, tx, 0, SIGHASH_ALL)
    sig1 = sk1.sign(sighash) + bytes([SIGHASH_ALL])
    sig2 = sk2.sign(sighash) + bytes([SIGHASH_ALL])

    # TC-02: Missing OP_0 dummy element (off-by-one) or non-OP_0 dummy (NULLDUMMY)
    tx_no_op0 = CMutableTransaction.from_tx(tx)
    tx_no_op0.vin[0] = CMutableTxIn(tx.vin[0].prevout, CScript([sig1, sig2, redeem]))
    with pytest.raises(ArgumentsInvalidError, match="missing dummy value"):
        VerifyScript(tx_no_op0.vin[0].scriptSig, p2sh_spk, tx_no_op0, 0, tx_helpers.VERIFY_FLAGS)

    tx_bad_dummy = CMutableTransaction.from_tx(tx)
    tx_bad_dummy.vin[0] = CMutableTxIn(tx.vin[0].prevout, CScript([OP_1, sig1, sig2, redeem]))
    with pytest.raises(ArgumentsInvalidError, match="dummy value not OP_0"):
        VerifyScript(tx_bad_dummy.vin[0].scriptSig, p2sh_spk, tx_bad_dummy, 0, tx_helpers.VERIFY_FLAGS)

    # TC-03: Reversed signature order [OP_0, sig2, sig1, redeem]
    tx_swapped = CMutableTransaction.from_tx(tx)
    tx_swapped.vin[0] = CMutableTxIn(tx.vin[0].prevout, CScript([OP_0, sig2, sig1, redeem]))
    with pytest.raises(VerifyScriptError):
        VerifyScript(tx_swapped.vin[0].scriptSig, p2sh_spk, tx_swapped, 0, tx_helpers.VERIFY_FLAGS)

    # TC-04: Only 1 signature (1-of-2) [OP_0, sig1, redeem]
    tx_one_sig = CMutableTransaction.from_tx(tx)
    tx_one_sig.vin[0] = CMutableTxIn(tx.vin[0].prevout, CScript([OP_0, sig1, redeem]))
    with pytest.raises(ValidationError):
        VerifyScript(tx_one_sig.vin[0].scriptSig, p2sh_spk, tx_one_sig, 0, tx_helpers.VERIFY_FLAGS)

    # Wrong scriptCode (signed against scriptPubKey instead of redeem_script)
    tx_wrong_sighash = CMutableTransaction.from_tx(tx)
    bad_sighash = SignatureHash(p2sh_spk, tx_wrong_sighash, 0, SIGHASH_ALL)
    bad_s1 = sk1.sign(bad_sighash) + bytes([SIGHASH_ALL])
    bad_s2 = sk2.sign(bad_sighash) + bytes([SIGHASH_ALL])
    tx_wrong_sighash.vin[0] = CMutableTxIn(tx.vin[0].prevout, CScript([OP_0, bad_s1, bad_s2, redeem]))
    with pytest.raises(VerifyScriptError):
        VerifyScript(tx_wrong_sighash.vin[0].scriptSig, p2sh_spk, tx_wrong_sighash, 0, tx_helpers.VERIFY_FLAGS)

    # Post-sign output amount tampering
    tx_tampered = CMutableTransaction.from_tx(tx)
    tx_tampered.vout[0] = CMutableTxOut(20_001, tx_tampered.vout[0].scriptPubKey)
    with pytest.raises(VerifyScriptError):
        VerifyScript(tx_tampered.vin[0].scriptSig, p2sh_spk, tx_tampered, 0, tx_helpers.VERIFY_FLAGS)


def test_task2_multisig_spend_check_dry_run_and_live_broadcast(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state_path, state = _make_test_task2_state(tmp_path)
    log_path = tmp_path / "execution_log.txt"
    t2 = state["task2"]
    expected_default_dest = state["task2_dest"]["address"]
    alt_dest = _make_test_wallet(b"\x55")["address"]

    monkeypatch.setattr(
        tx_helpers,
        "get_utxos",
        lambda addr, api_base=None: [
            {"txid": "c" * 64, "vout": 0, "value": 50_000, "status": {"confirmed": True, "block_height": 100}}
        ],
    )
    assert task2_multisig_spend.main(["--check", "--wallet", str(state_path)]) == 0
    assert t2["address"] in capsys.readouterr().out

    # Early validation rejects invalid destination before querying UTXOs
    utxo_called = {"count": 0}
    monkeypatch.setattr(
        task2_multisig_spend,
        "get_utxos",
        lambda addr, api_base=None: utxo_called.__setitem__("count", utxo_called["count"] + 1) or [],
    )
    assert (
        task2_multisig_spend.main(
            ["--wallet", str(state_path), "--dest", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "--sweep"]
        )
        == 1
    )
    assert utxo_called["count"] == 0

    monkeypatch.setattr(
        task2_multisig_spend,
        "get_utxos",
        lambda addr, api_base=None: [
            {"txid": "c" * 64, "vout": 0, "value": 50_000, "status": {"confirmed": True}}
        ],
    )
    broadcasts: list[str] = []
    monkeypatch.setattr(
        task2_multisig_spend,
        "broadcast_tx",
        lambda tx_obj, api_base=None: broadcasts.append(tx_obj.serialize().hex()) or "e" * 64,
    )

    # Defaults destination to task2_dest when --dest omitted, --dry-run does not broadcast
    assert (
        task2_multisig_spend.main(
            ["--wallet", str(state_path), "--log-file", str(log_path), "--sweep", "--dry-run"]
        )
        == 0
    )
    assert broadcasts == []
    assert expected_default_dest in log_path.read_text(encoding="utf-8")

    # Explicit --dest override + live broadcast updates wallet_state.json and execution_log.txt
    assert (
        task2_multisig_spend.main(
            [
                "--wallet", str(state_path),
                "--log-file", str(log_path),
                "--dest", alt_dest,
                "--amount", "20000",
                "--fee", "1800",
            ]
        )
        == 0
    )
    assert len(broadcasts) == 1
    log_text = log_path.read_text(encoding="utf-8")
    assert "Task 2 (P2SH 2-of-2 Multisig)" in log_text
    assert t2["redeem_script_hex"] in log_text
    assert "e" * 64 in log_text
    updated = json.loads(state_path.read_text(encoding="utf-8"))
    assert updated["task2"]["last_spend_txid"] == "e" * 64
    assert updated["task2"]["last_spend_dest"] == alt_dest


def test_corrupted_and_mainnet_wifs_raise_value_error_and_fail_cli_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state_path, state = _make_test_task2_state(tmp_path)
    t1 = _make_test_wallet(b"\x11")
    t2 = state["task2"]
    dest = state["task2_dest"]
    mainnet_wif = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"

    for bad_wif in ("corrupted-wif", mainnet_wif, "   "):
        tampered = dict(t2, wif1=bad_wif)
        tx_helpers.update_wallet_section("task2", tampered, state_path=state_path, force=True)

        with pytest.raises(ValueError, match="Invalid Bitcoin Testnet WIF|missing required field"):
            tx_helpers.load_task2_wallet(state_path)

        assert task2_multisig_spend.main(["--check", "--wallet", str(state_path)]) == 1
        assert task2_multisig_spend.main(["--wallet", str(state_path), "--sweep", "--dry-run"]) == 1
        assert "[ERROR]" in capsys.readouterr().err

        with pytest.raises(ValueError, match="Invalid Bitcoin Testnet WIF"):
            task2_multisig_spend.build_and_sign_p2sh_tx(
                bad_wif, t2["wif2"], t2["redeem_script_hex"], t2["address"],
                "a" * 64, 0, 50_000, dest["address"], 20_000, 1_800, False,
            )

        with pytest.raises(ValueError, match="Invalid Bitcoin Testnet WIF"):
            task1_spend.build_and_sign_p2pkh_tx(
                bad_wif, t1["address"], "a" * 64, 0, 50_000, dest["address"], 20_000, 500, False
            )

    # Whitespace-padded valid WIFs should still strip cleanly and sign without crashing
    built = task2_multisig_spend.build_and_sign_p2sh_tx(
        f"  {t2['wif1']}  ", f" {t2['wif2']} ", t2["redeem_script_hex"], t2["address"],
        "a" * 64, 0, 50_000, dest["address"], 20_000, 1_800, False,
    )
    assert built["send_sat"] == 20_000
