import { useState } from 'react';
import axios from 'axios';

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
  
  // 🌓 테마 상태 ('dark' | 'light') - 기본값: 'dark'
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  const isDark = theme === 'dark';
  const t = getThemeStyles(isDark);

  const handleSubmit = async (e: React.FormEvent) => {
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
    } catch (err: any) {
      console.error(err);
      setError(
        err.response?.data?.detail || '아티클을 요약하는 중 오류가 발생했습니다. URL을 확인해 주세요.'
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={t.container}>
      {/* Background Decor */}
      <div style={t.bgGlow} />

      {/* Main Content */}
      <div style={t.content}>
        {/* Header & Theme Toggle Switch */}
        <header style={t.header}>
          <div style={t.topBar}>
            <div style={t.badge}>✨ AI-Powered Article Summarizer</div>
            
            {/* 💡 Theme Toggle Button */}
            <button onClick={toggleTheme} style={t.toggleBtn} title="테마 변경">
              <span>{isDark ? '🌙 Dark' : '☀️ Light'}</span>
              <div style={t.toggleTrack}>
                <div style={t.toggleThumb(isDark)} />
              </div>
            </button>
          </div>

<h1 style={t.title}>
  긴 기술 아티클도 <br />
  <span style={t.highlightText}>핵심 3줄</span>로 똑똑하게
</h1>
          <p style={t.subtitle}>
            복잡한 개발 블로그와 아티클 URL을 입력하면, 핵심 요약과 기술 태그를 자동으로 추출합니다.
          </p>
        </header>

        {/* Input Form */}
        <form onSubmit={handleSubmit} style={t.form}>
          <div style={t.inputWrapper}>
            <span style={t.inputIcon}>🔗</span>
            <input
              type="url"
              placeholder="URL을 입력해주세요."
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              required
              style={t.input}
            />
            <button type="submit" disabled={loading} style={t.button(loading)}>
              {loading ? '요약 분석 중...' : '요약하기 🚀'}
            </button>
          </div>
        </form>

        {/* Error Message */}
        {error && (
          <div style={t.errorBox}>
            <span style={{ fontSize: '1.2rem' }}>🚨</span>
            <div>
              <strong style={{ display: 'block', marginBottom: '0.2rem' }}>요약 실패</strong>
              <span>{error}</span>
            </div>
          </div>
        )}

        {/* Result Card */}
        {result && (
          <div style={t.resultCard}>
            <div style={t.cardHeader}>
              <span style={t.cardCategory}>SUMMARY RESULT</span>
              <h2 style={t.articleTitle}>{result.title}</h2>
              
              {/* Tags */}
              <div style={t.tagList}>
                {result.tags.map((tag, idx) => (
                  <span key={idx} style={t.tagItem}>
                    #{tag}
                  </span>
                ))}
              </div>
            </div>

            <div style={t.divider} />

            {/* 3-Line Summary */}
            <div>
              <h3 style={t.summaryHeading}>💡 3줄 핵심 요약</h3>
              <div style={t.summaryList}>
                {result.summary.map((line, idx) => (
                  <div key={idx} style={t.summaryItem}>
                    <span style={t.summaryNum}>{idx + 1}</span>
                    <p style={t.summaryText}>{line}</p>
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

// 🎨 Theme Generator Function (Dark & Light Styles)
const getThemeStyles = (isDark: boolean) => ({
  container: {
    minHeight: '100vh',
    backgroundColor: isDark ? '#0F172A' : '#F8FAFC',
    color: isDark ? '#F8FAFC' : '#0F172A',
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
    position: 'relative' as const,
    overflow: 'hidden',
    padding: '3rem 1.5rem',
    transition: 'background-color 0.3s ease, color 0.3s ease',
  },
  bgGlow: {
    position: 'absolute' as const,
    top: '-10%',
    left: '50%',
    transform: 'translateX(-50%)',
    width: '600px',
    height: '600px',
    background: isDark
      ? 'radial-gradient(circle, rgba(99,102,241,0.15) 0%, rgba(15,23,42,0) 70%)'
      : 'radial-gradient(circle, rgba(99,102,241,0.1) 0%, rgba(248,250,252,0) 70%)',
    pointerEvents: 'none' as const,
  },
  content: {
    maxWidth: '720px',
    margin: '0 auto',
    position: 'relative' as const,
    zIndex: 1,
  },
  header: {
    marginBottom: '2.5rem',
  },
  topBar: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '1.5rem',
  },
  badge: {
    padding: '0.4rem 1rem',
    borderRadius: '9999px',
    backgroundColor: isDark ? 'rgba(99, 102, 241, 0.15)' : 'rgba(99, 102, 241, 0.1)',
    color: isDark ? '#818CF8' : '#4F46E5',
    fontSize: '0.85rem',
    fontWeight: '600',
    border: isDark ? '1px solid rgba(99, 102, 241, 0.3)' : '1px solid rgba(99, 102, 241, 0.2)',
  },
  toggleBtn: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.6rem',
    background: isDark ? '#1E293B' : '#FFFFFF',
    border: isDark ? '1px solid #334155' : '1px solid #E2E8F0',
    borderRadius: '20px',
    padding: '0.4rem 0.8rem',
    color: isDark ? '#94A3B8' : '#64748B',
    fontSize: '0.85rem',
    fontWeight: '600',
    cursor: 'pointer',
    boxShadow: isDark ? 'none' : '0 2px 4px rgba(0,0,0,0.05)',
  },
  toggleTrack: {
    width: '32px',
    height: '18px',
    backgroundColor: isDark ? '#4F46E5' : '#CBD5E1',
    borderRadius: '10px',
    position: 'relative' as const,
    transition: 'background-color 0.2s ease',
  },
  toggleThumb: (isDark: boolean) => ({
    width: '14px',
    height: '14px',
    backgroundColor: '#FFFFFF',
    borderRadius: '50%',
    position: 'absolute' as const,
    top: '2px',
    left: isDark ? '16px' : '2px',
    transition: 'left 0.2s ease',
  }),
  title: {
    fontSize: '2.5rem',
    fontWeight: '800',
    lineHeight: '1.25',
    color: isDark ? '#F8FAFC' : '#0F172A',
    margin: '0 0 1rem 0',
    textAlign: 'center' as const,
  },
  highlightText: {
    color: isDark ? '#A5B4FC' : '#4F46E5',
    fontWeight: '800',
  },
  subtitle: {
    color: isDark ? '#94A3B8' : '#475569',
    // fontSize: '1.05rem',
    lineHeight: '1.6',
    margin: 0,
    textAlign: 'center' as const,
  },
  form: {
    marginBottom: '2.5rem',
  },
  inputWrapper: {
    display: 'flex',
    alignItems: 'center',
    backgroundColor: isDark ? '#1E293B' : '#FFFFFF',
    borderRadius: '16px',
    padding: '0.5rem 0.5rem 0.5rem 1.2rem',
    border: isDark ? '1px solid #334155' : '1px solid #E2E8F0',
    boxShadow: isDark
      ? '0 10px 25px -5px rgba(0, 0, 0, 0.3)'
      : '0 10px 25px -5px rgba(0, 0, 0, 0.05)',
  },
  inputIcon: {
    fontSize: '1.2rem',
    marginRight: '0.8rem',
    opacity: 0.7,
  },
  input: {
    flex: 1,
    backgroundColor: 'transparent',
    border: 'none',
    color: isDark ? '#F8FAFC' : '#0F172A',
    fontSize: '1rem',
    outline: 'none',
  },
  button: (loading: boolean) => ({
    padding: '0.8rem 1.6rem',
    fontSize: '0.95rem',
    fontWeight: '700',
    color: '#FFFFFF',
    background: loading
      ? '#94A3B8'
      : 'linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%)',
    border: 'none',
    borderRadius: '12px',
    cursor: loading ? 'not-allowed' : 'pointer',
    transition: 'all 0.2s ease',
    boxShadow: '0 4px 12px rgba(79, 70, 229, 0.25)',
  }),
  errorBox: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.8rem',
    backgroundColor: isDark ? 'rgba(239, 68, 68, 0.1)' : '#FEF2F2',
    border: isDark ? '1px solid rgba(239, 68, 68, 0.2)' : '1px solid #FCA5A5',
    color: isDark ? '#FCA5A5' : '#991B1B',
    padding: '1rem 1.2rem',
    borderRadius: '12px',
    marginBottom: '2rem',
  },
  resultCard: {
    backgroundColor: isDark ? '#1E293B' : '#FFFFFF',
    borderRadius: '20px',
    padding: '2rem',
    border: isDark ? '1px solid #334155' : '1px solid #E2E8F0',
    boxShadow: isDark
      ? '0 20px 25px -5px rgba(0, 0, 0, 0.2)'
      : '0 20px 25px -5px rgba(0, 0, 0, 0.05)',
  },
  cardHeader: {
    marginBottom: '1.5rem',
  },
  cardCategory: {
    fontSize: '0.75rem',
    fontWeight: '700',
    letterSpacing: '0.05em',
    color: isDark ? '#818CF8' : '#4F46E5',
    display: 'block',
    marginBottom: '0.5rem',
  },
  articleTitle: {
    fontSize: '1.4rem',
    fontWeight: '700',
    color: isDark ? '#F8FAFC' : '#0F172A',
    margin: '0 0 1rem 0',
    lineHeight: '1.4',
  },
  tagList: {
    display: 'flex',
    gap: '0.5rem',
    flexWrap: 'wrap' as const,
  },
  tagItem: {
    backgroundColor: isDark ? 'rgba(99, 102, 241, 0.15)' : '#EEF2FF',
    color: isDark ? '#A5B4FC' : '#3730A3',
    padding: '0.3rem 0.8rem',
    borderRadius: '8px',
    fontSize: '0.85rem',
    fontWeight: '600',
  },
  divider: {
    height: '1px',
    backgroundColor: isDark ? '#334155' : '#E2E8F0',
    margin: '1.5rem 0',
  },
  summaryHeading: {
    fontSize: '1.1rem',
    fontWeight: '700',
    color: isDark ? '#E2E8F0' : '#1E293B',
    margin: '0 0 1.2rem 0',
  },
  summaryList: {
    display: 'flex',
    flexDirection: 'column' as const,
    gap: '1rem',
  },
  summaryItem: {
    display: 'flex',
    gap: '1rem',
    alignItems: 'flex-start',
  },
  summaryNum: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    width: '24px',
    height: '24px',
    backgroundColor: isDark ? '#334155' : '#EEF2FF',
    color: isDark ? '#818CF8' : '#4F46E5',
    fontSize: '0.85rem',
    fontWeight: '700',
    borderRadius: '50%',
    flexShrink: 0,
    marginTop: '0.1rem',
  },
  summaryText: {
    color: isDark ? '#CBD5E1' : '#334155',
    lineHeight: '1.6',
    margin: 0,
    fontSize: '1rem',
  },
});

export default App;