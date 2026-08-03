# 프로젝트명

## 프로젝트 소개
**시맨틱캐싱을 기반으로**
개발 아티클 URL을 넣으면 AI가 핵심 요약·태그를 뽑아 저장해주고, 쌓인 지식을 자연어로 질문해서 찾아낼 수 있는 '나만의 AI 지식 창고'
~~내 티스토리 블로그 글을 기반으로 유저와 대화하는 '나만의 AI 아바타 챗봇'~~
~~영어 기술 문서를 넣으면 개발 용어를 살려서 자연스럽게 번역해주는 '개발자 전용 번역기'~~
~~특정 데이터 뽑아달라는 자연어를 SQL 쿼리로 바꿔주는 'Smart DB Explorer'~~

## Tech Stack
- **Frontend:** React, TypeScript, Vite, Tailwind CSS
- **Backend:** FastAPI, Python 3.12
- **Infrastructure:** Docker, Redis

## 핵심 기능 및 기술적 도전
1. **실시간 스트리밍 UI:** Server-Sent Events(SSE)를 활용해 LLM의 응답 속도를 개선하고 사용자 체감 지연 시간을 단축
2. **시맨틱 캐싱:** Redis를 도입하여 중복 질문에 대한 API 비용을 최적화
3. **보안 관리:** `.env`를 통한 API Key 관리 및 환경 격리를 적용
4. **벡터 임베딩(Vector Embedding) 기반 유사도 측정**: Cosine Similarity를 이용해 질문 간의 유사도를 측정하는 백엔드 로직 구현.

## 실행 방법 (Local)
1. 프로젝트 클론
   ```bash
   git clone [레포지토리 주소]
## 백엔드 실행
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
## 프론트엔드 실행
cd frontend
npm install
npm run dev

## 폴더 구조 
my-llm-app/ (루트)
 ├── backend/ (파이썬 폴더)
 │    ├── .venv/ (가상환경)
 │    ├── requirements.txt (라이브러리 목록)
 │    └── ...
 └── frontend/ (리액트 폴더)
      ├── src/
      ├── package.json
      └── ...  

## 프로젝트 생성
mkdir my-llm-app
cd my-llm-app
mkdir backend
cd backend
py -3.12 -m venv .venv
.venv\Scripts\activate # Windows(cmd)
pip install fastapi uvicorn openai python-dotenv
pip freeze > requirements.txt
cd ..
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
