# Dev Semantic Archive

개발 아티클 URL을 넣으면 AI가 **핵심 3줄 요약·태그**를 추출하고, 쌓인 지식을 저장·재사용하는 **개인 AI 지식 창고**입니다.

LLM 호출 비용을 줄이기 위해 <strong>SQLite(영구 저장) + Redis(시맨틱 캐시)</strong>를 쓰고, 그 위에 임베딩 검색·RAG 질의응답이 동작합니다.

## Demo

<img src="docs/demo.gif" alt="Demo" width="100%" />

## 현재 아키텍처

```
URL / 붙여넣기
  → extract (본문 추출, 실패 시 Fallback)
  → analyze (스키마 검증: 3줄 요약·태그·use_case·action_point)
  → save + embedding (즉시 저장)
  → related (공통 태그 / 유사도)

재사용
  → 팀 공유용 초안 / 기획·기술 검토 메모 → 원클릭 복사
  → (심화) RAG 스트리밍 질의응답 + Redis 시맨틱 캐시
```

| 계층 | 역할 |
|------|------|
| **SQLite** | 아티클·요약·태그·use_case·action_point·임베딩 영구 저장 |
| **로컬 임베딩** | `paraphrase-multilingual-MiniLM-L12-v2` + 연관 지식/검색 |
| **Claude API** | 구조화 분석 + RAG 답변 스트리밍 |
| **RAG** | 검색 결과 기반 질의응답 + 출처 (접이식) |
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
1. **파이프라인 분리** — `extract → analyze → save` (`/api/extract`, `/api/analyze`)
2. **스키마 검증 분석** — 3줄 요약, 태그 3~5, use_case, action_point + 기존 태그 재사용
3. **본문 Fallback** — 크롤링 실패 시 붙여넣기 분석
4. **발표용 UI** — 상단 입력 / 중단 결과 / 우측 지식 창고
5. **연관 지식** — 공통 태그·임베딩 유사도 즉시 표시
6. **재사용 초안** — 팀 공유용 / 검토 메모 + 원클릭 복사 (`POST /api/drafts`)
7. **샘플 시드** — 발표용 4건 upsert + 임베딩 (`POST /api/demo/seed`)
8. **태그 필터·편집** — 창고 필터 칩, 결과 카드 태그 PATCH
9. **RAG 스트리밍 + Redis 시맨틱 캐시** — 접이식 심화 기능으로 유지

### 예정
1. 검색 UX·유사도 임계값·임베딩 모델 재평가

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
│   │   ├── config.py        # 환경설정
│   │   ├── schemas.py       # Pydantic 분석/API 스키마
│   │   ├── db.py            # SQLite 저장/조회 (+마이그레이션)
│   │   ├── scraper.py       # URL 본문 추출
│   │   ├── analyzer.py      # 구조화 AI 분석
│   │   ├── related.py       # 연관 지식
│   │   ├── drafts.py        # 공유/검토 초안
│   │   ├── demo_seed.py     # 발표용 샘플 시드
│   │   ├── embeddings.py    # 로컬 임베딩
│   │   ├── rag.py           # RAG 질의응답 (스트리밍)
│   │   └── semantic_cache.py # Redis 시맨틱 캐시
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
