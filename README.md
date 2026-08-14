# Dev Semantic Archive

개발 아티클 URL을 넣으면 AI가 **핵심 3줄 요약·태그**를 추출하고, 쌓인 지식을 저장·재사용하는 **개인 AI 지식 창고**입니다.

LLM 호출 비용을 줄이기 위해 <strong>SQLite(영구 저장) + Redis(시맨틱 캐시)</strong>를 쓰고, 그 위에 임베딩 검색·RAG 질의응답이 동작합니다.

## Demo

<img src="docs/demo.gif" alt="Demo" width="100%" />

## 현재 아키텍처

```
URL 요청
  → SQLite URL 캐시 HIT?
       ├─ HIT  → 저장된 요약 즉시 반환
       └─ MISS → 크롤링
                    → Redis 시맨틱 캐시 (유사 아티클 HIT?)
                         ├─ HIT  → 캐시된 요약 반환 (Claude 생략)
                         └─ MISS → Claude 요약
                                      → SQLite 저장
                                      → Redis 적재

지식 검색 / RAG
  → (Ask) Redis 시맨틱 캐시 (유사 질문 HIT?)
       ├─ HIT  → 캐시된 답변 반환
       └─ MISS → 질의 임베딩 → top-k 검색 → Claude 답변 스트리밍
                    → Redis에 질문·답변 캐시
```

| 계층 | 역할 |
|------|------|
| **SQLite** | 아티클·요약·태그·임베딩 영구 저장, 동일 URL 재사용 |
| **로컬 임베딩** | `paraphrase-multilingual-MiniLM-L12-v2` + cosine 검색 |
| **Claude API** | 요약·태그 생성, RAG 답변 스트리밍 |
| **RAG** | 검색 결과 기반 질의응답 + 출처 |
| **Redis** | 유사 요청/질문 시맨틱 캐시 |

## Tech Stack

- **Frontend:** React, TypeScript, Vite
- **Backend:** FastAPI, Python 3.12
- **LLM:** Anthropic Claude
- **DB:** SQLite (영구 저장)
- **Embedding:** sentence-transformers (`paraphrase-multilingual-MiniLM-L12-v2`)
- **Cache:** Redis (시맨틱 캐싱)
- **기타:** BeautifulSoup (크롤링), python-dotenv

## 핵심 기능

### 현재
1. 아티클 URL 크롤링 (제목·본문 추출)
2. Claude 기반 3줄 요약 + 기술 태그 생성
3. React UI (좌: 지식 검색·이력 / 우: 요약·RAG)
4. `.env` 기반 API Key 관리
5. **SQLite 연동** — 동일 URL 재요청 시 DB 재사용, 이력 조회 (`GET /api/articles`)
6. **벡터 임베딩 검색** — 요약 임베딩 저장, 자연어 검색 (`GET /api/search`)
7. **RAG 질의응답** — 관련 요약 retrieval 후 Claude 답변 스트리밍 + 출처 (`POST /api/ask`, `POST /api/ask/stream`)
8. **Redis 시맨틱 캐시** — 유사 아티클/질문 HIT 시 LLM 재호출 생략

### 예정
1. 검색 UX·유사도 임계값·임베딩 모델 재평가
2. (고민) `rag_pipeline` 단계 분리 리팩터링

## 실행 방법 (Local)

### 사전 준비
```bash
git clone https://github.com/arabotix/dev-semantic-archive.git
cd dev-semantic-archive
```

루트에 `.env` 파일 생성:
```env
ANTHROPIC_API_KEY=api_key
REDIS_URL=redis://127.0.0.1:6379/0
```

Redis는 선택입니다. 없어도 서버는 뜨며, 시맨틱 캐시만 비활성됩니다.

```bash
# Redis (Docker)
docker compose up -d redis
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

> 참고: 로컬에서 `8000` 포트가 다른 프로세스에 점유되어 있으면 백엔드가 뜨지 않을 수 있습니다. 해당 포트를 비운 뒤 실행하세요.

## 폴더 구조

```
llm-app/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI 엔드포인트
│   │   ├── db.py            # SQLite 저장/조회
│   │   ├── embeddings.py    # 로컬 sentence-transformers 임베딩
│   │   ├── rag.py           # RAG 질의응답 (스트리밍 포함)
│   │   ├── semantic_cache.py # Redis 시맨틱 캐시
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
├── docker-compose.yml       # Redis
├── .env                     # 로컬 전용 (git 제외)
├── .gitignore
├── package.json             # concurrently로 동시 실행
└── README.md
```

## 보안

- API Key는 `.env`에만 두고 Git에 커밋하지 않습니다.
- `.gitignore`에서 `.env`, `.venv/`, `node_modules/`, `*.db` 등을 제외합니다.
