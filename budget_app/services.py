"""서비스 계층: 입력 검증과 비즈니스 로직."""

import datetime
import heapq
import re
from dataclasses import dataclass, replace
from typing import Any

from budget_app.errors import NotFoundError, ValidationError
from budget_app.models import TRANSACTION_TYPES, Budget, Transaction
from budget_app.storage import BudgetStore, CategoryStore, TransactionRepository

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
    """거래 추가/수정/삭제 등 거래 관련 비즈니스 로직을 담당한다."""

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

    def update(
        self,
        tx_id: str,
        *,
        tx_date: datetime.date | None = None,
        tx_type: str | None = None,
        category: str | None = None,
        amount: int | None = None,
        memo: str | None = None,
        tags: list[str] | None = None,
    ) -> Transaction:
        """지정한 항목만 수정한다. None인 항목은 기존 값을 유지한다."""
        changes: dict[str, Any] = {}
        if tx_date is not None:
            changes["date"] = tx_date
        if tx_type is not None:
            changes["type"] = parse_type(tx_type)
        if category is not None:
            changes["category"] = self._categories.require(category)
        if amount is not None:
            changes["amount"] = parse_amount(str(amount))
        if memo is not None:
            changes["memo"] = memo.strip()
        if tags is not None:
            changes["tags"] = list(tags)
        if not changes:
            raise ValidationError(
                "수정할 항목이 지정되지 않았습니다.",
                hint="예: update -id TX-000003 -amount 20000",
            )

        clean_id = tx_id.strip().upper()
        current = self._transactions.get(clean_id)
        if current is None:
            raise NotFoundError(
                f"존재하지 않는 거래 id 입니다: {clean_id}",
                hint="list 또는 search 명령으로 id를 확인하세요.",
            )
        updated = replace(current, **changes)
        self._transactions.update(updated)
        return updated

    def delete(self, tx_id: str) -> str:
        """거래를 삭제하고 삭제한 id를 반환한다. 없으면 NotFoundError."""
        clean_id = tx_id.strip().upper()
        if not self._transactions.delete(clean_id):
            raise NotFoundError(
                f"존재하지 않는 거래 id 입니다: {clean_id}",
                hint="list 또는 search 명령으로 id를 확인하세요.",
            )
        return clean_id


@dataclass(frozen=True)
class SearchCriteria:
    """거래 검색 조건. None인 항목은 조건에서 제외한다."""

    date_from: datetime.date | None = None
    date_to: datetime.date | None = None
    category: str | None = None
    tx_type: str | None = None
    keyword: str | None = None
    tag: str | None = None

    def __post_init__(self) -> None:
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValidationError(
                "시작일이 종료일보다 늦습니다.",
                hint="-from 날짜는 -to 날짜와 같거나 더 빨라야 합니다.",
            )

    def matches(self, tx: Transaction) -> bool:
        """거래가 모든 조건에 맞는지 확인한다."""
        if self.date_from and tx.date < self.date_from:
            return False
        if self.date_to and tx.date > self.date_to:
            return False
        if self.category and tx.category != self.category:
            return False
        if self.tx_type and tx.type != self.tx_type:
            return False
        if self.keyword and self.keyword.lower() not in tx.memo.lower():
            return False
        if self.tag and self.tag not in tx.tags:
            return False
        return True


def _latest_first_key(tx: Transaction) -> tuple[datetime.date, str]:
    return (tx.date, tx.id)


class QueryService:
    """거래 조회(list/search)를 담당한다. 파일은 제너레이터로 한 건씩 읽는다."""

    def __init__(self, transactions: TransactionRepository) -> None:
        self._transactions = transactions

    def search(
        self, criteria: SearchCriteria, limit: int | None = None
    ) -> list[Transaction]:
        """조건에 맞는 거래를 최신순으로 반환한다."""
        if limit is not None and limit <= 0:
            raise ValidationError(
                "limit 값은 1 이상의 정수여야 합니다.", hint="예: -limit 10"
            )
        matched = (
            tx for tx in self._transactions.iter_all() if criteria.matches(tx)
        )
        if limit is None:
            return sorted(matched, key=_latest_first_key, reverse=True)
        return heapq.nlargest(limit, matched, key=_latest_first_key)

    def latest(self, limit: int) -> list[Transaction]:
        """최신 거래 limit건을 반환한다."""
        return self.search(SearchCriteria(), limit)


class BudgetService:
    """월 예산 설정과 조회를 담당한다."""

    def __init__(self, budgets: BudgetStore) -> None:
        self._budgets = budgets

    def set_budget(self, month: str, amount: int) -> Budget:
        """월 예산을 검증한 뒤 저장한다. 같은 달이 있으면 덮어쓴다."""
        budget = Budget(parse_month(month), int(parse_amount(str(amount))))
        self._budgets.save(budget)
        return budget

    def get_budget(self, month: str) -> Budget | None:
        """월 예산을 조회한다. 설정하지 않았으면 None."""
        return self._budgets.get(parse_month(month))


@dataclass(frozen=True)
class CategoryTotal:
    """카테고리별 지출 합계."""

    category: str
    amount: int


@dataclass(frozen=True)
class MonthlySummary:
    """월별 요약 결과."""

    month: str
    income: int
    expense: int
    count: int
    top_expenses: list[CategoryTotal]
    budget: int | None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def has_data(self) -> bool:
        return self.count > 0

    @property
    def usage_percent(self) -> float | None:
        """예산 대비 지출 사용률(%). 예산이 없으면 None."""
        if self.budget is None or self.budget <= 0:
            return None
        return self.expense / self.budget * 100

    @property
    def over_budget(self) -> bool:
        return self.budget is not None and self.expense > self.budget


class SummaryService:
    """월별 요약을 만든다. 거래는 제너레이터로 한 건씩 읽으며 누적한다."""

    def __init__(
        self, transactions: TransactionRepository, budgets: BudgetStore
    ) -> None:
        self._transactions = transactions
        self._budgets = budgets

    def summarize(self, month: str, top: int = 3) -> MonthlySummary:
        """해당 월의 수입/지출/잔액과 카테고리별 지출 TOP N을 계산한다."""
        clean_month = parse_month(month)
        if top <= 0:
            raise ValidationError(
                "top 값은 1 이상의 정수여야 합니다.", hint="예: -top 3"
            )
        income = 0
        expense = 0
        count = 0
        by_category: dict[str, int] = {}
        for tx in self._transactions.iter_all():
            if tx.date.isoformat()[:7] != clean_month:
                continue
            count += 1
            if tx.type == "income":
                income += tx.amount
            else:
                expense += tx.amount
                by_category[tx.category] = by_category.get(tx.category, 0) + tx.amount
        ranked = sorted(by_category.items(), key=lambda item: (-item[1], item[0]))
        budget = self._budgets.get(clean_month)
        return MonthlySummary(
            month=clean_month,
            income=income,
            expense=expense,
            count=count,
            top_expenses=[CategoryTotal(c, a) for c, a in ranked[:top]],
            budget=budget.amount if budget else None,
        )