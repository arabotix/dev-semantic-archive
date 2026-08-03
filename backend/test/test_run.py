from backend.app.scraper import scrape_article
from backend.app.summarizer import summarize_article

test_url = "https://oliveyoung.tech/2025-07-23/redis-tips-for-developer/"

print("1. 크롤링 시작...")
scraped_data = scrape_article(test_url)
print(f"제목: {scraped_data['title']}")
print(f"본문 길이: {len(scraped_data['content'])} 자")

print("\n2. Claude 요약 및 태그 추출 시작...")
result = summarize_article(scraped_data["title"], scraped_data["content"])

print("\n=== [결과] ===")
print("3줄 요약:")
for i, line in enumerate(result.get("summary", []), 1):
    print(f"  {i}. {line}")

print("\n핵심 태그:")
print(f"  {', '.join(result.get('tags', []))}")
