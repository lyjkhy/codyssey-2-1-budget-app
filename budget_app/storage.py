"""저장소 계층: JSONL 파일 입출력 (제너레이터 스트리밍, 원자적 쓰기)."""

import json
import os
import tempfile
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from budget_app.errors import StorageError
from budget_app.models import Budget, Transaction

DEFAULT_DATA_DIR = Path("data")
TRANSACTIONS_FILE = "transactions.jsonl"
CATEGORIES_FILE = "categories.jsonl"
BUDGETS_FILE = "budgets.jsonl"
DEFAULT_CATEGORIES: tuple[str, ...] = ("food", "transport", "rent", "salary", "etc")


def ensure_file(path: Path) -> bool:
    """폴더와 빈 파일이 없으면 만든다. 새로 만들었으면 True를 반환한다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return False
    path.touch()
    return True


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """JSONL 파일을 한 줄씩 읽어 dict로 내보낸다.

    제너레이터라서 파일 전체를 메모리에 올리지 않는다.
    """
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                yield json.loads(text)
            except json.JSONDecodeError as exc:
                raise StorageError(
                    f"{path.name} 파일 {line_no}번째 줄이 손상되었습니다.",
                    hint="해당 줄을 직접 수정하거나 삭제한 뒤 다시 실행하세요.",
                ) from exc


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    """레코드 1건을 파일 끝에 한 줄로 추가한다."""
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def rewrite_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None:
    """임시 파일에 먼저 쓴 뒤 os.replace로 교체한다(원자적 교체).

    쓰는 도중 오류가 나도 기존 파일은 그대로 남는다.
    """
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            for record in records:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


class CategoryStore:
    """카테고리 목록을 categories.jsonl에 저장한다."""

    def __init__(self, data_dir: Path = DEFAULT_DATA_DIR) -> None:
        self.path: Path = data_dir / CATEGORIES_FILE
        if ensure_file(self.path):
            for name in DEFAULT_CATEGORIES:
                append_jsonl(self.path, {"name": name})

    def names(self) -> list[str]:
        """등록된 카테고리 이름 목록을 반환한다."""
        return [record["name"] for record in read_jsonl(self.path)]

    def exists(self, name: str) -> bool:
        """카테고리가 등록되어 있는지 확인한다."""
        return any(record["name"] == name for record in read_jsonl(self.path))

    def add(self, name: str) -> bool:
        """카테고리를 추가한다. 이미 있으면 False를 반환한다."""
        if self.exists(name):
            return False
        append_jsonl(self.path, {"name": name})
        return True

    def remove(self, name: str) -> bool:
        """카테고리를 삭제한다. 없으면 False를 반환한다."""
        records = list(read_jsonl(self.path))
        remaining = [record for record in records if record["name"] != name]
        if len(remaining) == len(records):
            return False
        rewrite_jsonl(self.path, remaining)
        return True


class TransactionRepository:
    """거래 내역을 transactions.jsonl에 저장한다."""

    def __init__(self, data_dir: Path = DEFAULT_DATA_DIR) -> None:
        self.path: Path = data_dir / TRANSACTIONS_FILE
        ensure_file(self.path)

    def iter_all(self) -> Iterator[Transaction]:
        """저장된 거래를 한 건씩 내보낸다(제너레이터)."""
        for record in read_jsonl(self.path):
            yield Transaction.from_dict(record)

    def next_id(self) -> str:
        """다음 거래 id를 만든다. 예: TX-000012"""
        max_no = 0
        for record in read_jsonl(self.path):
            tx_id = str(record.get("id", ""))
            if tx_id.startswith("TX-") and tx_id[3:].isdigit():
                max_no = max(max_no, int(tx_id[3:]))
        return f"TX-{max_no + 1:06d}"

    def add(self, tx: Transaction) -> None:
        """거래 1건을 파일 끝에 추가한다."""
        append_jsonl(self.path, tx.to_dict())

    def get(self, tx_id: str) -> Transaction | None:
        """id로 거래를 찾는다. 없으면 None."""
        for tx in self.iter_all():
            if tx.id == tx_id:
                return tx
        return None

    def update(self, updated: Transaction) -> bool:
        """같은 id의 거래를 교체한다. 없으면 False를 반환한다."""
        found = False

        def records() -> Iterator[dict[str, Any]]:
            nonlocal found
            for record in read_jsonl(self.path):
                if record["id"] == updated.id:
                    found = True
                    yield updated.to_dict()
                else:
                    yield record

        rewrite_jsonl(self.path, records())
        return found

    def delete(self, tx_id: str) -> bool:
        """id에 해당하는 거래를 삭제한다. 없으면 False를 반환한다."""
        found = False

        def records() -> Iterator[dict[str, Any]]:
            nonlocal found
            for record in read_jsonl(self.path):
                if record["id"] == tx_id:
                    found = True
                else:
                    yield record

        rewrite_jsonl(self.path, records())
        return found

    def uses_category(self, name: str) -> bool:
        """해당 카테고리를 쓰는 거래가 하나라도 있는지 확인한다."""
        return any(tx.category == name for tx in self.iter_all())


class BudgetStore:
    """월별 예산을 budgets.jsonl에 저장한다. 월마다 1건만 유지한다."""

    def __init__(self, data_dir: Path = DEFAULT_DATA_DIR) -> None:
        self.path: Path = data_dir / BUDGETS_FILE
        ensure_file(self.path)

    def get(self, month: str) -> Budget | None:
        """해당 월의 예산을 반환한다. 없으면 None."""
        for record in read_jsonl(self.path):
            if record["month"] == month:
                return Budget.from_dict(record)
        return None

    def save(self, budget: Budget) -> None:
        """예산을 저장한다. 같은 달 예산이 있으면 덮어쓴다."""
        records = [r for r in read_jsonl(self.path) if r["month"] != budget.month]
        records.append(budget.to_dict())
        rewrite_jsonl(self.path, records)