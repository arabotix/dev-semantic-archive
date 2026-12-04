import { startTransition, useEffect, useMemo, useState, type SubmitEvent } from 'react';
import axios from 'axios';
import './App.css';

const API_BASE = import.meta.env.DEV ? 'http://127.0.0.1:8000' : '';

const ANALYZE_STEPS = [
  '본문을 추출하는 중…',
  '구조화 분석(요약·태그·활용) 중…',
  '저장·임베딩·연관 지식 연결 중…',
] as const;

interface ArticleItem {
  id: number;
  url: string;
  title: string;
  summary: string[];
  tags: string[];
  use_case?: string[];
  action_point?: string;
  source_type?: string;
  created_at: string;
}

interface RelatedArticle extends ArticleItem {
  score?: number | null;
  match_reason?: 'shared_tag' | 'embedding' | 'both';
  shared_tags?: string[];
}

interface AnalyzeResponse {
  id: number;
  url: string;
  title: string;
  summary: string[];
  summary_lines?: string[];
  tags: string[];
  use_case: string[];
  action_point: string;
  source_type: string;
  cached: boolean;
  cache_source?: string | null;
  created_at: string | null;
  related: RelatedArticle[];
}

interface DraftResponse {
  format: 'team_share' | 'review_memo';
  title: string;
  content: string;
}

interface AskSource extends ArticleItem {
  score: number;
}

interface AskResponse {
  answer: string;
  sources: AskSource[];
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

function matchReasonLabel(reason?: string): string {
  if (reason === 'shared_tag') return '같은 주제 태그';
  if (reason === 'both') return '태그·내용 모두 유사';
  return '내용이 비슷한 지식';
}

function renderShareBody(content: string) {
  return content.split(/(\[\d+\])/g).map((part, index) =>
    /^\[\d+\]$/.test(part) ? <strong key={index}>{part}</strong> : part,
  );
}

function axiosDetail(err: unknown): string {
  if (!axios.isAxiosError(err)) {
    return err instanceof Error ? err.message : '요청 중 오류가 발생했습니다.';
  }
  const data = err.response?.data as
    | {
        detail?:
          | string
          | { message?: string; code?: string }
          | Array<{ msg?: string; message?: string }>;
      }
    | undefined;
  const detail = data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => item?.msg || item?.message)
      .filter(Boolean);
    if (messages.length) return messages.join(' / ');
  }
  if (detail && typeof detail === 'object' && 'message' in detail && detail.message) {
    return detail.message;
  }
  return '요청 중 오류가 발생했습니다.';
}

async function copyText(text: string): Promise<boolean> {
  const value = text.trim();
  if (!value) return false;
  try {
    await navigator.clipboard.writeText(value);
    return true;
  } catch {
    try {
      const area = document.createElement('textarea');
      area.value = value;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.left = '-9999px';
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand('copy');
      document.body.removeChild(area);
      return ok;
    } catch {
      return false;
    }
  }
}

const SEED_URL_PREFIX = 'https://demo.dev-semantic-archive.local/seed/';

function isSeedArticle(article: ArticleItem): boolean {
  return article.url.startsWith(SEED_URL_PREFIX);
}

async function fetchArticles(params?: {
  q?: string;
  tag?: string;
  demoOnly?: boolean;
  signal?: AbortSignal;
}): Promise<ArticleItem[]> {
  const response = await axios.get<ArticleItem[]>(`${API_BASE}/api/articles`, {
    params: {
      limit: 50,
      q: params?.q || undefined,
      tag: params?.tag || undefined,
      demo_only: params?.demoOnly ? true : undefined,
      demo_first: true,
    },
    signal: params?.signal,
  });
  return response.data;
}

function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>('light');
  const [url, setUrl] = useState('');
  const [pasteOpen, setPasteOpen] = useState(false);
  const [pasteTitle, setPasteTitle] = useState('');
  const [pasteContent, setPasteContent] = useState('');
  const [loading, setLoading] = useState(false);
  const [loadingStep, setLoadingStep] = useState(0);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AnalyzeResponse | null>(null);
  const [tagInput, setTagInput] = useState('');
  const [tagSaving, setTagSaving] = useState(false);

  const [articles, setArticles] = useState<ArticleItem[]>([]);
  const [allTags, setAllTags] = useState<string[]>([]);
  const [libraryQuery, setLibraryQuery] = useState('');
  const [activeTag, setActiveTag] = useState<string | null>(null);
  const [libraryError, setLibraryError] = useState<string | null>(null);
  const [libraryLoading, setLibraryLoading] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [demoOnly, setDemoOnly] = useState(false);
  const [articleTotal, setArticleTotal] = useState(0);

  const [draftOpen, setDraftOpen] = useState(false);
  const [draftLoading, setDraftLoading] = useState(false);
  const [draft, setDraft] = useState<DraftResponse | null>(null);
  const [copied, setCopied] = useState(false);

  const [ragOpen, setRagOpen] = useState(false);
  const [askQuestion, setAskQuestion] = useState('');
  const [askLoading, setAskLoading] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [askResult, setAskResult] = useState<AskResponse | null>(null);

  const isDark = theme === 'dark';

  const refreshLibrary = async (opts?: {
    q?: string;
    tag?: string | null;
    demoOnly?: boolean;
  }) => {
    setLibraryLoading(true);
    setLibraryError(null);
    const useDemoOnly = opts?.demoOnly ?? demoOnly;
    try {
      const [items, tags, allItems] = await Promise.all([
        fetchArticles({
          q: opts?.q,
          tag: opts?.tag || undefined,
          demoOnly: useDemoOnly,
        }),
        axios.get<string[]>(`${API_BASE}/api/tags`).then((res) => res.data),
        fetchArticles({}),
      ]);
      startTransition(() => {
        setArticles(items);
        setAllTags(tags);
        setArticleTotal(allItems.length);
      });
    } catch (err) {
      setLibraryError(axiosDetail(err));
    } finally {
      setLibraryLoading(false);
    }
  };

  useEffect(() => {
    const controller = new AbortController();
    void refreshLibrary();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!loading) return;
    setLoadingStep(0);
    const timers = [
      window.setTimeout(() => setLoadingStep(1), 900),
      window.setTimeout(() => setLoadingStep(2), 1800),
    ];
    return () => timers.forEach((id) => window.clearTimeout(id));
  }, [loading]);

  const filteredHint = useMemo(() => {
    if (activeTag && libraryQuery) return `"${libraryQuery}" + #${activeTag}`;
    if (activeTag) return `#${activeTag}`;
    if (libraryQuery) return `"${libraryQuery}"`;
    return null;
  }, [activeTag, libraryQuery]);

  const showArticleAsResult = async (article: ArticleItem) => {
    setUrl(article.url.startsWith('paste://') ? '' : article.url);
    setError(null);
    let related: RelatedArticle[] = [];
    try {
      const res = await axios.get<RelatedArticle[]>(
        `${API_BASE}/api/articles/${article.id}/related`,
      );
      related = res.data;
    } catch {
      related = [];
    }
    setResult({
      id: article.id,
      url: article.url,
      title: article.title,
      summary: article.summary,
      summary_lines: article.summary,
      tags: article.tags,
      use_case: article.use_case || [],
      action_point: article.action_point || '',
      source_type: article.source_type || 'url',
      cached: true,
      cache_source: 'sqlite_url',
      created_at: article.created_at,
      related,
    });
  };

  const runAnalyze = async (payload: {
    url?: string;
    title?: string;
    content?: string;
    source_type: 'url' | 'paste';
    force?: boolean;
  }) => {
    setLoading(true);
    setError(null);
    setCopied(false);
    try {
      const response = await axios.post<AnalyzeResponse>(`${API_BASE}/api/analyze`, payload);
      setResult(response.data);
      if (payload.source_type === 'paste') {
        setPasteOpen(false);
      }
      await refreshLibrary({ q: libraryQuery, tag: activeTag });
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.status === 422) {
        const detail = err.response.data?.detail as
          | { code?: string; message?: string; title?: string; partial_content?: string }
          | undefined;
        if (detail?.code === 'needs_fallback') {
          setPasteOpen(true);
          if (detail.title) setPasteTitle(detail.title);
          if (detail.partial_content) setPasteContent(detail.partial_content);
          setError(detail.message || '본문 추출에 실패했습니다. 아래에 직접 붙여넣어 주세요.');
          return;
        }
      }
      setResult(null);
      setError(axiosDetail(err));
    } finally {
      setLoading(false);
    }
  };

  const handleAnalyzeUrl = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    const target = url.trim();
    if (!target) return;
    await runAnalyze({ url: target, source_type: 'url' });
  };

  const handleAnalyzePaste = async () => {
    const content = pasteContent.trim();
    if (!content) {
      setError('붙여넣을 본문이나 메모를 입력해 주세요.');
      return;
    }
    if (content.length < 100) {
      setError(`본문이 너무 짧습니다. 최소 100자 이상 입력해 주세요. (현재 ${content.length}자)`);
      return;
    }
    await runAnalyze({
      url: url.trim() || undefined,
      title: pasteTitle.trim() || undefined,
      content,
      source_type: 'paste',
      force: true,
    });
  };

  const handleSeed = async () => {
    setSeeding(true);
    setError(null);
    try {
      const res = await axios.post<{ inserted: number; updated: number; articles: ArticleItem[] }>(
        `${API_BASE}/api/demo/seed`,
      );
      setDemoOnly(true);
      setActiveTag(null);
      setLibraryQuery('');
      setSelectedIds([]);
      await refreshLibrary({ q: '', tag: null, demoOnly: true });
      const first = res.data.articles[0];
      if (first) {
        await showArticleAsResult(first);
      }
    } catch (err) {
      setError(axiosDetail(err));
    } finally {
      setSeeding(false);
    }
  };

  const handleLibrarySearch = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    await refreshLibrary({ q: libraryQuery, tag: activeTag });
  };

  const handleTagFilter = async (tag: string | null) => {
    const next = activeTag === tag ? null : tag;
    setActiveTag(next);
    await refreshLibrary({ q: libraryQuery, tag: next });
  };

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const removeTag = async (tag: string) => {
    if (!result?.id) return;
    const currentTags = Array.isArray(result.tags) ? result.tags : [];
    const next = currentTags.filter((item) => item !== tag);
    if (next.length === 0) {
      setError('태그는 최소 1개 이상 남겨 주세요.');
      return;
    }
    setTagSaving(true);
    setError(null);
    try {
      const res = await axios.patch<ArticleItem>(`${API_BASE}/api/articles/${result.id}/tags`, {
        tags: next,
      });
      setResult((prev) => (prev ? { ...prev, tags: res.data.tags || next } : prev));
      await refreshLibrary({ q: libraryQuery, tag: activeTag });
    } catch (err) {
      setError(axiosDetail(err));
    } finally {
      setTagSaving(false);
    }
  };

  const addTag = async () => {
    if (!result?.id) return;
    const value = tagInput.trim();
    if (!value) {
      setError('추가할 태그를 입력해 주세요.');
      return;
    }
    const currentTags = Array.isArray(result.tags) ? result.tags : [];
    if (currentTags.some((tag) => tag.toLowerCase() === value.toLowerCase())) {
      setTagInput('');
      return;
    }
    setTagSaving(true);
    setError(null);
    try {
      const res = await axios.patch<ArticleItem>(`${API_BASE}/api/articles/${result.id}/tags`, {
        tags: [...currentTags, value],
      });
      setResult((prev) => (prev ? { ...prev, tags: res.data.tags || [...currentTags, value] } : prev));
      setTagInput('');
      await refreshLibrary({ q: libraryQuery, tag: activeTag });
    } catch (err) {
      setError(axiosDetail(err));
    } finally {
      setTagSaving(false);
    }
  };

  const openDraft = async (
    format: 'team_share' | 'review_memo',
    ids?: number[],
  ) => {
    const articleIds = (ids && ids.length > 0 ? ids : result?.id ? [result.id] : selectedIds)
      .map((id) => Number(id))
      .filter((id) => Number.isFinite(id) && id > 0);
    if (articleIds.length === 0) {
      setError('초안을 만들 지식을 선택해 주세요.');
      return;
    }
    setDraftLoading(true);
    setDraftOpen(true);
    setCopied(false);
    setDraft(null);
    setError(null);
    try {
      const res = await axios.post<DraftResponse>(`${API_BASE}/api/drafts`, {
        article_ids: articleIds,
        format,
      });
      if (!res.data?.content?.trim()) {
        throw new Error('초안 내용이 비어 있습니다. 다른 항목으로 다시 시도해 주세요.');
      }
      setDraft(res.data);
    } catch (err) {
      setDraftOpen(false);
      setError(axiosDetail(err));
    } finally {
      setDraftLoading(false);
    }
  };

  const copyDraft = async () => {
    if (!draft?.content?.trim()) {
      setError('복사할 초안이 없습니다.');
      return;
    }
    const ok = await copyText(draft.content);
    if (!ok) {
      setError('클립보드 복사에 실패했습니다. 텍스트를 직접 선택해 복사해 주세요.');
      return;
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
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

      if (!response.ok || !response.body) {
        throw new Error('질문 답변 중 오류가 발생했습니다.');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let answer = '';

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
          if (!raw) continue;
          let event: {
            type: string;
            text?: string;
            detail?: string;
            sources?: AskSource[];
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
            setAskResult({
              answer: '',
              sources: event.sources ?? [],
              cached: Boolean(event.cached),
              cache_source: event.cache_source ?? null,
              cache_score: event.cache_score ?? null,
            });
          } else if (event.type === 'token' && event.text) {
            answer += event.text;
            const next = answer;
            setAskResult((prev) =>
              prev
                ? { ...prev, answer: next }
                : { answer: next, sources: [], cached: false },
            );
          } else if (event.type === 'error') {
            throw new Error(event.detail || '질문 답변 중 오류가 발생했습니다.');
          }
        }
      }
    } catch (err) {
      setAskResult(null);
      setAskError(err instanceof Error ? err.message : '질문 답변 중 오류가 발생했습니다.');
    } finally {
      setAskLoading(false);
    }
  };

  return (
    <div className="app" data-theme={theme}>
      <header className="topbar">
        <div className="topbar__copy">
          <div className="app__badge">사내 생성형 AI 업무혁신 데모</div>
          <h1 className="app__title">
            자료 하나면 <span className="app__highlight">추출 → 저장 → 재사용</span>
          </h1>
          <p className="app__subtitle">
            개발·기획·운영 누구나 URL이나 텍스트를 넣으면, 연관 지식과 공유/검토 초안까지 바로 만듭니다.
          </p>
        </div>
        <button
          type="button"
          className="theme-toggle"
          onClick={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
          aria-label="테마 전환"
        >
          <span className={`theme-toggle__track${isDark ? ' is-dark' : ''}`}>
            <span className="theme-toggle__thumb" />
          </span>
          <span className="theme-toggle__label">{isDark ? 'Dark' : 'Light'}</span>
        </button>
      </header>

      <section className="input-bar">
        <form onSubmit={handleAnalyzeUrl} className="input-bar__form">
          <input
            type="url"
            className="input-bar__url"
            placeholder="https://… 아티클·자료 URL"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            required={!pasteOpen}
          />
          <button type="submit" className="btn-primary" disabled={loading || seeding}>
            {loading ? '분석 중…' : '분석하기'}
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => void handleSeed()}
            disabled={loading || seeding}
          >
            {seeding ? '시드 중…' : '샘플 4건 불러오기'}
          </button>
          <button
            type="button"
            className="btn-ghost"
            onClick={() => setPasteOpen((prev) => !prev)}
          >
            {pasteOpen ? '붙여넣기 닫기' : '본문 직접 붙여넣기'}
          </button>
        </form>

        {pasteOpen && (
          <div className="fallback-panel">
            <div className="fallback-panel__head">
              <strong>Fallback · 본문/메모 직접 입력</strong>
              <span>URL 추출이 안 되면 회의 메모·메일·문서 일부를 붙여넣어 분석하세요.</span>
            </div>
            <input
              type="text"
              className="input-bar__url"
              placeholder="제목 (선택)"
              value={pasteTitle}
              onChange={(e) => setPasteTitle(e.target.value)}
            />
            <textarea
              className="fallback-panel__textarea"
              placeholder="아티클 본문, 회의 메모, 메일 내용을 붙여넣으세요 (최소 100자)"
              value={pasteContent}
              onChange={(e) => setPasteContent(e.target.value)}
              rows={7}
            />
            <div className="fallback-panel__actions">
              <button
                type="button"
                className="btn-primary"
                onClick={() => void handleAnalyzePaste()}
                disabled={loading}
              >
                붙여넣기 분석
              </button>
            </div>
          </div>
        )}

        {error && <p className="hint hint--error">{error}</p>}
        {loading && (
          <div className="loading-panel" aria-live="polite">
            <div className="loading-panel__spinner" />
            <div className="loading-panel__body">
              <strong className="loading-panel__title">파이프라인 진행 중</strong>
              <p className="loading-panel__step">{ANALYZE_STEPS[loadingStep]}</p>
            </div>
          </div>
        )}
      </section>

      <div className="demo-layout">
        <main className="demo-main">
          {!result && !loading && (
            <div className="empty-state">
              <h2>아직 분석 결과가 없습니다</h2>
              <p>
                URL 분석이나 <strong>샘플 4건 불러오기</strong>로 시작해 보세요.
                연관 지식 연결과 팀 공유/검토 초안 복사를 바로 시연할 수 있습니다.
              </p>
            </div>
          )}

          {result && (
            <article className="result-card result-card--demo">
              <div className="result-card__meta">
                <span className="result-card__category">ANALYSIS RESULT</span>
                <div className="result-card__meta-right">
                  {result.cached ? (
                    <span className="status-pill status-pill--cached">
                      {cacheLabel(result.cache_source)}
                    </span>
                  ) : (
                    <span className="status-pill status-pill--fresh">신규 분석</span>
                  )}
                  {result.created_at && (
                    <span className="entry__time">{formatKst(result.created_at)}</span>
                  )}
                </div>
              </div>

              <h2 className="result-card__title">{result.title || '제목 없음'}</h2>

              {(result.use_case || []).length > 0 && (
                <div className="badge-row" aria-label="활용 업무">
                  {(result.use_case || []).map((item) => (
                    <span key={item} className="use-badge">
                      {item}
                    </span>
                  ))}
                </div>
              )}

              <h3 className="summary__heading">핵심 3줄 요약</h3>
              <ol className="summary__list">
                {(result.summary || []).filter(Boolean).length > 0 ? (
                  (result.summary || []).filter(Boolean).map((line, idx) => (
                    <li key={`sum-${idx}`} className="summary__item">
                      <span className="summary__num">{idx + 1}</span>
                      <span className="summary__text">{line}</span>
                    </li>
                  ))
                ) : (
                  <li className="summary__item">
                    <span className="summary__num">!</span>
                    <span className="summary__text">요약이 비어 있습니다. 다시 분석해 주세요.</span>
                  </li>
                )}
              </ol>

              {result.action_point && (
                <div className="action-point">
                  <strong>바로 적용할 한 줄</strong>
                  <p>{result.action_point}</p>
                </div>
              )}

              <div className="tag-editor">
                <h3 className="summary__heading">태그 (클릭 시 삭제)</h3>
                <div className="tag-row">
                  {(result.tags || []).map((tag) => (
                    <button
                      key={tag}
                      type="button"
                      className="tag-chip tag-chip--editable"
                      onClick={() => void removeTag(tag)}
                      disabled={tagSaving}
                      title="클릭하여 삭제"
                    >
                      #{tag} ×
                    </button>
                  ))}
                </div>
                <div className="tag-add">
                  <input
                    type="text"
                    value={tagInput}
                    onChange={(e) => setTagInput(e.target.value)}
                    placeholder="태그 추가 후 Enter"
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        void addTag();
                      }
                    }}
                  />
                  <button type="button" className="btn-secondary" onClick={() => void addTag()} disabled={tagSaving}>
                    추가
                  </button>
                </div>
              </div>

              <div className="draft-actions">
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => void openDraft('team_share', result.id ? [result.id] : undefined)}
                >
                  팀 공유용 요약
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => void openDraft('review_memo', result.id ? [result.id] : undefined)}
                >
                  기획/검토 메모
                </button>
              </div>

              <section className="related-section">
                <div className="section__head">
                  <h3 className="section__title">연관 지식</h3>
                  {/* <span className="section__meta">왜 연결됐는지 표시</span> */}
                </div>
                {(result.related || []).length === 0 ? (
                  <p className="hint">
                    아직 연결된 지식이 없습니다. 샘플 4건을 불러오면 태그·내용 유사 연결이 바로 보입니다.
                  </p>
                ) : (
                  <ul className="related-list">
                    {(result.related || []).slice(0, 3).map((item) => (
                      <li key={`related-${item.id}`}>
                        <button
                          type="button"
                          className="related-card"
                          onClick={() => void showArticleAsResult(item)}
                        >
                          <span className="related-card__title">{item.title}</span>
                          <span className="related-card__meta">
                            <span className="status-pill">{matchReasonLabel(item.match_reason)}</span>
                            {item.shared_tags && item.shared_tags.length > 0 && (
                              <span className="related-card__tags">
                                {item.shared_tags.map((tag) => `#${tag}`).join(' ')}
                              </span>
                            )}
                            {typeof item.score === 'number' && (
                              <span>유사도 {(item.score * 100).toFixed(0)}%</span>
                            )}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </article>
          )}
        </main>

        <aside className="demo-library">
          <div className="library-sticky">
            <div className="section__head">
              <h2 className="section__title">지식 창고</h2>
              <span className="section__meta">
                {demoOnly ? `데모 ${articles.length}건` : `총 ${articleTotal || articles.length}건`}
              </span>
            </div>

            <div className="library-mode">
              <button
                type="button"
                className={`tag-chip${demoOnly ? ' is-active' : ''}`}
                onClick={() => {
                  setDemoOnly(true);
                  void refreshLibrary({ q: libraryQuery, tag: activeTag, demoOnly: true });
                }}
              >
                데모 샘플만
              </button>
              <button
                type="button"
                className={`tag-chip${!demoOnly ? ' is-active' : ''}`}
                onClick={() => {
                  setDemoOnly(false);
                  void refreshLibrary({ q: libraryQuery, tag: activeTag, demoOnly: false });
                }}
              >
                전체 보기
              </button>
            </div>

            <form onSubmit={handleLibrarySearch} className="library-search">
              <input
                type="search"
                placeholder="제목·요약·태그 검색"
                value={libraryQuery}
                onChange={(e) => setLibraryQuery(e.target.value)}
              />
              <button type="submit" className="btn-secondary" disabled={libraryLoading}>
                검색
              </button>
            </form>

            <div className="tag-filter tag-filter--sticky">
              <button
                type="button"
                className={`tag-chip${activeTag === null ? ' is-active' : ''}`}
                onClick={() => void handleTagFilter(null)}
              >
                전체
              </button>
              {allTags.slice(0, 12).map((tag) => (
                <button
                  key={tag}
                  type="button"
                  className={`tag-chip${activeTag === tag ? ' is-active' : ''}`}
                  onClick={() => void handleTagFilter(tag)}
                >
                  #{tag}
                </button>
              ))}
            </div>

            {selectedIds.length > 0 && (
              <div className="bulk-actions bulk-actions--sticky">
                <strong>선택한 {selectedIds.length}건</strong>
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => void openDraft('review_memo', selectedIds)}
                >
                  기획/검토 메모
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => void openDraft('team_share', selectedIds)}
                >
                  팀 공유용 요약
                </button>
              </div>
            )}

            {filteredHint && <p className="hint hint--tight">필터: {filteredHint}</p>}
            {libraryError && <p className="hint hint--error">{libraryError}</p>}
          </div>

          <div className="library-scroll">
            {libraryLoading && articles.length === 0 ? (
              <p className="hint">지식 창고를 불러오는 중…</p>
            ) : articles.length === 0 ? (
              <div className="empty-state empty-state--compact">
                <p>저장된 지식이 없습니다. 샘플 4건을 불러와 보세요.</p>
              </div>
            ) : (
              <ul className="entry-list">
                {articles.map((article) => (
                  <li key={article.id} className="library-item">
                    <label className="library-item__check">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(article.id)}
                        onChange={() => toggleSelect(article.id)}
                      />
                    </label>
                    <button
                      type="button"
                      className="entry"
                      onClick={() => void showArticleAsResult(article)}
                    >
                      <span className="entry__title">
                        {isSeedArticle(article) && <span className="seed-dot" title="데모 샘플" />}
                        {article.title}
                      </span>
                      <span className="entry__meta">
                        {(article.use_case || []).slice(0, 2).map((item) => (
                          <span key={item} className="use-badge use-badge--sm">
                            {item}
                          </span>
                        ))}
                        <span className="entry__time">{formatKst(article.created_at)}</span>
                      </span>
                      <span className="entry__tags">
                        {article.tags.slice(0, 4).map((tag) => `#${tag}`).join(' ')}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}

            <details
              className="rag-fold"
              open={ragOpen}
              onToggle={(e) => setRagOpen((e.target as HTMLDetailsElement).open)}
            >
              <summary>심화 · 지식에게 물어보기 (RAG)</summary>
              <form onSubmit={handleAsk} className="search-form">
                <div className="input-row">
                  <input
                    type="text"
                    placeholder="예: Hybrid Search는 RAG 품질에 왜 중요한가요?"
                    value={askQuestion}
                    onChange={(e) => setAskQuestion(e.target.value)}
                    required
                    className="input-row__field"
                  />
                  <button type="submit" disabled={askLoading} className="input-row__submit">
                    {askLoading ? '답변 중…' : '질문'}
                  </button>
                </div>
              </form>
              {askError && <p className="hint hint--error">{askError}</p>}
              {askLoading && !askResult && (
                <p className="hint">관련 지식을 검색하고 답변을 생성합니다…</p>
              )}
              {askResult && (
                <div className="rag-mini">
                  <p className={`rag-answer${askLoading ? ' rag-answer--streaming' : ''}`}>
                    {askResult.answer || '답변 생성 중…'}
                  </p>
                  {askResult.sources.length > 0 && (
                    <ul className="related-list">
                      {askResult.sources.map((source, idx) => (
                        <li key={`ask-${source.id}`}>
                          <button
                            type="button"
                            className="related-card"
                            onClick={() => void showArticleAsResult(source)}
                          >
                            <span className="related-card__title">
                              [{idx + 1}] {source.title}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </details>
          </div>
        </aside>
      </div>

      {draftOpen && (
        <div className="modal-backdrop" role="presentation" onClick={() => setDraftOpen(false)}>
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-label="재사용 초안"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal__head">
              <h3>{draft?.title || '초안 생성 중…'}</h3>
              <div className="modal__head-actions">
                {draft && (
                  <button type="button" className="btn-primary" onClick={() => void copyDraft()}>
                    {copied ? '복사됨 ✓' : '원클릭 복사'}
                  </button>
                )}
                <button type="button" className="btn-ghost" onClick={() => setDraftOpen(false)}>
                  닫기
                </button>
              </div>
            </div>
            {draftLoading && <p className="hint">초안을 구성하는 중…</p>}
            {draft && (
              <pre className="modal__body">{draft.format === 'team_share' ? renderShareBody(draft.content) : draft.content}</pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
