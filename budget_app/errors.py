"""사용자 정의 예외: 원인(message)과 해결 힌트(hint)를 함께 가진다."""


class BudgetError(Exception):
    """가계부 프로그램의 기본 예외. 종료 코드(exit_code)를 함께 가진다."""

    exit_code: int = 1

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message: str = message
        self.hint: str = hint


class ValidationError(BudgetError):
    """입력값 검증 실패 (날짜 형식, 금액, 타입, 카테고리 등)."""

    exit_code = 2


class NotFoundError(BudgetError):
    """존재하지 않는 id나 데이터."""

    exit_code = 3


class StorageError(BudgetError):
    """파일 읽기/쓰기 문제 (손상된 파일 등)."""

    exit_code = 4