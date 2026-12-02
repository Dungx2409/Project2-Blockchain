"""Generate a 2-of-2 P2SH Multisig wallet and destination P2PKH address in wallet_state.json."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import NETWORK, WALLET_STATE_PATH  # noqa: E402
from task1_keygen import generate_valid_secret_bytes  # noqa: E402
from tx_helpers import (  # noqa: E402
    ensure_testnet_params,
    get_api_candidates,
    get_explorer_base_url,
    load_wallet_state,
    save_wallet_state,
)
from bitcoin.core.script import OP_2, OP_CHECKMULTISIG, CScript  # noqa: E402
from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress, P2SHBitcoinAddress  # noqa: E402

ensure_testnet_params()


def create_multisig_wallet(
    state_path: Path = WALLET_STATE_PATH,
    force: bool = False,
) -> dict[str, Any]:
    """Create 2-of-2 P2SH multisig credentials and a fresh P2PKH destination address."""
    ensure_testnet_params()

    state: dict[str, Any] = load_wallet_state(state_path) if state_path.exists() else {"network": NETWORK}
    if ("task2" in state or "task2_dest" in state) and not force:
        raise FileExistsError(
            f"Section 'task2' or 'task2_dest' already exists in {state_path}. Pass --force to overwrite."
        )

    secret1 = generate_valid_secret_bytes()
    secret2 = generate_valid_secret_bytes()
    while secret2 == secret1:
        secret2 = generate_valid_secret_bytes()

    private_key1 = CBitcoinSecret.from_secret_bytes(secret1)
    private_key2 = CBitcoinSecret.from_secret_bytes(secret2)
    public_key1 = private_key1.pub
    public_key2 = private_key2.pub

    redeem_script = CScript([OP_2, public_key1, public_key2, OP_2, OP_CHECKMULTISIG])
    p2sh_address = P2SHBitcoinAddress.from_redeemScript(redeem_script)
    script_pubkey = p2sh_address.to_scriptPubKey()

    dest_secret = generate_valid_secret_bytes()
    dest_key = CBitcoinSecret.from_secret_bytes(dest_secret)
    dest_addr = P2PKHBitcoinAddress.from_pubkey(dest_key.pub)

    task2_data: dict[str, Any] = {
        "network": NETWORK,
        "wif1": str(private_key1),
        "wif2": str(private_key2),
        "pubkey1_hex": public_key1.hex(),
        "pubkey2_hex": public_key2.hex(),
        "redeem_script_hex": redeem_script.hex(),
        "address": str(p2sh_address),
        "scriptPubKey_hex": script_pubkey.hex(),
    }
    task2_dest_data: dict[str, Any] = {
        "network": NETWORK,
        "wif": str(dest_key),
        "pubkey_hex": dest_key.pub.hex(),
        "address": str(dest_addr),
        "scriptPubKey_hex": dest_addr.to_scriptPubKey().hex(),
    }

    state.setdefault("network", NETWORK)
    state["task2"] = task2_data
    state["task2_dest"] = task2_dest_data
    save_wallet_state(state, state_path)

    return {"task2": task2_data, "task2_dest": task2_dest_data}


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a Bitcoin Testnet 2-of-2 P2SH Multisig wallet (Task 2)."
    )
    parser.add_argument(
        "--wallet",
        type=Path,
        default=WALLET_STATE_PATH,
        help=f"Path to shared wallet_state.json (default: {WALLET_STATE_PATH.name})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing 'task2' and 'task2_dest' entries (WARNING: destroys previous keys).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for Task 2 2-of-2 multisig wallet generation."""
    args = _parse_args(argv)
    try:
        generated = create_multisig_wallet(state_path=args.wallet, force=args.force)
    except (FileExistsError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    t2 = generated["task2"]
    dest = generated["task2_dest"]
    explorer_base = get_explorer_base_url(get_api_candidates()[0])

    print("=== Bitcoin Testnet P2SH 2-of-2 Multisig Wallet Created (Task 2) ===")
    print(f"Network           : {t2['network']} (P2SH prefix 2)")
    print(f"Multisig Address  : {t2['address']}")
    print(f"Public Key 1 (hex): {t2['pubkey1_hex']}")
    print(f"Public Key 2 (hex): {t2['pubkey2_hex']}")
    print(f"Redeem Script     : {t2['redeem_script_hex']} ({len(bytes.fromhex(t2['redeem_script_hex']))} bytes)")
    print(f"scriptPubKey      : {t2['scriptPubKey_hex']}")
    print(f"Default Dest P2PKH: {dest['address']}")
    print(f"Saved To          : {args.wallet} ['task2', 'task2_dest'] (gitignored)")
    print(f"Explorer          : {explorer_base}/address/{t2['address']}")
    print("\n=== Next Step: Fund Multisig Address ===")
    print(f"Request tBTC from a faucet on the same testnet directly to {t2['address']}.")
    print("Keep the faucet receipt, funding TXID and output index (vout) for Task 2.")
    print("\nThen check incoming UTXO on the P2SH address with:")
    print("  python3 task2_multisig_spend.py --check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
