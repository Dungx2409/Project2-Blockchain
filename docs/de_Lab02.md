# KHÓA HỌC BLOCKCHAIN | 2026 — KHOA CÔNG NGHỆ TRI THỨC (KNOWLEDGE ENGINEERING DEPARTMENT)
# BÀI TẬP THỰC HÀNH SỐ 2 (LAB 02): TÌM HIỂU NGÔN NGỮ KỊCH BẢN CỦA BITCOIN (UNDERSTANDING BITCOIN'S SCRIPTING LANGUAGE)

> Tài liệu này dịch sát nghĩa, đầy đủ và trung thực 100% nội dung từ đề bài gốc [Lab 02.pdf](file:///d:/BlockChain/project-2-Blockchain/Lab%2002.pdf) (6 trang), giữ nguyên mọi ý nhỏ, mã nguồn minh họa và quy định nộp bài.

---

## 1. Mục tiêu (Objective)

Mục tiêu của bài thực hành này là giúp sinh viên hiểu sâu hơn về **Bitcoin Script** và cách thức ngôn ngữ này vận hành bên trong mạng lưới Bitcoin.

---

## 2. Kiến thức nền tảng (Prerequisites)

### 2.1 Giới thiệu về Bitcoin và Bitcoin Script (Introduction to Bitcoin and Bitcoin Script)

Bitcoin là một loại tiền kỹ thuật số phi tập trung cho phép thực hiện các giao dịch ngang hàng (peer-to-peer) mà không cần đến các bên trung gian như ngân hàng. Hệ thống vận hành trên một sổ cái phân tán gọi là **blockchain**, nơi ghi lại toàn bộ các giao dịch một cách an toàn và minh bạch. Một trong những tính năng cốt lõi của Bitcoin là ngôn ngữ kịch bản của nó, được gọi là **Bitcoin Script**, đóng vai trò then chốt trong việc định nghĩa các quy tắc để chi tiêu bitcoin.

* **Địa chỉ Bitcoin (Bitcoin Addresses):** Địa chỉ Bitcoin được dùng để nhận và gửi bitcoin. Chúng được suy xuất (derived) từ khóa công khai (public keys), và đến lượt mình, khóa công khai lại được suy xuất từ khóa bí mật (private keys). Một địa chỉ Bitcoin điển hình là một chuỗi dài gồm các ký tự chữ và số (alphanumeric), đóng vai trò là đích đến để nhận tiền.
* **Giao dịch Bitcoin (Bitcoin Transactions):** Giao dịch Bitcoin là những khối xây dựng nền tảng (fundamental building blocks) của mạng lưới Bitcoin. Mỗi giao dịch bao gồm các đầu vào (**inputs**) và các đầu ra (**outputs**). Các đầu vào tham chiếu đến các đầu ra giao dịch chưa được chi tiêu (**UTXOs – Unspent Transaction Outputs**) từ những giao dịch trước đó và cung cấp nguồn tiền cần thiết cho giao dịch mới. Các đầu ra chỉ định địa chỉ đích nhận và số lượng tiền được chuyển.
* **Bitcoin Script:** Bitcoin Script là một ngôn ngữ lập trình dựa trên ngăn xếp (**stack-based**), không hoàn chỉnh Turing (**non-Turing-complete**), được dùng để định nghĩa các điều kiện chi tiêu cho giao dịch Bitcoin. Nó bao gồm một tập hợp các mã lệnh (**opcodes**) thực hiện nhiều phép toán khác nhau trên ngăn xếp dữ liệu (data stack). Bitcoin Script được nhúng vào trong các đầu ra giao dịch và được các nút (nodes) trên mạng lưới đánh giá (evaluate) để xác định xem một giao dịch có hợp lệ hay không.

---

### 2.2 Hướng dẫn cơ bản: Tìm hiểu về Bitcoin Script (Tutorial: Understanding Bitcoin Script Basics)

Trong bài thực hành này, chúng ta sẽ khám phá Bitcoin Script và vai trò của nó trong việc tạo ra các điều kiện chi tiêu an toàn và có thể tùy biến cho các giao dịch Bitcoin. Trước khi đi sâu vào các nhiệm vụ, hãy cùng điểm qua một số kiến thức cơ bản về Bitcoin Script.

#### Các mã lệnh của Bitcoin Script (Bitcoin Script Opcodes)
Bitcoin Script sử dụng nhiều mã lệnh khác nhau để thực hiện các thao tác trên ngăn xếp dữ liệu. Dưới đây là một số mã lệnh thiết yếu của Bitcoin Script:

* `OP_DUP`: Nhân bản phần tử nằm trên đỉnh của ngăn xếp (top item on the stack).
* `OP_HASH160`: Áp dụng hàm băm `SHA-256` theo sau bởi hàm băm `RIPEMD-160` lên phần tử nằm trên đỉnh ngăn xếp.
* `OP_EQUALVERIFY`: So sánh hai phần tử trên đỉnh ngăn xếp xem có bằng nhau không và báo lỗi (fail) nếu chúng không bằng nhau.
* `OP_CHECKSIG`: Kiểm tra chữ ký số (signature) đối chiếu với khóa công khai (public key) và báo lỗi nếu không hợp lệ.
* `OP_CHECKMULTISIG`: Kiểm tra nhiều chữ ký số đối chiếu với nhiều khóa công khai.
* `OP_CHECKLOCKTIMEVERIFY`: Kiểm tra xem thời gian khóa (locktime) của giao dịch đã đạt tới hay chưa.

#### Tạo lập Bitcoin Script (Creating Bitcoin Script)
Bitcoin Script thường được sử dụng trong hai loại giao dịch chính: **Pay-to-Public-Key-Hash (P2PKH)** và **Pay-to-Script-Hash (P2SH)**. Kịch bản P2PKH khóa tiền vào một khóa công khai duy nhất, trong khi kịch bản P2SH cho phép các điều kiện chi tiêu phức tạp hơn thông qua việc sử dụng mã băm của kịch bản (script hash).

Trong phần hướng dẫn này, chúng ta sẽ tập trung vào việc tạo một kịch bản P2PKH đơn giản để khóa và mở khóa tiền.

#### Ví dụ về kịch bản P2PKH (P2PKH Script Example)
Dưới đây là một ví dụ về kịch bản P2PKH viết bằng ngôn ngữ Python; đoạn script này tạo ra một khóa bí mật ngẫu nhiên, suy xuất khóa công khai và tính toán địa chỉ Bitcoin tương ứng:

```python
# P2PKH Script
from bitcoin import *
from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress

# Generate a random private key
private_key = CBitcoinSecret.from_secret_bytes(os.urandom(32))

# Derive the public key and Bitcoin address
public_key = private_key.pub
address = P2PKHBitcoinAddress.from_pubkey(public_key)

print("Private Key:", private_key)
print("Public Key:", public_key.hex())
print("Bitcoin Address:", address)
```

Bây giờ bạn đã có hiểu biết cơ bản về Bitcoin và Bitcoin Script, hãy cùng chuyển sang các nhiệm vụ của bài thực hành.

---

## 3. Công cụ và Tài nguyên (Tools and Resources)

Bạn sẽ cần các công cụ và tài nguyên sau đây cho bài thực hành này:

* Một ví Bitcoin Testnet (dùng cho mục đích kiểm thử).
* Tài liệu hướng dẫn và các ví dụ về Bitcoin Script (được cung cấp làm tài liệu tham khảo).
* Một trình soạn thảo mã nguồn và môi trường phát triển (ví dụ: Python, JavaScript, hoặc bất kỳ ngôn ngữ nào bạn chọn).
* Quyền truy cập vào một vòi phát Bitcoin Testnet (**Bitcoin testnet faucet**) để nhận testnet BTC.

---

## 4. Nhiệm vụ 1: Thực thi Kịch bản Cơ bản (Task 1: Basic Script Execution)

### 4.1 Giới thiệu (Introduction)
Trong nhiệm vụ này, chúng ta sẽ bắt đầu bằng việc giải thích cấu trúc nền tảng của giao dịch Bitcoin và cách các kịch bản (scripts) được dùng để khóa và mở khóa tiền.

### 4.2 Nhiệm vụ (Task)
Nhiệm vụ đầu tiên của bạn là tạo một kịch bản Bitcoin đơn giản để khóa tiền vào một địa chỉ cụ thể bằng cách sử dụng kịch bản **Pay-to-Public-Key-Hash (P2PKH)**. Bạn sẽ được cung cấp một địa chỉ testnet (hoặc tự tạo/sử dụng địa chỉ testnet).

### 4.3 Yêu cầu (Requirements)

* **Tạo một kịch bản P2PKH (Create a P2PKH Script):** Trong Python, bạn có thể tạo một kịch bản P2PKH như sau:

```python
# P2PKH Script
from bitcoin import *
from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress

# Generate a random private key
private_key = CBitcoinSecret.from_secret_bytes(os.urandom(32))

# Derive the public key and Bitcoin address
public_key = private_key.pub
address = P2PKHBitcoinAddress.from_pubkey(public_key)

print("Private Key:", private_key)
print("Public Key:", public_key.hex())
print("Bitcoin Address:", address)
```

* **Khóa tiền (Lock Funds):** Sử dụng một **Bitcoin testnet faucet** để gửi testnet BTC tới địa chỉ Bitcoin vừa được tạo.

* **Chi tiêu số tiền đã khóa (Spend Locked Funds):** Viết một đoạn mã Python để chi tiêu số tiền đã khóa:

```python
# Spend Locked Funds
from bitcoin import *
from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress

# Private key and Bitcoin address from the previous step
private_key = CBitcoinSecret.from_secret_bytes(...)
address = P2PKHBitcoinAddress.from_pubkey(...)

# Create a transaction input (UTXO)
txid = '...' # Transaction ID of the UTXO you want to spend
output_index = ... # Index of the output in the transaction
txin = create_txin(txid, output_index)

# Create a transaction output to the desired destination
destination_address = '...' # Recipient's address
amount_to_send = ... # Amount to send in satoshis
txout = create_txout(amount_to_send, destination_address)

# Create the transaction
tx = create_signed_transaction([txin], [txout], [private_key])

# Broadcast the transaction
broadcast_tx(tx)
```

### 4.4 Đánh giá (Evaluation)
Mã nguồn của bạn sẽ được đánh giá để kiểm tra xem nó có khóa và mở khóa tiền thành công hay không. Chúng ta sẽ thảo luận về các kết quả đạt được và bất kỳ vấn đề nào bạn gặp phải trong quá trình thực hiện.

---

## 5. Nhiệm vụ 2: Giao dịch Đa chữ ký (Task 2: Multisignature Transactions)

### 5.1 Giới thiệu (Introduction)
Trong nhiệm vụ này, chúng ta sẽ giới thiệu khái niệm về các kịch bản đa chữ ký (**multisignature / multisig scripts**) và các trường hợp ứng dụng của chúng trong Bitcoin.

### 5.2 Nhiệm vụ (Task)
Nhiệm vụ thứ hai của bạn là tạo một kịch bản đa chữ ký **2-of-2** (yêu cầu đủ 2 trên tổng số 2 chữ ký) sử dụng các khóa công khai được cung cấp (hoặc tự sinh).

### 5.3 Yêu cầu (Requirements)

* **Tạo một kịch bản Multisig 2-of-2 (Create a 2-of-2 Multisig Script):** Viết các đoạn mã để tạo một địa chỉ multisig 2-of-2, khóa tiền vào địa chỉ đó, và sau đó chi tiêu số tiền ấy.

```python
# 2-of-2 Multisig Script
from bitcoin import *
from bitcoin.wallet import CBitcoinSecret, P2SHBitcoinAddress

# Generate two random private keys
private_key1 = CBitcoinSecret.from_secret_bytes(os.urandom(32))
private_key2 = CBitcoinSecret.from_secret_bytes(os.urandom(32))

# Derive the public keys
public_key1 = private_key1.pub
public_key2 = private_key2.pub

# Create a 2-of-2 multisig redeem script
redeem_script = CScript([OP_2, public_key1, public_key2, OP_2, OP_CHECKMULTISIG])

# Create a P2SH address from the redeem script
address = P2SHBitcoinAddress.from_redeemScript(redeem_script)

print("Private Key 1:", private_key1)
print("Private Key 2:", private_key2)
print("Redeem Script:", redeem_script.hex())
print("Multisig Address:", address)
```

* **Khóa tiền (Lock Funds):** Sử dụng một **Bitcoin testnet faucet** để gửi testnet BTC tới địa chỉ multisig vừa được tạo.

* **Chi tiêu số tiền đã khóa (Spend Locked Funds):** Viết một đoạn mã Python để chi tiêu số tiền đã khóa từ địa chỉ multisig:

```python
# Spend Funds from Multisig Address
from bitcoin import *
from bitcoin.wallet import CBitcoinSecret, P2SHBitcoinAddress

# Private keys and multisig address from the previous step
private_key1 = CBitcoinSecret.from_secret_bytes(...)
private_key2 = CBitcoinSecret.from_secret_bytes(...)
address = P2SHBitcoinAddress.from_redeemScript(...)

# Create a transaction input (UTXO)
txid = '...' # Transaction ID of the UTXO you want to spend
output_index = ... # Index of the output in the transaction
txin = create_txin(txid, output_index)

# Create a transaction output to the desired destination
destination_address = '...' # Recipient's address
amount_to_send = ... # Amount to send in satoshis
txout = create_txout(amount_to_send, destination_address)

# Create the transaction
tx = create_signed_transaction([txin], [txout], [private_key1, private_key2], redeem_script)

# Broadcast the transaction
broadcast_tx(tx)
```

### 5.4 Đánh giá (Evaluation)
Khả năng tạo và chi tiêu tiền từ một địa chỉ multisig của bạn sẽ được đánh giá. Chúng ta cũng sẽ thảo luận về các lợi ích bảo mật của địa chỉ multisig.

---

## 6. Nhiệm vụ 3: Phân tích và Suy ngẫm (Task 3: Analysis and Reflection)

### 6.1 Giới thiệu (Introduction)
Trong nhiệm vụ cuối cùng, hãy phân tích các hệ quả về mặt bảo mật (security implications) và các trường hợp sử dụng tiềm năng (potential use cases) của những kịch bản mà bạn đã tạo ra.

### 6.2 Nhiệm vụ (Task)
Viết một báo cáo tóm tắt những trải nghiệm và hiểu biết sâu sắc (insights) thu được từ bài thực hành này. Thảo luận về các ưu điểm và hạn chế của Bitcoin Script.

### 6.3 Đánh giá (Evaluation)
Những suy ngẫm (reflections) và mức độ am hiểu của bạn về các ứng dụng thực tiễn của Bitcoin Script sẽ được đánh giá.

---

## 7. Quy định nộp bài (Submission regulation)

* Sinh viên tạo một thư mục có tên `<Group's ID>` (Mã nhóm) chứa các thành phần sau đây:
  * Thư mục `<Code>`: chứa toàn bộ mã nguồn của đồ án.
  * Tệp thực thi (`Executable file` — tùy chọn / *optional*).
  * Tệp `<Report.pdf>` (tối đa **15 trang**, trình bày trang đơn / *single page*, cỡ chữ **12pt**) bao gồm các nội dung:
    * Thông tin về các thành viên trong nhóm.
    * Cấu trúc đồ án (Project structure).
    * Bất kỳ ghi chú/nhận xét nào khác về thiết kế hoặc quá trình cài đặt của bạn.
    * Tất cả các đường dẫn (links) và sách tham khảo liên quan đến bài nộp bắt buộc phải được trích dẫn.
    * **KHÔNG ĐƯỢC chèn mã nguồn (source code) vào trong báo cáo.**
    * Mô tả cách hệ thống vận hành: Cung cấp giải thích chi tiết về chức năng và luồng hoạt động của hệ thống, làm nổi bật các thành phần chính và sự tương tác giữa chúng.
    * Các khó khăn gặp phải trong quá trình cài đặt: Thảo luận về bất kỳ rào cản kỹ thuật, rào cản thiết kế hoặc hậu cần/vận hành (logistical hurdles) nào bạn đã đối mặt và cách bạn vượt qua chúng.
    * Bài học kinh nghiệm: Chia sẻ những hiểu biết sâu sắc và kiến thức thu nhận được trong suốt quá trình làm đồ án, đồng thời giải thích nó đã đóng góp như thế nào vào sự phát triển của bản thân.
    * Báo cáo có thể được viết bằng **tiếng Việt** hoặc **tiếng Anh**.
* Nén thư mục trên thành tệp `Group's ID.zip` để nộp bài.
* Nộp bài sai quy định sẽ bị điểm **"0" (không)**.
* Đạo văn (Plagiarism) và Gian lận (Cheating) sẽ bị điểm **"0" (không)** cho toàn bộ môn học và sẽ bị báo cáo lên Ban Chủ nhiệm / Hội đồng kỷ luật (Management Board) để xử lý theo quy định.

---

*Chúc các bạn hoàn thành tốt bài thực hành! (Good luck with your lab assignment!)*
