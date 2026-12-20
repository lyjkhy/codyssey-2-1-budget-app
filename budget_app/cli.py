"""CLI 계층: 명령행 인자 해석, 대화형 입력, 화면 출력."""

import argparse
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, TypeVar

from budget_app.decorators import handle_errors, log_execution, measure_time
from budget_app.errors import ValidationError
from budget_app.services import (
    CategoryService,
    TransactionService,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_tags,
    parse_type,
)
from budget_app.storage import (
    DEFAULT_DATA_DIR,
    CategoryStore,
    TransactionRepository,
)

T = TypeVar("T")


class BudgetArgumentParser(argparse.ArgumentParser):
    """인자 오류를 스택트레이스 없이 [오류]/[힌트] 형식으로 출력한다."""

    def error(self, message: str) -> NoReturn:
        print(f"[오류] 명령 입력이 올바르지 않습니다. ({message})", file=sys.stderr)
        print(f"[힌트] '{self.prog} -help' 로 사용 방법을 확인하세요.", file=sys.stderr)
        raise SystemExit(2)


@dataclass
class Services:
    """CLI가 사용하는 저장소와 서비스를 한데 묶는다."""

    transactions: TransactionRepository
    category_service: CategoryService
    transaction_service: TransactionService


def build_services(data_dir: Path) -> Services:
    """데이터 폴더를 기준으로 저장소와 서비스를 조립한다."""
    category_store = CategoryStore(data_dir)
    transactions = TransactionRepository(data_dir)
    category_service = CategoryService(category_store, transactions)
    transaction_service = TransactionService(transactions, category_service)
    return Services(transactions, category_service, transaction_service)


def prompt_until_valid(label: str, convert: Callable[[str], T]) -> T:
    """입력이 올바를 때까지 같은 항목을 다시 묻는다."""
    while True:
        try:
            return convert(input(f"{label}: "))
        except ValidationError as exc:
            print(f"[오류] {exc.message}", file=sys.stderr)
            if exc.hint:
                print(f"[힌트] {exc.hint}", file=sys.stderr)


@handle_errors
@log_execution
@measure_time
def cmd_add(args: argparse.Namespace) -> int:
    """거래를 대화형으로 입력받아 저장한다."""
    services = build_services(args.data_dir)
    tx_date = prompt_until_valid("날짜(YYYY-MM-DD)", parse_date)
    tx_type = prompt_until_valid("타입(income/expense)", parse_type)
    category = prompt_until_valid("카테고리", services.category_service.require)
    amount = prompt_until_valid("금액(양수)", parse_amount)
    memo = input("메모(선택): ")
    tags = parse_tags(input("태그(쉼표로 구분, 없으면 엔터): "))
    tx = services.transaction_service.add(
        tx_date, tx_type, category, amount, memo, tags
    )
    print(f"[저장 완료] id={tx.id}")
    return 0


@handle_errors
@log_execution
@measure_time
def cmd_category_list(args: argparse.Namespace) -> int:
    """등록된 카테고리를 출력한다."""
    services = build_services(args.data_dir)
    names = services.category_service.list_names()
    if not names:
        print("등록된 카테고리가 없습니다. category add 로 먼저 등록하세요.")
        return 0
    for name in names:
        print(f"- {name}")
    return 0


@handle_errors
@log_execution
@measure_time
def cmd_category_add(args: argparse.Namespace) -> int:
    """카테고리를 추가한다. -name이 없으면 입력을 받는다."""
    services = build_services(args.data_dir)
    if args.name is None:
        name = prompt_until_valid("카테고리명", parse_category_name)
    else:
        name = args.name
    added = services.category_service.add(name)
    print(f"[저장 완료] category={added}")
    return 0


@handle_errors
@log_execution
@measure_time
def cmd_category_remove(args: argparse.Namespace) -> int:
    """카테고리를 삭제한다. 사용 중인 카테고리는 삭제할 수 없다."""
    services = build_services(args.data_dir)
    if args.name is None:
        name = prompt_until_valid("삭제할 카테고리명", parse_category_name)
    else:
        name = args.name
    removed = services.category_service.remove(name)
    print(f"[삭제 완료] category={removed}")
    return 0


def _add_help(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-help", action="help", help="도움말을 출력합니다.")


def build_parser() -> argparse.ArgumentParser:
    """모든 명령과 옵션을 정의한다. 옵션 표기는 '-'로 통일한다."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "-data-dir",
        dest="data_dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        metavar="DIR",
        help="데이터 저장 폴더 (기본: ./data)",
    )
    common.add_argument(
        "-verbose", action="store_true", help="실행 로그와 실행 시간을 출력합니다."
    )

    parser = BudgetArgumentParser(
        prog="python -m budget_app",
        description="나만의 용돈 기입장 (콘솔 가계부)",
        add_help=False,
    )
    _add_help(parser)
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    add = commands.add_parser(
        "add", parents=[common], add_help=False, help="거래를 추가합니다 (대화형 입력)."
    )
    _add_help(add)
    add.set_defaults(handler=cmd_add)

    category = commands.add_parser(
        "category", add_help=False, help="카테고리를 관리합니다 (add/list/remove)."
    )
    _add_help(category)
    actions = category.add_subparsers(dest="action", metavar="<action>")

    cat_list = actions.add_parser(
        "list", parents=[common], add_help=False, help="카테고리 목록을 출력합니다."
    )
    _add_help(cat_list)
    cat_list.set_defaults(handler=cmd_category_list)

    cat_add = actions.add_parser(
        "add", parents=[common], add_help=False, help="카테고리를 추가합니다."
    )
    _add_help(cat_add)
    cat_add.add_argument("-name", help="카테고리 이름 (생략하면 입력을 받습니다).")
    cat_add.set_defaults(handler=cmd_category_add)

    cat_remove = actions.add_parser(
        "remove", parents=[common], add_help=False, help="카테고리를 삭제합니다."
    )
    _add_help(cat_remove)
    cat_remove.add_argument("-name", help="카테고리 이름 (생략하면 입력을 받습니다).")
    cat_remove.set_defaults(handler=cmd_category_remove)

    return parser


def configure_logging(verbose: bool) -> None:
    """-verbose일 때만 실행 로그(INFO)를 stderr로 출력한다."""
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="[%(levelname)s] %(message)s",
        stream=sys.stderr,
    )


def main(argv: list[str] | None = None) -> int:
    """프로그램 진입점. 종료 코드를 반환한다."""
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(getattr(args, "verbose", False))
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 0
    return handler(args)