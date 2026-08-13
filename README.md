# Dev Semantic Archive

개발 아티클 URL을 넣으면 AI가 **핵심 3줄 요약·태그**를 추출하고, 쌓인 지식을 저장·재사용하는 **개인 AI 지식 창고**입니다.

LLM 호출 비용을 줄이기 위해 **SQLite(영구 저장) + Redis(시맨틱 캐시)** 구조를 목표로 합니다.

## Demo

<img src="docs/demo.gif" alt="Demo" width="100%" />

## 아키텍처 방향

```
URL 요청
  → Redis 시맨틱 캐시 (유사 요청 HIT?)
       ├─ HIT  → 캐시된 요약 즉시 반환
       └─ MISS → 크롤링 → Claude 요약
                    → SQLite 저장 (Source of Truth)
                    → Redis 캐시 적재
```

| 계층 | 역할 |
|------|------|
| **SQLite** | 아티클·요약·태그·임베딩 영구 저장 |
| **로컬 임베딩** | `paraphrase-multilingual-MiniLM-L12-v2` + cosine 검색 |
| **Redis** | 임베딩 유사도 기반 시맨틱 캐시 (예정) |
| **Claude API** | 요약·태그 생성 |

## Tech Stack

- **Frontend:** React, TypeScript, Vite
- **Backend:** FastAPI, Python 3.12
- **LLM:** Anthropic Claude
- **DB:** SQLite (영구 저장)
- **Embedding:** sentence-transformers (`paraphrase-multilingual-MiniLM-L12-v2`)
- **Cache:** Redis (시맨틱 캐싱, 예정)
- **기타:** BeautifulSoup (크롤링), python-dotenv

## 핵심 기능

### 현재
1. 아티클 URL 크롤링 (제목·본문 추출)
2. Claude 기반 3줄 요약 + 기술 태그 생성
3. React UI에서 URL 입력 → 요약 결과 확인
4. `.env` 기반 API Key 관리
5. **SQLite 연동** — 동일 URL 재요청 시 DB 재사용, 이력 조회 (`GET /api/articles`)
6. **벡터 임베딩** — `paraphrase-multilingual-MiniLM-L12-v2`로 요약 임베딩 저장, 자연어 검색 (`GET /api/search`)

### 예정
1. **Redis 시맨틱 캐싱** — 유사 요청 HIT 시 LLM 재호출 생략, 비용·지연 감소
2. **고민** 검색 UX·임계값·모델 교체 재평가

## 실행 방법 (Local)

### 사전 준비
```bash
git clone https://github.com/arabotix/dev-semantic-archive.git
cd dev-semantic-archive
```

루트에 `.env` 파일 생성:
```env
ANTHROPIC_API_KEY=api_key
```

### 의존성 설치
```bash
# 루트 (frontend/backend 동시 실행용)
npm install

# Backend
cd backend
py -3.12 -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
cd ..

# Frontend
cd frontend
npm install
cd ..
```

### 실행
```bash
# 백엔드 + 프론트 동시 실행
npm run dev

# 개별 실행
npm run dev:backend   # http://127.0.0.1:8000
npm run dev:frontend  # http://localhost:5173
```

## 폴더 구조

```
llm-app/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI 엔드포인트
│   │   ├── db.py            # SQLite 저장/조회
│   │   ├── embeddings.py    # 로컬 sentence-transformers 임베딩
│   │   ├── scraper.py       # URL 크롤링
│   │   └── summarizer.py    # Claude 요약·태그
│   ├── data/                # archive.db (로컬, git 제외)
│   ├── test/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   └── ...
│   └── package.json
├── docs/
│   └── demo.gif             # README 데모
├── .env                     # 로컬 전용 (git 제외)
├── .gitignore
├── package.json             # concurrently로 동시 실행
└── README.md
```

## 보안

- API Key는 `.env`에만 두고 Git에 커밋하지 않습니다.
- `.gitignore`에서 `.env`, `.venv/`, `node_modules/`, `*.db` 등을 제외합니다.
