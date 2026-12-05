"""삼성닷컴 냉장고 모니터링 대시보드.

실행: streamlit run app.py
기획: 대시보드_기획서.md
"""

import os
import re
from pathlib import Path

import pandas as pd
import streamlit as st

BASE = Path(__file__).parent
DB_DIR = BASE / "삼성닷컴"
CHANGE_XLSX = BASE / "변경사항" / "변경사항.xlsx"

NEW_COLOR = "#2E6BE6"     # 신규
GONE_COLOR = "#E5603C"    # 단종

st.set_page_config(page_title="삼성닷컴 냉장고 모니터링", page_icon=":material/kitchen:", layout="wide")


# ── 파일 읽기 (수정시각을 인자로 넘겨 파일이 바뀌면 캐시 갱신) ────────────────
@st.cache_data(show_spinner=False)
def read_excel(path: str, mtime: float) -> pd.DataFrame:
    return pd.read_excel(path, dtype={"모델명": str})


def load(path: Path) -> pd.DataFrame:
    return read_excel(str(path), os.path.getmtime(path))


def real_files(paths) -> list[Path]:
    """엑셀 잠금파일(~$...)은 뺀다."""
    return [p for p in paths if not p.name.startswith("~$")]


def name_date(p: Path) -> str:
    """파일명 속 날짜로 '최신'을 정한다. 날짜 없는 파일은 가장 오래된 것으로 본다.

    배포 환경(Streamlit Cloud)은 git 에서 받은 파일의 수정시각이 모두 체크아웃 시각이라
    수정시각으로는 최신 파일을 고를 수 없다.
      삼성닷컴Product_DB2026_12_05.xlsx -> '20261205'
      11번가_data_20261205.xlsx          -> '20261205'
      삼성닷컴Product_DB.xlsx            -> '00000000'
    """
    m = re.search(r"(\d{4})_?(\d{2})_?(\d{2})", p.stem)
    return "".join(m.groups()) if m else "00000000"


# ── 파생 값 ─────────────────────────────────────────────────────────────
TYPE_RULES = [
    ("김치플러스 결합", "김치플러스"),
    ("와인냉장고", "와인"),
    ("양문형", "양문형"),
    ("4도어", "4도어"),
    ("3도어", "3도어"),
    ("2도어", "2도어"),
    ("1도어", "1도어"),
    ("빌트인", "빌트인"),
]


def product_type(name) -> str:
    name = str(name or "")
    for label, key in TYPE_RULES:
        if key in name:
            return label
    if "냉동고" in name and "냉장고" not in name:
        return "냉동고"
    return "일반형"


def total_capacity(v):
    """'636/420' -> 1056, '901' -> 901, 없으면 None."""
    nums = re.findall(r"\d+(?:\.\d+)?", str(v)) if pd.notna(v) else []
    return sum(float(n) for n in nums) if nums else None


def norm(s) -> str:
    return re.sub(r"[\s\-_]", "", str(s or "")).upper()


# ── 데이터 준비 ─────────────────────────────────────────────────────────
db_files = sorted(real_files(DB_DIR.glob("삼성닷컴Product_DB*.xlsx")), key=lambda p: (name_date(p), os.path.getmtime(p)))
if not db_files:
    st.error("삼성닷컴/삼성닷컴Product_DB*.xlsx 파일이 없습니다.", title="데이터 없음")
    st.stop()

latest_db_path = db_files[-1]
db = load(latest_db_path).copy()
db["제품타입"] = db["상품명"].map(product_type)
db["총용량(L)"] = db["용량(L)"].map(total_capacity)
prev_count = len(load(db_files[-2])) if len(db_files) > 1 else None

if CHANGE_XLSX.exists():
    chg = load(CHANGE_XLSX).copy()
    chg["날짜"] = pd.to_datetime(chg["날짜"]).dt.date
    chg["모델명"] = chg["모델명"].astype("string").str.strip()
else:
    chg = pd.DataFrame(columns=["날짜", "변동사항", "상품명", "모델명", "용량"])
chg["제품타입"] = chg["상품명"].map(product_type)
events = chg[chg["변동사항"].isin(["신규", "단종"])]
latest_day = chg["날짜"].max() if len(chg) else None
today_rows = chg[chg["날짜"] == latest_day] if latest_day else chg.iloc[0:0]
new_today = today_rows[today_rows["변동사항"] == "신규"]
gone_today = today_rows[today_rows["변동사항"] == "단종"]
change_models = set(events["모델명"].dropna())

# 외부 쇼핑몰: 쇼핑몰별 최신 수집 파일 → 변경사항 모델과 '같은 제품'만
mall_latest: dict[str, Path] = {}
for p in real_files(BASE.glob("*/수집/*_data_*.xlsx")):
    mall = p.name.split("_data_")[0]
    if mall not in mall_latest or name_date(p) > name_date(mall_latest[mall]):
        mall_latest[mall] = p

mall_frames = []
for mall, p in mall_latest.items():
    d = load(p).copy()
    if "상품명" not in d.columns or "모델명" not in d.columns:
        continue
    d["쇼핑몰"] = mall
    mall_frames.append(d)
mall_all = pd.concat(mall_frames, ignore_index=True) if mall_frames else pd.DataFrame()

if len(mall_all):
    mall_all = mall_all[mall_all["상품명"].notna()]
    same = [
        m in change_models and norm(m) in norm(n)
        for m, n in zip(mall_all["모델명"], mall_all["상품명"])
    ]
    matched = mall_all[same].copy()
    matched["렌탈"] = matched["상품명"].str.contains("렌탈|렌털", na=False)
else:
    matched = pd.DataFrame(columns=["쇼핑몰", "모델명", "상품명", "할인가", "별점", "리뷰수", "상품URL", "렌탈"])


# ── 헤더 · 사이드바 ─────────────────────────────────────────────────────
st.title("삼성닷컴 냉장고 모니터링")
st.caption(
    f"라인업 기준 **{latest_db_path.name}** · 변경사항 최신일 **{latest_day or '-'}** · "
    f"외부몰 {', '.join(sorted(mall_latest)) or '없음'}"
)

with st.sidebar:
    st.header("필터")
    all_types = sorted(db["제품타입"].unique())
    sel_types = st.multiselect("제품 타입", all_types, default=all_types, key="types",
                               help="제품 타입 구성, 용량×가격, 전체 라인업 표에 적용됩니다.")
    st.divider()
    st.subheader("데이터 파일")
    st.caption(f"라인업: `{latest_db_path.name}` ({len(db)}개)")
    if len(db_files) > 1:
        st.caption(f"비교 대상: `{db_files[-2].name}` ({prev_count}개)")
    st.caption(f"변경사항: `{CHANGE_XLSX.relative_to(BASE)}` ({len(chg)}행)")
    for mall, p in sorted(mall_latest.items()):
        st.caption(f"{mall}: `{p.relative_to(BASE)}`")

db_f = db[db["제품타입"].isin(sel_types)]


# ── KPI ────────────────────────────────────────────────────────────────
matched_models = matched["모델명"].nunique() if len(matched) else 0
with st.grid(4, gap="medium"):
    st.metric("판매 중 모델", f"{len(db):,}개",
              delta=(len(db) - prev_count) if prev_count is not None else None,
              delta_description="직전 DB 대비" if prev_count is not None else None,
              border=True, height="stretch")
    st.metric("신상품", f"{len(new_today)}건", help=f"{latest_day} 변경사항 기준",
              border=True, height="stretch")
    st.metric("단종", f"{len(gone_today)}건", help=f"{latest_day} 변경사항 기준",
              border=True, height="stretch")
    st.metric("외부몰 매칭", f"{matched_models} / {len(new_today)}",
              help="외부몰 수집 상품명에 모델명이 들어 있는 신상품 수 / 오늘 신상품 수",
              border=True, height="stretch")


# ── ① 도넛 · ② 산점도 ──────────────────────────────────────────────────
col1, col2 = st.columns(2)

with col1, st.container(border=True, height="stretch"):
    st.subheader("제품 타입 구성")
    st.caption("현재 판매 중인 모델이 어떤 타입으로 이루어져 있는지")
    type_cnt = db_f["제품타입"].value_counts().rename_axis("제품타입").reset_index(name="모델수")
    if len(type_cnt):
        st.echarts_chart(
            {
                "tooltip": {"trigger": "item", "formatter": "{b}: {@[1]}개 ({d}%)"},
                "legend": {"orient": "vertical", "right": 0, "top": "middle"},
                "dataset": {"source": type_cnt},
                "series": [{
                    "type": "pie", "radius": ["45%", "72%"], "center": ["38%", "50%"],
                    "encode": {"itemName": "제품타입", "value": "모델수"},
                    "label": {"show": False, "position": "center"},
                    "emphasis": {"label": {"show": True, "fontSize": 16, "fontWeight": "bold",
                                           "formatter": "{b}\n{@모델수}개 ({d}%)"}},
                    "itemStyle": {"borderRadius": 4, "borderWidth": 2},
                }],
            },
            height=340, alt="제품 타입별 모델 수 도넛 차트",
        )
    else:
        st.info("선택한 제품 타입이 없습니다.")

with col2, st.container(border=True, height="stretch"):
    st.subheader("용량 × 가격")
    st.caption("점 크기 = 리뷰 수 · 삼성닷컴 카드에 가격이 있는 모델만")
    sc = db_f.dropna(subset=["총용량(L)", "가격"])[["총용량(L)", "가격", "리뷰", "상품명", "모델명", "제품타입"]]
    sc = sc.assign(리뷰=sc["리뷰"].fillna(0))
    if len(sc):
        types = sorted(sc["제품타입"].unique())
        st.echarts_chart(
            {
                "tooltip": {"trigger": "item",
                            "formatter": "{@[3]}<br/>{@[4]}<br/>{@[0]}L · {@[1]}원 · 리뷰 {@[2]}"},
                "legend": {"top": 0, "type": "scroll"},
                "grid": {"left": 70, "right": 20, "top": 40, "bottom": 40},
                "dataset": [{"source": sc[sc["제품타입"] == t]} for t in types],
                "xAxis": {"type": "value", "name": "총 용량(L)", "nameLocation": "middle", "nameGap": 26,
                          "scale": True},
                "yAxis": {"type": "value", "name": "가격(원)", "scale": True},
                "visualMap": {"show": False, "dimension": 2, "min": 0,
                              "max": float(max(sc["리뷰"].max(), 1)),
                              "inRange": {"symbolSize": [6, 34]}},
                "series": [{"type": "scatter", "name": t, "datasetIndex": i,
                            "encode": {"x": "총용량(L)", "y": "가격"},
                            "itemStyle": {"opacity": 0.75}} for i, t in enumerate(types)],
            },
            height=340, alt="모델별 총 용량과 가격 산점도, 점 크기는 리뷰 수",
        )
    else:
        st.info("가격과 용량이 모두 있는 모델이 없습니다.")


# ── ③ 라인 · ④ 다이버징 막대 ───────────────────────────────────────────
col3, col4 = st.columns(2)

with col3, st.container(border=True, height="stretch"):
    st.subheader("신규·단종 추이")
    st.caption("변경사항.xlsx 날짜별 건수 (변경 없는 날은 0)")
    if len(chg):
        trend = (
            chg.assign(신규=(chg["변동사항"] == "신규").astype(int),
                       단종=(chg["변동사항"] == "단종").astype(int))
            .groupby("날짜", as_index=False)[["신규", "단종"]].sum()
            .sort_values("날짜")
        )
        trend["날짜"] = trend["날짜"].astype(str)
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "valueFormatter": "%,d건"},
                "legend": {"top": 0},
                "grid": {"left": 40, "right": 20, "top": 40, "bottom": 30},
                "dataset": {"source": trend},
                "xAxis": {"type": "category", "boundaryGap": False},
                "yAxis": {"type": "value", "minInterval": 1},
                "series": [
                    {"type": "line", "name": "신규", "encode": {"x": "날짜", "y": "신규"},
                     "symbolSize": 9, "itemStyle": {"color": NEW_COLOR}, "lineStyle": {"color": NEW_COLOR}},
                    {"type": "line", "name": "단종", "encode": {"x": "날짜", "y": "단종"},
                     "symbolSize": 9, "itemStyle": {"color": GONE_COLOR}, "lineStyle": {"color": GONE_COLOR}},
                ],
            },
            height=320, alt="날짜별 신규와 단종 건수 추이",
        )
    else:
        st.info("변경사항 기록이 없습니다.")

with col4, st.container(border=True, height="stretch"):
    st.subheader("타입별 신규(+) / 단종(−)")
    st.caption("변경사항 전체 기간 · 오른쪽 = 신규, 왼쪽 = 단종")
    if len(events):
        div = (
            events.assign(신규=(events["변동사항"] == "신규").astype(int),
                          단종=-(events["변동사항"] == "단종").astype(int))
            .groupby("제품타입", as_index=False)[["신규", "단종"]].sum()
            .sort_values("신규")
        )
        lim = int(max(div["신규"].max(), -div["단종"].min(), 1))
        div[["신규", "단종"]] = div[["신규", "단종"]].replace(0, float("nan"))   # 0 은 막대·라벨 숨김
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "valueFormatter": "%,d건"},
                "legend": {"top": 0},
                "grid": {"left": 110, "right": 30, "top": 40, "bottom": 30},
                "dataset": {"source": div},
                "xAxis": {"type": "value", "min": -lim, "max": lim, "minInterval": 1},
                "yAxis": {"type": "category", "axisTick": {"show": False}},
                "series": [
                    {"type": "bar", "name": "신규", "stack": "t", "encode": {"y": "제품타입", "x": "신규"},
                     "itemStyle": {"color": NEW_COLOR}, "label": {"show": True, "position": "right"}},
                    {"type": "bar", "name": "단종", "stack": "t", "encode": {"y": "제품타입", "x": "단종"},
                     "itemStyle": {"color": GONE_COLOR}, "label": {"show": True, "position": "left"}},
                ],
            },
            height=320, alt="제품 타입별 신규와 단종 건수 다이버징 막대",
        )
    else:
        st.info("신규·단종 기록이 없습니다.")


# ── ⑤ 그룹 막대: 신상품의 쇼핑몰별 가격 ──────────────────────────────────
with st.container(border=True):
    st.subheader("신상품 쇼핑몰별 가격")
    st.caption("외부몰은 상품명에 모델명이 들어간 상품의 최저 할인가 · 렌탈 상품 제외")
    new_models = list(new_today["모델명"].dropna().unique())
    samsung_price = (
        db[db["모델명"].isin(new_models)][["모델명", "가격"]]
        .dropna().drop_duplicates("모델명").assign(쇼핑몰="삼성닷컴").rename(columns={"가격": "가격"})
    )
    ext = matched[(~matched["렌탈"]) & matched["모델명"].isin(new_models)].dropna(subset=["할인가"])
    ext_price = ext.groupby(["모델명", "쇼핑몰"], as_index=False)["할인가"].min().rename(columns={"할인가": "가격"})
    price_long = pd.concat([samsung_price, ext_price], ignore_index=True)

    if len(price_long):
        malls = ["삼성닷컴"] + sorted(m for m in price_long["쇼핑몰"].unique() if m != "삼성닷컴")
        wide = (price_long.pivot_table(index="모델명", columns="쇼핑몰", values="가격", aggfunc="min")
                .reindex(index=new_models).reset_index())
        malls = [m for m in malls if m in wide.columns]
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "valueFormatter": "%,d원"},
                "legend": {"top": 0},
                "grid": {"left": 90, "right": 20, "top": 40, "bottom": 30},
                "dataset": {"source": wide[["모델명"] + malls]},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "name": "가격(원)"},
                "series": [{"type": "bar", "name": m, "encode": {"x": "모델명", "y": m},
                            "barMaxWidth": 48} for m in malls],
            },
            height=320, alt="신상품 모델별 삼성닷컴과 외부 쇼핑몰 가격 비교",
        )
        missing = [m for m in new_models if m not in set(samsung_price["모델명"])]
        if missing:
            st.caption(f"삼성닷컴 가격이 없는 신상품: {', '.join(missing)} (리스트 수집으로 추가된 모델)")
    else:
        st.info("가격을 비교할 신상품 데이터가 없습니다.", title="비교할 가격 없음")


# ── 상세 표 ────────────────────────────────────────────────────────────
with st.container(border=True):
    st.subheader("상세")
    view = st.segmented_control("보기", ["신상품", "단종", "외부몰 매칭", "전체 라인업"],
                                default="신상품", required=True, label_visibility="collapsed", key="view")

    if view in ("신상품", "단종"):
        rows = events[events["변동사항"] == ("신규" if view == "신상품" else "단종")]
        rows = rows.sort_values("날짜", ascending=False)[["날짜", "상품명", "모델명", "용량", "제품타입"]]
        if view == "신상품" and len(matched):
            agg = (matched[~matched["렌탈"]].groupby("모델명")
                   .agg(외부몰수=("쇼핑몰", "nunique"), 외부몰최저가=("할인가", "min")).reset_index())
            rows = rows.merge(agg, on="모델명", how="left")
        if len(rows):
            st.dataframe(rows, hide_index=True, alt=f"{view} 목록",
                         column_config={"외부몰최저가": st.column_config.NumberColumn(format="%,d원")})
        else:
            st.info(f"{view} 기록이 없습니다.")

    elif view == "외부몰 매칭":
        if len(matched):
            cols = [c for c in ["쇼핑몰", "모델명", "상품명", "할인가", "별점", "리뷰수", "렌탈", "상품URL"]
                    if c in matched.columns]
            st.dataframe(matched[cols], hide_index=True, alt="외부 쇼핑몰 매칭 상품",
                         column_config={
                             "할인가": st.column_config.NumberColumn(format="%,d원"),
                             "상품URL": st.column_config.LinkColumn("링크", display_text="열기"),
                         })
        else:
            st.info("변경사항 모델과 같은 제품으로 확인된 외부몰 상품이 없습니다.")

    else:
        st.dataframe(
            db_f[["상품명", "모델명", "제품타입", "용량(L)", "가격", "가격표기방식", "별점", "리뷰", "옵션"]],
            hide_index=True, alt="현재 판매 중인 냉장고 라인업",
            column_config={"가격": st.column_config.NumberColumn(format="%,d원")},
        )


# ── 데이터 챗봇 (Gemini) ──────────────────────────────────────────────────
# API 키는 코드에 두지 않는다: 로컬은 .streamlit/secrets.toml, Streamlit Cloud 는 앱 Settings > Secrets
#   GEMINI_API_KEY = "..."
#   GEMINI_MODEL   = "gemini-3.5-flash"   (선택)
DEFAULT_MODEL = "gemini-3.5-flash"
EXAMPLES = [
    "오늘 신상품 요약해줘",
    "가격이 가장 비싼 모델 5개는?",
    "4도어 모델은 몇 개고 평균 가격은?",
    "신상품의 외부몰 가격은?",
]


def secret(name, default=None):
    try:
        return st.secrets.get(name, default)
    except Exception:                    # secrets.toml 자체가 없을 때
        return default


@st.cache_resource(show_spinner=False)
def gemini_client(api_key: str):
    from google import genai
    return genai.Client(api_key=api_key)


def data_context() -> str:
    """챗봇에 넘길 대시보드 데이터 요약 (파일이 바뀌면 다음 질문부터 새 데이터)."""
    lineup = db[["상품명", "모델명", "제품타입", "용량(L)", "가격", "가격표기방식", "별점", "리뷰", "옵션"]]
    ext_cols = [c for c in ["쇼핑몰", "모델명", "상품명", "할인가", "별점", "리뷰수", "렌탈"] if c in matched.columns]
    return "\n\n".join([
        f"[기준] 라인업 파일 {latest_db_path.name}, 변경사항 최신일 {latest_day}",
        f"[KPI] 판매 중 모델 {len(db)}개"
        + (f" (직전 DB {prev_count}개 대비 {len(db) - prev_count:+d})" if prev_count is not None else "")
        + f", 최신일 신상품 {len(new_today)}건, 단종 {len(gone_today)}건, 외부몰 매칭 {matched_models}/{len(new_today)}",
        "[제품 타입별 모델 수]\n" + db["제품타입"].value_counts().to_string(),
        "[변경사항 — 신규/단종 기록]\n" + (events[["날짜", "변동사항", "상품명", "모델명", "용량"]].to_csv(index=False)
                                       if len(events) else "없음"),
        "[외부 쇼핑몰 매칭 상품 — 변경사항 모델과 같은 제품만]\n" + (matched[ext_cols].to_csv(index=False)
                                                       if len(matched) else "없음"),
        "[현재 삼성닷컴 냉장고 라인업 — 가격 비어 있음 = 카드에 가격 없음]\n" + lineup.to_csv(index=False),
    ])


SYSTEM_PROMPT = """너는 삼성닷컴 냉장고 모니터링 대시보드의 데이터 도우미다.
- 아래 [데이터]에 있는 내용만으로 한국어로 간결하게 답한다. 데이터에 없으면 없다고 말하고 추측하지 않는다.
- 가격은 원 단위에 천 단위 콤마를 붙인다 (예: 2,315,700원). 목록이 길면 표(마크다운)로 보여준다.
- 계산(개수, 평균, 순위)은 데이터의 행을 직접 세어서 한다.

[데이터]
"""

with st.container(border=True):
    head = st.container(horizontal=True, vertical_alignment="center")
    head.subheader(":material/chat: 데이터 챗봇")
    api_key = secret("GEMINI_API_KEY")
    model = secret("GEMINI_MODEL", DEFAULT_MODEL)

    if not api_key:
        st.info("`.streamlit/secrets.toml` 또는 Streamlit Cloud 의 Secrets 에 `GEMINI_API_KEY` 를 넣으면 "
                "대시보드 데이터에 대해 질문할 수 있습니다.", title="챗봇 사용 안 함")
    else:
        if "chat" not in st.session_state:
            st.session_state.chat = []
        if head.button("대화 지우기", icon=":material/delete_sweep:", type="tertiary",
                       disabled=not st.session_state.chat):
            st.session_state.chat = []
        st.caption(f"현재 대시보드 데이터(라인업·변경사항·외부몰)를 근거로 답합니다 · 모델 {model}")

        picked = None
        box = st.container(height=420)
        with box:
            if not st.session_state.chat:
                st.markdown("무엇이든 물어보세요. 예시 질문을 눌러도 됩니다.")
                with st.container(horizontal=True):
                    for i, q in enumerate(EXAMPLES):
                        if st.button(q, key=f"ex_{i}", type="secondary"):
                            picked = q
            for m in st.session_state.chat:
                with st.chat_message(m["role"]):
                    st.markdown(m["content"])
        typed = st.chat_input("대시보드 데이터에 대해 질문하세요", key="chat_input", submit_mode="disable")
        prompt = typed or picked

        if prompt:
            from google.genai import types

            st.session_state.chat.append({"role": "user", "content": prompt})
            with box:
                with st.chat_message("user"):
                    st.markdown(prompt)
                with st.chat_message("assistant"):
                    history = [
                        types.Content(role="user" if m["role"] == "user" else "model",
                                      parts=[types.Part(text=m["content"])])
                        for m in st.session_state.chat
                    ]

                    def stream():
                        resp = gemini_client(api_key).models.generate_content_stream(
                            model=model, contents=history,
                            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT + data_context()),
                        )
                        for chunk in resp:
                            if chunk.text:
                                yield chunk.text

                    try:
                        answer = st.write_stream(stream())
                    except Exception as e:
                        answer = f"답변을 받지 못했습니다: {type(e).__name__}: {str(e)[:200]}"
                        st.error(answer)
            st.session_state.chat.append({"role": "assistant", "content": answer})
            st.rerun()
