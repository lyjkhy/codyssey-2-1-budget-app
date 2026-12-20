"""공통 관심사 데코레이터: 예외 처리, 실행 로그, 실행 시간 측정."""

import functools
import logging
import sys
import time
from collections.abc import Callable
from typing import ParamSpec, TypeVar

from budget_app.errors import BudgetError

P = ParamSpec("P")
R = TypeVar("R")

logger = logging.getLogger("budget_app")


def log_execution(func: Callable[P, R]) -> Callable[P, R]:
    """함수의 실행 시작과 종료를 로그로 남긴다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        logger.info("실행 시작: %s", func.__name__)
        result = func(*args, **kwargs)
        logger.info("실행 종료: %s", func.__name__)
        return result

    return wrapper


def measure_time(func: Callable[P, R]) -> Callable[P, R]:
    """함수의 실행 시간을 측정해 로그로 남긴다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info("%s 실행 시간: %.2f ms", func.__name__, elapsed_ms)

    return wrapper


def handle_errors(func: Callable[P, int]) -> Callable[P, int]:
    """예외를 [오류]/[힌트] 메시지로 바꾸고 종료 코드를 반환한다.

    스택트레이스는 출력하지 않는다. 감싸는 함수는 종료 코드(int)를 반환해야 한다.
    """

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except BudgetError as exc:
            print(f"[오류] {exc.message}", file=sys.stderr)
            if exc.hint:
                print(f"[힌트] {exc.hint}", file=sys.stderr)
            return exc.exit_code
        except (KeyboardInterrupt, EOFError):
            print("\n[중단] 입력이 취소되었습니다.", file=sys.stderr)
            return 130
        except OSError as exc:
            print(f"[오류] 파일을 읽거나 쓰는 중 문제가 발생했습니다. ({exc})", file=sys.stderr)
            print("[힌트] 폴더 권한과 경로를 확인하세요. -data-dir 옵션으로 다른 폴더를 지정할 수 있습니다.", file=sys.stderr)
            return 4
        except Exception as exc:  # noqa: BLE001
            logger.debug("예상하지 못한 오류", exc_info=True)
            print(f"[오류] 예상하지 못한 문제가 발생했습니다. ({type(exc).__name__}: {exc})", file=sys.stderr)
            print("[힌트] 입력값과 데이터 파일을 확인한 뒤 다시 시도하세요.", file=sys.stderr)
            return 1

    return wrapper