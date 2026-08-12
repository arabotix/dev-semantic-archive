import { startTransition, useEffect, useState, type SubmitEvent } from 'react';
import axios from 'axios';
import './App.css';

const API_BASE = 'http://127.0.0.1:8000';

const SUMMARIZE_STEPS = [
  '페이지 본문을 읽는 중…',
  'Claude로 핵심 요약·태그 생성 중…',
  '결과를 정리하는 중…',
] as const;

interface SummarizeResponse {
  id: number | null;
  title: string;
  summary: string[];
  tags: string[];
  cached: boolean;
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
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  const [articles, setArticles] = useState<ArticleItem[]>([]);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searchResults, setSearchResults] = useState<SearchResultItem[] | null>(null);
  const [hasSearched, setHasSearched] = useState(false);

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  const isDark = theme === 'dark';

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

  return (
    <div className="app" data-theme={theme}>
      <div className="app__glow" />

      <div className="app__content">
        <header className="app__header">
          <div className="app__top-bar">
            <div className="app__badge">✨ AI-Powered Article Summarizer</div>

            <button onClick={toggleTheme} className="theme-toggle" title="테마 변경">
              <span>{isDark ? '🌙 Dark' : '☀️ Light'}</span>
              <div className="theme-toggle__track">
                <div className="theme-toggle__thumb" />
              </div>
            </button>
          </div>

          <h1 className="app__title">
            긴 기술 아티클도 <br />
            <span className="app__highlight">핵심 3줄</span>로 똑똑하게
          </h1>
          <p className="app__subtitle">
            복잡한 개발 블로그와 아티클 URL을 입력하면, 핵심 요약과 기술 태그를 자동으로 추출합니다.
          </p>
        </header>

        <form onSubmit={handleSubmit} className="app__form">
          <div className="input-row">
            <span className="input-row__icon">🔗</span>
            <input
              type="url"
              placeholder="URL을 입력해주세요."
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              required
              className="input-row__field"
            />
            <button type="submit" disabled={loading} className="input-row__submit">
              {loading ? '요약 분석 중...' : '요약하기 🚀'}
            </button>
          </div>
        </form>

        {error && (
          <div className="error-box">
            <span className="error-box__icon">🚨</span>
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

        {result && !loading && (
          <div className="result-card">
            <div className="result-card__header">
              <div className="result-card__meta">
                <span className="result-card__category">SUMMARY RESULT</span>
                <div className="result-card__meta-right">
                  {result.cached ? (
                    <span className="status-pill status-pill--cached">DB 캐시</span>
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
                {result.tags.map((tag, idx) => (
                  <span key={idx} className="tag-list__item">
                    #{tag}
                  </span>
                ))}
              </div>
            </div>

            <div className="result-card__divider" />

            <div>
              <h3 className="summary__heading">💡 3줄 핵심 요약</h3>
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
                {loading ? '재요약 중...' : '강제 재요약'}
              </button>
            </div>
          </div>
        )}

        <section className="history">
          <div className="history__header">
            <h3 className="history__title">지식 검색</h3>
            <span className="history__count">임베딩 유사도</span>
          </div>

          <form onSubmit={handleSearch} className="search-form">
            <div className="input-row input-row--search">
              <span className="input-row__icon">🔍</span>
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

          {searchError && <p className="history__error">{searchError}</p>}

          {hasSearched && !searchError && searchResults && searchResults.length === 0 && (
            <p className="history__empty">비슷한 저장된 요약이 없습니다. 아티클을 더 쌓아보세요.</p>
          )}

          {searchResults && searchResults.length > 0 && (
            <ul className="history__list search-results">
              {searchResults.map((article) => (
                <li key={`search-${article.id}`}>
                  <button
                    type="button"
                    className={`history__item${result?.id === article.id ? ' history__item--active' : ''}`}
                    onClick={() => handleSelectArticle(article)}
                  >
                    <span className="history__item-title">{article.title}</span>
                    <span className="history__item-meta">
                      <span className="status-pill status-pill--fresh">
                        유사도 {(article.score * 100).toFixed(1)}%
                      </span>
                      <span className="history__item-time">{formatKst(article.created_at)}</span>
                      {article.tags.slice(0, 3).map((tag) => (
                        <span key={tag} className="history__item-tag">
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

        <section className="history">
          <div className="history__header">
            <h3 className="history__title">저장된 요약</h3>
            <span className="history__count">{articles.length}개</span>
          </div>

          {historyError && (
            <div className="history__error-row">
              <p className="history__error">{historyError}</p>
              <button type="button" className="btn-secondary" onClick={() => void refreshArticles()}>
                다시 불러오기
              </button>
            </div>
          )}

          {!historyError && articles.length === 0 && (
            <p className="history__empty">아직 저장된 요약이 없습니다. URL을 요약하면 여기에 쌓입니다.</p>
          )}

          <ul className="history__list">
            {articles.map((article) => (
              <li key={article.id}>
                <button
                  type="button"
                  className={`history__item${result?.id === article.id ? ' history__item--active' : ''}`}
                  onClick={() => handleSelectArticle(article)}
                >
                  <span className="history__item-title">{article.title}</span>
                  <span className="history__item-meta">
                    <span className="history__item-time">{formatKst(article.created_at)}</span>
                    {article.tags.slice(0, 3).map((tag) => (
                      <span key={tag} className="history__item-tag">
                        #{tag}
                      </span>
                    ))}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}

export default App;
