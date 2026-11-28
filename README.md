# 내 지표 사전 — 인사 데이터

지표마다 **정의서 한 장**이 있고, 카드는 정의서대로만 값을 계산합니다.
정의서(`metrics/` 폴더의 JSON)를 고치거나 새로 넣으면 코드를 고치지 않아도 카드와 대시보드가 바뀝니다.

데이터는 직원 약 570명(재직 기준) IT · 제조 회사의 인사 시스템 추출본입니다. 수업용 **합성 데이터**이고 실제 회사 · 사람과 관계가 없습니다. 기간은 2024-07 ~ 2025-12입니다.

## 돌려보기 · 올리기

```
python -m http.server 8001
```

http://localhost:8001 을 엽니다. 처음 열 때 데이터 엔진(DuckDB-WASM)을 jsdelivr 에서 받습니다. 테이블은 SQL에 나올 때 그 테이블만 받습니다.
올릴 때는 이 폴더를 GitHub 저장소로 만들고 Vercel → Import → Application Preset: Other → Deploy. 서버 함수도 API 키도 없습니다.

## 지금 들어 있는 지표

| 지표 | id | 정의 | 2025-12 |
|---|---|---|---:|
| 직원 한 명당 월 인건비 | `labor_cost_per_employee` | 그 달 지급된 급여 합계(기본 · 수당 · 기타) ÷ 그 달 급여에 나온 사번 수. 지급월 기준 | 4,677,608원 |

- 분모는 «그 달 급여를 받은 사람»이라 월말 재직자 수와 다릅니다(그 달 중간 퇴사자 포함).
- 1월(설 상여 + 전년도 성과급)과 10월(추석 상여)은 기타급여 때문에 크게 튑니다. 3월부터는 정기 인상으로 기본급여가 오르고, 수당급여는 초과근로보다 한 달 늦게 움직입니다.
- 이 지표로 답할 수 없는 것: 초과근로가 생긴 달 기준의 인건비, 상여와 식대 각각의 금액.

## 파일

| 파일 | 하는 일 |
|---|---|
| `metrics/*.json` | ★ **정의서** — 여섯 요소(분자 · 분모 · 기간 · 거르기 · 제외 · 최소 표본), 계산 SQL, 출처(계보), 버린 정의와 이유. **사람이 정한다** |
| `metrics/index.json` | 카드로 보여 줄 정의서 파일 이름 목록. 정의서를 새로 만들면 여기에도 한 줄 더한다 |
| `dashboard.json` | «대시보드» 탭 구성. `headline`(위에 크게) · `trends`(월별 추이)에 **지표 id만** 적는다. 숫자는 카드와 같은 계산을 그대로 쓰고, 대시보드용 SQL은 없다 |
| `app.js` · `index.html` · `style.css` | 화면. 지표 이름도 «무엇을 셀지»도 들어 있지 않다 |
| `data/*.parquet` · `schema.json` | 인사 데이터 6개 테이블과 테이블 설명(한 행이 무엇인지 · 행 수 · 열) |
| `docs/데이터_사전.md` | 원본 데이터 사전 — 컬럼 뜻, 회사의 지표 기준, 급여 규칙 |
| `erd.html` | 테이블 관계도. 값이 실제로 이어지는 선만 그었다 |
| `tools/duckdb_mcp.py` · `.mcp.json` | Claude Code가 이 폴더의 데이터에 직접 SQL을 돌리는 연결 (읽기 전용, 배포 제외) |
| `tools/check_metrics.py` | 정의서를 파이썬으로 다시 계산해 화면의 숫자와 맞춰 본다 (배포 제외) |

## 데이터

| 테이블 | 한 행 = | 행 수 |
|---|---|---:|
| `employees` | 직원 1명 (퇴사자 포함) | 688 |
| `attendance` | 직원 1명의 근무일 하루 | 207,454 |
| `payroll` | 직원 1명의 한 달 급여 **항목 1개** (한 사람 · 한 달이 3행) | 30,633 |
| `job_openings` | 채용 공고 1건 | 146 |
| `applicants` | 공고 1건에 지원한 사람 1명 | 3,312 |
| `reviews` | 직원 1명의 한 해 성과 평가 | 1,085 |

이름 · 연락처 같은 개인을 알아볼 수 있는 열은 없습니다. 직원은 사번(`emp_id`)으로만 나옵니다.

## 정의서 한 장의 모양

```json
{
  "id": "labor_cost_per_employee",
  "name": "직원 한 명당 월 인건비",
  "purpose": "무엇을 재려는지 한 문장",
  "kind": "base",
  "unit": "원",
  "scale": 1,
  "elements": {
    "numerator": "…", "denominator": "…", "period": "…", "filter": "…", "exclusion": "…",
    "min_sample": { "value": 50, "reason": "…" }
  },
  "sql": "SELECT SUM(amount) AS numerator, COUNT(DISTINCT emp_id) AS denominator FROM payroll WHERE pay_month = '{month}'",
  "sources": ["payroll.pay_month", "payroll.emp_id", "payroll.amount"],
  "rejected": [ { "name": "버린 정의", "sql": "…", "reason": "버린 이유" } ],
  "unanswerable": "이 지표로 답할 수 없는 것"
}
```

- SQL은 `numerator` 열(나누는 지표면 `denominator` 열도)을 돌려줍니다. `{month}` · `{month_start}` · `{month_end}`는 화면의 기준월로 바뀝니다.
- 분모가 있으면 기본으로 `numerator ÷ denominator × 100`(%)으로 계산합니다. 금액처럼 %가 아닌 지표는 `"scale": 1`을 적습니다. 분모가 `min_sample` 미만이면 값을 표시하지 않습니다.
- `"kind": "derived"`는 다른 지표를 가져다 씁니다: `"inputs": {"a": "…", "b": "…"}`, `"formula": "a / b"`.
- 요소가 비어 있으면 카드에 **정의 미완성**이 뜨고, 어느 요소가 비었는지 알려 줍니다.

## 지키는 것

- **읽기만 합니다.** SELECT · WITH로 시작하는 한 문장만 실행합니다. 정의서에 바꾸는 명령이 들어 있으면 그 카드만 «계산 오류»가 됩니다.
- 모든 숫자 옆에 SQL이 있습니다(카드의 «SQL 보기»).
- 계산은 브라우저 안에서만 합니다. 데이터는 밖으로 나가지 않습니다.

## 확인한 것

- 파이썬 DuckDB(`tools/check_metrics.py`)로 다시 계산한 2025-12 값이 4,677,608원입니다(2,675,591,500 ÷ 572).
- 분자 · 분모를 원본 테이블에서 따로 센 값과 같습니다. `payroll` 행 수로 분모를 세면 1,716(세 배)이 됩니다.
- 화면 기준월은 2025-01 ~ 2025-12만 고를 수 있습니다(`app.js`의 `MONTHS`). 데이터의 2024-07 ~ 12는 화면에 나오지 않습니다.
