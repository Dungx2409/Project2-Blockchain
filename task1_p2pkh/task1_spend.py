"""Inspect UTXOs (--check) or build, sign, VerifyScript, and broadcast a P2PKH spend."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import (  # noqa: E402
    DUST_LIMIT_SAT,
    EXECUTION_LOG_PATH,
    TASK1_DEFAULT_FEE_SAT,
    WALLET_STATE_PATH,
)
from tx_helpers import (  # noqa: E402
    VERIFY_FLAGS,
    BitcoinAPIError,
    broadcast_tx,
    check_balance,
    compute_spend_amounts,
    create_signed_transaction,
    create_txin,
    create_txout,
    ensure_testnet_params,
    get_api_candidates,
    get_explorer_base_url,
    get_utxos,
    load_task1_wallet,
    load_wallet_state,
    save_wallet_state,
    select_utxo,
    validate_testnet_address,
)
from bitcoin.core.script import SIGHASH_ALL, SignatureHash  # noqa: E402
from bitcoin.core.scripteval import VerifyScriptError  # noqa: E402
from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress  # noqa: E402

ensure_testnet_params()


def build_and_sign_p2pkh_tx(
    wif: str,
    source_address: str,
    utxo_txid: str,
    utxo_vout: int,
    utxo_value_sat: int,
    destination_address: str,
    amount_sat: int | None,
    fee_sat: int = TASK1_DEFAULT_FEE_SAT,
    sweep: bool = False,
) -> dict[str, Any]:
    """Build, sign, and locally VerifyScript a 1-input P2PKH transaction via tx_helpers."""
    ensure_testnet_params()
    dest_addr_obj = validate_testnet_address(destination_address)
    src_addr_obj = validate_testnet_address(source_address)
    if not isinstance(src_addr_obj, P2PKHBitcoinAddress):
        raise ValueError(f"Task 1 source address must be P2PKH, got: {source_address}")

    private_key = CBitcoinSecret(wif)
    derived_addr = P2PKHBitcoinAddress.from_pubkey(private_key.pub)
    if str(derived_addr) != str(src_addr_obj):
        raise ValueError(
            f"Wallet private key address ({derived_addr}) does not match source address ({src_addr_obj})."
        )

    send_sat, change_sat, effective_fee_sat, dust_absorbed_sat = compute_spend_amounts(
        utxo_value_sat=utxo_value_sat,
        amount_sat=amount_sat,
        fee_sat=fee_sat,
        sweep=sweep,
    )

    txin = create_txin(utxo_txid, utxo_vout)
    txouts = [create_txout(send_sat, str(dest_addr_obj))]
    if change_sat > 0:
        txouts.append(create_txout(change_sat, str(src_addr_obj)))

    tx = create_signed_transaction([txin], txouts, [private_key], verify_flags=VERIFY_FLAGS)

    txin_script_pubkey = src_addr_obj.to_scriptPubKey()
    sighash = SignatureHash(txin_script_pubkey, tx, 0, SIGHASH_ALL)
    raw_tx_bytes = tx.serialize()

    return {
        "tx": tx,
        "source_address": str(src_addr_obj),
        "destination_address": str(dest_addr_obj),
        "utxo_txid": utxo_txid,
        "utxo_vout": utxo_vout,
        "utxo_value_sat": utxo_value_sat,
        "send_sat": send_sat,
        "change_sat": change_sat,
        "requested_fee_sat": fee_sat,
        "effective_fee_sat": effective_fee_sat,
        "dust_absorbed_sat": dust_absorbed_sat,
        "scriptPubKey_hex": txin_script_pubkey.hex(),
        "scriptPubKey_asm": repr(txin_script_pubkey),
        "sighash_hex": sighash.hex(),
        "pubkey_hex": private_key.pub.hex(),
        "scriptSig_hex": tx.vin[0].scriptSig.hex(),
        "scriptSig_asm": repr(tx.vin[0].scriptSig),
        "raw_tx_hex": raw_tx_bytes.hex(),
        "tx_size_bytes": len(raw_tx_bytes),
    }


def append_execution_log(log_path: Path, record: dict[str, Any]) -> None:
    """Append a structured execution record to execution_log.txt for Task 3 reporting."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "=" * 72,
        f"Timestamp          : {timestamp}",
        f"Task               : Task 1 (P2PKH)",
        f"Mode               : {record['mode']}",
        f"Source Address     : {record['source_address']}",
        f"Input UTXO         : {record['utxo_txid']}:{record['utxo_vout']} ({record['utxo_value_sat']} sat)",
        f"Destination Address: {record['destination_address']}",
        f"Amount Sent        : {record['send_sat']} sat",
        f"Change Returned    : {record['change_sat']} sat",
        f"Effective Fee      : {record['effective_fee_sat']} sat (dust absorbed: {record['dust_absorbed_sat']} sat)",
        f"Tx Size            : {record['tx_size_bytes']} bytes",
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
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check Task 1 P2PKH UTXOs (--check) or build, sign, verify, and broadcast a spend."
    )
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
        default=TASK1_DEFAULT_FEE_SAT,
        help=f"Transaction fee in satoshis (default: {TASK1_DEFAULT_FEE_SAT}).",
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
        default=WALLET_STATE_PATH,
        help=f"Path to shared wallet_state.json (default: {WALLET_STATE_PATH.name})",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=EXECUTION_LOG_PATH,
        help=f"Path to execution log file (default: {EXECUTION_LOG_PATH.name})",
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
    return parser.parse_args(argv)


def _run_check_mode(args: argparse.Namespace) -> int:
    """Inspect UTXOs and print balance summary for Task 1 or an explicit address."""
    try:
        address = args.address or load_task1_wallet(args.wallet)["address"]
        summary = check_balance(address, api_base=args.api_base, include_details=args.details)
    except (FileNotFoundError, ValueError, BitcoinAPIError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    active_api = get_api_candidates(args.api_base)[0]
    explorer_base = get_explorer_base_url(active_api)

    if not summary["utxos"]:
        print(
            f"[ERROR] No UTXO found for address {summary['address']}.\n"
            f"Check explorer: {explorer_base}/address/{summary['address']}\n"
            "Please request tBTC from a Testnet faucet and wait for the transaction to appear.",
            file=sys.stderr,
        )
        return 1

    if args.json:
        print(json.dumps(summary, indent=2))
        return 0

    print("=== Bitcoin Testnet UTXO Summary (Task 1) ===")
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


def _resolve_interactive_inputs(args: argparse.Namespace) -> tuple[str, int | None, bool]:
    """Resolve destination and amount/sweep from CLI flags or interactive prompt."""
    destination = args.destination
    if not destination:
        destination = input("Destination Testnet address: ").strip()

    sweep = bool(args.sweep)
    amount = args.amount
    if not sweep and amount is None:
        raw_choice = input("Amount in satoshis (or type 'sweep' to send all minus fee): ").strip()
        if raw_choice.lower() == "sweep":
            sweep = True
        else:
            try:
                amount = int(raw_choice)
            except ValueError as exc:
                raise ValueError(f"Invalid satoshi amount '{raw_choice}'.") from exc

    return destination, amount, sweep


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for Task 1 UTXO check and P2PKH spend."""
    args = _parse_args(argv)
    if args.check:
        return _run_check_mode(args)

    try:
        wallet = load_task1_wallet(args.wallet)
        destination, amount_sat, sweep = _resolve_interactive_inputs(args)

        validate_testnet_address(destination)
        if args.fee <= 0:
            raise ValueError(f"Fee must be positive, got {args.fee} satoshis.")
        if not sweep and (amount_sat is None or amount_sat <= DUST_LIMIT_SAT):
            raise ValueError(
                f"Amount ({amount_sat} sat) must exceed dust threshold ({DUST_LIMIT_SAT} sat)."
            )

        utxos = get_utxos(wallet["address"], api_base=args.api_base)
        min_needed = (args.fee + DUST_LIMIT_SAT + 1) if sweep else (int(amount_sat) + args.fee)
        selected = select_utxo(
            utxos,
            min_amount_sat=min_needed,
            preferred_txid=args.txid,
            preferred_vout=args.vout,
        )
        if not selected.get("status", {}).get("confirmed", False):
            print("[WARN] Selected UTXO is unconfirmed in mempool; proceeding anyway.")

        built = build_and_sign_p2pkh_tx(
            wif=wallet["wif"],
            source_address=wallet["address"],
            utxo_txid=selected["txid"],
            utxo_vout=int(selected["vout"]),
            utxo_value_sat=int(selected["value"]),
            destination_address=destination,
            amount_sat=amount_sat,
            fee_sat=args.fee,
            sweep=sweep,
        )
    except (FileNotFoundError, ValueError, VerifyScriptError, BitcoinAPIError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    if built["dust_absorbed_sat"] > 0:
        print(
            f"[INFO] Remainder ({built['dust_absorbed_sat']} sat) <= dust threshold ({DUST_LIMIT_SAT} sat); "
            f"added to fee (effective fee = {built['effective_fee_sat']} sat)."
        )

    active_api = get_api_candidates(args.api_base)[0]
    explorer_base = get_explorer_base_url(active_api)

    record = dict(built)
    record["verify_status"] = "PASSED (SCRIPT_VERIFY_P2SH, STRICTENC, DERSIG, LOW_S)"

    if args.dry_run:
        record["mode"] = "DRY RUN"
        record["broadcast_txid"] = None
        record["explorer_url"] = None
        append_execution_log(args.log_file, record)
        print("=== P2PKH Transaction Signed & Verified (DRY RUN) ===")
        print(f"Input UTXO    : {built['utxo_txid']}:{built['utxo_vout']} ({built['utxo_value_sat']} sat)")
        print(f"Destination   : {built['destination_address']} ({built['send_sat']} sat)")
        print(f"Change        : {built['change_sat']} sat")
        print(f"Effective Fee : {built['effective_fee_sat']} sat")
        print("VerifyScript  : PASSED")
        print(f"Raw Tx Hex    : {built['raw_tx_hex']}")
        print(f"Log Saved To  : {args.log_file}")
        return 0

    try:
        txid = broadcast_tx(built["tx"], api_base=args.api_base)
    except BitcoinAPIError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    explorer_url = f"{explorer_base}/tx/{txid}"
    record["mode"] = "LIVE BROADCAST"
    record["broadcast_txid"] = txid
    record["explorer_url"] = explorer_url
    append_execution_log(args.log_file, record)

    # Record latest spend TXID in shared wallet_state.json for downstream Task 2 / reporting.
    try:
        state = load_wallet_state(args.wallet)
        if isinstance(state.get("task1"), dict):
            state["task1"]["last_spend_txid"] = txid
            state["task1"]["last_spend_dest"] = built["destination_address"]
            state["task1"]["last_spend_amount_sat"] = built["send_sat"]
            save_wallet_state(state, args.wallet)
    except (FileNotFoundError, ValueError):
        pass

    print("=== P2PKH Transaction Broadcasted Successfully ===")
    print("VerifyScript  : PASSED")
    print(f"Input UTXO    : {built['utxo_txid']}:{built['utxo_vout']} ({built['utxo_value_sat']} sat)")
    print(f"Amount Sent   : {built['send_sat']} sat -> {built['destination_address']}")
    print(f"Change        : {built['change_sat']} sat -> {built['source_address']}")
    print(f"Effective Fee : {built['effective_fee_sat']} sat")
    print(f"TXID          : {txid}")
    print(f"Explorer URL  : {explorer_url}")
    print(f"Log Saved To  : {args.log_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
