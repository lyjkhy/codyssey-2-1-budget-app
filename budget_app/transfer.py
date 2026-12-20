"""CSV 가져오기/내보내기(import/export) 서비스."""

import calendar
import csv
import datetime
from dataclasses import dataclass
from pathlib import Path

from budget_app.errors import NotFoundError, ValidationError
from budget_app.models import Transaction
from budget_app.services import (
    CategoryService,
    QueryService,
    SearchCriteria,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_month,
    parse_tags,
    parse_type,
)
from budget_app.storage import TransactionRepository

CSV_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount", "memo", "tags")
_REQUIRED_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount")


@dataclass(frozen=True)
class ImportResult:
    """CSV 가져오기 결과."""

    imported: int
    skipped: int
    errors: list[str]


class ImportExportService:
    """CSV 가져오기/내보내기를 담당한다."""

    def __init__(
        self,
        transactions: TransactionRepository,
        categories: CategoryService,
        query: QueryService,
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._query = query

    @staticmethod
    def _export_criteria(
        month: str | None,
        date_from: datetime.date | None,
        date_to: datetime.date | None,
    ) -> SearchCriteria:
        if month is None and date_from is None and date_to is None:
            raise ValidationError(
                "내보낼 기간 조건이 필요합니다.",
                hint="예: export -out export.csv -month 2024-01 "
                "또는 -from 2024-01-01 -to 2024-01-31",
            )
        if month is not None:
            if date_from is not None or date_to is not None:
                raise ValidationError(
                    "-month 와 -from/-to 는 함께 사용할 수 없습니다.",
                    hint="둘 중 하나만 지정하세요.",
                )
            clean = parse_month(month)
            year, mon = int(clean[:4]), int(clean[5:])
            last_day = calendar.monthrange(year, mon)[1]
            return SearchCriteria(
                date_from=datetime.date(year, mon, 1),
                date_to=datetime.date(year, mon, last_day),
            )
        return SearchCriteria(date_from=date_from, date_to=date_to)

    def export_csv(
        self,
        out_path: Path,
        month: str | None = None,
        date_from: datetime.date | None = None,
        date_to: datetime.date | None = None,
    ) -> int:
        """조건에 맞는 거래를 CSV(UTF-8, 헤더 포함)로 저장하고 건수를 반환한다."""
        criteria = self._export_criteria(month, date_from, date_to)
        records = list(reversed(self._query.search(criteria)))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(CSV_COLUMNS)
            for tx in records:
                writer.writerow(
                    [
                        tx.date.isoformat(),
                        tx.type,
                        tx.category,
                        tx.amount,
                        tx.memo,
                        ",".join(tx.tags),
                    ]
                )
        return len(records)

    @staticmethod
    def _row_to_transaction(
        row: dict[str, str | None], number: int, category_names: set[str]
    ) -> Transaction:
        category = parse_category_name(row.get("category") or "")
        if category not in category_names:
            raise ValidationError(f"등록되지 않은 카테고리입니다: {category}")
        return Transaction(
            id=f"TX-{number:06d}",
            type=parse_type(row.get("type") or ""),
            date=parse_date(row.get("date") or ""),
            amount=parse_amount(row.get("amount") or ""),
            category=category,
            memo=(row.get("memo") or "").strip(),
            tags=parse_tags(row.get("tags") or ""),
        )

    def import_csv(self, in_path: Path) -> ImportResult:
        """CSV를 한 행씩 읽어 검증 후 저장한다. 잘못된 행은 건너뛴다."""
        if not in_path.is_file():
            raise NotFoundError(
                f"가져올 파일을 찾을 수 없습니다: {in_path}",
                hint="파일 경로를 확인하세요.",
            )
        category_names = set(self._categories.list_names())
        next_no = int(self._transactions.next_id()[3:])
        imported = 0
        errors: list[str] = []
        with in_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            header = reader.fieldnames or []
            missing = [col for col in _REQUIRED_COLUMNS if col not in header]
            if missing:
                raise ValidationError(
                    f"CSV 헤더에 필수 컬럼이 없습니다: {', '.join(missing)}",
                    hint="헤더는 date,type,category,amount,memo,tags 형식이어야 합니다 "
                    "(memo, tags는 생략 가능).",
                )
            for row in reader:
                line_no = reader.line_num
                try:
                    tx = self._row_to_transaction(row, next_no, category_names)
                except ValidationError as exc:
                    errors.append(f"{line_no}번째 줄: {exc.message}")
                    continue
                self._transactions.add(tx)
                next_no += 1
                imported += 1
        return ImportResult(imported, len(errors), errors)