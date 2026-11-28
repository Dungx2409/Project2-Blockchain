# KẾ HOẠCH THỰC HIỆN CHI TIẾT LAB 02 — BITCOIN SCRIPT (P2PKH & P2SH 2-OF-2 MULTISIG)
## CSC15010 – Lộ trình Triển khai Từng Bước, Bức Tranh Tổng Thể và Giải thích Lý thuyết Chuyên sâu

Tài liệu này trình bày kế hoạch thực hiện trọn vẹn **Lab 02 (Understanding Bitcoin's Scripting Language)** từ khâu chuẩn bị môi trường, cài đặt mã nguồn cho **Task 1 (P2PKH)**, **Task 2 (P2SH 2-of-2 Multisig)**, kiểm thử xác thực trên mạng **Bitcoin Testnet**, đến **Task 3 (Phân tích bảo mật & Báo cáo)**. Tại mỗi giai đoạn, các khái niệm mật mã và cơ chế nội bộ của Bitcoin được lồng ghép giải thích từ gốc rễ (*First-Principles*) để người đọc nắm vững bản chất ngay khi theo dõi.

---

## PHẦN 1: BỨC TRANH TỔNG THỂ VÀ CÁC KHÁI NIỆM CỐT LÕI

### 1.1 Định vị Lab 02 trong Kiến trúc Bitcoin

Khác với hệ thống ngân hàng truyền thống hay Ethereum (sử dụng mô hình tài khoản và số dư — *Account-based Model*), mạng lưới Bitcoin vận hành theo mô hình **UTXO (*Unspent Transaction Output*)**. Trong mô hình này, không hề tồn tại một "tài khoản" lưu con số dư cố định; thay vào đó, tài sản của bạn là tổng hợp các "tờ tiền kỹ thuật số" rời rạc (các đầu ra giao dịch chưa được chi tiêu) nằm rải rác trên blockchain.

Mỗi UTXO bị **khóa** bởi một đoạn mã kịch bản gọi là `scriptPubKey` (*Locking Script*). Để chi tiêu UTXO đó trong một giao dịch mới, người chi tiêu phải cung cấp một đoạn mã **mở khóa** gọi là `scriptSig` (*Unlocking Script*) nằm trong đầu vào (`TxIn`) của giao dịch mới. Khi một Full Node trên mạng Bitcoin nhận được giao dịch, nó ghép `scriptSig + scriptPubKey` lại và chạy trên một máy ảo ngăn xếp (**Stack-based VM**) không có vòng lặp (*Non-Turing-complete*). Nếu sau khi chạy xong, phần tử trên đỉnh ngăn xếp là `True` (`1`), giao dịch hợp lệ và UTXO được phép chi tiêu.

```mermaid
flowchart LR
    F["Bitcoin Testnet Faucet<br/>(Cấp Testnet BTC)"] -->|"Gửi tBTC tạo UTXO #1"| T1_Lock["Task 1: Địa chỉ P2PKH<br/>(Khóa bằng PubKeyHash)"]
    T1_Lock -->|"Chi tiêu UTXO #1<br/>Cung cấp Sig + PubKey"| T1_Spend["Giao dịch P2PKH hợp lệ<br/>(TxID Task 1)"]
    T1_Spend -->|"Tùy chọn: Chuyển tiếp tBTC<br/>hoặc xin Faucet riêng"| T2_Lock["Task 2: Địa chỉ P2SH 2-of-2<br/>(Khóa bằng ScriptHash)"]
    T2_Lock -->|"Chi tiêu UTXO #2<br/>Cung cấp OP_0 + Sig1 + Sig2 + RedeemScript"| T2_Spend["Giao dịch Multisig hợp lệ<br/>(TxID Task 2)"]
    T2_Spend -->|"Thu thập bằng chứng TxID,<br/>đánh giá lỗ hổng & ứng dụng"| T3["Task 3: Phân tích & Báo cáo<br/>(Report.pdf <= 15 trang)"]
```

### 1.2 Bảng Tổng hợp Khái niệm và Thuật ngữ Cốt lõi

Trước khi đi vào từng bước cài đặt, cần nắm rõ ý nghĩa kỹ thuật của toàn bộ các khái niệm xuyên suốt bài Lab:

| Khái niệm / Thuật ngữ | Bản chất Kỹ thuật (Under the Hood) | Vai trò trong Lab 02 |
| :--- | :--- | :--- |
| **`Private Key` & `WIF`** | Số nguyên ngẫu nhiên 256-bit ($k \in [1, n-1]$ với $n$ là bậc của đường cong `secp256k1`). Định dạng **WIF (*Wallet Import Format*)** mã hóa `Private Key` kèm byte phiên bản mạng và checksum bằng `Base58Check`. | Dùng để ký giao dịch (`ECDSA`). Trong code Python là đối tượng `CBitcoinSecret`. |
| **`Public Key`** | Điểm $K = k \cdot G$ trên đường cong Elliptic `secp256k1` ($G$ là điểm sinh). Dạng **Compressed** dài `33 bytes` (tiền tố `0x02`/`0x03` + tọa độ $x$); dạng **Uncompressed** dài `65 bytes` (`0x04` + $x$ + $y$). | Dùng để đối chiếu chữ ký trong `OP_CHECKSIG` / `OP_CHECKMULTISIG` và tính địa chỉ nhận tiền. |
| **`UTXO`** | Đầu ra của một giao dịch trước chưa bị tham chiếu làm đầu vào của giao dịch nào khác, được định danh duy nhất bởi cặp `(txid, output_index)`. | Là nguồn tiền đầu vào (`TxIn`) cho hai kịch bản chi tiêu ở Task 1 và Task 2. |
| **`Satoshi`** | Đơn vị nhỏ nhất của Bitcoin: $1\text{ BTC} = 10^8\text{ satoshis}$. Giao thức Bitcoin chỉ lưu số nguyên 64-bit `satoshi` để tránh sai số dấu phẩy động. | Mọi tham số `amount_to_send` và phí giao dịch đều phải quy đổi sang `satoshi`. |
| **`Transaction Fee`** | $\text{Fee} = \sum \text{Input}_{\text{value}} - \sum \text{Output}_{\text{value}}$. Không có trường riêng ghi phí; phần chênh lệch mặc định thuộc về thợ đào (Miner). | Phải chừa lại tối thiểu vài trăm đến vài nghìn satoshi làm phí, nếu không nút mạng sẽ từ chối phát tán. |
| **`scriptPubKey`** | Kịch bản khóa nằm trong `TxOut` của giao dịch cũ, quy định điều kiện để mở khóa số tiền đó. | Với Task 1 là kịch bản P2PKH; với Task 2 là kịch bản P2SH (`OP_HASH160 <hash> OP_EQUAL`). |
| **`scriptSig`** | Kịch bản mở khóa nằm trong `TxIn` của giao dịch mới, chứa chữ ký số và dữ liệu chứng minh quyền chi tiêu. | Task 1 chứa `<sig> <pubKey>`; Task 2 chứa `OP_0 <sig1> <sig2> <redeemScript>`. |
| **`redeemScript`** | Kịch bản điều kiện thực sự trong giao dịch P2SH (ví dụ: `OP_2 <pk1> <pk2> OP_2 OP_CHECKMULTISIG`). | Lúc khóa tiền chỉ cần băm của nó; lúc chi tiêu bắt buộc phải công bố toàn bộ `redeemScript` trong `scriptSig`. |
| **`SIGHASH_ALL`** | Cờ ký giao dịch mặc định (`0x01`), cam kết chữ ký bảo vệ **toàn bộ các đầu vào và toàn bộ các đầu ra** của giao dịch. | Ngăn chặn kẻ tấn công sửa đổi địa chỉ nhận hoặc số tiền sau khi giao dịch đã được ký. |

### 1.3 Lưu ý Kỹ thuật Quan trọng: Khoảng trống giữa Mã giả Đề bài và Thư viện Thực tế (`python-bitcoinlib`)

Trong đề bài [Lab 02.pdf](file:///d:/BlockChain/project-2-Blockchain/docs/Lab%2002.pdf), các đoạn mã minh họa gọi các hàm như `create_txin`, `create_txout`, `create_signed_transaction`, `broadcast_tx`. Trên thực tế, khi cài đặt thư viện `python-bitcoinlib` (package cung cấp `from bitcoin import *` và `from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress, P2SHBitcoinAddress`), **các hàm tiện ích bậc cao này không tồn tại sẵn** trong thư viện lõi mà thường là hàm tự định nghĩa (*helper wrappers*).

Do đó, trong kế hoạch triển khai, nhóm sẽ tự xây dựng module `tx_helpers.py` bọc quanh các lớp chuẩn của `python-bitcoinlib` (`CMutableTxIn`, `COutPoint`, `CMutableTxOut`, `CMutableTransaction`, `SignatureHash`, `VerifyScript`) và dùng `requests` gọi REST API công khai của Testnet Explorer (`mempool.space/testnet/api` hoặc `blockstream.info/testnet/api`) để hiện thực đúng hành vi của 4 hàm trên:

| Hàm trong `tx_helpers.py` | Đầu vào chính | Đầu ra / Hành vi thực tế |
| :--- | :--- | :--- |
| `create_txin(txid, output_index)` | `txid` (hex), `output_index` (`int`) | Trả về `CMutableTxIn(COutPoint(lx(txid), output_index))` (tự đảo *Little-Endian*). |
| `create_txout(amount_sat, dest_addr)` | `amount_sat` (`int`), `dest_addr` (`str`) | Trả về `CMutableTxOut(amount_sat, CBitcoinAddress(dest_addr).to_scriptPubKey())`. |
| `create_signed_transaction(...)` | `txins`, `txouts`, `privkeys`, `redeem_script=None` | Tự nhận diện P2PKH (`redeem_script=None`) hay P2SH (`redeem_script!=None`), tính `SignatureHash`, ký, lắp `scriptSig`, chạy `VerifyScript` cục bộ rồi trả về `tx`. |
| `broadcast_tx(tx)` | `tx` (`CMutableTransaction`) | Gọi `HTTP POST` gửi `tx.serialize().hex()` lên API Testnet; trả về `txid` mới hoặc báo lỗi chi tiết từ node. |

> [!IMPORTANT]
> **Bốn bẫy kỹ thuật dễ gây lỗi nhất khi dùng `python-bitcoinlib`:**
> 1. **Quên chọn mạng Testnet:** Mặc định thư viện chạy trên `mainnet`. Bắt buộc phải gọi `bitcoin.SelectParams('testnet')` ở đầu mỗi script để địa chỉ P2PKH bắt đầu bằng `m` hoặc `n` và P2SH bắt đầu bằng `2`.
> 2. **Thứ tự Byte của `txid` (`Endianness`):** Trên các trang Explorer, `txid` hiển thị theo thứ tự **Big-Endian** (chuỗi hex đảo ngược). Trong cấu trúc nhị phân nội bộ của Bitcoin (`COutPoint`), `txid` lưu theo thứ tự **Little-Endian**. Bắt buộc phải dùng hàm `lx(txid)` do `bitcoin.core` cung cấp khi truyền vào `COutPoint(lx(txid), output_index)`.
> 3. **Nạp lại `Private Key` ở bước `spend` (`WIF` vs `raw bytes`):** Khi chạy file tạo khóa (`keygen`), `print(private_key)` in ra chuỗi **WIF** (bắt đầu bằng `c...`). Sang file chi tiêu (`spend`), nếu nạp lại bằng chuỗi WIF đó thì **phải dùng `CBitcoinSecret("c...")`**, tuyệt đối không truyền chuỗi WIF vào `CBitcoinSecret.from_secret_bytes(...)` (hàm này chỉ nhận mảng `32 bytes` thô).
> 4. **Lỗi thiếu OpenSSL DLL trên Windows:** Trên Python 3.10+ bản Windows, `python-bitcoinlib` dùng `ctypes` tìm `libeay32`/`ssl` nhưng thường không tự thấy `libcrypto-3-x64.dll` nằm trong thư mục `DLLs\` của Python. `tx_helpers.py` cần có đoạn nạp sẵn đường dẫn `libcrypto` từ thư mục cài đặt Python để chạy ổn định trên mọi máy Windows.

---

## PHẦN 2: GIAI ĐOẠN 0 — CHUẨN BỊ MÔI TRƯỜNG, CÔNG CỤ VÀ TESTNET FAUCET

### 2.1 Thiết lập Môi trường Lập trình và Cấu trúc Thư mục

Để tuân thủ ngay từ đầu **Mục 7 (Quy định nộp bài)**, tổ chức thư mục dự án theo cấu trúc chuẩn:

```text
<Group_ID>/
├── Code/
│   ├── requirements.txt          # python-bitcoinlib, requests
│   ├── config.py                 # Cấu hình mạng testnet, API endpoint, phí mặc định
│   ├── tx_helpers.py             # Hiện thực create_txin, create_txout, ký & VerifyScript, broadcast_tx
│   ├── task1_keygen.py           # Sinh khóa và địa chỉ P2PKH (Task 1)
│   ├── task1_spend.py            # Tạo, ký, kiểm chứng cục bộ và broadcast giao dịch P2PKH
│   ├── task2_multisig_gen.py     # Sinh 2 cặp khóa, redeem_script và địa chỉ P2SH 2-of-2 (Task 2)
│   ├── task2_multisig_spend.py   # Ký đồng thời bằng 2 khóa và chi tiêu UTXO từ P2SH
│   ├── wallet_state.json         # Lưu WIF, address, redeem_script_hex, txid dùng chung giữa các script
│   └── tests/
│       └── test_local_scripts.py # Kiểm thử VerifyScript cục bộ cho các ca hợp lệ & ca lỗi
└── Report.pdf                    # Báo cáo tổng kết <= 15 trang, font 12pt, KHÔNG chèn source code
```

**Lệnh cài đặt môi trường Python (khuyến nghị dùng `venv`):**
* Cài đặt `python-bitcoinlib` và `requests`.
* Kiểm tra nhanh bằng `python -c "import bitcoin; bitcoin.SelectParams('testnet'); print('OK')"` để xác nhận thư viện hoạt động bình thường trên Windows.
* **Linh hoạt khi bảo vệ vấn đáp:** Các file `task1_spend.py` và `task2_multisig_spend.py` mặc định đọc từ `wallet_state.json`, nhưng nên hỗ trợ thêm tham số dòng lệnh tùy chọn (như `--dest <address>`) để sẵn sàng chạy ngay nếu giảng viên cung cấp một địa chỉ đích cụ thể lúc chấm bài (theo Mục 4.2 & 5.2 của đề bài).

### 2.2 Chiến lược Testnet & Faucet (Tránh tắc nghẽn Hậu cần)

Các vòi phát Bitcoin Testnet (*Faucet*) thường giới hạn IP, yêu cầu giải Captcha, hoặc đôi khi hết thanh khoản trên Testnet3/Testnet4. Để tránh bị kẹt ở khâu chờ tiền:
1. **Xin Faucet tập trung một lần vào địa chỉ P2PKH của Task 1** (ví dụ nhận được `0.001 tBTC = 100,000 satoshis`).
2. **Chốt luồng tiền Task 1 $\rightarrow$ Task 2 và Thứ tự chạy 5 bước:** Vì `task1_spend.py` cần biết trước địa chỉ P2SH `2...` của Task 2 để gửi tiền tới, thứ tự chạy chuẩn phải là:
   1. Chạy `task1_keygen.py` $\rightarrow$ tạo địa chỉ P2PKH Task 1.
   2. Chạy `task2_multisig_gen.py` $\rightarrow$ tạo sẵn địa chỉ P2SH `2...` (Task 2) và `task2_dest_address`.
   3. Xin tBTC từ Faucet vào địa chỉ P2PKH Task 1.
   4. Chạy `task1_spend.py` $\rightarrow$ chi tiêu UTXO Task 1 gửi thẳng sang địa chỉ P2SH `2...` (chừa `~1,000 satoshis` làm phí).
   5. Chạy `task2_multisig_spend.py` $\rightarrow$ ký 2-of-2 chi tiêu UTXO từ P2SH gửi về `task2_dest_address`.
3. Ghi lại đầy đủ `txid`, `vout` (`output_index`), số lượng `satoshi` thực nhận thông qua API `https://mempool.space/testnet4/api/address/<address>/utxo` (hoặc đổi `API_BASE` trong `config.py` sang `/testnet/api` nếu dùng Testnet3).

> [!NOTE]
> **Các quyết định kỹ thuật đã chốt cho giai đoạn code:**
> 1. **Mạng Testnet mặc định:** Chốt dùng **Testnet4** (`https://mempool.space/testnet4/api`, dự phòng Testnet3 tại `https://mempool.space/testnet/api` cấu hình trong `config.py`). Cả hai đều dùng chung `SelectParams('testnet')`, địa chỉ `m`/`n` (P2PKH) và `2` (P2SH), nhưng Faucet thuộc mạng nào phải dùng đúng API của mạng đó.
> 2. **Lưu trữ trạng thái cục bộ (`wallet_state.json`):** Toàn bộ `WIF`, `address`, `redeem_script.hex()` và `txid` sinh ra từ `task1_keygen.py` / `task2_multisig_gen.py` được lưu tự động vào `wallet_state.json` để các script `spend` tự đọc lại, tránh copy-paste nhầm lẫn.
> 3. **Địa chỉ đích cuối cùng cho Task 2 (`task2_dest_address`):** Tự sinh thêm **1 địa chỉ P2PKH mới tinh** làm đích nhận tBTC khi chi tiêu từ địa chỉ P2SH 2-of-2 (khép kín luồng `Faucet -> Task 1 P2PKH -> Task 2 P2SH -> task2_dest_address`, tuân thủ nguyên tắc không tái sử dụng địa chỉ cũ).

---

## PHẦN 3: KẾ HOẠCH CHI TIẾT TASK 1 — PAY-TO-PUBLIC-KEY-HASH (P2PKH)

> [!NOTE]
> **Yêu cầu Đề bài Task 1 (Mục 4 — [de_Lab02.md](file:///d:/BlockChain/project-2-Blockchain/docs/de_Lab02.md)):**
> * **Mục tiêu:** Tạo một kịch bản Bitcoin cơ bản khóa tiền vào một địa chỉ Testnet bằng **P2PKH**, nạp tiền thật trên mạng thử nghiệm (Lock Funds), rồi viết code Python chi tiêu số tiền đó (Spend Locked Funds).
> * **Đầu ra cần đạt:** Địa chỉ P2PKH (`m...`/`n...`), giao dịch chi tiêu chạy qua `VerifyScript` cục bộ và được xác nhận trên Block Explorer (`TxID` làm bằng chứng cho báo cáo).

Để hiểu và cài đặt trơn tru Task 1, toàn bộ quy trình được chia thành **5 bước nối tiếp theo đúng dòng đời của một giao dịch**. Mọi khái niệm kỹ thuật liên quan được giải thích ngay tại bước nó xuất hiện.

```mermaid
sequenceDiagram
    participant Dev as Script Python (Local)
    participant Faucet as Testnet Faucet
    participant Net as Bitcoin Testnet Node / API

    Dev->>Dev: Bước 1: Sinh Private Key -> Public Key -> Address (m.../n...)
    Dev->>Faucet: Bước 2: Gửi tBTC tới Address (tạo UTXO + scriptPubKey)
    Faucet->>Net: Ghi nhận UTXO (txid, output_index, satoshis)
    Dev->>Net: Truy vấn API lấy thông tin UTXO vừa nhận
    Dev->>Dev: Bước 3: Dựng TxIn (lx(txid), vout) & TxOut (amount - fee)
    Dev->>Dev: Bước 4: Ký SignatureHash(SIGHASH_ALL) -> tạo scriptSig
    Dev->>Dev: Bước 5a: Chạy VerifyScript() mô phỏng trên Stack cục bộ
    Dev->>Net: Bước 5b: Broadcast raw tx hex -> Node xác thực & đưa vào Mempool
```

---

### Bước 1: Sinh cặp khóa và Địa chỉ Testnet P2PKH (`task1_keygen.py`)

Ở bước này, ta tạo ra danh tính để nhận tiền trên mạng Testnet theo chuỗi biến đổi một chiều:

$$\text{Private Key} \xrightarrow{\text{ECDSA secp256k1}} \text{Public Key} \xrightarrow{\text{HASH160}} \text{PubKeyHash} \xrightarrow{\text{Base58Check}} \text{Address}$$

* **Các khái niệm xuất hiện tại bước này:**
  * **`Private Key` (Khóa bí mật) & `WIF`:** Là một số nguyên ngẫu nhiên `32 bytes` (`os.urandom(32)`). Ai giữ số này có toàn quyền tiêu tiền. Để dễ lưu trữ và tránh gõ nhầm, `CBitcoinSecret` mã hóa khóa thô thành định dạng **WIF (*Wallet Import Format*)** — trên Testnet thường bắt đầu bằng chữ `c` (ví dụ: `cNcBUemoNGVRN9fRtxrmtteAPQeWZ399d2REmX1TBjvWpRfNMy91`).
  * **`Public Key` (Khóa công khai):** Được tính từ `Private Key` bằng thuật toán đường cong Elliptic **`secp256k1`** ($K = k \cdot G$). Tính xuôi rất nhanh nhưng không thể tính ngược lại `Private Key`. Dạng nén (*Compressed*) dài `33 bytes` (ví dụ: `03f02889...79dc341a`).
  * **`HASH160` & `PubKeyHash`:** Hàm băm một chiều chạy `SHA-256` rồi đến `RIPEMD-160` lên `Public Key` để rút gọn từ `33 bytes` xuống còn **`20 bytes`** (`bbc1e42a39d05a4cc61752d6963b7f69d09bb27b`). Việc dùng mã băm thay cho `Public Key` gốc giúp địa chỉ ngắn hơn và giấu kín `Public Key` thật cho đến tận lúc tiêu tiền.
  * **`Base58Check` & `Address` (Địa chỉ Bitcoin):** Lấy `PubKeyHash` (`20 bytes`), gắn `1 byte` định danh mạng Testnet P2PKH (`0x6f`) vào đầu và `4 bytes` checksum chống gõ sai vào cuối, rồi mã hóa `Base58` (loại bỏ các ký tự dễ nhầm như `0`, `O`, `I`, `l`) để ra địa chỉ bắt đầu bằng `m` hoặc `n` (ví dụ: `mxdivjAqQSQj4LrAMX1XLQidyfU3pCWeS7`).

---

### Bước 2: Nhận tiền từ Faucet — Tạo `UTXO` và Kịch bản khóa (`scriptPubKey`)

Bạn dùng địa chỉ vừa tạo (`mxdivj...WeS7`) để nhận Testnet BTC (ví dụ `0.001 tBTC`) từ Faucet, sau đó truy vấn API `GET https://mempool.space/testnet4/api/address/<address>/utxo` để lấy thông tin đồng tiền vừa nhận.

* **Cấu trúc JSON trả về từ API UTXO:**
  API trả về một **mảng JSON (`list`)** chứa toàn bộ các UTXO chưa tiêu của địa chỉ đó (nếu chưa có tiền hoặc tiền đã tiêu hết sẽ trả về mảng rỗng `[]`):
  ```json
  [
    {
      "txid": "a1b2c3d4...64_ky_tu_hex...",
      "vout": 0,
      "status": {
        "confirmed": true,
        "block_height": 2814520,
        "block_hash": "00000000...",
        "block_time": 1700000000
      },
      "value": 100000
    }
  ]
  ```
  * **Ý nghĩa từng trường và cách ánh xạ vào code `task1_spend.py`:**
    * `txid`: Mã định danh của giao dịch cũ đã nạp tiền cho bạn $\rightarrow$ truyền vào `txid` (nhớ bọc `lx(txid)`).
    * `vout` (*Vector Output Index*): Chỉ số vị trí của đầu ra trong giao dịch cũ (đánh số từ `0`, `1`, ...). **Ý nghĩa:** Một giao dịch Bitcoin có thể tạo ra **nhiều đầu ra cùng lúc** (ví dụ: đầu ra `0` gửi tiền cho bạn, đầu ra `1` trả tiền thừa về lại cho ví Faucet, hoặc Faucet phát cùng lúc cho 10 người từ `0` đến `9`). Do đó, chỉ biết `txid` là chưa đủ; hệ thống bắt buộc phải dùng cặp `(txid, vout)` để trỏ đúng vào "tờ tiền" thuộc về địa chỉ của bạn $\rightarrow$ truyền vào `output_index`.
    * `value`: Số tiền của UTXO tính bằng **`satoshi`** (`100000` = `0.001 tBTC`) $\rightarrow$ dùng để tính `amount_to_send = value - fee`.
    * `status`: Trạng thái xác nhận của giao dịch trên blockchain, gồm `confirmed` (`true` nếu đã được đào vào block, `false` nếu đang nằm chờ trong `Mempool`), `block_height` (số thứ tự khối chứa giao dịch), `block_hash` (mã băm của khối đó) và `block_time` (mốc thời gian Unix lúc khối được đào). Nên đợi `confirmed: true` hoặc ít nhất đã xuất hiện trong API để chắc chắn Faucet đã phát thành công.

* **Các khái niệm xuất hiện tại bước này:**
  * **`UTXO` (*Unspent Transaction Output*):** Bitcoin không có "số dư tài khoản" gộp chung; tiền của bạn là các đầu ra rời rạc chưa chi tiêu từ các giao dịch trước. Mỗi UTXO được định danh duy nhất bởi **`txid`** (mã giao dịch tạo ra nó) và **`output_index`** (hay `vout`, vị trí đầu ra `0`, `1`... trong giao dịch đó). Mỗi UTXO bắt buộc phải **tiêu hết cả cục** trong 1 lần.
  * **`Satoshi`:** Đơn vị nhỏ nhất của Bitcoin ($1\text{ BTC} = 10^8\text{ satoshis}$). `0.001 tBTC` tương ứng `100,000 satoshis`. Giao thức Bitcoin chỉ dùng số nguyên `satoshi` để tránh sai số dấu phẩy động.
  * **Kịch bản khóa `scriptPubKey` (*Locking Script*):** Khi Faucet gửi tiền vào địa chỉ của bạn, nó đính kèm vào UTXO một "ổ khóa" quy định ai muốn tiêu số tiền này phải chứng minh được mình sở hữu `PubKeyHash` tương ứng. Cấu trúc chính xác của nó là:
    * **Dạng Opcode:** `OP_DUP OP_HASH160 <PubKeyHash> OP_EQUALVERIFY OP_CHECKSIG`
    * **Dạng Byte trên mạng (25 bytes):** `76` (`OP_DUP`) + `a9` (`OP_HASH160`) + `14` (độ dài 20 bytes) + `bbc1e42a...d09bb27b` (`PubKeyHash`) + `88` (`OP_EQUALVERIFY`) + `ac` (`OP_CHECKSIG`).

---

### Bước 3: Dựng cấu trúc giao dịch chi tiêu (`task1_spend.py`)

Ở bước này, ta dựng khung của một đối tượng giao dịch `CMutableTransaction` (lúc này phần chữ ký mở khóa `scriptSig` vẫn còn **rỗng**):

```python
txin = CMutableTxIn(COutPoint(lx(txid), output_index))
txout = CMutableTxOut(amount_to_send, CBitcoinAddress(destination_address).to_scriptPubKey())
tx = CMutableTransaction([txin], [txout])
```

* **Cấu trúc Cây của `Transaction` (Trạng thái trước khi ký):**
  ```text
  Transaction (khung chưa ký)
  ├── nVersion   : 01000000                       (4 bytes)  -> Phiên bản giao dịch = 1
  ├── vin        : Danh sách các đầu vào (Inputs)
  │   ├── TxIn[0]                                          -> UTXO thứ nhất cần tiêu
  │   │   ├── prevout.hash : 1c8a...2d9f          (32 bytes) -> txid đảo ngược (Little-Endian)
  │   │   ├── prevout.n    : 00000000             (4 bytes)  -> Chỉ số vout = 0
  │   │   ├── scriptSig    : <RỖNG>               (0 bytes)  -> Sẽ lắp chữ ký ở Bước 4
  │   │   └── nSequence    : ffffffff             (4 bytes)  -> Hiệu lực ngay, không khóa thời gian
  │   └── (TxIn[1], ... nếu cần gom nhiều UTXO)
  ├── vout       : Danh sách các đầu ra (Outputs)
  │   ├── TxOut[0]                                         -> Tiền gửi cho người nhận
  │   │   ├── nValue       : b882010000000000     (8 bytes)  -> 99,000 satoshis (Little-Endian)
  │   │   └── scriptPubKey : 76a914...88ac        (25 bytes) -> Ổ khóa của người nhận
  │   └── (TxOut[1], ... tùy chọn: đầu ra trả tiền thừa về lại ví mình)
  └── nLockTime  : 00000000                       (4 bytes)  -> Được đào ngay, không đợi block
  ```

* **Giải thích ngắn gọn các thông số trong cây trên:**
  * **`nVersion`:** Phiên bản định dạng giao dịch (`1` = chuẩn cơ bản; `2` = hỗ trợ khóa thời gian tương đối BIP68).
  * **`vin` (`TxIn[0]`, `TxIn[1]`, ...):** Danh sách các UTXO đầu vào mang ra tiêu; nếu 1 tờ tiền không đủ thì phải gom nhiều `TxIn` và mỗi `TxIn[i]` sẽ có `scriptSig` riêng.
  * **`prevout.hash`:** Mã `txid` của giao dịch cũ; bắt buộc dùng `lx(txid)` đảo sang *Little-Endian* vì chuẩn nhị phân Bitcoin lưu ngược với Explorer.
  * **`prevout.n` (`vout`):** Vị trí đầu ra (`0`, `1`, ...) trong giao dịch cũ để trỏ đúng UTXO của bạn.
  * **`scriptSig`:** Ô chứa kịch bản mở khóa (ở Bước 3 để rỗng vì chưa ký).
  * **`nSequence`:** Cờ trạng thái của đầu vào (`0xffffffff` = giao dịch có hiệu lực ngay, bỏ qua cơ chế khóa thời gian).
  * **`vout` (`TxOut[0]`, `TxOut[1]`, ...):** Danh sách các đầu ra nhận tiền; nếu chỉ tiêu một phần UTXO thì phải thêm `TxOut[1]` trả tiền thừa về ví mình, nếu không phần dư thành phí cho thợ đào.
  * **`nValue`:** Số tiền gửi tính bằng `satoshi`; phải chừa lại phần chênh lệch làm phí ($\text{Fee} = \sum \text{Input} - \sum \text{Output}$), ước lượng theo `sat/vByte` từ `GET https://mempool.space/testnet4/api/v1/fees/recommended` (ví dụ P2PKH ~200 bytes $\times$ 5 sat/vB = `1,000 satoshis`).
  * **`scriptPubKey`:** Kịch bản khóa ("ổ khóa") gắn cho người nhận mới.
  * **`nLockTime`:** Mốc thời gian hoặc số block sớm nhất giao dịch được phép đào (`0` = đào ngay lập tức).

---

### Bước 4: Ký giao dịch & Tạo Kịch bản mở khóa (`scriptSig`)

Lúc mới dựng ở Bước 3, ô `TxIn[0].scriptSig` vẫn đang `<RỖNG>`. Ta thực hiện 3 dòng lệnh sau để tạo chữ ký số và lắp "chìa khóa" vào ô trống đó:

```python
sighash = SignatureHash(address.to_scriptPubKey(), tx, 0, SIGHASH_ALL)
sig = private_key.sign(sighash) + bytes([SIGHASH_ALL])
txin.scriptSig = CScript([sig, private_key.pub])
```

* **1. Cấu trúc của chữ ký `sig` (Định dạng DER + cờ `SIGHASH_ALL`, ~72 bytes):**

| Thành phần | Giá trị mẫu | Kích thước | Ý nghĩa |
| :--- | :--- | :---: | :--- |
| Header DER | `30 44` | `2 bytes` | `0x30` = kiểu Sequence; `0x44` = tổng 68 bytes theo sau |
| Tiền tố `r` | `02 20` | `2 bytes` | `0x02` = kiểu số nguyên; `0x20` = dài 32 bytes |
| Giá trị `r` | `a1f8...3c10` | `32 bytes` | Thành phần thứ 1 của chữ ký toán học ECDSA |
| Tiền tố `s` | `02 20` | `2 bytes` | `0x02` = kiểu số nguyên; `0x20` = dài 32 bytes |
| Giá trị `s` | `7c91...9e02` | `32 bytes` | Thành phần thứ 2 của chữ ký toán học ECDSA |
| Cờ ký | `01` | `1 byte` | `SIGHASH_ALL` (khóa cứng toàn bộ Input & Output) |

* **2. Cấu trúc Cây của `Transaction` sau khi ký (Sẵn sàng phát tán — tổng ~225 bytes):**
  ```text
  Transaction (đã ký, tx.serialize().hex() ~ 450 ký tự hex)
  ├── nVersion   : 01000000                       (4 bytes)
  ├── vin[0]
  │   ├── prevout.hash : 1c8a...2d9f              (32 bytes)
  │   ├── prevout.n    : 00000000                 (4 bytes)
  │   ├── scriptSig    : (~107 bytes)             -> ĐÃ ĐƯỢC LẮP ĐẦY Ở BƯỚC NÀY
  │   │   ├── len(sig) : 48                       (1 byte)   -> 0x48 = 72 bytes
  │   │   ├── sig      : 3044...01                (72 bytes) -> Bảng phân rã DER ở trên
  │   │   ├── len(pk)  : 21                       (1 byte)   -> 0x21 = 33 bytes
  │   │   └── pubkey   : 03f02889...79dc341a      (33 bytes) -> Public Key nén ở Bước 1
  │   └── nSequence    : ffffffff                 (4 bytes)
  ├── vout[0]
  │   ├── nValue       : b882010000000000         (8 bytes)
  │   └── scriptPubKey : 76a914...88ac            (25 bytes)
  └── nLockTime  : 00000000                       (4 bytes)
  ```

* **3. Quy trình ký diễn ra như thế nào & Ý nghĩa các thông số:**
  * **Cơ chế ký 3 bước bên dưới 3 dòng lệnh:**
    1. **Tạo bản tóm tắt để ký (`sighash` — `32 bytes`):** Ta không ký trực tiếp lên con số tiền hay lên `tx` đang trống, vì như vậy không gắn kết với ổ khóa cũ. Hàm `SignatureHash` tạo một bản sao tạm của **toàn bộ giao dịch `tx`** (`nVersion` + danh sách `TxIn` + danh sách `TxOut` + `nLockTime`), nhét `address.to_scriptPubKey()` của UTXO cũ vào ô `TxIn[0].scriptSig` đang trống, gắn `4 bytes` cờ `01000000` (`SIGHASH_ALL`) vào cuối, rồi băm **`SHA-256` hai lần** (`Hash256`) **cả bản nháp `tx` đó** để thu được mã băm `sighash` dài `32 bytes`.
    2. **Thực hiện ký `ECDSA`:** Hàm `private_key.sign(sighash)` dùng thuật toán đường cong Elliptic `secp256k1` ký lên `32 bytes` `sighash` đó để sinh ra cặp số `(r, s)` đóng gói theo chuẩn nhị phân **DER**, sau đó nối thêm `1 byte` `0x01` (`SIGHASH_ALL`) ở đuôi tạo thành `sig` hoàn chỉnh.
    3. **Lắp chìa khóa vào `TxIn[0].scriptSig`:** `CScript([sig, private_key.pub])` thay thế bản nháp tạm thời bằng `[sig, pubkey]` thật vào đối tượng `tx`.
  * **Ý nghĩa các thông số mới trong cây:**
    * **`len(sig)` & `len(pk)` (*Push Opcode*):** Trong Bitcoin Script, bất kỳ byte nào từ `0x01` đến `0x4b` (1 đến 75) đều là **lệnh đẩy dữ liệu**, không phải dữ liệu. Do đó `0x48` (= 72) ra lệnh *"đọc 72 bytes tiếp theo (`sig`) đẩy lên Stack"* và `0x21` (= 33) ra lệnh *"đọc 33 bytes tiếp theo (`pubkey`) đẩy lên Stack"*. Nhờ vậy trên cây có 4 dòng nhưng trên `Stack` chỉ nhận đúng **2 phần tử** `[sig, pubkey]`.
    * **`sig`:** Chữ ký `ECDSA` + cờ `SIGHASH_ALL` (`0x01`), cam kết bảo vệ toàn bộ Input và Output khỏi mọi chỉnh sửa trên đường truyền.
    * **`pubkey`:** Khóa công khai nén của ví bạn, dùng để Node băm kiểm tra khớp địa chỉ và xác minh chữ ký `sig`.
    * *(Lưu ý: Nếu có nhiều đầu vào `TxIn[0]`, `TxIn[1]`, ..., cần lặp `SignatureHash(..., tx, i, SIGHASH_ALL)` để ký riêng từng `TxIn[i]`.)*

---

### Bước 5: Kiểm chứng cục bộ (`VerifyScript`), Phát tán lên mạng và Cách Node xác thực

1. **Kiểm chứng cục bộ trước khi gửi mạng:**
   Gọi `VerifyScript(txin.scriptSig, address.to_scriptPubKey(), tx, 0, (SCRIPT_VERIFY_P2SH,))`. Hàm này chạy máy ảo Bitcoin Script ngay trên máy bạn; nếu sai chữ ký hoặc sai khóa, nó báo lỗi ngay mà không cần gửi lên mạng.
   * **Ý nghĩa các tham số:** `0` là chỉ số của đầu vào (`TxIn[0]`) đang cần kiểm tra (vì một giao dịch có thể gom nhiều UTXO làm nhiều đầu vào); `SCRIPT_VERIFY_P2SH` là cờ bật quy tắc kiểm tra chuẩn BIP16 cho kịch bản P2SH (trong Task 2 còn kết hợp thêm cờ `SCRIPT_VERIFY_STRICTENC` để bắt buộc chữ ký `ECDSA` tuân thủ định dạng nhị phân DER nghiêm ngặt theo chuẩn mạng Bitcoin hiện đại).
2. **Phát tán (`broadcast_tx`):**
   Chuyển toàn bộ giao dịch `tx` thành chuỗi nhị phân hex bằng `tx.serialize().hex()` (~225 bytes) và gửi qua `HTTP POST` tới API Testnet (`https://mempool.space/testnet4/api/tx`):
   * **Dữ liệu gửi đi (*Request*):** Phương thức `POST`, `Content-Type: text/plain`, phần thân (*body*) là **nguyên chuỗi hex** của giao dịch (không bọc JSON).
   * **Kết quả trả về (*Response*):**
     * **Thành công (`HTTP 200 OK`):** Trả về một chuỗi văn bản duy nhất dài `64 ký tự hex` — đó chính là **`txid` mới** của giao dịch chi tiêu (được tính bằng `SHA-256(SHA-256(raw_tx))` đảo byte). Bạn dán `txid` này lên `https://mempool.space/testnet4/tx/<txid>` để xem trạng thái.
     * **Thất bại (`HTTP 400 Bad Request`):** Trả về thông báo lỗi trực tiếp từ Bitcoin Core để gỡ lỗi, ví dụ: `min relay fee not met` (phí quá thấp), `bad-txns-inputs-missingorspent` (UTXO không tồn tại hoặc đã tiêu rồi), hoặc `mandatory-script-verify-flag-failed` (sai chữ ký / sai `scriptSig`).
3. **Cách Full Node trên mạng xử lý & thực thi trên `Stack`:**
   * **`Stack` (Ngăn xếp):** Là cấu trúc dữ liệu dạng chồng đĩa **LIFO (*Last-In, First-Out* — Vào sau, Ra trước)**. Bitcoin Script không có biến hay vòng lặp; mọi phép toán đều đẩy vào và rút ra từ đỉnh của `Stack`.
   * Khi nhận giao dịch, Node kiểm tra UTXO `(txid, output_index)` còn tồn tại không (chống chi tiêu kép), kiểm tra `Fee >= min_relay_fee`, rồi **ghép `scriptSig` + `scriptPubKey`** để chạy tuần tự từ trái sang phải trên `Stack`:

| Bước | Thành phần thực thi | Trạng thái Ngăn xếp (Đáy $\rightarrow$ Đỉnh) | Ý nghĩa kiểm tra |
| :---: | :--- | :--- | :--- |
| 1 | `scriptSig`: Đẩy `<sig>` | `[sig]` | Nạp chữ ký của người chi tiêu |
| 2 | `scriptSig`: Đẩy `<Public Key>` | `[sig, PublicKey]` | Nạp khóa công khai tương ứng |
| 3 | `scriptPubKey`: `OP_DUP` | `[sig, PublicKey, PublicKey]` | Nhân bản `PublicKey` (1 bản đem băm đối chiếu địa chỉ, 1 bản giữ lại kiểm chữ ký) |
| 4 | `scriptPubKey`: `OP_HASH160` | `[sig, PublicKey, hash(PublicKey)]` | Băm `PublicKey` vừa nhân bản bằng `SHA-256 + RIPEMD-160` |
| 5 | `scriptPubKey`: Đẩy `<PubKeyHash>` | `[sig, PublicKey, hash(PublicKey), PubKeyHash]` | Nạp `PubKeyHash` (`bbc1e42a...`) nằm sẵn trong ổ khóa UTXO cũ |
| 6 | `scriptPubKey`: `OP_EQUALVERIFY` | `[sig, PublicKey]` | So sánh `hash(PublicKey) == PubKeyHash`; nếu sai -> **từ chối ngay**; nếu khớp -> xóa cả hai |
| 7 | `scriptPubKey`: `OP_CHECKSIG` | `[True]` | Tự tính lại `sighash` của giao dịch và kiểm tra `<sig>` bằng `PublicKey`; đúng -> đẩy `True` |

* **Giải thích các Opcode sử dụng trong Task 1:**
  * **`OP_DUP` (`0x76`):** Lấy phần tử trên đỉnh `Stack`, nhân bản thành 2 bản giống hệt nhau (1 bản đem băm đối chiếu địa chỉ, 1 bản giữ lại để kiểm chữ ký).
  * **`OP_HASH160` (`0xa9`):** Rút phần tử trên đỉnh `Stack`, chạy `SHA-256` rồi chạy tiếp `RIPEMD-160`, sau đó đẩy kết quả `20 bytes` lên lại đỉnh `Stack`.
  * **`OP_EQUALVERIFY` (`0x88`):** Rút 2 phần tử trên đỉnh `Stack` so sánh bằng nhau (`OP_EQUAL`) rồi kiểm tra kết quả phải là `True` (`OP_VERIFY`). Nếu khác nhau -> **dừng và từ chối giao dịch ngay**; nếu bằng nhau -> xóa cả 2 và đi tiếp.
  * **`OP_CHECKSIG` (`0xac`):** Rút `<PublicKey>` và `<sig>` khỏi `Stack`, tự tính lại `sighash` của giao dịch hiện tại và dùng thuật toán `ECDSA` kiểm tra chữ ký. Hợp lệ -> đẩy `True` (`1`) lên `Stack`.

* **Kết thúc:** Đỉnh `Stack` là `True` $\rightarrow$ Node đưa giao dịch vào **`Mempool`** (hàng đợi chờ đào) và lan truyền ra toàn mạng Testnet. Khi thợ đào đóng khối mới, UTXO cũ bị xóa và UTXO mới cho người nhận chính thức có hiệu lực. Lưu lại `txid` mới từ Explorer làm bằng chứng cho báo cáo.

---

## PHẦN 4: KẾ HOẠCH CHI TIẾT TASK 2 — P2SH 2-OF-2 MULTISIGNATURE

> [!NOTE]
> **Yêu cầu Đề bài Task 2 (Mục 5 — [de_Lab02.md](file:///d:/BlockChain/project-2-Blockchain/docs/de_Lab02.md)):**
> * **Mục tiêu:** Tạo một kịch bản đa chữ ký **2-of-2** (yêu cầu đủ 2 trên tổng số 2 chữ ký) bằng cơ chế **P2SH**, nạp tiền vào địa chỉ Multisig (Lock Funds), rồi viết code Python ký đồng thời bằng cả 2 khóa để chi tiêu số tiền đó (Spend Locked Funds).
> * **Đầu ra cần đạt:** 2 cặp khóa, `redeem_script`, địa chỉ P2SH (`2...`), giao dịch chi tiêu chạy qua `VerifyScript` cục bộ và được xác nhận trên Block Explorer (`TxID` làm bằng chứng cho báo cáo).

Toàn bộ Task 2 cũng đi theo **5 bước tuần tự** tương tự Task 1, trong đó các khái niệm về `P2SH`, `redeem_script`, lỗi *off-by-one* của `OP_CHECKMULTISIG` và xác thực 2 pha được lồng ghép giải thích ngay tại bước xuất hiện.

```mermaid
sequenceDiagram
    participant Dev as Script Python (Local)
    participant Faucet as Testnet Faucet / Task 1
    participant Net as Bitcoin Testnet Node / API

    Dev->>Dev: Bước 1: Sinh 2 Private Keys -> 2 Public Keys -> redeem_script -> Address (2...)
    Dev->>Faucet: Bước 2: Gửi tBTC tới Address P2SH (khóa bằng HASH160(redeem_script))
    Faucet->>Net: Tạo UTXO P2SH (txid, vout, satoshis)
    Dev->>Net: Truy vấn API lấy thông tin UTXO P2SH
    Dev->>Dev: Bước 3: Dựng khung tx (lưu ý phí cao hơn P2PKH: ~1,500–2,000 sat)
    Dev->>Dev: Bước 4: Ký sig1 & sig2 trên SignatureHash(redeem_script) -> lắp OP_0 vào scriptSig
    Dev->>Dev: Bước 5a: Chạy VerifyScript(P2SH, STRICTENC) mô phỏng 2 pha cục bộ
    Dev->>Net: Bước 5b: Broadcast raw tx hex (~310–350B) -> Node xác thực 2 pha & đưa vào Mempool
```

---

### Bước 1: Sinh 2 cặp khóa, `redeem_script` và Địa chỉ P2SH (`task2_multisig_gen.py`)

Khác với Task 1 chỉ dùng 1 khóa, ở bước này ta sinh **2 cặp khóa độc lập** (`private_key1`, `private_key2` $\rightarrow$ `public_key1`, `public_key2`), đóng gói thành kịch bản điều kiện `redeem_script` rồi băm nó thành một địa chỉ P2SH:

```python
redeem_script = CScript([OP_2, public_key1, public_key2, OP_2, OP_CHECKMULTISIG])
address = P2SHBitcoinAddress.from_redeemScript(redeem_script)
```

* **`redeem_script` là gì, đọc thế nào & Vai trò ổ khóa thật sự:**
  * **Cách đọc / đánh vần:** `redeem` phiên âm là `/rɪˈdiːm/` (đọc là **"ri-đim"**), nghĩa là *"chuộc lại / giải ngân / mở khóa"*; `redeem_script` đọc là **"ri-đim sờ-críp"** (kịch bản để mở khóa/giải ngân tiền).
  * **Ổ khóa thật sự ở Task 2 chính là `redeem_script`, KHÔNG phải `scriptPubKey`:** Trong Task 1, `scriptPubKey` tự làm ổ khóa luôn. Nhưng trong Task 2 (P2SH), `scriptPubKey` (`OP_HASH160 <hash> OP_EQUAL`) chỉ đóng vai trò cái **"vỏ bọc niêm phong"** giữ mã băm trên blockchain; còn **`redeem_script` (`OP_2 <pk1> <pk2> OP_2 OP_CHECKMULTISIG`) mới là ổ khóa thực sự** quy định điều kiện ai được phép tiêu tiền.
  * **Quyền quyết định số chữ ký tối thiểu (`M-of-N`):** Người tạo kịch bản có toàn quyền chọn ngưỡng **`M`** (số chữ ký tối thiểu) và **`N`** (tổng số khóa công khai, tối đa 15 khóa theo chuẩn P2SH tiêu chuẩn), ví dụ `1-of-2`, `2-of-3`, `3-of-5`, bằng cách thay `OP_M` và `OP_N` tương ứng. Riêng trong **Lab 02 Task 2**, đề bài chỉ định cấu hình **`2-of-2`** (`M = 2`, `N = 2`).

* **Cấu trúc Cây của `redeem_script` (tổng `71 bytes`):**
  ```text
  redeem_script (71 bytes)
  ├── OP_2             : 52                  (1 byte)  -> M = 2 (số chữ ký tối thiểu bắt buộc)
  ├── len(pk1)         : 21                  (1 byte)  -> Push Opcode: đẩy 33 bytes tiếp theo
  ├── public_key1      : 02a1b2...           (33 bytes)-> Khóa công khai nén thứ 1
  ├── len(pk2)         : 21                  (1 byte)  -> Push Opcode: đẩy 33 bytes tiếp theo
  ├── public_key2      : 03c3d4...           (33 bytes)-> Khóa công khai nén thứ 2
  ├── OP_2             : 52                  (1 byte)  -> N = 2 (tổng số khóa công khai trong nhóm)
  └── OP_CHECKMULTISIG : ae                  (1 byte)  -> Lệnh đối chiếu M chữ ký với N khóa
  ```

* **Giải thích các thông số & Opcode trong `redeem_script`:**
  * **`OP_2` đầu (`0x52`) & `M = 2`:**
    * *Tại sao `OP_2` lại có mã hex là `52`?* Vì trong bảng mã lệnh Bitcoin Script, dải `0x01–0x4b` (1 đến 75) đã bị chiếm làm Push Opcode, nên các lệnh hằng số nguyên `OP_1` đến `OP_16` được dời lên dải `0x51–0x60` (`OP_1 = 0x51`, `OP_2 = 0x52`, ..., `OP_16 = 0x60`).
    * *`M = 2` là gì?* Trong chuẩn đa chữ ký tổng quát **`M-of-N Multisig`**, `N` là tổng số người giữ chìa khóa và `M` là ngưỡng số chữ ký tối thiểu bắt buộc để mở khóa (`M <= N`). `OP_2` đầu chính là `M = 2`.
  * **`len(pk1)`, `len(pk2)` (`0x21`):** Push Opcode (= 33), ra lệnh đẩy đúng `33 bytes` của `public_key1` và `public_key2` lên `Stack`.
  * **`OP_2` cuối (`0x52`) & `N = 2`:** Đẩy số nguyên `2` (`N`) lên `Stack`, báo cho máy ảo biết tổng cộng có **2 khóa công khai** tham gia (`2-of-2`).
  * **`OP_CHECKMULTISIG` (`0xae`):** Opcode kiểm tra đa chữ ký — rút `N`, rút `N` khóa công khai, rút `M`, rồi đối chiếu `M` chữ ký nằm bên dưới xem có khớp theo đúng thứ tự không.
  * Hàm `P2SHBitcoinAddress.from_redeemScript(redeem_script)` băm `HASH160(redeem_script)` (`20 bytes`), gắn version byte `0xc4` để tạo ra địa chỉ dạng `2N3oefVeg6stiTb5Kh3ozCSkaqmx91FDbsm`. Lưu lại `private_key1`, `private_key2`, `redeem_script.hex()`, `address`.

---

### Bước 2: Khóa tiền vào Địa chỉ Multisig — Tạo `UTXO` & `scriptPubKey` P2SH

Bạn dùng Testnet Faucet (hoặc chuyển một phần tBTC từ Task 1) gửi vào địa chỉ `2N3o...bsm` vừa tạo, sau đó truy vấn `GET https://mempool.space/testnet4/api/address/<address>/utxo` để lấy `txid`, `vout` và `value` (cấu trúc JSON giống hệt Task 1; nếu soi thêm qua `GET /tx/<txid>`, trường `scriptpubkey_type` sẽ là `"p2sh"`).

* **Cấu trúc Cây của ổ khóa `scriptPubKey` P2SH (chỉ dài `23 bytes` — khác với `25 bytes` của P2PKH):**
  ```text
  scriptPubKey P2SH (23 bytes)
  ├── OP_HASH160       : a9                  (1 byte)  -> Băm phần tử trên đỉnh Stack
  ├── len(scriptHash)  : 14                  (1 byte)  -> Push Opcode: đẩy 20 bytes tiếp theo
  ├── RedeemScriptHash : 74828439...2c91     (20 bytes)-> HASH160(redeem_script)
  └── OP_EQUAL         : 87                  (1 byte)  -> So sánh 2 phần tử trên đỉnh có bằng nhau không
  ```

* **Giải thích các thông số & Opcode trong `scriptPubKey` P2SH:**
  * **`OP_HASH160` (`0xa9`):** Băm phần tử trên đỉnh `Stack` (lúc chi tiêu chính là toàn bộ `redeem_script`) bằng `SHA-256` rồi `RIPEMD-160`.
  * **`len(scriptHash)` (`0x14` = 20):** Push Opcode đẩy `20 bytes` của `RedeemScriptHash` lên `Stack`.
  * **`OP_EQUAL` (`0x87`):** So sánh 2 mã băm xem có bằng nhau không rồi đẩy `True`/`False` lên `Stack`. *(Lưu ý: P2SH dùng `OP_EQUAL` chứ không dùng `OP_EQUALVERIFY` vì sau khi khớp mã băm, máy ảo còn chuyển sang Pha 2 để giải mã và chạy tiếp `redeem_script`).*

---

### Bước 3: Dựng khung giao dịch chi tiêu P2SH (`task2_multisig_spend.py`)

Tương tự Bước 3 của Task 1, ta dựng đối tượng `CMutableTransaction` với `TxIn[0]` trỏ tới `(lx(txid), output_index)` của UTXO P2SH và `TxOut[0]` (cùng `TxOut[1]` trả tiền thừa nếu cần).

* **Cấu trúc Cây của `Transaction P2SH` (Trạng thái trước khi ký):**
  ```text
  Transaction P2SH (khung chưa ký)
  ├── nVersion   : 01000000                       (4 bytes)
  ├── vin[0]
  │   ├── prevout.hash : 3a7f...90e1              (32 bytes) -> txid của UTXO P2SH (Little-Endian)
  │   ├── prevout.n    : 00000000                 (4 bytes)  -> vout = 0
  │   ├── scriptSig    : <RỖNG>                   (0 bytes)  -> Sẽ lắp OP_0 + 2 chữ ký + redeem_script ở Bước 4
  │   └── nSequence    : ffffffff                 (4 bytes)
  ├── vout[0]
  │   ├── nValue       : e07e010000000000         (8 bytes)  -> 98,000 satoshis (đã trừ 2,000 sat phí)
  │   └── scriptPubKey : 76a914...88ac            (25 bytes) -> Ổ khóa của người nhận
  └── nLockTime  : 00000000                       (4 bytes)
  ```

* **Điểm khác biệt về Phí giao dịch (`Transaction Fee`) ở Task 2:**
  * Ở Task 1 (P2PKH), `scriptSig` chỉ nặng `~107 bytes` nên tổng giao dịch ~225 bytes (`fee ~ 1,000 satoshis`).
  * Ở Task 2 (P2SH 2-of-2), `scriptSig` phải gánh **2 chữ ký** (`~144 bytes`) + **toàn bộ `redeem_script`** (`71 bytes`) + `OP_0` $\approx 220\text{ bytes}$, đẩy tổng kích thước giao dịch lên **`~310–350 bytes`**. Do đó cần chừa mức phí cao hơn: **`fee >= 1,500–2,000 satoshis`** (hoặc nhân kích thước `330` với `fastestFee` từ API `fees/recommended`).

---

### Bước 4: Ký đồng thời 2-of-2 & Lắp `scriptSig`

Ta thực hiện ký đồng thời bằng cả 2 khóa bí mật và đóng gói vào `TxIn[0].scriptSig`:

```python
sighash = SignatureHash(redeem_script, tx, 0, SIGHASH_ALL)
sig1 = private_key1.sign(sighash) + bytes([SIGHASH_ALL])
sig2 = private_key2.sign(sighash) + bytes([SIGHASH_ALL])
txin.scriptSig = CScript([OP_0, sig1, sig2, redeem_script])
```

* **1. Quy trình ký 2-of-2 diễn ra như thế nào?**
  1. **Tính chung một `sighash` (`32 bytes`) từ toàn bộ `tx` và `redeem_script`:** Khác với Task 1, hàm `SignatureHash(redeem_script, tx, 0, SIGHASH_ALL)` tạo bản nháp của **toàn bộ giao dịch `tx`** (`nVersion` + `TxIn` + `TxOut` + `nLockTime`), tạm thời chèn **`redeem_script`** (KHÔNG phải `address.to_scriptPubKey()` `a914...87`) vào `TxIn[0].scriptSig` đang trống, gắn `01000000` (`SIGHASH_ALL`) ở cuối rồi băm `Hash256` **cả bản nháp `tx` đó**. **Lý do:** Ở Pha 2 xác thực P2SH, khi chạy đến `OP_CHECKMULTISIG`, máy ảo dùng chính `redeem_script` làm *scriptCode* nền để băm lại toàn bộ giao dịch; nếu ký trên `scriptPubKey` thì `sighash` sẽ lệch hoàn toàn.
  2. **Hai khóa ký độc lập trên cùng `sighash`:** `private_key1` và `private_key2` cùng dùng `ECDSA secp256k1` ký lên chung mã `sighash` đó và gắn `0x01` (`SIGHASH_ALL`) để tạo ra `sig1`, `sig2` (cấu trúc DER ~72 bytes giống bảng DER ở Task 1). *(Ngoài thực tế, 2 người ở 2 máy khác nhau có thể ký độc lập rồi gửi chữ ký cho nhau ghép lại).*
  3. **Đóng gói `scriptSig` theo đúng thứ tự:** Xếp `[OP_0, sig1, sig2, redeem_script]` trong đó `sig1` bắt buộc đứng trước `sig2` để khớp với thứ tự `public_key1`, `public_key2` trong `redeem_script`.

> [!WARNING]
> **Chi tiết sống còn — Lỗi Off-by-one của `OP_CHECKMULTISIG` và quy tắc `OP_0`:**
> Trong mã nguồn Bitcoin Core nguyên thủy, opcode `OP_CHECKMULTISIG` bị một lỗi lập trình lịch sử: khi rút các phần tử khỏi ngăn xếp, nó **pop dư 1 phần tử** ở cuối cùng mà không sử dụng đến. Do không thể sửa trực tiếp opcode (sẽ gây Hard Fork), cộng đồng Bitcoin quy ước `scriptSig` **bắt buộc phải chèn thêm phần tử giả `OP_0` ở đầu danh sách chữ ký**. Nếu thiếu `OP_0`, lệnh `VerifyScript` và mọi node Testnet sẽ từ chối giao dịch (lỗi `NULLDUMMY` theo BIP147).

* **2. Cấu trúc Cây của `Transaction P2SH 2-of-2` sau khi ký (Sẵn sàng phát tán — tổng ~310–350 bytes):**
  ```text
  Transaction P2SH 2-of-2 (đã ký, tx.serialize().hex() ~ 650 ký tự hex)
  ├── nVersion   : 01000000                       (4 bytes)
  ├── vin[0]
  │   ├── prevout.hash : 3a7f...90e1              (32 bytes)
  │   ├── prevout.n    : 00000000                 (4 bytes)
  │   ├── scriptSig    : (~220 bytes)             -> ĐÃ ĐƯỢC LẮP ĐẦY Ở BƯỚC NÀY
  │   │   ├── OP_0         : 00                   (1 byte)   -> Phần tử giả né lỗi off-by-one
  │   │   ├── len(sig1)    : 48                   (1 byte)   -> Push Opcode: đẩy 72 bytes sig1
  │   │   ├── sig1         : 3044...01            (~72 bytes)-> Chữ ký private_key1 + 0x01
  │   │   ├── len(sig2)    : 48                   (1 byte)   -> Push Opcode: đẩy 72 bytes sig2
  │   │   ├── sig2         : 3045...01            (~72 bytes)-> Chữ ký private_key2 + 0x01
  │   │   ├── len(redeem)  : 47                   (1 byte)   -> Push Opcode: đẩy 71 bytes tiếp theo
  │   │   └── redeem_script: 5221...52ae          (71 bytes) -> Kịch bản gốc ở Bước 1
  │   └── nSequence    : ffffffff                 (4 bytes)
  ├── vout[0]
  │   ├── nValue       : e07e010000000000         (8 bytes)  -> 98,000 satoshis
  │   └── scriptPubKey : 76a914...88ac            (25 bytes) -> Ổ khóa của người nhận
  └── nLockTime  : 00000000                       (4 bytes)
  ```

* **3. Giải thích các thông số & Opcode mới trong `scriptSig`:**
  * **`OP_0` (`0x00`):** Opcode đẩy một mảng rỗng (giá trị `0`) lên đáy `Stack` làm phần tử thế mạng cho lỗi pop dư của `OP_CHECKMULTISIG`.
  * **`len(sig1)` / `len(sig2)` (`0x48`):** Push Opcode báo độ dài từng chữ ký DER (`~72 bytes`) để máy ảo cắt đúng phần tử đẩy lên `Stack`.
  * **`sig1`, `sig2`:** Hai chữ ký `ECDSA + SIGHASH_ALL` ký trên cùng `sighash`; nếu đảo ngược `[OP_0, sig2, sig1, redeem_script]` sẽ bị từ chối.
  * **`len(redeem)` (`0x47` = 71):** Vì `redeem_script` của `2-of-2` dài `71 bytes` ($\le 75$ bytes), `python-bitcoinlib` dùng ngay Push Opcode 1-byte `0x47` để đẩy toàn bộ `redeem_script` lên `Stack` như **1 khối dữ liệu duy nhất**. *(Lưu ý: nếu dùng multisig 3 khóa trở lên làm `redeem_script` dài `76–255 bytes`, thư viện mới tự động chuyển sang dùng `OP_PUSHDATA1` `0x4c` + 1 byte độ dài).*
  * **`redeem_script`:** Kịch bản gốc ở Bước 1, được công bố lần đầu tiên vào lúc chi tiêu.

---

### Bước 5: Kiểm chứng cục bộ (`VerifyScript`), Broadcast & Cách Node xác thực 2 Pha

1. **Kiểm chứng cục bộ trước khi gửi mạng:**
   Gọi `VerifyScript(txin.scriptSig, address.to_scriptPubKey(), tx, 0, (SCRIPT_VERIFY_P2SH, SCRIPT_VERIFY_STRICTENC))`.
   * Cờ `SCRIPT_VERIFY_P2SH` bật chế độ xác thực 2 pha chuẩn BIP16; cờ `SCRIPT_VERIFY_STRICTENC` bắt buộc chữ ký `ECDSA` tuân thủ chuẩn DER nghiêm ngặt theo quy tắc mạng Bitcoin hiện đại.
2. **Phát tán (`broadcast_tx`):**
   Tuần tự hóa `tx.serialize().hex()` (`~310–350 bytes`) và gửi qua `HTTP POST https://mempool.space/testnet4/api/tx` (`Content-Type: text/plain`, cùng cơ chế Request/Response như Task 1).
3. **Cách Full Node xác thực P2SH theo 2 Pha trên `Stack`:**
   Sau khi kiểm tra UTXO tồn tại và `Fee >= min_relay_fee`, Node thực thi kịch bản theo **2 pha bắt buộc**:

| Pha | Thành phần thực thi | Trạng thái Ngăn xếp (Đáy $\rightarrow$ Đỉnh) | Ý nghĩa kiểm tra |
| :---: | :--- | :--- | :--- |
| **1** | `scriptSig`: Đẩy `OP_0`, `sig1`, `sig2`, `redeem_script` | `[0, sig1, sig2, redeem_script]` | Nạp phần tử giả `OP_0`, 2 chữ ký và toàn bộ `redeem_script` gốc |
| **1** | `scriptPubKey`: `OP_HASH160` | `[0, sig1, sig2, hash(redeem_script)]` | Băm `redeem_script` trên đỉnh Stack |
| **1** | `scriptPubKey`: Đẩy `<RedeemScriptHash>` & `OP_EQUAL` | `[0, sig1, sig2, True]` $\rightarrow$ `[0, sig1, sig2]` | So khớp 2 mã băm; nếu `True`, bộ máy P2SH pop bỏ `True` rồi chuyển sang Pha 2 |
| **2** | Giải mã `redeem_script`: `OP_2 <pk1> <pk2> OP_2` | `[0, sig1, sig2, 2, pk1, pk2, 2]` | Nạp `M=2`, 2 khóa công khai `pk1`, `pk2` và `N=2` |
| **2** | `redeem_script`: `OP_CHECKMULTISIG` | `[True]` | Kiểm tra `sig1` khớp `pk1`, `sig2` khớp `pk2` (và pop bỏ `OP_0` ở đáy); đúng hết -> đẩy `True` |

4. **Cơ chế kiểm tra chống giả mạo của Node đằng sau Bảng xác thực 2 Pha:**
   * **Chống tráo kịch bản (`OP_HASH160` + `OP_EQUAL` ở Pha 1):** Node tự băm `redeem_script` do người gửi nộp lên và đối chiếu với `RedeemScriptHash` (`20 bytes`) nằm cứng trong UTXO cũ trên blockchain. Nhờ tính kháng va chạm của `HASH160`, kẻ tấn công không thể tự tạo `redeem_script` giả gắn khóa của hắn để thay thế.
   * **Chống sửa đổi nội dung giao dịch (Tự tính `sighash_node` của toàn bộ `tx`):** Trong giao dịch gửi lên mạng hoàn toàn **không chứa `sighash`**. Khi chạy `OP_CHECKMULTISIG`, Node nhận `tx` và tự tay băm `Hash256` lại **toàn bộ cấu trúc `tx`** (`nVersion` + `TxIn` + `TxOut` + `nLockTime`, chèn tạm `redeem_script` và gắn `01000000` của `SIGHASH_ALL`) để tái tạo `sighash_node` (`32 bytes`). Chỉ cần kẻ xấu sửa `1 satoshi` ở `nValue` hay đổi `1 ký tự` địa chỉ nhận ở `TxOut`, `sighash_node` sẽ lệch hoàn toàn và cả hai chữ ký đều vô hiệu.
   * **Chống giả mạo chữ ký, thiếu chữ ký & Chi tiêu kép (`ECDSA_Verify` + `UTXO Set`):**
     * `OP_CHECKMULTISIG` chạy hàm xác minh `ECDSA_Verify(pubkey, sighash_node, (r, s))` trên đường cong `secp256k1` (kiểm tra phép toán có khớp thành phần `r` trong chữ ký hay không) cho cả `sig1`, `sig2` với `public_key1`, `public_key2`, đồng thời bắt buộc đủ `M = 2` chữ ký từ 2 khóa khác nhau và đúng thứ tự (`sig1` trước `sig2`).
     * Trước khi chạy Script, Node đã tra cứu `(prevout.hash, prevout.n)` trong `UTXO Set` để chặn tấn công phát lại (*Replay Attack*) / chi tiêu kép (*Double-Spend*); và vì `txid` của UTXO cũ nằm bên trong `sighash_node`, chữ ký của lần tiêu này không thể đem gắn sang một UTXO khác.

* **Kết thúc:** Đỉnh `Stack` là `True` $\rightarrow$ Node đưa giao dịch vào `Mempool`, API trả về `txid` mới (`HTTP 200 OK`). Kiểm tra `txid` trên Explorer và lưu ảnh làm bằng chứng cho báo cáo.

---

## PHẦN 5: KẾ HOẠCH CHI TIẾT TASK 3 — PHÂN TÍCH BẢO MẬT, ĐÁNH GIÁ & VIẾT BÁO CÁO

> [!NOTE]
> **Yêu cầu Đề bài Task 3 (Mục 6 & Mục 7 — [de_Lab02.md](file:///d:/BlockChain/project-2-Blockchain/docs/de_Lab02.md)):**
> * **Mục tiêu:** Phân tích hệ quả bảo mật, các ứng dụng thực tiễn, ưu điểm và hạn chế của Bitcoin Script (qua trải nghiệm ở Task 1 & Task 2).
> * **Đầu ra cần đạt:** Tệp `Report.pdf` ($\le 15$ trang, trang đơn, font 12pt, **không chèn source code**) chứa đủ 9 nội dung quy định, đóng gói cùng thư mục `Code/` thành `<Group's ID>.zip`.

### 5.1 Khung Phân tích Chuyên sâu cho Phần Báo cáo

Phần này trả lời trực diện **Mục 6 (Task 3)** của đề bài, tập trung vào chiều sâu kỹ thuật thay vì liệt kê bề mặt:

#### 1. So sánh Hệ quả Bảo mật (Security Implications): P2PKH vs. 2-of-2 Multisig
* **Điểm lỗi đơn (*Single Point of Failure*):** Trong P2PKH, toàn bộ quyền kiểm soát tài sản phụ thuộc vào **một** `private_key` duy nhất. Nếu lộ khóa $\rightarrow$ mất tiền; nếu mất khóa $\rightarrow$ mất tiền.
* **Kiểm soát đồng thuận (*Joint Control*) và Rủi ro mất khóa ở `2-of-2`:**
  * *Ưu điểm bảo mật:* Kẻ tấn công chiếm được 1 thiết bị (1 khóa) vẫn **không thể** chi tiêu tiền.
  * *Rủi ro vận hành:* Chỉ cần 1 trong 2 bên làm mất khóa (hoặc không hợp tác ký), UTXO bị khóa vĩnh viễn trên blockchain không thể khôi phục. Đây là lý do thực tế thường nâng cấp từ `2-of-2` lên `2-of-3` (thêm 1 bên trọng tài / khóa dự phòng lạnh).
* **Quyền riêng tư & Tái sử dụng địa chỉ:** Với cả P2PKH và P2SH, trước khi chi tiêu, `Public Key` và `redeemScript` được giấu sau lớp băm `HASH160`. Ngay khi chi tiêu lần đầu, chúng bị công khai vĩnh viễn trên sổ cái $\rightarrow$ không nên tái sử dụng địa chỉ cũ cho các giao dịch nhận tiền về sau.

#### 2. Trường hợp Ứng dụng Thực tiễn (Practical Use Cases)
* **P2PKH:** Giao dịch thanh toán cá nhân hàng ngày giữa hai người dùng trên ví đơn.
* **2-of-2 Multisig:**
  * **Xác thực hai yếu tố (*2FA Wallet*):** Một khóa lưu trên điện thoại/laptop, một khóa lưu trên ví phần cứng (Hardware Wallet) hoặc máy chủ bảo mật.
  * **Kênh thanh toán Layer 2 (Lightning Network):** Kênh giao dịch hai chiều bắt đầu bằng một *Funding Transaction* khóa tiền vào địa chỉ **2-of-2 Multisig** giữa Alice và Bob; mọi cập nhật trạng thái off-chain đều cần sự đồng thuận chữ ký của cả hai bên.
  * **Tài khoản đồng sở hữu doanh nghiệp:** Yêu cầu cả Giám đốc và Kế toán trưởng cùng ký duyệt mới được giải ngân.

#### 3. Ưu điểm và Hạn chế của Bitcoin Script
| Khía cạnh | Ưu điểm (Advantages) | Hạn chế (Limitations) |
| :--- | :--- | :--- |
| **Tính tất định & An toàn** | **Non-Turing-complete** (không có vòng lặp vô hạn, không đệ quy) giúp loại bỏ hoàn toàn nguy cơ treo máy (*Halting Problem*) và tấn công DoS lên các nút mạng, không cần cơ chế Gas phức tạp như EVM. | Không thể viết các hợp đồng thông minh có trạng thái phức tạp, vòng lặp duyệt mảng hay logic tài chính phi tuyến (AMM, Lending) trực tiếp trên Script. |
| **Mô hình thực thi** | **Stateless & Stack-based**: việc xác thực mỗi UTXO độc lập hoàn toàn với các giao dịch khác, dễ kiểm chứng song song. | Không có khả năng đọc trạng thái toàn cục (*Global State*) hay giao tiếp giữa các hợp đồng như trên Ethereum. |
| **Khả năng mở rộng** | Tách biệt rõ ràng dữ liệu khóa và dữ liệu mở khóa; hỗ trợ P2SH giúp che giấu logic phức tạp sau mã băm `20 bytes`. | Kích thước script và chữ ký bị giới hạn chặt (ví dụ: giới hạn số lượng khóa công khai tối đa trong `OP_CHECKMULTISIG`, kích thước `redeemScript` tối đa `520 bytes` trên P2SH chuẩn). |

### 5.2 Dàn ý `Report.pdf` & Checklist Tuân thủ Quy định Nộp bài (Mục 7)

#### 1. Gợi ý Dàn ý Bố cục `Report.pdf` (Tối đa 15 trang, Font 12pt, Single Page)
Để trình bày mạch lạc và không bị vượt quá giới hạn 15 trang, phân bổ báo cáo theo 6 chương chuẩn:
* **Trang 1 — Thông tin nhóm & Cấu trúc đồ án:** Danh sách thành viên, phân công công việc, sơ đồ cây thư mục `Code/` và mô tả vai trò từng file (không dán code).
* **Trang 2–3 — Kiến trúc tổng thể & Thiết kế hệ thống:** Giải thích mô hình UTXO, máy ảo Stack Bitcoin Script, cách ánh xạ các hàm helper (`tx_helpers.py`) và luồng tương tác giữa script cục bộ với Testnet API.
* **Trang 4–6 — Hiện thực Task 1 (P2PKH):** Sơ đồ tuần tự, cấu trúc `scriptPubKey` & `scriptSig`, bảng trạng thái Stack, bảng tham số giao dịch thực tế (`Address`, `TxID` nạp, `TxID` chi tiêu, `Fee`) và ảnh chụp xác nhận trên Block Explorer.
* **Trang 7–9 — Hiện thực Task 2 (P2SH 2-of-2 Multisig):** Sơ đồ 2 pha xác thực P2SH, cấu trúc `redeem_script` & `scriptSig` (nhấn mạnh `OP_0` và thứ tự chữ ký), bảng tham số thực tế và ảnh chụp xác nhận trên Explorer.
* **Trang 10–12 — Task 3 (Phân tích Bảo mật, Ứng dụng & Đánh giá Bitcoin Script):** Nội dung phân tích ở Mục 5.1 và kết quả kiểm thử âm tính (`Negative Testing`) ở Mục 6.2.
* **Trang 13–14 — Khó khăn, Bài học kinh nghiệm & Tài liệu tham khảo:** Trình bày các lỗi đã gặp (`lx(txid)`, `OP_0`, `SelectParams('testnet')`, Faucet rate-limit), bài học rút ra và trích dẫn đầy đủ các link/sách tham khảo.

#### 2. Checklist Rà soát Trước khi Nén `<Group's ID>.zip`
Trước khi nén file nộp bài `<Group's ID>.zip`, bắt buộc rà soát toàn bộ danh sách kiểm tra sau để tránh bị **0 điểm** do sai quy cách:

* [ ] **Cấu trúc thư mục:** Thư mục gốc đặt đúng tên `<Group's ID>`, bên trong có thư mục `Code/` chứa toàn bộ mã nguồn và tệp `Report.pdf`.
* [ ] **Định dạng `Report.pdf`:** Tối đa **15 trang**, trình bày **single page** (1 cột/trang đơn), cỡ chữ **12pt**, viết bằng tiếng Việt hoặc tiếng Anh thống nhất.
* [ ] **Quy tắc CẤM chèn mã nguồn:** Tuyệt đối **KHÔNG dán source code** vào trong `Report.pdf`. Thay vào đó, trình bày bằng sơ đồ luồng hoạt động (*Sequence / Flowchart*), giải thích các hàm/thành phần chính, bảng tham số giao dịch và ảnh chụp màn hình bằng chứng (`TxID`, kết quả trên Block Explorer).
* [ ] **Đủ 9 nội dung bắt buộc trong báo cáo (theo đúng Mục 7 đề bài):**
  1. Thông tin các thành viên trong nhóm.
  2. Cấu trúc đồ án (`Project structure`).
  3. Các ghi chú/nhận xét về thiết kế hoặc cài đặt (ví dụ: cách tự xây dựng `tx_helpers.py`, kiểm chứng cục bộ bằng `VerifyScript`).
  4. Trích dẫn đầy đủ toàn bộ các đường dẫn (links) và sách tham khảo liên quan.
  5. Tuyệt đối **KHÔNG chèn mã nguồn** vào trong báo cáo.
  6. Mô tả chi tiết cách hệ thống vận hành, luồng xử lý, các thành phần chính và tương tác giữa chúng.
  7. Các khó khăn gặp phải (kỹ thuật: `OP_0` dummy byte, `lx(txid)` Little-Endian, `SelectParams('testnet')`; hậu cần: Faucet rate-limit) và cách khắc phục.
  8. Bài học kinh nghiệm và sự đóng góp vào phát triển bản thân.
  9. Ngôn ngữ trình bày nhất quán bằng **tiếng Việt** hoặc **tiếng Anh**.
* [ ] **Kiểm tra đạo văn:** Toàn bộ nội dung báo cáo và code tự viết/chỉnh sửa rõ ràng, có trích dẫn nguồn tham khảo đầy đủ.

---

## PHẦN 6: LỘ TRÌNH THỰC HIỆN VÀ KỊCH BẢN KIỂM THỬ

### 6.1 Lộ trình Triển khai (Milestones)

| Giai đoạn | Công việc chính | Sản phẩm đầu ra (`Deliverable`) | Tiêu chí hoàn thành (`Definition of Done`) |
| :---: | :--- | :--- | :--- |
| **M0** | Cài đặt Python, `python-bitcoinlib`, `requests`; dựng `config.py` và `tx_helpers.py` | Bộ khung dự án `Code/` | Import thành công trên mạng `testnet`, gọi API kiểm tra UTXO hoạt động. |
| **M1** | Hiện thực & chạy **Task 1** (`task1_keygen.py`, `task1_spend.py`) | Địa chỉ P2PKH + `TxID` chi tiêu trên Testnet | `VerifyScript` cục bộ trả về `PASS`; giao dịch chi tiêu được xác nhận trên Block Explorer. |
| **M2** | Hiện thực & chạy **Task 2** (`task2_multisig_gen.py`, `task2_multisig_spend.py`) | Địa chỉ P2SH `2...` + `redeemScript` + `TxID` chi tiêu | `VerifyScript` cục bộ trả về `PASS`; giao dịch 2-of-2 được xác nhận trên Block Explorer. |
| **M3** | Viết bộ kiểm thử âm tính (`test_local_scripts.py`) | Kết quả unit test cục bộ | Chứng minh script **từ chối** khi thiếu `OP_0`, sai chữ ký, hoặc đảo thứ tự `sig1`/`sig2`. |
| **M4** | Hoàn thiện **Task 3** & biên soạn `Report.pdf` ($\le 15$ trang, 12pt) | `Report.pdf` + `<Group_ID>.zip` | Đủ 9 mục quy định, không chứa source code, nén đúng cấu trúc nộp bài. |

### 6.2 Kịch bản Kiểm thử Cục bộ (`Negative Testing`) nên thực hiện để Hiểu sâu & Bảo vệ Vấn đáp

Ngoài việc chạy thành công các giao dịch trên Testnet, nên viết thêm các ca kiểm thử cục bộ bằng `VerifyScript` (không tốn phí mạng) để kiểm chứng trực tiếp lý thuyết:

| Mã Ca | Kịch bản kiểm thử | Điều kiện đầu vào (`scriptSig`) | Kết quả kỳ vọng (`VerifyScript`) | Ý nghĩa chứng minh |
| :---: | :--- | :--- | :--- | :--- |
| **TC-01** | P2PKH & P2SH hợp lệ | Đủ chữ ký đúng thứ tự + `OP_0` (với P2SH) | **PASS** (đỉnh Stack = `True`) | Xác nhận logic ký và đóng gói chuẩn xác 100%. |
| **TC-02** | Thiếu `OP_0` trong P2SH 2-of-2 | `[sig1, sig2, redeem_script]` (bỏ `OP_0`) | **FAIL** (`NULLDUMMY` / thiếu phần tử Stack) | Chứng minh thực nghiệm lỗi *off-by-one* của `OP_CHECKMULTISIG`. |
| **TC-03** | Sai thứ tự chữ ký trong P2SH | `[OP_0, sig2, sig1, redeem_script]` | **FAIL** (`SCRIPT_ERR_EVAL_FALSE`) | Chứng minh chữ ký phải xếp đúng thứ tự `public_key1`, `public_key2`. |
| **TC-04** | Thiếu chữ ký (`1-of-2`) | `[OP_0, sig1, redeem_script]` | **FAIL** (không đủ `M=2` chữ ký) | Chứng minh cơ chế kiểm soát đồng thuận `2-of-2` không thể tiêu bằng 1 khóa. |
