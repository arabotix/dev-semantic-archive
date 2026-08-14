import { startTransition, useEffect, useState, type SubmitEvent } from 'react';
import axios from 'axios';
import './App.css';

const API_BASE = 'http://127.0.0.1:8000';

const SUMMARIZE_STEPS = [
  '페이지 본문을 읽는 중…',
  'Claude로 핵심 요약·태그 생성 중…',
  '결과를 정리하는 중…',
] as const;

const SAMPLE_RESULT = {
  title: '예시: 벡터 검색으로 관련 문서를 찾는 방법',
  summary: [
    '임베딩으로 문서를 벡터화하면 키워드가 달라도 의미적으로 비슷한 글을 찾을 수 있습니다.',
    '저장된 요약과 질의의 코사인 유사도를 비교해 상위 결과를 보여줍니다.',
    '같은 URL은 DB 캐시로 재사용해 LLM 호출 비용을 줄입니다.',
  ],
  tags: ['임베딩', '벡터검색', '캐시'],
} as const;

interface SummarizeResponse {
  id: number | null;
  title: string;
  summary: string[];
  tags: string[];
  cached: boolean;
  cache_source?: string | null;
  created_at: string | null;
}

interface ArticleItem {
  id: number;
  url: string;
  title: string;
  summary: string[];
  tags: string[];
  created_at: string;
}

interface SearchResultItem extends ArticleItem {
  score: number;
}

interface AskResponse {
  answer: string;
  sources: SearchResultItem[];
  cached?: boolean;
  cache_source?: string | null;
  cache_score?: number | null;
}

function cacheLabel(source?: string | null): string {
  if (source === 'redis_semantic') return 'Redis 시맨틱 캐시';
  if (source === 'sqlite_url') return 'DB 캐시';
  return '캐시';
}

function formatKst(iso: string | null | undefined): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString('ko-KR', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

async function fetchArticles(signal?: AbortSignal): Promise<ArticleItem[]> {
  const response = await axios.get<ArticleItem[]>(`${API_BASE}/api/articles`, {
    params: { limit: 20 },
    signal,
  });
  return response.data;
}

function App() {
  const [url, setUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [loadingStep, setLoadingStep] = useState(0);
  const [result, setResult] = useState<SummarizeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [theme, setTheme] = useState<'dark' | 'light'>('light');
  const [articles, setArticles] = useState<ArticleItem[]>([]);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searchResults, setSearchResults] = useState<SearchResultItem[] | null>(null);
  const [hasSearched, setHasSearched] = useState(false);
  const [askQuestion, setAskQuestion] = useState('');
  const [askLoading, setAskLoading] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [askResult, setAskResult] = useState<AskResponse | null>(null);

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  const isDark = theme === 'dark';

  const showArticle = (article: ArticleItem) => {
    setUrl(article.url);
    setError(null);
    setResult({
      id: article.id,
      title: article.title,
      summary: article.summary,
      tags: article.tags,
      cached: true,
      created_at: article.created_at,
    });
  };

  const refreshArticles = async () => {
    try {
      const data = await fetchArticles();
      startTransition(() => {
        setArticles(data);
        setHistoryError(null);
      });
    } catch (err) {
      console.error(err);
      startTransition(() => {
        setHistoryError('저장된 요약을 불러오지 못했습니다. 서버가 켜져 있는지 확인해 주세요.');
      });
    }
  };

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    let attempt = 0;
    let retryTimer: number | undefined;

    const load = () => {
      fetchArticles(controller.signal)
        .then((data) => {
          if (cancelled) return;
          startTransition(() => {
            setArticles(data);
            setHistoryError(null);
          });
        })
        .catch((err: unknown) => {
          if (cancelled) return;
          if (axios.isCancel(err) || (axios.isAxiosError(err) && err.code === 'ERR_CANCELED')) {
            return;
          }
          console.error(err);
          attempt += 1;
          if (attempt < 6) {
            retryTimer = window.setTimeout(load, attempt * 700);
            return;
          }
          startTransition(() => {
            setHistoryError('저장된 요약을 불러오지 못했습니다. 서버가 켜져 있는지 확인해 주세요.');
          });
        });
    };

    load();

    return () => {
      cancelled = true;
      controller.abort();
      if (retryTimer !== undefined) {
        window.clearTimeout(retryTimer);
      }
    };
  }, []);

  const summarizeUrl = async (targetUrl: string, force = false) => {
    const trimmed = targetUrl.trim();
    if (!trimmed) return;

    setLoading(true);
    setLoadingStep(0);
    setError(null);
    setResult(null);

    const stepTimer = window.setInterval(() => {
      setLoadingStep((prev) => Math.min(prev + 1, SUMMARIZE_STEPS.length - 1));
    }, 2200);

    try {
      const response = await axios.post<SummarizeResponse>(`${API_BASE}/api/summarize`, {
        url: trimmed,
        force,
      });
      setResult(response.data);
      setUrl(trimmed);
      await refreshArticles();
    } catch (err: unknown) {
      console.error(err);
      const detail = axios.isAxiosError(err)
        ? (err.response?.data as { detail?: string } | undefined)?.detail
        : undefined;
      setError(detail || '아티클을 요약하는 중 오류가 발생했습니다. URL을 확인해 주세요.');
    } finally {
      window.clearInterval(stepTimer);
      setLoading(false);
      setLoadingStep(0);
    }
  };

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    await summarizeUrl(url, false);
  };

  const handleForceRefresh = async () => {
    if (!url.trim()) return;
    await summarizeUrl(url, true);
  };

  const handleSelectArticle = (article: ArticleItem) => {
    showArticle(article);
  };

  const handleSearch = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    const query = searchQuery.trim();
    if (!query) return;

    setSearchLoading(true);
    setSearchError(null);
    setHasSearched(true);

    try {
      const response = await axios.get<SearchResultItem[]>(`${API_BASE}/api/search`, {
        params: { q: query, limit: 5 },
      });
      setSearchResults(response.data);
    } catch (err: unknown) {
      console.error(err);
      const detail = axios.isAxiosError(err)
        ? (err.response?.data as { detail?: string } | undefined)?.detail
        : undefined;
      setSearchResults(null);
      setSearchError(detail || '검색 중 오류가 발생했습니다.');
    } finally {
      setSearchLoading(false);
    }
  };

  const handleAsk = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    const question = askQuestion.trim();
    if (!question) return;

    setAskLoading(true);
    setAskError(null);
    setAskResult(null);

    try {
      const response = await fetch(`${API_BASE}/api/ask/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, limit: 3 }),
      });

      if (!response.ok) {
        let detail = '질문 답변 중 오류가 발생했습니다.';
        try {
          const payload = (await response.json()) as { detail?: string };
          if (payload.detail) detail = payload.detail;
        } catch {
          // ignore JSON parse errors for non-JSON error bodies
        }
        throw new Error(detail);
      }

      if (!response.body) {
        throw new Error('스트리밍 응답을 받지 못했습니다.');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let answer = '';
      let sawDone = false;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n\n');
        buffer = parts.pop() ?? '';

        for (const part of parts) {
          const dataLine = part
            .split('\n')
            .map((line) => line.trimEnd())
            .find((line) => line.startsWith('data:'));
          if (!dataLine) continue;

          const raw = dataLine.slice(5).trim();
          if (!raw || raw === '[DONE]') continue;

          let event: {
            type: string;
            text?: string;
            detail?: string;
            sources?: SearchResultItem[];
            cached?: boolean;
            cache_source?: string | null;
            cache_score?: number | null;
          };
          try {
            event = JSON.parse(raw);
          } catch {
            continue;
          }

          if (event.type === 'meta') {
            setAskResult((prev) => ({
              answer: prev?.answer ?? '',
              sources: event.sources ?? [],
              cached: Boolean(event.cached),
              cache_source: event.cache_source ?? null,
              cache_score: event.cache_score ?? null,
            }));
          } else if (event.type === 'token' && event.text) {
            answer += event.text;
            const nextAnswer = answer;
            setAskResult((prev) =>
              prev
                ? { ...prev, answer: nextAnswer }
                : {
                    answer: nextAnswer,
                    sources: [],
                    cached: false,
                    cache_source: null,
                    cache_score: null,
                  },
            );
          } else if (event.type === 'error') {
            throw new Error(event.detail || '질문 답변 중 오류가 발생했습니다.');
          } else if (event.type === 'done') {
            sawDone = true;
          }
        }
      }

      if (!sawDone && !answer.trim()) {
        throw new Error('답변을 받지 못했습니다. 잠시 후 다시 시도해 주세요.');
      }
    } catch (err: unknown) {
      console.error(err);
      const detail =
        err instanceof Error ? err.message : '질문 답변 중 오류가 발생했습니다.';
      setAskResult(null);
      setAskError(detail);
    } finally {
      setAskLoading(false);
    }
  };

  return (
    <div className="app" data-theme={theme}>
      <header className="topbar">
        <div className="topbar__copy">
          <div className="app__badge">AI-Powered Article Summarizer</div>
          <h1 className="app__title">
            긴 기술 아티클도 <span className="app__highlight">핵심 3줄</span>로 똑똑하게
          </h1>
          <p className="app__subtitle">
            복잡한 개발 블로그와 아티클 URL을 입력하면, 핵심 요약과 기술 태그를 자동으로 추출합니다.
          </p>
        </div>

        <button type="button" onClick={toggleTheme} className="theme-toggle" title="테마 변경">
          <span>{isDark ? 'Dark' : 'Light'}</span>
          <div className="theme-toggle__track" data-mode={theme}>
            <div className="theme-toggle__thumb" />
          </div>
        </button>
      </header>

      <div className="workspace">
        <aside className="pane pane--search">
          <section className="section">
            <div className="section__head">
              <h2 className="section__title">지식 검색</h2>
              <span className="section__meta">임베딩 유사도</span>
            </div>

            <form onSubmit={handleSearch} className="search-form">
              <div className="input-row">
                <input
                  type="search"
                  placeholder="예: 벡터 검색, RAG, 캐시 전략"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  required
                  className="input-row__field"
                />
                <button type="submit" disabled={searchLoading} className="input-row__submit">
                  {searchLoading ? '검색 중...' : '검색'}
                </button>
              </div>
            </form>

            {searchError && <p className="hint hint--error">{searchError}</p>}

            {hasSearched && !searchError && searchResults && searchResults.length === 0 && (
              <p className="hint">비슷한 저장된 요약이 없습니다. 아티클을 더 쌓아보세요.</p>
            )}

            {searchResults && searchResults.length > 0 && (
              <ul className="entry-list">
                {searchResults.map((article) => (
                  <li key={`search-${article.id}`}>
                    <button
                      type="button"
                      className={`entry${result?.id === article.id ? ' entry--active' : ''}`}
                      onClick={() => handleSelectArticle(article)}
                    >
                      <span className="entry__title">{article.title}</span>
                      <span className="entry__meta">
                        <span className="status-pill">
                          유사도 {(article.score * 100).toFixed(1)}%
                        </span>
                        <span className="entry__time">{formatKst(article.created_at)}</span>
                        {article.tags.slice(0, 2).map((tag) => (
                          <span key={tag} className="tag">
                            #{tag}
                          </span>
                        ))}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="section section--grow">
            <div className="section__head">
              <h2 className="section__title">저장된 요약</h2>
              <span className="section__meta">{articles.length}개</span>
            </div>

            {historyError && (
              <div className="hint-row">
                <p className="hint hint--error">{historyError}</p>
                <button type="button" className="btn-secondary" onClick={() => void refreshArticles()}>
                  다시 불러오기
                </button>
              </div>
            )}

            {!historyError && articles.length === 0 && (
              <p className="hint">아직 저장된 요약이 없습니다. URL을 요약하면 여기에 쌓입니다.</p>
            )}

            <ul className="entry-list entry-list--scroll">
              {articles.map((article) => (
                <li key={article.id}>
                  <button
                    type="button"
                    className={`entry${result?.id === article.id ? ' entry--active' : ''}`}
                    onClick={() => handleSelectArticle(article)}
                  >
                    <span className="entry__title">{article.title}</span>
                    <span className="entry__meta">
                      <span className="entry__time">{formatKst(article.created_at)}</span>
                      {article.tags.slice(0, 3).map((tag) => (
                        <span key={tag} className="tag">
                          #{tag}
                        </span>
                      ))}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        </aside>

        <main className="pane pane--summary">
          <section className="section">
            <div className="section__head">
              <h2 className="section__title">요약</h2>
              <span className="section__meta">URL → 3줄 핵심</span>
            </div>

            <form onSubmit={handleSubmit} className="search-form">
              <div className="input-row">
                <input
                  type="url"
                  placeholder="URL을 입력해주세요."
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  required
                  className="input-row__field"
                />
                <button type="submit" disabled={loading} className="input-row__submit">
                  {loading ? '요약 분석 중...' : '요약하기'}
                </button>
              </div>
            </form>
          </section>

          {error && (
            <div className="error-box">
              <div>
                <strong className="error-box__title">요약 실패</strong>
                <span>{error}</span>
              </div>
            </div>
          )}

          {loading && (
            <div className="loading-panel" aria-live="polite" aria-busy="true">
              <div className="loading-panel__spinner" />
              <div className="loading-panel__body">
                <strong className="loading-panel__title">요약 진행 중</strong>
                <p className="loading-panel__step">{SUMMARIZE_STEPS[loadingStep]}</p>
                <ol className="loading-panel__list">
                  {SUMMARIZE_STEPS.map((step, idx) => (
                    <li
                      key={step}
                      className={
                        idx < loadingStep
                          ? 'is-done'
                          : idx === loadingStep
                            ? 'is-active'
                            : undefined
                      }
                    >
                      {step}
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          )}

          {!loading && !result && !error && (
            <>
              <p className="preview-guide">
                URL을 입력하면 아래와 같이 요약이 나타납니다.
              </p>
              <div className="result-card result-card--sample" aria-hidden="true">
                <div className="result-card__header">
                  <div className="result-card__meta">
                    <span className="result-card__category">SUMMARY RESULT</span>
                    <div className="result-card__meta-right">
                      <span className="status-pill status-pill--fresh">미리보기</span>
                    </div>
                  </div>

                  <h2 className="result-card__title">{SAMPLE_RESULT.title}</h2>

                  <div className="tag-list">
                    {SAMPLE_RESULT.tags.map((tag) => (
                      <span key={tag} className="tag-list__item">
                        #{tag}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="result-card__divider" />

                <div>
                  <h3 className="summary__heading">3줄 핵심 요약</h3>
                  <div className="summary__list">
                    {SAMPLE_RESULT.summary.map((line, idx) => (
                      <div key={idx} className="summary__item">
                        <span className="summary__num">{idx + 1}</span>
                        <p className="summary__text">{line}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </>
          )}

          {result && !loading && (
            <div className="result-card">
              <div className="result-card__header">
                <div className="result-card__meta">
                  <span className="result-card__category">SUMMARY RESULT</span>
                  <div className="result-card__meta-right">
                    {result.cached ? (
                      <span className="status-pill status-pill--cached">
                        {cacheLabel(result.cache_source)}
                      </span>
                    ) : (
                      <span className="status-pill status-pill--fresh">새로 요약</span>
                    )}
                    {result.created_at && (
                      <span className="result-card__time">{formatKst(result.created_at)}</span>
                    )}
                  </div>
                </div>

                <h2 className="result-card__title">{result.title}</h2>

                <div className="tag-list">
                  {result.tags.map((tag) => (
                    <span key={tag} className="tag-list__item">
                      #{tag}
                    </span>
                  ))}
                </div>
              </div>

              <div className="result-card__divider" />

              <div>
                <h3 className="summary__heading">3줄 핵심 요약</h3>
                <div className="summary__list">
                  {result.summary.map((line, idx) => (
                    <div key={idx} className="summary__item">
                      <span className="summary__num">{idx + 1}</span>
                      <p className="summary__text">{line}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="result-card__actions">
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={loading || !url.trim()}
                  onClick={() => void handleForceRefresh()}
                >
                  강제 재요약
                </button>
              </div>
            </div>
          )}

          <section className="section rag-section">
            <div className="section__head">
              <h2 className="section__title">지식에게 물어보기</h2>
              <span className="section__meta">RAG</span>
            </div>

            <form onSubmit={handleAsk} className="search-form">
              <div className="input-row">
                <input
                  type="text"
                  placeholder="예: Redis TTL은 왜 중요한가요?"
                  value={askQuestion}
                  onChange={(e) => setAskQuestion(e.target.value)}
                  required
                  className="input-row__field"
                />
                <button type="submit" disabled={askLoading} className="input-row__submit">
                  {askLoading ? '답변 중...' : '질문하기'}
                </button>
              </div>
            </form>

            {askError && <p className="hint hint--error">{askError}</p>}

            {askLoading && !askResult && (
              <div className="loading-panel" aria-live="polite" aria-busy="true">
                <div className="loading-panel__spinner" />
                <div className="loading-panel__body">
                  <strong className="loading-panel__title">RAG 진행 중</strong>
                  <p className="loading-panel__step">관련 지식을 검색하고 답변을 생성하는 중…</p>
                </div>
              </div>
            )}

            {askResult && (
              <div className="result-card rag-card">
                <div className="result-card__meta">
                  <span className="result-card__category">RAG ANSWER</span>
                  <div className="result-card__meta-right">
                    {askLoading ? (
                      <span className="status-pill status-pill--fresh">스트리밍 중</span>
                    ) : askResult.cached ? (
                      <span className="status-pill status-pill--cached">
                        {cacheLabel(askResult.cache_source)}
                        {askResult.cache_score != null
                          ? ` ${(askResult.cache_score * 100).toFixed(1)}%`
                          : ''}
                      </span>
                    ) : (
                      <span className="status-pill status-pill--fresh">
                        출처 {askResult.sources.length}개
                      </span>
                    )}
                  </div>
                </div>
                <p
                  className={`rag-answer${askLoading ? ' rag-answer--streaming' : ''}`}
                  aria-live="polite"
                >
                  {askResult.answer || (askLoading ? '답변 생성 중…' : '')}
                </p>

                {askResult.sources.length > 0 && (
                  <>
                    <div className="result-card__divider" />
                    <h3 className="summary__heading">참고한 지식</h3>
                    <ul className="entry-list">
                      {askResult.sources.map((source, idx) => (
                        <li key={`ask-source-${source.id}`}>
                          <button
                            type="button"
                            className="entry"
                            onClick={() => handleSelectArticle(source)}
                          >
                            <span className="entry__title">
                              [{idx + 1}] {source.title}
                            </span>
                            <span className="entry__meta">
                              <span className="status-pill">
                                유사도 {(source.score * 100).toFixed(1)}%
                              </span>
                              <span className="entry__time">{formatKst(source.created_at)}</span>
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </div>
            )}
          </section>
        </main>
      </div>
    </div>
  );
}

export default App;
