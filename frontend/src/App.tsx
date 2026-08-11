import { useState, type SubmitEvent } from 'react';
import axios from 'axios';
import './App.css';

interface SummarizeResponse {
  title: string;
  summary: string[];
  tags: string[];
}

function App() {
  const [url, setUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<SummarizeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  const isDark = theme === 'dark';

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!url.trim()) return;

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const response = await axios.post<SummarizeResponse>('http://127.0.0.1:8000/api/summarize', {
        url: url.trim(),
      });
      setResult(response.data);
    } catch (err: unknown) {
      console.error(err);
      const detail = axios.isAxiosError(err)
        ? (err.response?.data as { detail?: string } | undefined)?.detail
        : undefined;
      setError(detail || '아티클을 요약하는 중 오류가 발생했습니다. URL을 확인해 주세요.');
    } finally {
      setLoading(false);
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

        {result && (
          <div className="result-card">
            <div className="result-card__header">
              <span className="result-card__category">SUMMARY RESULT</span>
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
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
