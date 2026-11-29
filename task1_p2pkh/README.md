# Bitcoin Lab 02 — Task 1 (P2PKH) & Task 2 (P2SH 2-of-2 Multisig)

Bộ script Python được chuẩn hóa theo [kehoach.md](../docs/kehoach.md), thực hiện quy trình sinh khóa, kiểm tra UTXO, tạo/ký/kiểm chứng cục bộ (`VerifyScript`) và phát tán giao dịch **P2PKH** (Task 1) và **P2SH 2-of-2 Multisig** (Task 2) trên mạng **Bitcoin Testnet** bằng `python-bitcoinlib`.

## 1. Cấu trúc thư mục

```text
task1_p2pkh/
├── requirements.txt          # python-bitcoinlib, requests, python-dotenv
├── .gitignore                # Ignore wallet_state.json, .env, __pycache__, .pytest_cache, .venv
├── .env.example              # Mẫu cấu hình BITCOIN_API_BASE (Testnet3 / Testnet4)
├── config.py                 # Cấu hình mạng testnet, API endpoint, phí mặc định, đường dẫn file
├── tx_helpers.py             # Hiện thực create_txin, create_txout, create_signed_transaction, broadcast_tx & OpenSSL loader
├── task1_keygen.py           # Sinh Private Key (WIF), Public Key, địa chỉ P2PKH (m.../n...) -> wallet_state.json
├── task1_spend.py            # Kiểm tra UTXO (--check) và dựng/ký/VerifyScript/broadcast giao dịch P2PKH
├── task2_multisig_gen.py     # Sinh 2 cặp khóa, redeem_script 2-of-2, địa chỉ P2SH (2...) & task2_dest
├── task2_multisig_spend.py   # Kiểm tra UTXO P2SH (--check) và ký đồng thời 2-of-2 để chi tiêu P2SH
├── wallet_state.json         # Lưu WIF, address, redeem_script_hex, txid dùng chung (gitignored)
├── execution_log.txt         # Nhật ký bằng chứng giao dịch phục vụ báo cáo Task 3
└── tests/
    └── test_local_scripts.py # Bộ unit test & negative test (TC-01..TC-04) cho Task 1 & Task 2
```

## 2. Cài đặt môi trường

Khuyến nghị dùng `venv` riêng (tránh cài gói `bitcoin` / `pybitcointools` chung môi trường vì trùng namespace `import bitcoin` với `python-bitcoinlib`):

```bash
cd task1_p2pkh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Cấu hình mạng API (tùy chọn)

Mặc định `config.py` gọi **Testnet3** tại `https://mempool.space/testnet/api` (tự fallback sang `https://blockstream.info/testnet/api`) để tương thích với ví Task 1 đã nạp tBTC. Nếu cần ghim endpoint hoặc chuyển sang **Testnet4**:

```bash
cp .env.example .env
# Sửa BITCOIN_API_BASE trong .env, ví dụ:
# BITCOIN_API_BASE=https://mempool.space/testnet4/api
```

## 3. Hướng dẫn chạy Task 1 (P2PKH)

### Bước 1: Tạo ví Testnet P2PKH
```bash
python3 task1_keygen.py
```
- Sinh 32 bytes ngẫu nhiên trong $[1, n-1]$ dưới `bitcoin.SelectParams('testnet')`.
- Suy xuất khóa công khai nén (33 bytes), địa chỉ P2PKH (`m...` hoặc `n...`) và `scriptPubKey`.
- Lưu vào `wallet_state.json` mục `task1` (quyền `0600`, không ghi đè nếu thiếu `--force`).

### Bước 2: Nạp tBTC từ Faucet & kiểm tra UTXO
Nhận tBTC từ Testnet3 faucet vào địa chỉ ở Bước 1, sau đó kiểm tra:
```bash
python3 task1_spend.py --check
# Hoặc xem thêm kích thước/phí giao dịch nạp:
python3 task1_spend.py --check --details
```

### Bước 3: Chi tiêu UTXO P2PKH (`--fee 500`)
```bash
# Kiểm tra ký & VerifyScript cục bộ trước khi gửi mạng (không broadcast):
python3 task1_spend.py --dest <TESTNET_DEST_ADDR> --amount 10000 --fee 500 --dry-run

# Gửi một phần số dư (tự trả tiền thừa nếu change > 546 sat):
python3 task1_spend.py --dest <TESTNET_DEST_ADDR> --amount 10000 --fee 500

# Gửi toàn bộ số dư của UTXO trừ phí (--sweep):
python3 task1_spend.py --dest <TESTNET_DEST_ADDR> --sweep --fee 500
```

## 4. Hướng dẫn chạy Task 2 (P2SH 2-of-2 Multisig)

### Cơ chế xác thực P2SH 2 pha
- **`redeem_script` (71 bytes):** `OP_2 <public_key1 (33B)> <public_key2 (33B)> OP_2 OP_CHECKMULTISIG`
- **`scriptPubKey` (23 bytes):** `OP_HASH160 <HASH160(redeem_script)> OP_EQUAL` (địa chỉ Testnet bắt đầu bằng `2...`)
- **`scriptSig` (~220 bytes):** `OP_0 <sig1> <sig2> <redeem_script>`
  - Bắt buộc có phần tử giả `OP_0` ở đầu để xử lý lỗi *off-by-one* của `OP_CHECKMULTISIG` (quy tắc `NULLDUMMY` BIP147).
  - Cả `sig1` và `sig2` phải ký trên `SignatureHash(redeem_script, tx, 0, SIGHASH_ALL)` và xếp đúng thứ tự `public_key1`, `public_key2`.

### Bước 1: Sinh 2 cặp khóa, `redeem_script` và địa chỉ P2SH
```bash
python3 task2_multisig_gen.py
```
- Sinh 2 khóa bí mật độc lập (`wif1`, `wif2`), `redeem_script`, địa chỉ P2SH `2...` (lưu mục `task2`) và 1 địa chỉ P2PKH đích mới tinh (lưu mục `task2_dest`) trong `wallet_state.json`. Không ghi đè nếu thiếu `--force`.

### Bước 2: Khóa tiền vào địa chỉ P2SH `2...`
Chuyển trực tiếp tBTC từ Task 1 sang địa chỉ P2SH ở Bước 1 (hoặc xin Faucet riêng vào địa chỉ `2...`):
```bash
python3 task1_spend.py --dest <P2SH_ADDRESS> --amount 50000 --fee 500
python3 task2_multisig_spend.py --check
```

### Bước 3: Ký đồng thời 2-of-2 & chi tiêu từ P2SH (`--fee 1800`)
Giao dịch P2SH 2-of-2 nặng khoảng `~310–350` bytes nên dùng phí mặc định `1,800` satoshis (`1,500–2,000` sat). Mặc định gửi về `task2_dest`, có thể ghi đè bằng `--dest <ADDRESS>` khi bảo vệ:
```bash
# Kiểm tra cục bộ với VerifyScript (P2SH, STRICTENC, DERSIG, LOW_S, NULLDUMMY, CLEANSTACK):
python3 task2_multisig_spend.py --sweep --dry-run

# Chi tiêu toàn bộ UTXO về task2_dest và broadcast lên Testnet:
python3 task2_multisig_spend.py --sweep

# Hoặc gửi về địa chỉ chỉ định bởi giảng viên:
python3 task2_multisig_spend.py --dest <LECTURER_ADDR> --amount 20000 --fee 1800
```

- Mọi giao dịch chi tiêu đều được kiểm tra bằng `VerifyScript` trước khi `broadcast_tx` gửi lên mạng và lưu đầy đủ `redeemScript`, `scriptPubKey`, `scriptSig`, `sighash`, `raw_tx_hex`, `TXID` vào `execution_log.txt` cùng `wallet_state.json`.

## 5. Chạy bộ kiểm thử tự động & Negative Tests (`TC-01`..`TC-04`)

Bộ test trong `tests/test_local_scripts.py` kiểm chứng cả Task 1 lẫn Task 2, bao gồm ma trận kiểm thử âm tính cho P2SH 2-of-2 (`TC-01` hợp lệ, `TC-02` thiếu/sai `OP_0`, `TC-03` đảo thứ tự `sig2, sig1`, `TC-04` thiếu chữ ký `1-of-2`, ký nhầm `scriptPubKey` thay vì `redeem_script`, sửa output sau khi ký):

```bash
cd task1_p2pkh
pytest tests/test_local_scripts.py -v
```
