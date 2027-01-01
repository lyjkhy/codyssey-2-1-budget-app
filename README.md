# 나만의 용돈 기입장 (budget_app)

파이썬 표준 라이브러리만으로 만든 콘솔 용돈 기입장(가계부) 프로그램입니다. 수입과 지출을 기록하고, 검색, 월별 요약, 월 예산 초과 경고, CSV 가져오기/내보내기를 지원합니다. (코디세이 과제 2-1)

## 주요 기능

- 거래 추가(대화형 입력), 수정, 삭제
- 최신순 목록 조회와 조건 검색 (기간, 카테고리, 타입, 메모 검색어, 태그)
- 월별 요약: 수입/지출/잔액, 카테고리별 지출 TOP N, 예산 사용률과 초과 경고
- 월 예산 설정과 조회
- 카테고리 추가/조회/삭제 (거래에서 사용 중인 카테고리는 삭제 불가)
- CSV 가져오기/내보내기

## 실행 환경

- Python 3.10 이상 (개발과 검증: Python 3.15.2, Windows + PowerShell)
- 외부 패키지 없음 (표준 라이브러리만 사용)

## 설치와 실행

```powershell
cd\
winget install --id Python.Python.3.14 -e --source winget
winget install --id Git.Git -e --source winget
git clone https://github.com/lyjkhy/codyssey-2-1-budget-app.git
cd codyssey-2-1-budget-app
python -m budget_app -help
```

- 실행 형식: `python -m budget_app <명령> [옵션]`
- 모든 옵션은 대시 한 개(`-`)로 씁니다. 예: `-help`, `-limit`, `-from`
- 모든 명령에서 공통으로 쓸 수 있는 옵션
  - `-data-dir DIR`: 데이터 저장 폴더 (기본: `./data`)
  - `-verbose`: 실행 로그와 실행 시간 출력
  - `-help`: 도움말

## 명령 요약

| 명령 | 설명 |
|---|---|
| `add` | 거래를 추가합니다 (대화형 입력) |
| `list` | 최신순으로 거래 목록을 출력합니다 (`-limit N`, 기본 20) |
| `search` | 조건으로 거래를 검색합니다 (최신순) |
| `update` | 거래를 수정합니다 (바꿀 항목만 옵션으로 지정) |
| `delete` | 거래를 삭제합니다 |
| `budget set` / `budget show` | 월 예산을 설정/조회합니다 |
| `summary` | 월별 요약을 출력합니다 |
| `category list` / `add` / `remove` | 카테고리를 관리합니다 |
| `import` | CSV 파일에서 거래를 가져옵니다 |
| `export` | 거래를 CSV 파일로 내보냅니다 |

## 명령 사용 예시

```powershell
# 거래 추가 (날짜, 타입, 카테고리, 금액, 메모, 태그를 차례로 입력)
python -m budget_app add

# 최신순 목록 (최대 10건)
python -m budget_app list -limit 10

# 검색: 기간, 카테고리, 타입, 메모 검색어, 태그 조건을 조합
python -m budget_app search -from 2024-03-01 -to 2024-03-31 -category food -q 점심 -tag meal

# 수정: 바꿀 항목만 지정, 지정하지 않은 항목은 그대로 유지
python -m budget_app update -id TX-000002 -amount 13000 -memo "점심(수정)"

# 삭제
python -m budget_app delete -id TX-000002

# 월 예산 설정과 조회
python -m budget_app budget set -month 2024-03 -amount 400000
python -m budget_app budget show -month 2024-03

# 월별 요약 (지출 TOP 3)
python -m budget_app summary -month 2024-03 -top 3

# 카테고리 관리
python -m budget_app category list
python -m budget_app category add -name hobby
python -m budget_app category remove -name hobby

# CSV 가져오기/내보내기
python -m budget_app import -from samples/import_sample.csv
python -m budget_app export -out export.csv -month 2024-03
python -m budget_app export -out export.csv -from 2024-03-01 -to 2024-03-31
```

목록 출력 예시는 아래와 같습니다.

```text
TX-000004 | 2024-03-10 | expense | rent | 500000 | 월세 | #monthly
TX-000003 | 2024-03-05 | expense | transport | 1450 | 지하철
```

## 저장 파일 위치와 형식

- 기본 위치는 실행한 폴더의 `./data` 입니다. `-data-dir DIR` 옵션으로 바꿀 수 있습니다.
- 폴더와 파일은 처음 실행할 때 자동으로 만들어집니다.
- 파일 형식은 JSON Lines(`.jsonl`)이고, 한 줄이 한 개의 레코드입니다. 인코딩은 UTF-8입니다.

| 파일 | 내용 |
|---|---|
| `data/transactions.jsonl` | 거래 내역 |
| `data/categories.jsonl` | 카테고리 목록 |
| `data/budgets.jsonl` | 월별 예산 |

```json
{"id": "TX-000001", "type": "income", "date": "2024-03-01", "amount": 3000000, "category": "salary", "memo": "3월 급여", "tags": ["job"]}
{"name": "food"}
{"month": "2024-03", "amount": 400000}
```

각각 `transactions.jsonl`, `categories.jsonl`, `budgets.jsonl`의 한 줄 예시입니다. 기본 카테고리는 `food`, `transport`, `rent`, `salary`, `etc` 입니다.

## CSV 가져오기/내보내기

CSV는 UTF-8이고 첫 줄은 헤더입니다.

| 컬럼 | 필수 | 설명 | 예시 |
|---|---|---|---|
| `date` | Y | 날짜 (`YYYY-MM-DD`) | `2024-03-02` |
| `type` | Y | `income` 또는 `expense` | `expense` |
| `category` | Y | 등록된 카테고리 이름 | `food` |
| `amount` | Y | 0보다 큰 정수 (쉼표 허용) | `12000` |
| `memo` | N | 메모 | `점심` |
| `tags` | N | 쉼표로 구분한 태그 (쉼표가 있으면 큰따옴표로 감쌈) | `"meal,work"` |

```csv
date,type,category,amount,memo,tags
2024-03-01,income,salary,3000000,3월 급여,job
2024-03-02,expense,food,12000,점심,"meal,work"
```

- 가져오기(`import -from PATH`)
  - 한 행씩 읽어 검증하고, 올바른 행은 저장하고 잘못된 행은 건너뜁니다. 건너뛴 행은 줄 번호와 이유를 함께 출력합니다.
  - 필수 컬럼(`date`, `type`, `category`, `amount`)이 헤더에 없으면 아무것도 저장하지 않고 오류로 끝납니다. `memo`, `tags` 컬럼은 없어도 됩니다.
  - 등록되지 않은 카테고리의 행은 건너뜁니다. 먼저 `category add`로 등록하세요.
  - 거래 id는 가져오는 순서대로 새로 부여됩니다.
  - 예시 파일: `samples/import_sample.csv` (정상 4행과 잘못된 2행)
- 내보내기(`export -out PATH`)
  - `-month YYYY-MM` 또는 `-from/-to` 중 하나로 기간을 지정해야 합니다. 둘을 함께 쓸 수 없습니다.
  - 오래된 날짜부터 순서대로 저장합니다.
  - 파일은 BOM 없는 UTF-8입니다. Excel에서 한글이 깨져 보이면 "데이터 > 텍스트/CSV 가져오기"에서 UTF-8을 선택하세요. 가져오기는 BOM이 있는 UTF-8 파일도 읽을 수 있습니다.
## 설계와 동작 규칙

- **거래 id**: `TX-000001` 형식이며, 현재 가장 큰 번호 + 1로 부여합니다. 마지막 거래를 삭제하면 그 번호가 다시 쓰일 수 있습니다.
- **카테고리**: 처음 실행할 때 기본 카테고리가 자동으로 만들어집니다. 거래에서 사용 중인 카테고리는 삭제할 수 없습니다.
- **수정(`update`)**: 바꿀 항목만 옵션으로 지정합니다. 지정하지 않은 항목은 유지하고, `-memo ""`, `-tags ""`로 메모와 태그를 지울 수 있습니다.
- **목록과 검색**: 최신순으로 출력합니다. 파일을 한 줄씩 읽는 제너레이터(`yield`)로 처리하고, `-limit`이 있으면 `heapq.nlargest`로 필요한 건수만 유지해 전체를 메모리에 올리지 않습니다.
- **안전한 저장**: 수정, 삭제, 카테고리 삭제, 예산 저장은 임시 파일에 쓴 뒤 `os.replace`로 교체합니다. 중간에 실패해도 원본 파일이 깨지지 않습니다.
- **월별 요약**: 수입, 지출, 잔액, 지출 카테고리 TOP N, 예산 사용률을 보여 주고, 지출이 예산을 넘으면 경고합니다. 데이터가 없는 달은 "데이터 없음"으로 표시합니다.

## 오류 처리와 종료 코드

오류는 스택 트레이스 없이 **원인과 힌트** 두 줄로 출력합니다.

```text
[오류] transactions.jsonl 파일 1번째 줄이 손상되었습니다.
[힌트] 해당 줄을 직접 수정하거나 삭제한 뒤 다시 실행하세요.
```

| 종료 코드 | 의미 |
|---|---|
| 0 | 성공 |
| 1 | 예상하지 못한 오류 |
| 2 | 입력 오류 (형식, 범위, 사용 중인 카테고리 삭제 등) |
| 3 | 대상을 찾을 수 없음 (없는 거래 id, 없는 파일 등) |
| 4 | 저장소 오류 (데이터 파일 손상, 파일 입출력 실패) |
| 130 | 사용자가 중단함 (Ctrl+C) |

`-verbose` 옵션을 주면 실행 로그와 실행 시간을 함께 출력합니다.

## 프로젝트 구조

```text
budget_app/
  __main__.py     진입점 (python -m budget_app)
  cli.py          명령줄 인터페이스(argparse), 입출력 형식
  services.py     입력 검증과 업무 로직 (거래, 카테고리, 예산, 검색, 요약)
  transfer.py     CSV 가져오기/내보내기
  storage.py      JSONL 파일 저장소 (제너레이터 읽기, 원자적 쓰기)
  models.py       데이터 클래스 (Transaction, Budget)
  decorators.py   handle_errors, log_execution, measure_time
  errors.py       사용자 정의 예외 (원인, 힌트, 종료 코드)
samples/
  import_sample.csv   가져오기 예시 파일
screenshots/          실행 화면
```

- 의존 방향은 `cli → services/transfer → storage → models` 입니다.
- 데코레이터는 모든 `cmd_*` 명령 함수에 적용했습니다. `handle_errors`는 예외를 원인/힌트 메시지와 종료 코드로 바꾸고, `log_execution`과 `measure_time`은 `-verbose`에서 실행 정보를 보여 줍니다.
- 모든 함수와 메서드에 타입 힌트를 붙였습니다.

## 실행 화면

거래 추가와 카테고리 관리:

![거래 추가와 카테고리](screenshots/01_add_and_category.png)

월별 요약과 예산 초과 경고:

![월별 요약과 예산 경고](screenshots/02_summary_budget_warning.png)

오류 처리 (데이터 파일 손상):

![오류 처리](screenshots/03_error_handling.png) 
