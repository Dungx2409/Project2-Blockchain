"""Bitcoin Script & Testnet API helpers implementing kehoach.md interfaces."""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import sys
from typing import Any, Callable, Sequence

import requests
import urllib3.util.connection as urllib3_conn

from config import (
    DEFAULT_TESTNET_APIS,
    DEFAULT_TIMEOUT_SEC,
    DUST_LIMIT_SAT,
    NETWORK,
    WALLET_STATE_PATH,
    get_env_api_base,
)


# python-bitcoinlib 0.12.2 nạp OpenSSL bằng:
#     ctypes.cdll.LoadLibrary(find_library('ssl.35') or find_library('ssl')
#                             or find_library('libeay32'))
# Trên Windows cả ba lời gọi trả về None, nên câu lệnh import đổ với
# "TypeError: argument of type 'NoneType' is not iterable". Nạp sẵn DLL là chưa
# đủ: phải để find_library() trả về đúng đường dẫn. Từ OpenSSL 1.1, các hàm
# BN_*/EC_*/ECDSA_* mà thư viện cần nằm trong libcrypto chứ không phải libssl.
_OPENSSL_LOOKUP_NAMES = ("ssl.35", "ssl", "libeay32")

# CPython bản Windows kèm sẵn libcrypto-3.dll (không có hậu tố -x64) trong DLLs/.
_OPENSSL_DLL_NAMES = (
    "libcrypto-3-x64.dll",
    "libcrypto-3.dll",
    "libcrypto-1_1-x64.dll",
    "libcrypto-1_1.dll",
    "libeay32.dll",
)


def _patch_find_library(target: str) -> None:
    """Trỏ ctypes.util.find_library vào đúng DLL cho python-bitcoinlib."""
    original = ctypes.util.find_library

    def patched(name: str, _orig=original, _target=target):
        return _target if name in _OPENSSL_LOOKUP_NAMES else _orig(name)

    ctypes.util.find_library = patched


def configure_windows_openssl() -> str | None:
    """Ensure Python's bundled OpenSSL DLLs are discoverable on Windows (Python 3.10+)."""
    if sys.platform != "win32":
        return None

    # Hệ thống tự tìm được thì không cần can thiệp.
    if any(ctypes.util.find_library(name) for name in _OPENSSL_LOOKUP_NAMES):
        return None

    search_dirs = [
        Path(sys.base_prefix) / "DLLs",
        Path(sys.prefix) / "DLLs",
        Path(sys.prefix) / "Library" / "bin",      # Anaconda / Miniconda
        Path(sys.base_prefix) / "Library" / "bin",
    ]
    override = os.getenv("BITCOIN_LIBCRYPTO", "").strip()
    if override:
        search_dirs.insert(0, Path(override).parent)

    for dll_dir in search_dirs:
        if not dll_dir.is_dir():
            continue
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(str(dll_dir))
        for candidate in _OPENSSL_DLL_NAMES:
            dll_path = dll_dir / candidate
            if not dll_path.is_file():
                continue
            try:
                ctypes.CDLL(str(dll_path))
            except OSError:
                continue
            _patch_find_library(str(dll_path))
            return str(dll_path)

    found = ctypes.util.find_library("libeay32") or ctypes.util.find_library("crypto")
    if found:
        ctypes.CDLL(found)
        _patch_find_library(found)
        return found
    return None


configure_windows_openssl()

import bitcoin  # noqa: E402
from bitcoin.base58 import Base58Error  # noqa: E402
from bitcoin.core import (  # noqa: E402
    CMutableTransaction,
    CMutableTxIn,
    CMutableTxOut,
    COutPoint,
    CTransaction,
    lx,
)
from bitcoin.core.script import (  # noqa: E402
    OP_0,
    OP_2,
    OP_CHECKMULTISIG,
    CScript,
    SIGHASH_ALL,
    SignatureHash,
)
from bitcoin.core.scripteval import (  # noqa: E402
    SCRIPT_VERIFY_CLEANSTACK,
    SCRIPT_VERIFY_NULLDUMMY,
    SCRIPT_VERIFY_P2SH,
    VerifyScript,
)
from bitcoin.wallet import (  # noqa: E402
    CBitcoinAddress,
    CBitcoinAddressError,
    CBitcoinSecret,
    CBitcoinSecretError,
    P2PKHBitcoinAddress,
    P2SHBitcoinAddress,
)

bitcoin.SelectParams(NETWORK)

VERIFY_FLAGS = (
    SCRIPT_VERIFY_P2SH,
    SCRIPT_VERIFY_NULLDUMMY,
    SCRIPT_VERIFY_CLEANSTACK,
)
# Flag names written to the execution log, in the same order as VERIFY_FLAGS.
VERIFY_FLAG_NAMES = ("P2SH", "NULLDUMMY", "CLEANSTACK")
VERIFY_STATUS = "PASSED (local VerifyScript: " + ", ".join(VERIFY_FLAG_NAMES) + ")"


def sort_addrinfo_ipv4_first(records: list[tuple[Any, ...]]) -> list[tuple[Any, ...]]:
    """Order DNS address records so IPv4 (AF_INET) is attempted before IPv6."""
    return sorted(records, key=lambda rec: 0 if rec[0] == socket.AF_INET else 1)


def _create_connection_ipv4_first(
    address: tuple[str, int],
    timeout: Any = socket._GLOBAL_DEFAULT_TIMEOUT,
    source_address: tuple[str, int] | None = None,
    socket_options: Any = None,
) -> socket.socket:
    """Connect preferring IPv4 first to avoid multi-record IPv6 stalls, keeping IPv6 fallback."""
    host, port = address
    if host.startswith("["):
        host = host.strip("[]")
    err: OSError | None = None
    family = urllib3_conn.allowed_gai_family()
    records = sort_addrinfo_ipv4_first(
        socket.getaddrinfo(host, port, family, socket.SOCK_STREAM)
    )
    set_opts = getattr(urllib3_conn, "_set_socket_options", None)

    for af, socktype, proto, _canonname, sa in records:
        sock: socket.socket | None = None
        try:
            sock = socket.socket(af, socktype, proto)
            if set_opts is not None:
                set_opts(sock, socket_options)
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sa)
            return sock
        except OSError as exc:
            err = exc
            if sock is not None:
                sock.close()

    if err is not None:
        raise err
    raise OSError("getaddrinfo returns an empty list")


urllib3_conn.create_connection = _create_connection_ipv4_first


class BitcoinAPIError(RuntimeError):
    """Raised when a Bitcoin Testnet explorer API call fails."""


def ensure_testnet_params() -> None:
    """Ensure python-bitcoinlib is configured for Bitcoin Testnet."""
    bitcoin.SelectParams(NETWORK)


def get_api_candidates(api_base: str | None = None) -> list[str]:
    """Return ordered API base URLs, avoiding cross-network fallback when overridden."""
    explicit = api_base.strip() if api_base else ""
    if explicit:
        return [explicit.rstrip("/")]

    env_base = get_env_api_base()
    if env_base:
        return [env_base.rstrip("/")]

    return list(DEFAULT_TESTNET_APIS)


def get_explorer_base_url(api_base: str) -> str:
    """Convert an explorer REST API base URL into its web UI base URL."""
    cleaned = api_base.strip().rstrip("/")
    if cleaned.endswith("/api"):
        return cleaned[:-4]
    return cleaned


def validate_testnet_address(address: str) -> CBitcoinAddress:
    """Validate and parse a Bitcoin Testnet address using python-bitcoinlib."""
    ensure_testnet_params()
    candidate = address.strip() if isinstance(address, str) else ""
    if not candidate:
        raise ValueError("Invalid Bitcoin Testnet address: empty string")
    try:
        return CBitcoinAddress(candidate)
    except (CBitcoinAddressError, Base58Error, ValueError) as exc:
        raise ValueError(f"Invalid Bitcoin Testnet address '{candidate}': {exc}") from exc


def _validate_txid(txid: str) -> str:
    """Validate and normalize a 64-char Big-Endian hex TXID."""
    clean_txid = txid.strip() if isinstance(txid, str) else ""
    if len(clean_txid) != 64:
        raise ValueError(f"Invalid TXID length: expected 64 hex chars, got {len(clean_txid)}")
    try:
        bytes.fromhex(clean_txid)
    except ValueError as exc:
        raise ValueError(f"Invalid non-hex TXID '{clean_txid}'") from exc
    return clean_txid


def coerce_secret(privkey: CBitcoinSecret | str) -> CBitcoinSecret:
    """Convert a WIF string or CBitcoinSecret into CBitcoinSecret under Testnet params."""
    ensure_testnet_params()
    if isinstance(privkey, CBitcoinSecret):
        return privkey
    if isinstance(privkey, str):
        cleaned = privkey.strip()
        if not cleaned:
            raise ValueError("Invalid Bitcoin Testnet WIF private key: empty string")
        try:
            return CBitcoinSecret(cleaned)
        except (Base58Error, CBitcoinSecretError, ValueError) as exc:
            raise ValueError(f"Invalid Bitcoin Testnet WIF private key: {exc}") from exc
    raise TypeError(f"Expected CBitcoinSecret or WIF str, got {type(privkey).__name__}")


def coerce_redeem_script(redeem_script: CScript | bytes | str) -> CScript:
    """Convert a CScript, raw bytes, or hex string into a CScript."""
    if isinstance(redeem_script, CScript):
        return redeem_script
    if isinstance(redeem_script, bytes):
        return CScript(redeem_script)
    if isinstance(redeem_script, str):
        try:
            return CScript(bytes.fromhex(redeem_script.strip()))
        except ValueError as exc:
            raise ValueError(f"Invalid hex in redeem_script: {exc}") from exc
    raise TypeError(f"Unsupported redeem_script type: {type(redeem_script).__name__}")


def create_txin(txid: str, output_index: int) -> CMutableTxIn:
    """Build a CMutableTxIn from a Big-Endian hex TXID (converted via lx) and vout index."""
    ensure_testnet_params()
    clean_txid = _validate_txid(txid)
    if not isinstance(output_index, int) or isinstance(output_index, bool) or output_index < 0:
        raise ValueError(f"Invalid output_index: expected non-negative int, got {output_index!r}")
    return CMutableTxIn(COutPoint(lx(clean_txid), output_index))


def create_txout(amount_sat: int, dest_addr: str) -> CMutableTxOut:
    """Build a CMutableTxOut for a Testnet destination address and satoshi amount."""
    ensure_testnet_params()
    if not isinstance(amount_sat, int) or isinstance(amount_sat, bool) or amount_sat <= 0:
        raise ValueError(f"Output amount must be a positive integer in satoshis, got {amount_sat!r}")
    addr = validate_testnet_address(dest_addr)
    return CMutableTxOut(amount_sat, addr.to_scriptPubKey())


def create_signed_transaction(
    txins: Sequence[CMutableTxIn],
    txouts: Sequence[CMutableTxOut],
    privkeys: Sequence[CBitcoinSecret | str],
    redeem_script: CScript | bytes | str | None = None,
    verify_flags: tuple[int, ...] = VERIFY_FLAGS,
) -> CMutableTransaction:
    """Construct, sign (P2PKH or P2SH 2-of-2), locally VerifyScript, and return the transaction."""
    ensure_testnet_params()
    if not txins:
        raise ValueError("txins must contain at least one input")
    if not txouts:
        raise ValueError("txouts must contain at least one output")
    if not privkeys:
        raise ValueError("privkeys must contain at least one private key")

    secrets = [coerce_secret(k) for k in privkeys]
    tx = CMutableTransaction(list(txins), list(txouts))

    if redeem_script is None:
        if len(secrets) not in (1, len(tx.vin)):
            raise ValueError(
                f"P2PKH signing expects 1 key or {len(tx.vin)} keys (one per input), got {len(secrets)}"
            )
        for idx, txin in enumerate(tx.vin):
            sk = secrets[0] if len(secrets) == 1 else secrets[idx]
            script_pubkey = P2PKHBitcoinAddress.from_pubkey(sk.pub).to_scriptPubKey()
            sighash = SignatureHash(script_pubkey, tx, idx, SIGHASH_ALL)
            sig = sk.sign(sighash) + bytes([SIGHASH_ALL])
            txin.scriptSig = CScript([sig, sk.pub])
            VerifyScript(txin.scriptSig, script_pubkey, tx, idx, verify_flags)
        return tx

    redeem = coerce_redeem_script(redeem_script)
    p2sh_script_pubkey = P2SHBitcoinAddress.from_redeemScript(redeem).to_scriptPubKey()
    for idx, txin in enumerate(tx.vin):
        sighash = SignatureHash(redeem, tx, idx, SIGHASH_ALL)
        sigs = [sk.sign(sighash) + bytes([SIGHASH_ALL]) for sk in secrets]
        # OP_0 dummy element satisfies OP_CHECKMULTISIG off-by-one pop (BIP147 NULLDUMMY).
        txin.scriptSig = CScript([OP_0, *sigs, redeem])
        VerifyScript(txin.scriptSig, p2sh_script_pubkey, tx, idx, verify_flags)
    return tx


def compute_spend_amounts(
    utxo_value_sat: int,
    amount_sat: int | None,
    fee_sat: int,
    sweep: bool,
) -> tuple[int, int, int, int]:
    """Compute (send_sat, change_sat, effective_fee_sat, dust_absorbed_sat)."""
    if fee_sat <= 0:
        raise ValueError(f"Fee must be positive, got {fee_sat} satoshis.")
    if utxo_value_sat <= fee_sat:
        raise ValueError(
            f"Insufficient UTXO value ({utxo_value_sat} sat) to cover fee ({fee_sat} sat)."
        )

    if sweep:
        send_sat = utxo_value_sat - fee_sat
        if send_sat <= DUST_LIMIT_SAT:
            raise ValueError(
                f"Swept output ({send_sat} sat) is at or below dust threshold ({DUST_LIMIT_SAT} sat)."
            )
        return send_sat, 0, fee_sat, 0

    if amount_sat is None:
        raise ValueError("Specify amount_sat or enable sweep=True.")
    if amount_sat <= DUST_LIMIT_SAT:
        raise ValueError(
            f"Amount ({amount_sat} sat) must exceed dust threshold ({DUST_LIMIT_SAT} sat)."
        )
    if utxo_value_sat < amount_sat + fee_sat:
        raise ValueError(
            f"Insufficient UTXO value: have {utxo_value_sat} sat, "
            f"need {amount_sat + fee_sat} sat (amount {amount_sat} + fee {fee_sat})."
        )

    remainder = utxo_value_sat - amount_sat - fee_sat
    if remainder > DUST_LIMIT_SAT:
        return amount_sat, remainder, fee_sat, 0

    # Fold sub-dust remainder into miner fee so the node never rejects a dust change output.
    return amount_sat, 0, fee_sat + remainder, remainder


def _request_with_fallback(
    method: str,
    path: str,
    api_base: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    is_preferred: Callable[[requests.Response], bool] | None = None,
    **request_kwargs: Any,
) -> tuple[requests.Response, str]:
    """Execute an HTTP request across candidate API endpoints with unified error handling."""
    candidates = get_api_candidates(api_base)
    errors: list[str] = []
    fallback_ok: tuple[requests.Response, str] | None = None

    for idx, base in enumerate(candidates):
        url = f"{base}{path}"
        has_more = idx < len(candidates) - 1
        try:
            if method == "GET":
                response = requests.get(url, timeout=timeout, **request_kwargs)
            elif method == "POST":
                response = requests.post(url, timeout=timeout, **request_kwargs)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")
        except requests.RequestException as exc:
            errors.append(f"{base}: {exc}")
            continue

        if response.status_code == 200:
            if is_preferred is None or is_preferred(response) or not has_more:
                return response, base
            if fallback_ok is None:
                fallback_ok = (response, base)
            continue

        snippet = response.text.strip() or f"HTTP {response.status_code}"
        if 400 <= response.status_code < 500:
            if method == "GET" and response.status_code == 404 and has_more:
                errors.append(f"{base}: HTTP 404 ({snippet})")
                continue
            raise BitcoinAPIError(f"API rejected request at {url} ({response.status_code}): {snippet}")
        errors.append(f"{base}: HTTP {response.status_code} ({snippet})")

    if fallback_ok is not None:
        return fallback_ok
    raise BitcoinAPIError("; ".join(errors))


def _has_non_empty_json_list(response: requests.Response) -> bool:
    """Check whether a 200 UTXO response contains at least one entry."""
    try:
        payload = response.json()
    except ValueError:
        return False
    return isinstance(payload, list) and len(payload) > 0


def get_utxos(
    address: str,
    api_base: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> list[dict[str, Any]]:
    """Fetch unspent transaction outputs (UTXOs) for a Testnet address."""
    addr = str(validate_testnet_address(address))
    try:
        response, _ = _request_with_fallback(
            "GET",
            f"/address/{addr}/utxo",
            api_base=api_base,
            timeout=timeout,
            is_preferred=_has_non_empty_json_list,
        )
    except BitcoinAPIError as exc:
        raise BitcoinAPIError(f"Failed to fetch UTXOs for {addr}: {exc}") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise BitcoinAPIError(f"Invalid JSON returned from UTXO endpoint: {exc}") from exc

    if not isinstance(data, list):
        raise BitcoinAPIError(f"Expected list of UTXOs, got {type(data).__name__}")
    return data


def get_tx_details(
    txid: str,
    api_base: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> dict[str, Any]:
    """Fetch transaction metadata from the Testnet explorer API."""
    clean_txid = _validate_txid(txid)
    try:
        response, _ = _request_with_fallback(
            "GET",
            f"/tx/{clean_txid}",
            api_base=api_base,
            timeout=timeout,
        )
    except BitcoinAPIError as exc:
        raise BitcoinAPIError(f"Failed to fetch transaction {clean_txid}: {exc}") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise BitcoinAPIError(f"Invalid JSON returned from TX endpoint: {exc}") from exc

    if not isinstance(data, dict):
        raise BitcoinAPIError(f"Expected dict for TX details, got {type(data).__name__}")
    return data


def check_balance(
    address: str,
    api_base: str | None = None,
    include_details: bool = False,
) -> dict[str, Any]:
    """Fetch UTXOs and summarize confirmed/unconfirmed balances in satoshis."""
    ensure_testnet_params()
    validated_addr = str(validate_testnet_address(address))
    raw_utxos = get_utxos(validated_addr, api_base=api_base)

    normalized_utxos: list[dict[str, Any]] = []
    confirmed_sat = 0
    unconfirmed_sat = 0

    for item in raw_utxos:
        status = item.get("status") or {}
        is_confirmed = bool(status.get("confirmed", False))
        value = int(item.get("value", 0))
        if is_confirmed:
            confirmed_sat += value
        else:
            unconfirmed_sat += value

        entry: dict[str, Any] = {
            "txid": item["txid"],
            "vout": int(item["vout"]),
            "value": value,
            "confirmed": is_confirmed,
            "block_height": status.get("block_height"),
        }
        if include_details:
            entry["details"] = get_tx_details(item["txid"], api_base=api_base)
        normalized_utxos.append(entry)

    return {
        "address": validated_addr,
        "utxos": normalized_utxos,
        "confirmed_satoshi": confirmed_sat,
        "unconfirmed_satoshi": unconfirmed_sat,
        "total_satoshi": confirmed_sat + unconfirmed_sat,
    }


def broadcast_tx(
    tx: CTransaction | CMutableTransaction | str,
    api_base: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> str:
    """Broadcast a signed transaction (or raw hex) via POST /tx and return its TXID."""
    if isinstance(tx, (CTransaction, CMutableTransaction)):
        clean_hex = tx.serialize().hex()
    elif isinstance(tx, str):
        clean_hex = tx.strip()
    else:
        raise TypeError(f"Expected transaction object or hex str, got {type(tx).__name__}")

    if not clean_hex:
        raise ValueError("Transaction hex must not be empty")
    try:
        bytes.fromhex(clean_hex)
    except ValueError as exc:
        raise ValueError("Transaction hex must be valid hexadecimal") from exc

    try:
        response, _ = _request_with_fallback(
            "POST",
            "/tx",
            api_base=api_base,
            timeout=timeout,
            data=clean_hex,
            headers={"Content-Type": "text/plain"},
        )
    except BitcoinAPIError as exc:
        raise BitcoinAPIError(f"Broadcast failed: {exc}") from exc

    txid = response.text.strip()
    if len(txid) != 64:
        raise BitcoinAPIError(f"Unexpected broadcast response (expected 64-char TXID): '{txid}'")
    try:
        bytes.fromhex(txid)
    except ValueError as exc:
        raise BitcoinAPIError(f"Unexpected non-hex TXID returned by API: '{txid}'") from exc
    return txid


def select_utxo(
    utxos: list[dict[str, Any]],
    min_amount_sat: int | None = None,
    preferred_txid: str | None = None,
    preferred_vout: int | None = None,
) -> dict[str, Any]:
    """Select an appropriate UTXO, preferring confirmed outputs or an explicit outpoint."""
    if not utxos:
        raise ValueError("No UTXO found for wallet address. Fund it from a Testnet faucet first.")

    if preferred_vout is not None and not preferred_txid:
        raise ValueError("--vout requires --txid")

    if preferred_txid:
        target = preferred_txid.strip().lower()
        matches = [
            u for u in utxos
            if str(u.get("txid", "")).lower() == target
            and (preferred_vout is None or int(u.get("vout", -1)) == preferred_vout)
        ]
        if not matches:
            raise ValueError(
                f"Specified UTXO ({preferred_txid}"
                + (f":{preferred_vout}" if preferred_vout is not None else "")
                + ") was not found among unspent outputs."
            )
        chosen = max(matches, key=lambda u: int(u["value"]))
        if min_amount_sat is not None and int(chosen["value"]) < min_amount_sat:
            raise ValueError(
                f"Insufficient UTXO value: selected UTXO has {chosen['value']} satoshis, "
                f"need at least {min_amount_sat} satoshis."
            )
        return chosen

    def _sort_key(utxo: dict[str, Any]) -> tuple[int, int]:
        confirmed = 1 if utxo.get("status", {}).get("confirmed", False) else 0
        return (confirmed, int(utxo["value"]))

    if min_amount_sat is None:
        return max(utxos, key=_sort_key)

    eligible = [u for u in utxos if int(u["value"]) >= min_amount_sat]
    if not eligible:
        highest = max(int(u["value"]) for u in utxos)
        raise ValueError(
            f"Insufficient UTXO balance: largest UTXO has {highest} satoshis, "
            f"need at least {min_amount_sat} satoshis."
        )
    return max(eligible, key=_sort_key)


def load_wallet_state(state_path: Path = WALLET_STATE_PATH) -> dict[str, Any]:
    """Load the shared wallet_state.json file from disk."""
    if not state_path.exists():
        raise FileNotFoundError(
            f"Wallet state file not found at {state_path}. Run task1_keygen.py first."
        )
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Corrupted wallet state JSON at {state_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Wallet state JSON at {state_path} must be a JSON object.")
    return data


def save_wallet_state(state_data: dict[str, Any], state_path: Path = WALLET_STATE_PATH) -> None:
    """Persist shared wallet_state.json with restrictive file permissions."""
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state_data, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(state_path, 0o600)
    except OSError:
        pass


def _load_required_section(
    state_path: Path,
    section_key: str,
    required_fields: tuple[str, ...],
    setup_hint: str,
) -> dict[str, Any]:
    """Load a named section from wallet_state.json and verify required string fields."""
    state = load_wallet_state(state_path)
    section = state.get(section_key)
    if not isinstance(section, dict):
        raise ValueError(
            f"Wallet state at {state_path} is missing '{section_key}' section. {setup_hint}"
        )
    for required in required_fields:
        if not isinstance(section.get(required), str) or not section[required].strip():
            raise ValueError(
                f"Wallet state '{section_key}' at {state_path} is missing required field '{required}'."
            )
    return section


def load_task1_wallet(state_path: Path = WALLET_STATE_PATH) -> dict[str, Any]:
    """Load and validate the Task 1 P2PKH section from wallet_state.json."""
    return _load_required_section(
        state_path,
        section_key="task1",
        required_fields=("wif", "address"),
        setup_hint="Run task1_keygen.py first.",
    )


def load_task2_wallet(state_path: Path = WALLET_STATE_PATH) -> dict[str, Any]:
    """Load and validate the Task 2 P2SH 2-of-2 multisig section from wallet_state.json."""
    ensure_testnet_params()
    section = _load_required_section(
        state_path,
        section_key="task2",
        required_fields=("wif1", "wif2", "redeem_script_hex", "address"),
        setup_hint="Run task2_multisig_gen.py first.",
    )

    addr_obj = validate_testnet_address(section["address"])
    if not isinstance(addr_obj, P2SHBitcoinAddress):
        raise ValueError(f"Task 2 address must be Testnet P2SH, got: {section['address']}")

    redeem_script = coerce_redeem_script(section["redeem_script_hex"])

    derived_p2sh = P2SHBitcoinAddress.from_redeemScript(redeem_script)
    if str(derived_p2sh) != str(addr_obj):
        raise ValueError(
            f"Task 2 redeem_script address ({derived_p2sh}) does not match stored address ({addr_obj})."
        )

    sk1 = coerce_secret(section["wif1"])
    sk2 = coerce_secret(section["wif2"])
    expected_redeem = CScript([OP_2, sk1.pub, sk2.pub, OP_2, OP_CHECKMULTISIG])
    if bytes(redeem_script) != bytes(expected_redeem):
        raise ValueError(
            "Task 2 wif1/wif2 public keys do not match stored redeem_script."
        )
    return section


def update_wallet_section(
    section_key: str,
    section_data: dict[str, Any],
    state_path: Path = WALLET_STATE_PATH,
    force: bool = False,
) -> dict[str, Any]:
    """Update a named section (e.g., 'task1', 'task2') inside wallet_state.json."""
    if state_path.exists():
        state = load_wallet_state(state_path)
    else:
        state = {"network": NETWORK}

    if section_key in state and not force:
        raise FileExistsError(
            f"Section '{section_key}' already exists in {state_path}. Pass --force to overwrite."
        )

    state.setdefault("network", NETWORK)
    state[section_key] = section_data
    save_wallet_state(state, state_path)
    return state


def record_spend_in_wallet_state(
    state_path: Path,
    section_key: str,
    txid: str,
    destination: str,
    send_sat: int,
) -> None:
    """Persist the latest broadcast TXID and destination into wallet_state.json."""
    try:
        state = load_wallet_state(state_path)
        if isinstance(state.get(section_key), dict):
            state[section_key]["last_spend_txid"] = txid
            state[section_key]["last_spend_dest"] = destination
            state[section_key]["last_spend_amount_sat"] = send_sat
            save_wallet_state(state, state_path)
    except (FileNotFoundError, ValueError):
        pass


def append_execution_log_entry(
    log_path: Path,
    task_label: str,
    record: dict[str, Any],
) -> None:
    """Append a structured execution record to execution_log.txt for Task 3 reporting."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "=" * 72,
        f"Timestamp          : {timestamp}",
        f"Task               : {task_label}",
        f"Mode               : {record['mode']}",
        f"Source Address     : {record['source_address']}",
        f"Input UTXO         : {record['utxo_txid']}:{record['utxo_vout']} ({record['utxo_value_sat']} sat)",
        f"Destination Address: {record['destination_address']}",
        f"Amount Sent        : {record['send_sat']} sat",
        f"Change Returned    : {record['change_sat']} sat",
        f"Effective Fee      : {record['effective_fee_sat']} sat (dust absorbed: {record['dust_absorbed_sat']} sat)",
        f"Tx Size            : {record['tx_size_bytes']} bytes",
    ]
    if record.get("redeem_script_hex"):
        lines.extend(
            [
                f"redeemScript (hex) : {record['redeem_script_hex']}",
                f"redeemScript (asm) : {record['redeem_script_asm']}",
            ]
        )
    lines.extend(
        [
            f"scriptPubKey (hex) : {record['scriptPubKey_hex']}",
            f"scriptPubKey (asm) : {record['scriptPubKey_asm']}",
            f"Sighash (hex)      : {record['sighash_hex']}",
            f"scriptSig (hex)    : {record['scriptSig_hex']}",
            f"scriptSig (asm)    : {record['scriptSig_asm']}",
            f"VerifyScript       : {record['verify_status']}",
            f"Broadcast TXID     : {record.get('broadcast_txid') or 'N/A (dry-run)'}",
            f"Explorer URL       : {record.get('explorer_url') or 'N/A (dry-run)'}",
            f"Raw Tx Hex         : {record['raw_tx_hex']}",
            "",
        ]
    )
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def add_common_spend_cli_args(
    parser: argparse.ArgumentParser,
    default_fee_sat: int,
    wallet_default: Path,
    log_default: Path,
) -> None:
    """Register shared CLI arguments for --check and spend scripts."""
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check UTXOs and confirmed/unconfirmed balance instead of spending.",
    )
    parser.add_argument(
        "--address",
        help="Optional Testnet address override for --check.",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="With --check, also query GET /tx/{txid} for each UTXO.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="With --check, output machine-readable JSON.",
    )
    parser.add_argument(
        "--dest",
        "--destination",
        dest="destination",
        help="Destination Bitcoin Testnet address.",
    )
    amount_group = parser.add_mutually_exclusive_group()
    amount_group.add_argument(
        "--amount",
        type=int,
        help="Amount to send in satoshis.",
    )
    amount_group.add_argument(
        "--sweep",
        action="store_true",
        help="Send entire UTXO minus fee (no change output).",
    )
    parser.add_argument(
        "--fee",
        type=int,
        default=default_fee_sat,
        help=f"Transaction fee in satoshis (default: {default_fee_sat}).",
    )
    parser.add_argument(
        "--txid",
        help="Optional specific UTXO TXID to spend.",
    )
    parser.add_argument(
        "--vout",
        type=int,
        help="Optional specific UTXO output index (requires --txid).",
    )
    parser.add_argument(
        "--wallet",
        type=Path,
        default=wallet_default,
        help=f"Path to shared wallet_state.json (default: {wallet_default.name})",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=log_default,
        help=f"Path to execution log file (default: {log_default.name})",
    )
    parser.add_argument(
        "--api-base",
        help="Override explorer API base URL (e.g. https://mempool.space/testnet4/api).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build, sign, VerifyScript, and log without broadcasting to Testnet.",
    )


def print_balance_report(
    summary: dict[str, Any],
    task_label: str,
    api_base: str | None = None,
    as_json: bool = False,
) -> int:
    """Print formatted UTXO summary and return 1 if empty, else 0."""
    active_api = get_api_candidates(api_base)[0]
    explorer_base = get_explorer_base_url(active_api)

    if not summary["utxos"]:
        print(
            f"[ERROR] No UTXO found for address {summary['address']}.\n"
            f"Check explorer: {explorer_base}/address/{summary['address']}\n"
            "Please fund this address and wait for the transaction to appear.",
            file=sys.stderr,
        )
        return 1

    if as_json:
        print(json.dumps(summary, indent=2))
        return 0

    print(f"=== Bitcoin Testnet UTXO Summary ({task_label}) ===")
    print(f"Address     : {summary['address']}")
    print(f"Explorer    : {explorer_base}/address/{summary['address']}")
    print(f"Total       : {summary['total_satoshi']} satoshis ({summary['total_satoshi'] / 1e8:.8f} tBTC)")
    print(f"Confirmed   : {summary['confirmed_satoshi']} satoshis")
    print(f"Unconfirmed : {summary['unconfirmed_satoshi']} satoshis")
    print(f"UTXO Count  : {len(summary['utxos'])}\n")

    for idx, utxo in enumerate(summary["utxos"]):
        height_note = f", block_height={utxo['block_height']}" if utxo["block_height"] is not None else ""
        print(
            f"[{idx}] txid={utxo['txid']} | vout={utxo['vout']} | "
            f"value={utxo['value']} sat | confirmed={utxo['confirmed']}{height_note}"
        )
        if "details" in utxo:
            tx_info = utxo["details"]
            print(f"    tx_size={tx_info.get('size')} bytes | tx_fee={tx_info.get('fee')} sat")

    return 0


def resolve_amount_or_sweep(amount_arg: int | None, sweep_arg: bool) -> tuple[int | None, bool]:
    """Resolve satoshi amount or sweep flag from CLI args or interactive prompt."""
    sweep = bool(sweep_arg)
    amount = amount_arg
    if not sweep and amount is None:
        raw_choice = input("Amount in satoshis (or type 'sweep' to send all minus fee): ").strip()
        if raw_choice.lower() == "sweep":
            sweep = True
        else:
            try:
                amount = int(raw_choice)
            except ValueError as exc:
                raise ValueError(f"Invalid satoshi amount '{raw_choice}'.") from exc
    return amount, sweep
