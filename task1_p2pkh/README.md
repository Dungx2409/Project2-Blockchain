# Bitcoin Lab 02 — Task 1: Basic P2PKH Lock & Spend

Bộ script Python được chuẩn hóa theo [kehoach.md](../docs/kehoach.md), thực hiện quy trình sinh khóa, kiểm tra UTXO, tạo/ký/kiểm chứng cục bộ (`VerifyScript`) và phát tán giao dịch **Pay-to-Public-Key-Hash (P2PKH)** trên mạng **Bitcoin Testnet** bằng `python-bitcoinlib`.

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
├── wallet_state.json         # Lưu WIF, address, txid dùng chung giữa các script (gitignored)
├── execution_log.txt         # Nhật ký bằng chứng giao dịch phục vụ báo cáo Task 3
└── tests/
    └── test_local_scripts.py # Bộ unit test & negative test cho tx_helpers, Task 1 (và Task 2 ở bước sau)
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

## 3. Hướng dẫn chạy từng bước

### Bước 1: Tạo ví Testnet P2PKH
```bash
python3 task1_keygen.py
```
- Sinh 32 bytes ngẫu nhiên trong $[1, n-1]$ dưới `bitcoin.SelectParams('testnet')`.
- Suy xuất khóa công khai nén (33 bytes), địa chỉ P2PKH (`m...` hoặc `n...`) và `scriptPubKey`.
- Lưu thông tin ví vào `wallet_state.json` mục `task1` (quyền `0600`, đã thêm vào `.gitignore`).
- Không ghi đè mục `task1` đã tồn tại trừ khi truyền `--force`.

### Bước 2: Nạp tBTC từ Faucet (Human-in-the-loop Checkpoint)
Lấy địa chỉ ví in ở Bước 1 và nhận Testnet BTC từ một faucet Testnet3, ví dụ:
- `https://coinfaucet.eu/en/btc-testnet/`
- `https://bitcoinfaucet.uo1.net/`
- `https://testnet-faucet.com/btc-testnet/`

### Bước 3: Kiểm tra UTXO đã nhận
```bash
python3 task1_spend.py --check
# Hoặc xem thêm kích thước/phí giao dịch nạp:
python3 task1_spend.py --check --details
```
Script gọi `GET /address/{address}/utxo` và liệt kê từng `txid`, `vout`, `value` (satoshi), `confirmed`. Nếu chưa có UTXO nào, script báo lỗi rõ ràng và trả exit code `1`.

### Bước 4: Chi tiêu UTXO (Build, Sign, VerifyScript & Broadcast)
Có thể truyền tham số qua CLI hoặc chạy không tham số để nhập tương tác:

```bash
# Kiểm tra ký & VerifyScript cục bộ trước khi gửi mạng (không broadcast):
python3 task1_spend.py --dest <TESTNET_DEST_ADDR> --amount 10000 --fee 500 --dry-run

# Gửi một phần số dư (tự tạo output tiền thừa về ví nguồn nếu change > 546 sat):
python3 task1_spend.py --dest <TESTNET_DEST_ADDR> --amount 10000 --fee 500

# Gửi toàn bộ số dư của UTXO trừ phí (--sweep):
python3 task1_spend.py --dest <TESTNET_DEST_ADDR> --sweep --fee 500
```

- Bên dưới sử dụng các hàm chuẩn hóa trong `tx_helpers.py`: `create_txin`, `create_txout`, `create_signed_transaction` (gọi `VerifyScript` cục bộ) và `broadcast_tx`.
- Nếu phần dư `<= 546` satoshis (ngưỡng dust), phần dư được gộp vào phí giao dịch để tránh node từ chối lỗi `dust`.
- Toàn bộ `raw_tx_hex`, `scriptPubKey`, `scriptSig`, `sighash` và `TXID` được ghi vào `execution_log.txt` và cập nhật `last_spend_txid` vào `wallet_state.json`.

## 4. Chạy bộ kiểm thử tự động

```bash
cd task1_p2pkh
pytest tests/test_local_scripts.py -v
```
