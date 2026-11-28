---
name: my-hr-data
description: "이 폴더의 인사·조직 데이터(data/*.parquet, 직원 · 근태 · 급여 · 채용 공고 · 지원자 · 성과 평가)를 DuckDB로 조회할 때 쓰는 맥락. 재직자 · 인원 · 인건비 · 초과근로 · 퇴사율 · 채용 기간을 세거나, employees · attendance · payroll · job_openings · applicants · reviews 를 조인하거나, 숫자가 이상하게 나올 때(행 수로 센 인원, 한 달 밀린 수당, 지금 부서로 묶인 과거 값) 사용한다."
---

# 인사 데이터 분석 (my-metrics)

수업용 **합성 데이터**다. 직원 약 570명(재직 기준)의 IT · 제조 회사, 부서 8개.
기간은 **2024-07-01 ~ 2025-12-31**(급여 2024-07 ~ 2025-12 지급분). 마지막 달은 2025-12.
원문 사전은 `docs/데이터_사전.md`, 테이블 형식은 `schema.json`, 관계 그림은 `erd.html`.

## 먼저 지킬 것

- 지표를 세 달라는 말을 받으면 **`metrics/` 의 정의서를 먼저 찾아 그대로 센다.** 답 첫 줄에 따른 정의서 id를 적는다. 정의서가 없으면 세지 말고 정해야 할 가정(분모 · 기간 · 제외)을 먼저 묻는다 (`CLAUDE.md`).
- 데이터는 MCP 서버 `edata9-data` 로 조회한다: `list_tables` · `describe_table` · `query`(읽기 전용, SELECT/WITH 한 문장, 앞 20행만 돌려줌). 큰 결과는 집계해서 받는다.
- `../domain-data/다음달/` 은 쓰지 않는다.

## SQL 방언: DuckDB

- 테이블은 이름 그대로 쓴다(`employees`, `payroll` …). 스키마 접두어 없음.
- 날짜 리터럴: `DATE '2025-12-31'`. 월 문자열: `strftime(work_date, '%Y-%m')`. 월말: `last_day(d)`.
- 날짜 빼기는 일수(정수): `close_date - open_date`.
- 안전한 나눗셈: `a / NULLIF(b, 0)`. 정수끼리 `/` 는 DOUBLE을 돌려준다.
- `FILTER (WHERE …)` 집계, `GROUP BY ALL`, `QUALIFY` 를 쓸 수 있다.

## 엔터티 — «직원»이 무엇인가

**직원 = `employees` 한 행 (퇴사자 포함).** 688행이지만 재직자는 그보다 적다(2025-12-31 기준 567명).

**재직자 (기준일 d):** `hire_date <= d AND (leave_date IS NULL OR leave_date > d)`

```sql
SELECT COUNT(*) FROM employees
WHERE hire_date <= DATE '2025-12-31'
  AND (leave_date IS NULL OR leave_date > DATE '2025-12-31');   -- 567
```

| 엔터티 | 테이블 | 식별자 | 비고 |
|---|---|---|---|
| 직원 | `employees` | `emp_id` (E10001 …) | 퇴사자 포함. 부서 · 직급은 **지금 값 하나**만 있다 |
| 채용 공고 | `job_openings` | `opening_id` (R5001 …) | 결원 공고는 `replaced_emp_id` 로 대체 대상 직원을 가리킨다 |
| 지원자 | `applicants` | `applicant_id` (A200001 …) | 입사했으면 `hired_emp_id` 가 직원 사번 |

지원자와 직원은 다른 엔터티다. 지원자가 입사하면 `applicants.hired_emp_id = employees.emp_id` 로 이어진다.

## 테이블 — 한 행이 무엇인가

| 테이블 | 한 행 = | 키 | 행 수 |
|---|---|---|---:|
| `employees` | 직원 1명 (퇴사자 포함) | `emp_id` | 688 |
| `attendance` | 직원 1명의 근무일 하루 (주말·공휴일 없음, 연차·병가 포함) | `emp_id` + `work_date` | 207,454 |
| `payroll` | 직원 1명의 한 달 급여 **항목 1개** — 한 사람·한 달이 3행 | `pay_month` + `emp_id` + `pay_item` | 30,633 |
| `job_openings` | 채용 공고 1건 | `opening_id` | 146 |
| `applicants` | 공고 1건에 지원한 사람 1명 | `applicant_id` | 3,312 |
| `reviews` | 직원 1명의 한 해 성과 평가 | `emp_id` + `review_year` | 1,085 |

**관계 (값으로 확인함):**
- `employees` 1 : N `attendance` · `payroll` · `reviews` (`emp_id`, 고아 행 없음)
- `job_openings` 1 : N `applicants` (`opening_id`, 고아 행 없음)
- `applicants.hired_emp_id` → `employees.emp_id` — 127개 중 **6개는 employees 에 없다** (2025-12 말 마감 공고의 입사 예정자). INNER JOIN 하면 빠진다.
- `job_openings.replaced_emp_id` → `employees.emp_id` — 120개 모두 이어진다. 다만 진행중 공고 2건(R5151 · R5152)의 대체 대상은 아직 퇴사일이 없다.

**결측값이 뜻하는 것:** `leave_date` · `leave_reason` 비면 재직 중 / `close_date` 비면 진행중 공고 / `replaced_emp_id` 비면 증원 공고 / `hired_emp_id` 비면 입사하지 않은 지원자.

**코드 값:**
- `payroll.pay_item`: 기본급여 · 수당급여 · 기타급여
- `attendance.work_type`: 근무 · 연차 · 병가 (연차·병가는 `regular_hours = 0`, 초과근로 0)
- `job_openings.status`: 채용완료 · 진행중 · 취소 / `opening_type`: 결원 · 증원
- `applicants.last_stage`: 서류 → 1차면접 → 2차면접 → 처우협의 → 입사
- `reviews.rating`: S · A · B · C (S가 가장 높음)

## 표준 거르기

**항상 거를 것은 없다.** 테스트 · 내부 데이터 플래그가 없다. 거르기는 지표 정의서마다 정한다.

## 자주 묻는 지표

### 직원 한 명당 월 인건비 — 정의서 있음
- **정의서:** `metrics/직원_한_명당_월_인건비.json` (id `labor_cost_per_employee`). 이 정의서의 SQL을 그대로 쓴다.
- **식:** 그 달 `payroll.amount` 합 ÷ 그 달 `payroll` 의 `COUNT(DISTINCT emp_id)`, 지급월(`pay_month`) 기준, 거르기 · 제외 없음, 분모 50명 미만이면 표시하지 않음.
- **2025-12:** 2,675,591,500 ÷ 572 = **4,677,608원**.
- **주의:** 분모는 «그 달 급여를 받은 사람»이라 월말 재직자(567)가 아니다(12월 중 퇴사자 5명 포함). 1월 · 9/10월은 상여 · 성과급 때문에 높다. 상여와 식대는 둘 다 기타급여라 나눌 수 없다.

### 1인당 초과근로 — 정의서 없음
- **사전의 정의:** 그 달 `attendance.overtime_hours` 합 ÷ 그 달 `attendance` 에 나온 사번 수.
- **2025-12 (사전 정의대로):** 8,660 ÷ 572 = 15.14시간.
- **정의서가 없으니 세기 전에 물을 것:** 분모(월중 입·퇴사자 포함 여부, 월말 재직자), 기간(월 합계인지 근무일당인지 — 달마다 근무일 수가 18~23일로 다르다), 제외(팀장 · 본부장).

### 퇴사율 — 정의서 없음
- **사전에 있는 것:** 퇴사자 수 = `leave_date` 가 그 기간에 있는 직원 수. 퇴사율의 분모는 사전에 없다.
- **정의서가 없으니 세기 전에 물을 것:** 분모(월초 · 월말 · 평균 재직자, 급여 인원), 기간(당월 vs 최근 12개월 — 2025-12 기준 약 0.9% vs 약 16%로 크게 다르다), 제외(계약만료 · 계약직).

### 그 밖에 사전에 있는 정의
- 인건비 = `payroll.amount` 합 (세 항목 전부)
- 월 인원 = 그 달 `payroll` 의 `COUNT(DISTINCT emp_id)`
- 채용 기간 = 채용완료 공고의 `close_date - open_date` (일)

## 회사 규칙 (숫자를 읽을 때)

- **시간외수당은 다음 달 지급:** 수당급여 = 전월 초과근로 × 통상시급 × 1.5 + 직책수당(팀장 30만 · 본부장 60만).
- **정기 인상은 3월:** 2025-03 급여부터 기본급여가 오른다.
- **기타급여:** 매달 식대 20만 원 + 명절 상여(기본급여 50%, 2024-09 · 2025-01 · 2025-10) + 전년도 성과급(1월).
- 입사 · 퇴사가 있는 달의 기본급여 · 식대는 재직 일수로 일할 계산한다.
- 성과 평가는 그해 9월 30일 이전 입사자 중 12월 31일 재직자만 받는다.

## 신입이 하는 실수

- **`payroll` 행 수로 인원을 센다.** 직원 한 명에 항목이 세 행이라 세 배가 된다 → `COUNT(DISTINCT emp_id)`. (2025-12: 행 1,716 vs 사번 572)
- **12월 수당급여를 12월 초과근로로 읽는다.** 수당급여는 한 달 뒤에 지급된다 → 12월 수당은 11월 초과근로분. 초과근로가 생긴 달 기준으로 보려면 `pay_month` 를 한 달 당겨 맞춘다. 2025-12 초과근로분은 데이터에 없다(2026-01 지급).
- **지난 달도 지금 부서로 묶인다.** `employees.dept` 는 지금 소속 하나뿐이라 부서 이동 이력이 없다. 과거 월을 부서별로 나누면 그때 부서가 아니라 **지금 부서** 기준이다. 답에 이 사실을 적는다. 직급 · 직책도 같다.

## 자주 쓰는 쿼리

### 월 인원 (급여 기준)
```sql
SELECT pay_month, COUNT(DISTINCT emp_id) AS headcount
FROM payroll
GROUP BY 1 ORDER BY 1;
```

### 부서별 1인당 인건비 (지금 부서 기준)
```sql
SELECT e.dept,
       SUM(p.amount) / COUNT(DISTINCT p.emp_id) AS cost_per_emp,
       COUNT(DISTINCT p.emp_id) AS n          -- 50명 미만이면 값을 보고하지 않는다
FROM payroll p JOIN employees e USING (emp_id)
WHERE p.pay_month = '2025-12'
GROUP BY 1 ORDER BY 2 DESC;
```

### 초과근로 발생월과 수당 지급월 맞추기
```sql
WITH ot AS (
  SELECT strftime(work_date, '%Y-%m') AS m, SUM(overtime_hours) AS ot_hours
  FROM attendance GROUP BY 1
), allow AS (
  SELECT strftime(strptime(pay_month, '%Y-%m') - INTERVAL 1 MONTH, '%Y-%m') AS m,   -- 지급월 → 발생월
         SUM(amount) AS allowance
  FROM payroll WHERE pay_item = '수당급여' GROUP BY 1
)
SELECT m, ot_hours, allowance FROM ot LEFT JOIN allow USING (m) ORDER BY m;
```

### 기간 중 퇴사자 수 (사유별)
```sql
SELECT leave_reason, COUNT(*) AS leavers
FROM employees
WHERE leave_date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31'
GROUP BY 1 ORDER BY 2 DESC;
```

### 채용 기간 (채용완료 공고)
```sql
SELECT dept, COUNT(*) AS filled, MEDIAN(close_date - open_date) AS median_days
FROM job_openings
WHERE status = '채용완료'
GROUP BY 1 ORDER BY 3 DESC;
```

## 데이터 최신 여부

한 번 추출한 파일이라 갱신되지 않는다. 마지막 달 확인:
```sql
SELECT MAX(pay_month) FROM payroll;            -- 2025-12
SELECT MAX(work_date) FROM attendance;         -- 2025-12-31
```
