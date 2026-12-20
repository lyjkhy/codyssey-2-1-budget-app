"""데이터 모델 정의: 거래(Transaction)와 월 예산(Budget)."""

import datetime
from dataclasses import dataclass, field
from typing import Any

TRANSACTION_TYPES: tuple[str, ...] = ("income", "expense")


@dataclass
class Transaction:
    """수입/지출 거래 1건을 표현한다."""

    id: str
    type: str
    date: datetime.date
    amount: int
    category: str
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """파일에 저장하기 위한 dict로 변환한다."""
        return {
            "id": self.id,
            "type": self.type,
            "date": self.date.isoformat(),
            "amount": self.amount,
            "category": self.category,
            "memo": self.memo,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Transaction":
        """저장된 dict를 Transaction 객체로 복원한다."""
        return cls(
            id=str(data["id"]),
            type=str(data["type"]),
            date=datetime.date.fromisoformat(str(data["date"])),
            amount=int(data["amount"]),
            category=str(data["category"]),
            memo=str(data.get("memo", "")),
            tags=[str(tag) for tag in data.get("tags", [])],
        )


@dataclass
class Budget:
    """월 예산 1건을 표현한다. month는 'YYYY-MM' 형식이다."""

    month: str
    amount: int

    def to_dict(self) -> dict[str, Any]:
        return {"month": self.month, "amount": self.amount}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Budget":
        return cls(month=str(data["month"]), amount=int(data["amount"]))