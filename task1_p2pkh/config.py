"""Configuration constants for Bitcoin Lab 02 (Testnet3 default, Testnet4 via .env)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent

load_dotenv(dotenv_path=PROJECT_DIR / ".env")
load_dotenv()

NETWORK = "testnet"

# Default to Testnet3 so existing funded Task 1 UTXOs remain accessible;
# set BITCOIN_API_BASE=https://mempool.space/testnet4/api in .env for Testnet4.
DEFAULT_TESTNET_APIS: tuple[str, ...] = (
    "https://mempool.space/testnet/api",
    "https://blockstream.info/testnet/api",
)
TESTNET4_DEFAULT_API = "https://mempool.space/testnet4/api"

DUST_LIMIT_SAT = 546
DEFAULT_TIMEOUT_SEC = 15.0

TASK1_DEFAULT_FEE_SAT = 500
TASK2_DEFAULT_FEE_SAT = 1800

WALLET_STATE_PATH = PROJECT_DIR / "wallet_state.json"
EXECUTION_LOG_PATH = PROJECT_DIR / "execution_log.txt"


def get_env_api_base() -> str:
    """Return explicit BITCOIN_API_BASE override from environment if set."""
    return os.getenv("BITCOIN_API_BASE", "").strip()
