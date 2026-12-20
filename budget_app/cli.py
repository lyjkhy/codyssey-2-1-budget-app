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
from budget_app.transfer import ImportExportService
from budget_app.services import parse_date

from budget_app.models import Transaction
from budget_app.services import (
    BudgetService,
    CategoryService,
    MonthlySummary,
    QueryService,
    SearchCriteria,
    SummaryService,
    TransactionService,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_month,
    parse_tags,
    parse_type,
)
from budget_app.storage import (
    DEFAULT_DATA_DIR,
    BudgetStore,
    CategoryStore,
    TransactionRepository,
)

T = TypeVar("T")

DEFAULT_LIST_LIMIT = 20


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
    query_service: QueryService
    budget_service: BudgetService
    summary_service: SummaryService
    transfer_service: ImportExportService

def build_services(data_dir: Path) -> Services:
    """데이터 폴더를 기준으로 저장소와 서비스를 조립한다."""
    category_store = CategoryStore(data_dir)
    transactions = TransactionRepository(data_dir)
    category_service = CategoryService(category_store, transactions)
    transaction_service = TransactionService(transactions, category_service)
    query_service = QueryService(transactions)
    budget_store = BudgetStore(data_dir)
    budget_service = BudgetService(budget_store)
    summary_service = SummaryService(transactions, budget_store)
    transfer_service = ImportExportService(transactions, category_service, query_service)
    return Services(
        transactions,
        category_service,
        transaction_service,
        query_service,
        budget_service,
        summary_service,
        transfer_service,
    )


def prompt_until_valid(label: str, convert: Callable[[str], T]) -> T:
    """입력이 올바를 때까지 같은 항목을 다시 묻는다."""
    while True:
        try:
            return convert(input(f"{label}: "))
        except ValidationError as exc:
            print(f"[오류] {exc.message}", file=sys.stderr)
            if exc.hint:
                print(f"[힌트] {exc.hint}", file=sys.stderr)


def format_transaction(tx: Transaction) -> str:
    """거래 1건을 한 줄 문자열로 만든다."""
    line = (
        f"{tx.id} | {tx.date.isoformat()} | {tx.type:<7} | "
        f"{tx.category} | {tx.amount} | {tx.memo}"
    )
    if tx.tags:
        line += " | " + " ".join(f"#{tag}" for tag in tx.tags)
    return line.rstrip()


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
def cmd_list(args: argparse.Namespace) -> int:
    """최신순으로 거래 목록을 출력한다."""
    services = build_services(args.data_dir)
    transactions = services.query_service.latest(args.limit)
    if not transactions:
        print("저장된 거래가 없습니다. add 명령으로 먼저 거래를 추가하세요.")
        return 0
    for tx in transactions:
        print(format_transaction(tx))
    return 0


@handle_errors
@log_execution
@measure_time
def cmd_search(args: argparse.Namespace) -> int:
    """조건에 맞는 거래를 최신순으로 출력한다."""
    services = build_services(args.data_dir)
    criteria = SearchCriteria(
        date_from=parse_date(args.date_from) if args.date_from else None,
        date_to=parse_date(args.date_to) if args.date_to else None,
        category=args.category.strip() if args.category else None,
        tx_type=parse_type(args.tx_type) if args.tx_type else None,
        keyword=args.keyword,
        tag=args.tag,
    )
    results = services.query_service.search(criteria, args.limit)
    if not results:
        print("[검색 결과] 조건에 맞는 거래가 없습니다.")
        return 0
    print(f"[검색 결과] {len(results)}건")
    for tx in results:
        print(format_transaction(tx))
    return 0


@handle_errors
@log_execution
@measure_time
def cmd_update(args: argparse.Namespace) -> int:
    """-id로 지정한 거래에서 입력한 항목만 수정한다 (옵션 방식)."""
    services = build_services(args.data_dir)
    updated = services.transaction_service.update(
        args.tx_id,
        tx_date=parse_date(args.new_date) if args.new_date is not None else None,
        tx_type=args.new_type,
        category=args.new_category,
        amount=parse_amount(args.new_amount) if args.new_amount is not None else None,
        memo=args.new_memo,
        tags=parse_tags(args.new_tags) if args.new_tags is not None else None,
    )
    print(f"[수정 완료] id={updated.id}")
    print(format_transaction(updated))
    return 0


@handle_errors
@log_execution
@measure_time
def cmd_delete(args: argparse.Namespace) -> int:
    """-id로 지정한 거래를 삭제한다."""
    services = build_services(args.data_dir)
    deleted_id = services.transaction_service.delete(args.tx_id)
    print(f"[삭제 완료] id={deleted_id}")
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


def format_summary(summary: MonthlySummary, top: int) -> list[str]:
    """월별 요약을 출력용 문자열 목록으로 만든다."""
    if not summary.has_data:
        return [f"[{summary.month}] 데이터 없음 (해당 월의 거래가 없습니다)"]
    lines = [
        f"총 수입: {summary.income}원",
        f"총 지출: {summary.expense}원",
        f"잔액: {summary.balance}원",
    ]
    if summary.budget is None:
        lines.append("예산: 설정 안 됨 (budget set 으로 설정할 수 있습니다)")
    else:
        usage = summary.usage_percent or 0.0
        lines.append(f"예산: {summary.budget}원 (사용률 {usage:.1f}%)")
        if summary.over_budget:
            over = summary.expense - summary.budget
            lines.append(f"[경고] 예산을 {over}원 초과했습니다!")
    lines.append("")
    lines.append(f"지출 TOP {top}")
    if not summary.top_expenses:
        lines.append("지출 내역이 없습니다.")
    for rank, item in enumerate(summary.top_expenses, start=1):
        lines.append(f"{rank}) {item.category} {item.amount}원")
    return lines


@handle_errors
@log_execution
@measure_time
def cmd_budget_set(args: argparse.Namespace) -> int:
    """월 예산을 설정한다."""
    services = build_services(args.data_dir)
    budget = services.budget_service.set_budget(args.month, parse_amount(args.amount))
    print(f"[저장 완료] {budget.month} 예산 {budget.amount}원")
    return 0


@handle_errors
@log_execution
@measure_time
def cmd_budget_show(args: argparse.Namespace) -> int:
    """월 예산을 조회한다."""
    services = build_services(args.data_dir)
    budget = services.budget_service.get_budget(args.month)
    if budget is None:
        print(f"[안내] {args.month} 예산이 설정되어 있지 않습니다. budget set 으로 설정하세요.")
        return 0
    print(f"{budget.month} 예산 {budget.amount}원")
    return 0


@handle_errors
@log_execution
@measure_time
def cmd_summary(args: argparse.Namespace) -> int:
    """월별 요약(수입/지출/잔액, 예산 사용률, 지출 TOP N)을 출력한다."""
    services = build_services(args.data_dir)
    summary = services.summary_service.summarize(args.month, args.top)
    for line in format_summary(summary, args.top):
        print(line)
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

    list_cmd = commands.add_parser(
        "list",
        parents=[common],
        add_help=False,
        help="최신순으로 거래 목록을 출력합니다.",
    )
    _add_help(list_cmd)
    list_cmd.add_argument(
        "-limit",
        type=int,
        default=DEFAULT_LIST_LIMIT,
        metavar="N",
        help=f"출력할 최대 건수 (기본: {DEFAULT_LIST_LIMIT})",
    )
    list_cmd.set_defaults(handler=cmd_list)

    search = commands.add_parser(
        "search",
        parents=[common],
        add_help=False,
        help="조건으로 거래를 검색합니다 (최신순).",
    )
    _add_help(search)
    search.add_argument(
        "-from", dest="date_from", metavar="YYYY-MM-DD", help="검색 시작일"
    )
    search.add_argument("-to", dest="date_to", metavar="YYYY-MM-DD", help="검색 종료일")
    search.add_argument("-category", help="카테고리")
    search.add_argument(
        "-type", dest="tx_type", metavar="TYPE", help="타입 (income/expense)"
    )
    search.add_argument("-q", dest="keyword", metavar="KEYWORD", help="메모 검색어")
    search.add_argument("-tag", help="태그")
    search.add_argument(
        "-limit", type=int, default=None, metavar="N", help="출력할 최대 건수 (기본: 전체)"
    )
    search.set_defaults(handler=cmd_search)

    update = commands.add_parser(
        "update",
        parents=[common],
        add_help=False,
        help="거래를 수정합니다 (바꿀 항목만 옵션으로 지정).",
    )
    _add_help(update)
    update.add_argument(
        "-id", dest="tx_id", required=True, metavar="ID", help="수정할 거래 id"
    )
    update.add_argument(
        "-date", dest="new_date", metavar="YYYY-MM-DD", help="새 날짜"
    )
    update.add_argument(
        "-type", dest="new_type", metavar="TYPE", help="새 타입 (income/expense)"
    )
    update.add_argument("-category", dest="new_category", help="새 카테고리")
    update.add_argument("-amount", dest="new_amount", metavar="AMOUNT", help="새 금액")
    update.add_argument("-memo", dest="new_memo", help="새 메모 (빈 문자열이면 삭제)")
    update.add_argument(
        "-tags", dest="new_tags", help="새 태그 (쉼표로 구분, 빈 문자열이면 삭제)"
    )
    update.set_defaults(handler=cmd_update)

    delete = commands.add_parser(
        "delete", parents=[common], add_help=False, help="거래를 삭제합니다."
    )
    _add_help(delete)
    delete.add_argument(
        "-id", dest="tx_id", required=True, metavar="ID", help="삭제할 거래 id"
    )
    delete.set_defaults(handler=cmd_delete)

    budget = commands.add_parser(
        "budget", add_help=False, help="월 예산을 관리합니다 (set/show)."
    )
    _add_help(budget)
    budget_actions = budget.add_subparsers(dest="action", metavar="<action>")

    budget_set = budget_actions.add_parser(
        "set", parents=[common], add_help=False, help="월 예산을 설정합니다."
    )
    _add_help(budget_set)
    budget_set.add_argument("-month", required=True, metavar="YYYY-MM", help="예산 월")
    budget_set.add_argument(
        "-amount", required=True, metavar="AMOUNT", help="예산 금액(양수)"
    )
    budget_set.set_defaults(handler=cmd_budget_set)

    budget_show = budget_actions.add_parser(
        "show", parents=[common], add_help=False, help="월 예산을 조회합니다."
    )
    _add_help(budget_show)
    budget_show.add_argument("-month", required=True, metavar="YYYY-MM", help="조회할 월")
    budget_show.set_defaults(handler=cmd_budget_show)

    summary = commands.add_parser(
        "summary", parents=[common], add_help=False, help="월별 요약을 출력합니다."
    )
    _add_help(summary)
    summary.add_argument("-month", required=True, metavar="YYYY-MM", help="요약할 월")
    summary.add_argument(
        "-top", type=int, default=3, metavar="N", help="지출 TOP N (기본: 3)"
    )
    summary.set_defaults(handler=cmd_summary)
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

    import_cmd = commands.add_parser(
        "import",
        parents=[common],
        add_help=False,
        help="CSV 파일에서 거래를 가져옵니다.",
    )
    _add_help(import_cmd)
    import_cmd.add_argument(
        "-from",
        dest="source",
        type=Path,
        required=True,
        metavar="PATH",
        help="가져올 CSV 파일 경로",
    )
    import_cmd.set_defaults(handler=cmd_import)

    export_cmd = commands.add_parser(
        "export",
        parents=[common],
        add_help=False,
        help="거래를 CSV 파일로 내보냅니다.",
    )
    _add_help(export_cmd)
    export_cmd.add_argument(
        "-out",
        dest="out",
        type=Path,
        required=True,
        metavar="PATH",
        help="저장할 CSV 파일 경로",
    )
    export_cmd.add_argument(
        "-month", metavar="YYYY-MM", help="내보낼 월 (-from/-to 와 함께 사용 불가)"
    )
    export_cmd.add_argument(
        "-from", dest="date_from", metavar="YYYY-MM-DD", help="내보낼 기간의 시작일"
    )
    export_cmd.add_argument(
        "-to", dest="date_to", metavar="YYYY-MM-DD", help="내보낼 기간의 종료일"
    )
    export_cmd.set_defaults(handler=cmd_export)

    return parser


@handle_errors
@log_execution
@measure_time
def cmd_import(args: argparse.Namespace) -> int:
    """CSV 파일에서 거래를 가져온다."""
    services = build_services(args.data_dir)
    result = services.transfer_service.import_csv(args.source)
    print(f"[완료] 가져오기: 저장 {result.imported}건, 건너뜀 {result.skipped}건")
    for message in result.errors:
        print(f"  - {message}")
    return 0


@handle_errors
@log_execution
@measure_time
def cmd_export(args: argparse.Namespace) -> int:
    """조건에 맞는 거래를 CSV 파일로 내보낸다."""
    services = build_services(args.data_dir)
    count = services.transfer_service.export_csv(
        args.out,
        month=args.month,
        date_from=parse_date(args.date_from) if args.date_from else None,
        date_to=parse_date(args.date_to) if args.date_to else None,
    )
    print(f"[완료] {args.out} ({count}건 내보냄)")
    return 0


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
