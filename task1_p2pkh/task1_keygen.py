"""Generate a Bitcoin Testnet P2PKH wallet and persist it under 'task1' in wallet_state.json."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import WALLET_STATE_PATH  # noqa: E402
from tx_helpers import (  # noqa: E402
    ensure_testnet_params,
    get_api_candidates,
    get_explorer_base_url,
    update_wallet_section,
)
from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress  # noqa: E402

ensure_testnet_params()

SECP256K1_ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def generate_valid_secret_bytes() -> bytes:
    """Draw 32 cryptographic random bytes strictly within [1, secp256k1_n - 1]."""
    while True:
        candidate = os.urandom(32)
        scalar = int.from_bytes(candidate, "big")
        if 1 <= scalar < SECP256K1_ORDER:
            return candidate


def create_p2pkh_wallet(
    state_path: Path = WALLET_STATE_PATH,
    force: bool = False,
) -> dict[str, Any]:
    """Create a Testnet P2PKH keypair/address and store it in wallet_state.json['task1']."""
    ensure_testnet_params()
    secret_bytes = generate_valid_secret_bytes()
    private_key = CBitcoinSecret.from_secret_bytes(secret_bytes)
    public_key = private_key.pub
    address = P2PKHBitcoinAddress.from_pubkey(public_key)
    script_pubkey = address.to_scriptPubKey()

    wallet_data: dict[str, Any] = {
        "network": "testnet",
        "wif": str(private_key),
        "pubkey_hex": public_key.hex(),
        "address": str(address),
        "scriptPubKey_hex": script_pubkey.hex(),
    }
    update_wallet_section("task1", wallet_data, state_path=state_path, force=force)
    return wallet_data


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a Bitcoin Testnet P2PKH wallet (Task 1) in wallet_state.json."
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
        help="Overwrite existing 'task1' entry (WARNING: destroys previous private key).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for Task 1 key/address generation."""
    args = _parse_args(argv)
    try:
        wallet = create_p2pkh_wallet(state_path=args.wallet, force=args.force)
    except (FileExistsError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    explorer_base = get_explorer_base_url(get_api_candidates()[0])
    print("=== Bitcoin Testnet P2PKH Wallet Created (Task 1) ===")
    print(f"Network         : {wallet['network']} (P2PKH prefix m/n)")
    print(f"Wallet Address  : {wallet['address']}")
    print(f"Public Key (hex): {wallet['pubkey_hex']}")
    print(f"scriptPubKey    : {wallet['scriptPubKey_hex']}")
    print(f"Saved To        : {args.wallet} ['task1'] (gitignored; keep WIF secret)")
    print(f"Explorer        : {explorer_base}/address/{wallet['address']}")
    print("\n=== Human-in-the-loop Checkpoint: Fund Wallet via Testnet Faucet ===")
    print("Send tBTC to the address above using a Testnet faucet (captcha required):")
    print("  1. https://coinfaucet.eu/en/btc-testnet/")
    print("  2. https://bitcoinfaucet.uo1.net/")
    print("  3. https://testnet-faucet.com/btc-testnet/")
    print("\nAfter funding, verify UTXO receipt with:")
    print("  python3 task1_spend.py --check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
