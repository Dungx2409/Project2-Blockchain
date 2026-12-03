# Lab 02 · Bitcoin Script

Bài thực hành dùng Python để khóa và chi tiêu tBTC bằng P2PKH (Task 1) và P2SH multisig 2-of-2 (Task 2). Nhật ký trong `execution_log.txt` ghi các giao dịch Testnet3 đã thực hiện. Báo cáo nằm trong `Report.pdf` ở thư mục cha, biên dịch từ `Report.tex` cùng chỗ.

## Cài đặt và chạy kiểm thử

Từ thư mục chứa `Code/`, chạy các lệnh dưới đây với Python 3.10. Các lệnh ở những phần tiếp theo đều chạy trong `Code/`, với môi trường ảo đã kích hoạt.

```bash
cd Code
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

Trên Windows PowerShell, kích hoạt môi trường bằng `.\.venv\Scripts\Activate.ps1`. Trên Windows, `tx_helpers.py` tự dò `libcrypto` đi kèm Python rồi đăng ký lại cho `ctypes.util.find_library` trước khi nạp `python-bitcoinlib`; thiếu bước này thì `import bitcoin.wallet` sẽ hỏng. Nếu máy không có sẵn thư viện, đặt biến môi trường `BITCOIN_LIBCRYPTO` trỏ tới tệp `libcrypto-3-x64.dll`. Bộ 21 test dùng khóa tạm và giả lập các phản hồi HTTP. Các ca kiểm thử ký và xác minh chạy trực tiếp bằng `python-bitcoinlib==0.12.2`.

## Task 1 · Khóa và chi tiêu bằng P2PKH

1. Chạy `python task1_keygen.py`. Sao chép giá trị **Wallet Address**. Nếu đã tạo ví, dùng lại địa chỉ lưu trong mục `task1` của ví.
2. Yêu cầu faucet gửi tBTC **trực tiếp đến Wallet Address**, cùng mạng với API của chương trình. Mặc định dự án sử dụng Testnet3. Giữ biên nhận của faucet và đối chiếu đầu ra bằng `python task1_spend.py --check --details`. [Faucet Testnet3](https://coinfaucet.eu/en/btc-testnet/)
3. Đặt `DEST` thành địa chỉ Testnet của người nhận. Ví dụ dưới đây gửi 20.000 sat với phí 500 sat và trả phần tiền thừa đủ lớn về ví nguồn.

```bash
read -rp 'Địa chỉ nhận tBTC: ' DEST
python task1_spend.py --dest "$DEST" --amount 20000 --fee 500 --dry-run
```

Kiểm tra địa chỉ, số tiền và phí rồi chạy lại lệnh chi tiêu sau khi bỏ `--dry-run` để phát giao dịch. Lưu TXID mà mạng trả về. Nếu ví có nhiều UTXO, dùng `--txid` và `--vout` để chọn chính xác đầu ra cần chi.

## Task 2 · Khóa và chi tiêu bằng P2SH 2-of-2

1. Chạy `python task2_multisig_gen.py`. **Multisig Address** là địa chỉ P2SH nhận tiền. **Default Dest P2PKH** là ví nhận tiền sau khi chi. Nếu đã tạo ví, dùng lại địa chỉ P2SH trong mục `task2`.
2. Theo mục 5.3 của đề, yêu cầu faucet gửi tBTC **trực tiếp đến Multisig Address**. Lưu biên nhận, mạng và TXID nạp. Chạy `python task2_multisig_spend.py --check --details`, tìm TXID khớp và ghi lại chỉ số `vout`.
3. Nhập hai giá trị vừa kiểm tra. Lệnh sau ký bằng hai khóa theo thứ tự trong redeem script, kiểm tra chữ ký cục bộ và chuyển toàn bộ giá trị của **UTXO đã chọn** trừ phí về `task2_dest`. Lần chạy có `--dry-run` chỉ dựng giao dịch.

```bash
read -rp 'TXID faucet nạp trực tiếp vào P2SH: ' FUNDING_TXID
read -rp 'Chỉ số vout nhận tiền: ' FUNDING_VOUT
python task2_multisig_spend.py --txid "$FUNDING_TXID" --vout "$FUNDING_VOUT" --sweep --fee 1800 --dry-run
```

Kiểm tra kết quả rồi chạy lại với cùng TXID và vout, bỏ `--dry-run` để phát giao dịch. Lưu TXID chi. Trên explorer, đối chiếu đầu vào của giao dịch chi với đúng cặp TXID và vout của faucet. Dùng `--dest` nếu cần gửi về địa chỉ khác.

## Kết quả thực nghiệm đã lưu

| Giao dịch trên Testnet3 | Kết quả |
| --- | --- |
| [Nạp Task 1](https://blockstream.info/testnet/tx/4e35ec2a6cf7589e5559ded76aee70969f4e0625bb9ff60de7779ead14673a1a) | Ví P2PKH nhận 249.846 sat tại vout 0, block 5.381.988. |
| [Chi từ P2PKH](https://blockstream.info/testnet/tx/f271b7ec5ace079158c443b6623ab681b67c3cb48960939c111abaab73193b5f) | Gửi 20.000 sat, trả lại 229.346 sat tại vout 1, phí 500 sat. |
| [Khóa vào P2SH](https://blockstream.info/testnet/tx/f92b74c8283fc6979ca9708efc3e788bd8f9591425bcd6e1fe5063bb910fb600) | Ví Task 1 chi vout 1 ở trên để khóa 50.000 sat tại vout 0 của giao dịch này. |
| [Chi bằng hai chữ ký](https://blockstream.info/testnet/tx/846e756827f90decf084a6a0a94e19650e8882ecbda9d6f6270646bdbc299de4) | Chi đúng 50.000 sat từ P2SH, trả 48.200 sat về ví đích, phí 1.800 sat. |
| [Faucet nạp thẳng vào P2SH](https://blockstream.info/testnet/tx/9454576058a2505c8b9598842002eadc19fe5c01a8e69778ae735e728519a046) | Đúng yêu cầu mục 5.3: 102.124 sat vào vout 0, block 5.395.411. |
| [Chi đầu ra faucet bằng hai chữ ký](https://blockstream.info/testnet/tx/11c5d09a5a09f375e8d0e00b3458fbf45529212d026a3908226e90de8155d976) | Chi đúng `94545760…:0`, trả 100.324 sat về ví đích, phí 1.800 sat, 304 byte, block 5.395.466. |
| [Faucet nạp Task 1 lượt 2](https://blockstream.info/testnet/tx/f75854a0bb97ebedb0000ff101a13e1b46be018908153f86162565e83005bdbe) | coinfaucet.eu nạp 185.582 sat vào vout 1, block 5.395.468. |
| [Chi lượt 2 từ P2PKH](https://blockstream.info/testnet/tx/317e2a39b813048c2fea51ff5dc6ff94898b6345d960b375ebf59ab605496e7f) | Chi đúng `f75854a0…:1`: gửi 20.000 sat, trả 165.082 sat tiền thừa tại vout 1, phí 500 sat, block 5.395.469. |
| [Faucet nạp Task 1 lượt 3](https://blockstream.info/testnet/tx/82ecbc70db56f1fbbf5bb7427f518109073126e940d84108d3535fe8cf4efd18) | coinfaucet.eu nạp 134.481 sat vào vout 0, block 5.395.730; có biên nhận nguyên văn. |
| [Chi lượt 3 từ P2PKH](https://blockstream.info/testnet/tx/eb81e489817dbb184c3eeeba11a76172970b5b413810bdf893e0ce0a274e6410) | Chi đúng `82ecbc70…:0`: gửi 20.000 sat, trả 113.981 sat tiền thừa tại vout 1, phí 500 sat, block 5.395.732. |

Bằng chứng nạp tiền lưu trong `docs/`:

- **Task 2**: `task2-faucet-receipt.txt` là biên nhận nguyên văn do faucet phát hành.
- **Task 1 lượt 3**: `task1-faucet-receipt-round3.txt` chép nguyên văn dòng "We sent 0.00134481 bitcoins to address mkjW4Zgh… tx: 82ecbc70…" của coinfaucet.eu, kèm ảnh chụp khung kết quả (`task1-faucet-receipt-round3.png`, đã bỏ phần có IP).
- **Task 1 lượt 2**: `task1-faucet-receipt.txt` ghi yêu cầu gửi tới coinfaucet.eu và phản hồi của trang. Kèm theo là mốc thời gian độc lập từ mempool.space và chuỗi 13 giao dịch một đầu vào nối khoản nạp `f75854a0` về chính ví đã trả lượt Task 2.
- **Task 1 lượt 1**: không lưu được trang faucet. `task1-funding-evidence.txt` ghi phần đối chiếu on-chain: `4e35ec2a` là nguồn cấp vốn từ bên ngoài **duy nhất** của ví khi đó, và ví trả tiền thuộc một chuỗi khác với ví coinfaucet.

Chuỗi giao dịch trên chứng minh việc khóa và chi tiêu P2SH theo hai nguồn vốn khác nhau. Nguồn của 50.000 sat là tiền thừa Task 1; nguồn của 102.124 sat là faucet nạp trực tiếp theo đúng mục 5.3 của đề.

Ngày 02/12/2026 faucet đã nạp trực tiếp 102.124 sat vào đúng địa chỉ P2SH theo mục 5.3; biên nhận lưu ở `docs/task2-faucet-receipt.txt`. Ngày 03/12/2026, chính đầu ra đó được chi bằng hai chữ ký qua lệnh dưới đây, nên vòng *faucet nạp vào multisig rồi chi số tiền ấy* đã khép trên cùng một đồng tiền:

```bash
python task2_multisig_spend.py \
  --txid 9454576058a2505c8b9598842002eadc19fe5c01a8e69778ae735e728519a046 \
  --vout 0 --sweep --fee 1800
```

Lần dựng thử trước đó dùng thêm `--dry-run`, chỉ ký và chạy `VerifyScript` cục bộ mà không phát giao dịch. Bản ghi đầy đủ của lượt phát thật là bản ghi thứ tư trong `execution_log.txt`: redeem script, giá trị băm để ký, `scriptSig` gồm phần tử rỗng và hai chữ ký, cùng giao dịch thô. Băm SHA-256 hai lần giao dịch thô đó rồi đảo thứ tự byte cho lại đúng TXID `11c5d09a…`, và `VerifyScript` chạy lại trên dữ liệu đã lưu vẫn đạt.

## Tệp và cấu hình

- `task1_keygen.py`, `task1_spend.py` thực hiện Task 1. `task2_multisig_gen.py`, `task2_multisig_spend.py` thực hiện Task 2.
- `tx_helpers.py` xử lý UTXO, tạo đầu vào và đầu ra, ký, chạy `VerifyScript` và gửi giao dịch qua API. Phiên bản thư viện dùng trong bài hỗ trợ các cờ `P2SH`, `NULLDUMMY` và `CLEANSTACK` mà chương trình bật. Việc mạng đã nhận giao dịch và việc giao dịch đã vào block được kiểm tra riêng qua TXID.
- `config.py` cấu hình API Testnet3 mặc định. Khi dùng Testnet4, đặt `BITCOIN_API_BASE=https://mempool.space/testnet4/api` trong `.env` trước khi chạy. Faucet, API và explorer phải cùng mạng. Dùng `--wallet` để lưu mỗi mạng trong một tệp ví riêng.
- `wallet_state.json` được sinh trên máy chạy. Tệp chứa khóa bí mật WIF của cả hai bên ký. Giữ tệp này riêng, kể cả sau khi đã nén bài nộp. Cờ `--force` thay khóa hiện có.
- `execution_log.txt` ghi giao dịch thô, kịch bản, phí và TXID. Các bản ghi cũ liệt kê cả cờ được truyền vào thư viện tại thời điểm chạy. Trong bản 0.12.2, tên cờ `STRICTENC`, `DERSIG`, `LOW_S` xuất hiện trong log cũ chưa chứng minh thư viện đã thực thi riêng ba quy tắc này. Phần ghi chú ở đầu tệp giải thích khác biệt định dạng giữa các bản ghi; mỗi bản ghi mới ghi rõ tên các cờ đã bật (`P2SH`, `NULLDUMMY`, `CLEANSTACK`). Dùng `--log-file` để lưu lần thực nghiệm mới sang tệp khác.

## Biên dịch và đóng gói từ repo

Từ thư mục chứa `Report.tex`, điền mã nhóm (`\GroupID`), danh sách thành viên (`\TeamMembers`) và bảng phân công (`\TeamTasks`; để trống thì báo cáo không in bảng này) ở đầu tệp, rồi chạy:

```bash
pdflatex -halt-on-error Report.tex
pdflatex -halt-on-error Report.tex
pdfinfo Report.pdf
python3 package_submission.py
```

Môi trường biên dịch cần pdfLaTeX, hỗ trợ tiếng Việt T5, Latin Modern và các gói LaTeX khai báo trong `Report.tex`. Kiểm tra PDF không quá 15 trang. Script đóng gói lấy mã nhóm trên trang bìa làm tên ZIP và thư mục gốc. Khi trang bìa còn thiếu mã nhóm hoặc danh sách thành viên, script tạo `Lab02-draft.zip` để xem trước. Bên trong gồm `Report.pdf` và các tệp công khai của `Code/`. Danh sách tệp được chọn tường minh để tránh đưa ví, `.env`, môi trường ảo và cache vào bài nộp.
