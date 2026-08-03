import requests
from bs4 import BeautifulSoup


def scrape_article(url: str) -> dict:
    """
    입력받은 URL에서 제목과 본문 텍스트를 추출하는 함수
    """
    headers = {
        # 크롤링 차단 방지를 위해 일반 브라우저 User-Agent 설정
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.encoding = "utf-8"

        soup = BeautifulSoup(response.text, "html.parser")

        title = soup.title.string.strip() if soup.title else "제목 없음"

        for element in soup(
            ["script", "style", "nav", "header", "footer", "aside", "form"]
        ):
            element.decompose()

        paragraphs = soup.find_all("p")
        content = "\n".join(
            [p.get_text().strip() for p in paragraphs if len(p.get_text().strip()) > 15]
        )

        if len(content) < 100:
            content = soup.get_text(separator="\n", strip=True)

        return {
            "title": title,
            "content": content[
                :6000
            ],  # Claude 토큰 절약을 위해 상위 6000자까지만 자름 향후 테스트 해보고 +- 예정
        }

    except Exception as e:
        print(f"[크롤링 에러] {e}")
        return {"title": "제목을 가져올 수 없음", "content": ""}
