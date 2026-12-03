"""Create <group ID>.zip from the public deliverables listed below."""

from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
PUBLIC_FILES = (
    "Report.pdf",
    "Code/.env.example",
    "Code/.gitignore",
    "Code/README.md",
    "Code/requirements.txt",
    "Code/config.py",
    "Code/tx_helpers.py",
    "Code/task1_keygen.py",
    "Code/task1_spend.py",
    "Code/task2_multisig_gen.py",
    "Code/task2_multisig_spend.py",
    "Code/tests/test_local_scripts.py",
    "Code/execution_log.txt",
    "Code/docs/task1-faucet-receipt.txt",
    "Code/docs/task1-faucet-receipt-round3.txt",
    "Code/docs/task1-faucet-receipt-round3.png",
    "Code/docs/task1-funding-evidence.txt",
    "Code/docs/task2-faucet-receipt.txt",
)


def main() -> None:
    # Console Windows mac dinh dung codepage he thong, khong in duoc tieng Viet.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    source = ROOT / "Report.tex"
    tex = source.read_text(encoding="utf-8")
    group = re.search(r"^\\newcommand\{\\GroupID\}\{([^{}\n]*)\}", tex, re.MULTILINE)
    if not group:
        raise SystemExit("Không đọc được GroupID trong Report.tex.")
    group_id = group[1].strip().replace(r"\_", "_")
    draft = not group_id or r"\newcommand{\TeamMembers}{}" in tex
    if draft:
        group_id = "Lab02-draft"
    if group_id in {".", ".."} or any(c in group_id for c in '/\\:*?"<>|'):
        raise SystemExit("Mã nhóm phải là tên thư mục hợp lệ.")
    report = ROOT / "Report.pdf"
    if not report.is_file() or report.stat().st_mtime_ns < source.stat().st_mtime_ns:
        raise SystemExit("Biên dịch lại Report.pdf từ Report.tex trước khi đóng gói.")

    # Rebuild from scratch so files removed from the list cannot survive an update.
    archive = ROOT / f"{group_id}.zip"
    with TemporaryDirectory(dir=ROOT) as directory:
        temporary = Path(directory) / "submission.zip"
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as output:
            for name in PUBLIC_FILES:
                output.write(ROOT / name, arcname=f"{group_id}/{name}")
        temporary.replace(archive)
    print(f"{archive.name} (bản nháp, còn thiếu thông tin nhóm)" if draft else archive.name)


if __name__ == "__main__":
    main()
