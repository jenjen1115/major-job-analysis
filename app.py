import io
import re
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="전공·직업 일치도 분석",
    page_icon="📊",
    layout="wide",
)

st.title("📊 전공과 직업의 일치도 분석")
st.caption("CSV를 업로드하면 실제 데이터의 구조를 확인하고, 선택한 컬럼을 기준으로 분석합니다.")

# 업로드 전에는 안내만 표시합니다. 임의 데이터·가상 KPI·예시 그래프는 만들지 않습니다.
uploaded_file = st.file_uploader(
    "분석할 CSV 파일을 선택하세요",
    type=["csv"],
    help="파일은 현재 세션의 메모리에서만 처리하며 서버 디스크에 영구 저장하지 않습니다.",
)

if uploaded_file is None:
    st.info("CSV 파일을 업로드하면 행 수, 컬럼, 미리보기, 결측치 및 분석 결과가 표시됩니다.")
    st.markdown(
        """
        **사용 방법**
        1. CSV 파일을 업로드합니다.
        2. 실제 컬럼명을 확인합니다.
        3. 연령·직업·산업·성별·가구 소득·교육정도에 해당하는 컬럼을 직접 매핑합니다.
        4. 분석 결과와 결측치 현황을 확인합니다.

        **주의:** 개인별 관측치가 아닌 집계 자료이거나 연령대·소득 구간처럼 범주형 값인 경우,
        평균연령·평균가구 소득 등의 평균은 계산할 수 없습니다.
        """
    )
    st.stop()


def read_csv_with_fallback(file_bytes):
    """요청한 순서대로 인코딩을 시도합니다."""
    errors = []
    for encoding in ("utf-8-sig", "utf-8", "cp949"):
        try:
            frame = pd.read_csv(io.BytesIO(file_bytes), encoding=encoding)
            return frame, encoding
        except UnicodeDecodeError as exc:
            errors.append(f"{encoding}: {exc}")
        except pd.errors.EmptyDataError:
            raise ValueError("CSV 파일에 읽을 수 있는 데이터가 없습니다. 빈 파일인지 확인해 주세요.")
        except pd.errors.ParserError as exc:
            raise ValueError(f"CSV 형식을 해석하지 못했습니다. 구분자와 따옴표 형식을 확인해 주세요. ({exc})")
    raise ValueError(
        "지원하는 인코딩(UTF-8-SIG, UTF-8, CP949)으로 파일을 읽지 못했습니다. "
        "CSV 인코딩을 확인해 주세요."
    )


try:
    file_bytes = uploaded_file.getvalue()
    if not file_bytes or not file_bytes.strip():
        st.error("업로드한 파일이 비어 있습니다. 데이터가 포함된 CSV를 선택해 주세요.")
        st.stop()

    df, used_encoding = read_csv_with_fallback(file_bytes)

    if df.empty or len(df.columns) == 0:
        st.error("CSV에 분석할 행 또는 컬럼이 없습니다.")
        st.stop()

    # 공백이 있는 헤더를 정리하되 실제 컬럼명은 가능한 한 유지합니다.
    df.columns = [str(c).strip() for c in df.columns]

except ValueError as exc:
    st.error(str(exc))
    st.stop()
except Exception as exc:
    st.error(f"파일을 처리하는 중 문제가 발생했습니다: {exc}")
    st.stop()

st.success(f"CSV 업로드 및 읽기 완료 · 적용 인코딩: {used_encoding}")

# 1) 파일 기본 정보
st.subheader("1. 데이터 기본 정보")
c1, c2, c3 = st.columns(3)
c1.metric("행 수", f"{len(df):,}")
c2.metric("컬럼 수", f"{len(df.columns):,}")
c3.metric("파일 크기", f"{len(file_bytes):,} bytes")

with st.expander("실제 컬럼명과 자료형", expanded=True):
    schema = pd.DataFrame({
        "컬럼명": df.columns,
        "자료형": [str(dtype) for dtype in df.dtypes],
        "결측치 수": [int(df[col].isna().sum()) for col in df.columns],
    })
    st.dataframe(schema, use_container_width=True, hide_index=True)

st.subheader("2. 데이터 미리보기")
st.dataframe(df.head(20), use_container_width=True)

st.subheader("3. 결측치 현황")
missing = df.isna().sum().rename("결측치 수").to_frame()
missing["결측 비율(%)"] = (missing["결측치 수"] / max(len(df), 1) * 100).round(2)
st.dataframe(
    missing[missing["결측치 수"] > 0].sort_values("결측치 수", ascending=False)
    if (missing["결측치 수"] > 0).any()
    else pd.DataFrame({"결과": ["결측치가 없습니다."]}),
    use_container_width=True,
)
st.caption("결측값은 0으로 대체하거나 보간하지 않습니다.")

# 실제 데이터에 존재하는 컬럼만 선택지로 사용합니다.
columns = list(df.columns)
no_map = "선택 안 함"

def guess_column(keywords):
    for col in columns:
        normalized = str(col).lower().replace(" ", "")
        if any(word.lower().replace(" ", "") in normalized for word in keywords):
            return col
    return no_map

def select_mapping(label, key, keywords=(), fallback_col=no_map):
    options = [no_map] + columns
    default_col = guess_column(keywords) if keywords else no_map
    if default_col == no_map and fallback_col in options:
        default_col = fallback_col
    default_index = options.index(default_col) if default_col in options else 0
    return st.selectbox(label, options, index=default_index, key=key)

st.subheader("4. 분석 컬럼 매핑")
st.write("파일마다 컬럼명이 달라도 실제 컬럼을 직접 선택할 수 있습니다. 자동 선택은 이름을 바탕으로 한 제안이며 반드시 확인해 주세요.")

with st.expander("매핑 설정 열기", expanded=True):
    left, right = st.columns(2)
    fallback_category_col = "특성별(2)" if "특성별(2)" in columns else no_map
    with left:
        age_col = select_mapping("연령 컬럼", "map_age", ("연령", "나이", "age"), fallback_category_col)
        job_col = select_mapping("직업 컬럼", "map_job", ("직업", "직종", "job", "occupation"), fallback_category_col)
        industry_col = select_mapping("산업 컬럼", "map_industry", ("산업", "industry"), fallback_category_col)
    with right:
        gender_col = select_mapping("성별 컬럼", "map_gender", ("성별", "gender", "sex"), fallback_category_col)
        income_col = select_mapping("가구 소득 컬럼", "map_income", ("가구소득", "가구 소득", "income"), fallback_category_col)
        education_col = select_mapping("교육정도 컬럼", "map_education", ("교육정도", "학력", "education"), fallback_category_col)

    st.markdown("**분류 필터 (선택 사항)**")
    st.caption("하나의 값 컬럼에 연령·직업·산업·성별 등이 함께 들어 있는 데이터는 분류 컬럼과 항목별 분류값을 각각 지정하세요.")
    filter_options = [no_map] + columns
    default_filter_col = "특성별(1)" if "특성별(1)" in columns else no_map
    filter_index = filter_options.index(default_filter_col) if default_filter_col in filter_options else 0
    filter_col = st.selectbox("분류 기준 컬럼", filter_options, index=filter_index, key="filter_col")

    available_filter_values = [no_map]
    if filter_col != no_map:
        available_filter_values += sorted(df[filter_col].dropna().astype(str).unique().tolist())

    filter_defaults = {
        "age": "연령",
        "job": "직업",
        "industry": "산업",
        "gender": "성별",
        "income": "가구소득",
        "education": "교육정도(전공관련)",
    }
    filter_cols = st.columns(3)
    role_filters = {}
    for i, (role, label) in enumerate([
        ("age", "연령 분류값"), ("job", "직업 분류값"),
        ("industry", "산업 분류값"), ("gender", "성별 분류값"),
        ("income", "소득 분류값"), ("education", "교육정도 분류값")
    ]):
        default_value = filter_defaults[role]
        default_value = default_value if default_value in available_filter_values else no_map
        default_index = available_filter_values.index(default_value)
        with filter_cols[i % 3]:
            role_filters[role] = st.selectbox(
                label, available_filter_values, index=default_index, key=f"filter_{role}"
            )

def scoped_series(column, role):
    if column == no_map:
        return None, None
    subset = df
    selected_filter = role_filters.get(role, no_map)
    if filter_col != no_map and selected_filter != no_map:
        subset = subset[subset[filter_col].astype(str) == str(selected_filter)]
    return subset[column], subset.index

def numeric_mean(column, metric_name):
    if column == no_map:
        return None, f"{metric_name}: 연결된 컬럼이 없습니다."
    role = {"평균연령": "age", "평균가구 소득": "income", "평균교육정도": "education"}[metric_name]
    series, _ = scoped_series(column, role)
    if series is None or series.empty:
        return None, f"{metric_name}: 선택한 조건에 해당하는 데이터가 없습니다."
    converted = pd.to_numeric(series, errors="coerce")
    failed = int(series.notna().sum() - converted.notna().sum())
    valid = converted.dropna()
    if valid.empty:
        return None, (
            f"{metric_name}: 숫자형 값이 없어 평균을 계산할 수 없습니다"
            + (f" (숫자 변환 실패 {failed}건)." if failed else " (범주형 데이터일 수 있습니다).")
        )
    note = f"숫자 변환 실패 {failed}건은 평균 계산에서 제외했습니다." if failed else ""
    return float(valid.mean()), note

def category_counts(column, role):
    if column == no_map:
        return None
    series, _ = scoped_series(column, role)
    if series is None:
        return None
    clean = series.dropna().astype(str).str.strip()
    clean = clean[clean != ""]
    if clean.empty:
        return None
    return clean.value_counts().rename_axis("항목").reset_index(name="행 수")

st.subheader("5. 핵심 지표")
metric_specs = [
    ("평균연령", age_col),
    ("평균가구 소득", income_col),
    ("평균교육정도", education_col),
]
computed = {}
notes = []
for label, col in metric_specs:
    value, note = numeric_mean(col, label)
    computed[label] = value
    if note:
        notes.append(note)

# 범주형 KPI는 평균으로 오인하지 않도록 실제 범주 수로 표시합니다.
job_counts = category_counts(job_col, "job")
industry_counts = category_counts(industry_col, "industry")
gender_counts = category_counts(gender_col, "gender")

valid_mask = pd.Series(False, index=df.index)
for role, col in [
    ("age", age_col), ("job", job_col), ("industry", industry_col),
    ("gender", gender_col), ("income", income_col), ("education", education_col)
]:
    if col != no_map:
        selected_filter = role_filters.get(role, no_map)
        role_mask = df[col].notna()
        if filter_col != no_map and selected_filter != no_map:
            role_mask &= df[filter_col].astype(str) == str(selected_filter)
        valid_mask |= role_mask
valid_rows = int(valid_mask.sum())

kpi_cols = st.columns(4)
kpi_cols[0].metric("평균연령", f"{computed['평균연령']:.2f}" if computed["평균연령"] is not None else "계산 불가")
kpi_cols[1].metric("평균가구 소득", f"{computed['평균가구 소득']:.2f}" if computed["평균가구 소득"] is not None else "계산 불가")
kpi_cols[2].metric("평균교육정도", f"{computed['평균교육정도']:.2f}" if computed["평균교육정도"] is not None else "계산 불가")
kpi_cols[3].metric("유효 행 수", f"{valid_rows:,}")

st.markdown("**직업·산업·성별 분포**")
dist_cols = st.columns(3)
for container, label, counts in [
    (dist_cols[0], "직업", job_counts),
    (dist_cols[1], "산업", industry_counts),
    (dist_cols[2], "성별", gender_counts),
]:
    with container:
        st.markdown(f"**{label}**")
        if counts is None:
            st.info(f"{label} 컬럼을 매핑하면 분포가 표시됩니다.")
        else:
            st.dataframe(counts, use_container_width=True, hide_index=True)
            st.bar_chart(counts.set_index("항목")["행 수"])

if notes:
    with st.expander("평균 지표 계산 안내", expanded=True):
        for note in notes:
            st.warning(note)

unmapped = [
    label for label, col in [
        ("연령", age_col), ("직업", job_col), ("산업", industry_col),
        ("성별", gender_col), ("가구 소득", income_col), ("교육정도", education_col)
    ] if col == no_map
]
if unmapped:
    st.warning("아직 매핑되지 않은 항목: " + ", ".join(unmapped) + ". 해당 지표는 계산하거나 표시할 수 없습니다.")

# 숫자 변환 실패를 별도 진단할 수 있도록 실제 숫자형 컬럼 선택 제공
st.subheader("6. 숫자형 변환 점검")
diagnostic_col = st.selectbox("숫자 변환을 점검할 컬럼", [no_map] + columns, key="diagnostic_col")
if diagnostic_col != no_map:
    raw = df[diagnostic_col]
    converted = pd.to_numeric(raw, errors="coerce")
    failed_mask = raw.notna() & converted.isna()
    d1, d2, d3 = st.columns(3)
    d1.metric("원본 비결측 값", f"{int(raw.notna().sum()):,}")
    d2.metric("숫자 변환 성공", f"{int(converted.notna().sum()):,}")
    d3.metric("숫자 변환 실패", f"{int(failed_mask.sum()):,}")
    if failed_mask.any():
        st.caption("숫자 변환에 실패한 실제 값 일부")
        st.dataframe(raw[failed_mask].astype(str).value_counts().head(20).rename("건수").to_frame(), use_container_width=True)

# 7) 연도별 응답 추이: 실제 컬럼명이 연도_응답항목 패턴일 때만 표시
st.subheader("7. 연도별 전공·직업 일치도 추이")
year_pattern = re.compile(r"^(20\d{2})[_\-](.+)$")
year_columns = {}
for col in columns:
    match = year_pattern.match(str(col))
    if match:
        year, response = match.groups()
        try:
            pd.to_numeric(df[col], errors="raise")
            year_columns.setdefault(response, []).append((int(year), col))
        except (ValueError, TypeError):
            pass

if year_columns:
    response_options = sorted(year_columns.keys())
    selected_response = st.selectbox("응답 항목", response_options)
    # 한 행을 선택하여 동일한 관측 단위의 연도 추이를 비교합니다.
    row_labels = []
    for idx, row in df.iterrows():
        label_parts = [str(row[c]) for c in columns[:min(3, len(columns))] if pd.notna(row[c])]
        row_labels.append(f"{idx}: " + " / ".join(label_parts))
    selected_row_label = st.selectbox("추이를 확인할 데이터 행", row_labels)
    selected_index = int(selected_row_label.split(":", 1)[0])
    points = sorted(year_columns[selected_response], key=lambda x: x[0])
    trend = pd.DataFrame({
        "연도": [year for year, _ in points],
        "값": [pd.to_numeric(df.loc[selected_index, col], errors="coerce") for _, col in points],
    }).dropna()
    if trend.empty:
        st.info("선택한 행에는 해당 응답 항목의 유효한 연도별 값이 없습니다.")
    else:
        st.line_chart(trend.set_index("연도"))
        st.dataframe(trend, use_container_width=True, hide_index=True)
else:
    st.info("컬럼명이 '연도_응답항목' 형태인 숫자형 연도 데이터가 없어 연도별 추이 그래프를 표시하지 않습니다.")

st.caption("분석은 업로드된 원본 데이터에 근거합니다. 결측값 보간, 0 대체, 임의 데이터 생성은 수행하지 않습니다.")
