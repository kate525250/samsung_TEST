# samsung_TEST

삼성닷컴 상품 수집·모니터링 테스트용 저장소입니다.

## 구성 (예정)

| 파일 | 내용 |
|---|---|
| `삼성닷컴_테스트.ipynb` | 상품카드 1개의 옵션(색상·용량 등) 조합별 수집 |
| `삼성닷컴Product_DB.ipynb` | 냉장고 전체 상품 수집 → `삼성닷컴Product_DB.xlsx` |
| `Product_Monitoring.ipynb` | 신규·단종 모니터링, `변경사항.xlsx` 누적 기록 |

## 실행 환경

- Python 3.11
- selenium, pandas, openpyxl
- Chrome (드라이버는 Selenium Manager가 자동 설치)

```bash
pip install selenium pandas openpyxl
```

## 대상 페이지

- https://www.samsung.com/sec/refrigerators/all-refrigerators/
