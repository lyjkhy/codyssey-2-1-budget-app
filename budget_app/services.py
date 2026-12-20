"""서비스 계층: 입력 검증과 비즈니스 로직."""

import datetime
import re

from budget_app.errors import NotFoundError, ValidationError
from budget_app.models import TRANSACTION_TYPES, Transaction
from budget_app.storage import CategoryStore, TransactionRepository

_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_AMOUNT_PATTERN = re.compile(r"^\d+$")


def parse_date(text: str) -> datetime.date:
    """'YYYY-MM-DD' 문자열을 날짜로 변환한다."""
    value = text.strip()
    error = ValidationError(
        "날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", hint="예: 2024-01-15"
    )
    if not _DATE_PATTERN.match(value):
        raise error
    try:
        return datetime.date.fromisoformat(value)
    except ValueError as exc:
        raise error from exc


def parse_month(text: str) -> str:
    """'YYYY-MM' 형식을 검증해 반환한다."""
    value = text.strip()
    if not _MONTH_PATTERN.match(value):
        raise ValidationError(
            "월 형식이 올바르지 않습니다 (YYYY-MM).", hint="예: 2024-01"
        )
    return value


def parse_type(text: str) -> str:
    """거래 타입(income/expense)을 검증해 반환한다."""
    value = text.strip().lower()
    if value not in TRANSACTION_TYPES:
        raise ValidationError(
            "타입은 income 또는 expense 만 사용할 수 있습니다.", hint="예: expense"
        )
    return value


def parse_amount(text: str) -> int:
    """금액을 양의 정수로 변환한다. 쉼표(,)는 허용한다."""
    value = text.strip().replace(",", "")
    if not _AMOUNT_PATTERN.match(value) or int(value) <= 0:
        raise ValidationError(
            "금액은 0보다 큰 정수여야 합니다.", hint="예: 15000"
        )
    return int(value)


def parse_tags(text: str) -> list[str]:
    """쉼표로 구분된 태그 문자열을 중복 없는 리스트로 변환한다."""
    tags: list[str] = []
    for part in text.split(","):
        tag = part.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def parse_category_name(text: str) -> str:
    """카테고리 이름이 비어 있지 않은지 확인하고 공백을 정리해 반환한다."""
    value = text.strip()
    if not value:
        raise ValidationError("카테고리 이름이 비어 있습니다.", hint="예: food")
    return value


class CategoryService:
    """카테고리 추가/조회/삭제와 사용 여부 검사를 담당한다."""

    def __init__(
        self, categories: CategoryStore, transactions: TransactionRepository
    ) -> None:
        self._categories = categories
        self._transactions = transactions

    def list_names(self) -> list[str]:
        return self._categories.names()

    def add(self, name: str) -> str:
        clean = parse_category_name(name)
        if not self._categories.add(clean):
            raise ValidationError(
                f"이미 등록된 카테고리입니다: {clean}",
                hint="category list 명령으로 등록된 목록을 확인하세요.",
            )
        return clean

    def remove(self, name: str) -> str:
        clean = parse_category_name(name)
        if not self._categories.exists(clean):
            raise NotFoundError(
                f"등록되지 않은 카테고리입니다: {clean}",
                hint="category list 명령으로 등록된 목록을 확인하세요.",
            )
        if self._transactions.uses_category(clean):
            raise ValidationError(
                f"사용 중인 카테고리는 삭제할 수 없습니다: {clean}",
                hint="해당 카테고리를 쓰는 거래를 먼저 수정하거나 삭제하세요.",
            )
        self._categories.remove(clean)
        return clean

    def require(self, name: str) -> str:
        """등록된 카테고리인지 확인하고 정리된 이름을 반환한다."""
        clean = parse_category_name(name)
        if not self._categories.exists(clean):
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: {clean}",
                hint="category list 로 목록을 확인하거나 category add 로 먼저 등록하세요.",
            )
        return clean


class TransactionService:
    """거래 추가 등 거래 관련 비즈니스 로직을 담당한다."""

    def __init__(
        self, transactions: TransactionRepository, categories: CategoryService
    ) -> None:
        self._transactions = transactions
        self._categories = categories

    def add(
        self,
        tx_date: datetime.date,
        tx_type: str,
        category: str,
        amount: int,
        memo: str = "",
        tags: list[str] | None = None,
    ) -> Transaction:
        """거래를 검증한 뒤 새 id를 발급해 저장하고, 저장된 거래를 반환한다."""
        clean_type = parse_type(tx_type)
        clean_amount = parse_amount(str(amount))
        clean_category = self._categories.require(category)
        tx = Transaction(
            id=self._transactions.next_id(),
            type=clean_type,
            date=tx_date,
            amount=clean_amount,
            category=clean_category,
            memo=memo.strip(),
            tags=list(tags) if tags else [],
        )
        self._transactions.add(tx)
        return tx