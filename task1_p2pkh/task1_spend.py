"""Inspect UTXOs (--check) or build, sign, VerifyScript, and broadcast a P2PKH spend."""

from __future__ import annotations

import argparse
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
    add_common_spend_cli_args,
    append_execution_log_entry,
    broadcast_tx,
    check_balance,
    coerce_secret,
    compute_spend_amounts,
    create_signed_transaction,
    create_txin,
    create_txout,
    ensure_testnet_params,
    get_api_candidates,
    get_explorer_base_url,
    get_utxos,
    load_task1_wallet,
    print_balance_report,
    record_spend_in_wallet_state,
    resolve_amount_or_sweep,
    select_utxo,
    validate_testnet_address,
)
from bitcoin.core import ValidationError  # noqa: E402
from bitcoin.core.script import SIGHASH_ALL, SignatureHash  # noqa: E402
from bitcoin.wallet import P2PKHBitcoinAddress  # noqa: E402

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

    private_key = coerce_secret(wif)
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
    """Append a structured Task 1 P2PKH execution record to execution_log.txt."""
    append_execution_log_entry(log_path, "Task 1 (P2PKH)", record)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check Task 1 P2PKH UTXOs (--check) or build, sign, verify, and broadcast a spend."
    )
    add_common_spend_cli_args(
        parser,
        default_fee_sat=TASK1_DEFAULT_FEE_SAT,
        wallet_default=WALLET_STATE_PATH,
        log_default=EXECUTION_LOG_PATH,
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

    return print_balance_report(summary, "Task 1", api_base=args.api_base, as_json=args.json)


def _resolve_interactive_inputs(args: argparse.Namespace) -> tuple[str, int | None, bool]:
    """Resolve destination and amount/sweep from CLI flags or interactive prompt."""
    destination = args.destination.strip() if args.destination else input("Destination Testnet address: ").strip()
    amount, sweep = resolve_amount_or_sweep(args.amount, args.sweep)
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
    except (FileNotFoundError, ValueError, ValidationError, BitcoinAPIError) as exc:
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
    record["verify_status"] = "PASSED (P2SH, STRICTENC, DERSIG, LOW_S, NULLDUMMY, CLEANSTACK)"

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
    record_spend_in_wallet_state(
        args.wallet, "task1", txid, built["destination_address"], built["send_sat"]
    )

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
