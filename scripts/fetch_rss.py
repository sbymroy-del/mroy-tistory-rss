
import json
import re
import html
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import xml.etree.ElementTree as ET

# 기본 설정
CONFIG = Path("config/shops.json")
OUTPUT = Path("data")
MAX_POSTS = 6

OUTPUT.mkdir(parents=True, exist_ok=True)


def clean_text(value):
    """HTML 태그를 제거하고 짧은 요약 생성"""
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:180]



def get_image(item):
    """RSS 본문에서 실제 게시글 이미지 추출"""
    from urllib.parse import urljoin

    sources = []

    for child in item:
        if child.tag.endswith("encoded"):
            sources.append(child.text or "")

    sources.append(item.findtext("description", ""))

    for source in sources:
        source = html.unescape(source)

        images = re.findall(
            r"<img\b[^>]*>",
            source,
            re.IGNORECASE
        )

        for image in images:
            for attribute in (
                "data-original",
                "data-src",
                "src"
            ):
                match = re.search(
                    rf'\b{attribute}\s*=\s*["\']([^"\']+)["\']',
                    image,
                    re.IGNORECASE
                )

                if not match:
                    continue

                url = html.unescape(match.group(1))
                url = urljoin("https://", url)

                if (
                    "no-image" in url.lower()
                    or "tistory_admin/static/images" in url.lower()
                    or not url.startswith(("http://", "https://"))
                ):
                    continue

                return url

    return ""



def fetch_shop(shop):
    shop_id = shop["id"]
    name = shop["name"]
    rss_url = shop["rss"]

    if not rss_url:
        print(f"SKIP: {name} - RSS address missing")
        return

    print(f"Fetching: {name}")

    request = Request(
        rss_url,
        headers={"User-Agent": "Mozilla/5.0 MROY-RSS-Sync/1.0"}
    )

    with urlopen(request, timeout=25) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)
    posts = []

    for item in root.findall(".//item")[:MAX_POSTS]:
        description = item.findtext("description", "")

        posts.append({
            "title": item.findtext("title", "").strip(),
            "link": item.findtext("link", "").strip(),
            "date": item.findtext("pubDate", "").strip(),
            "summary": clean_text(description),
            "thumbnail": get_image(item)
        })

    result = {
        "shop_id": shop_id,
        "shop_name": name,
        "rss_url": rss_url,
        "posts": posts
    }

    output_file = OUTPUT / f"{shop_id}.json"

    new_content = json.dumps(
        result,
        ensure_ascii=False,
        indent=2
    ) + "\n"

    if (
        output_file.exists()
        and output_file.read_text(encoding="utf-8")
        == new_content
    ):
        print(f"No changes: {name}")
        return

    output_file.write_text(
        new_content,
        encoding="utf-8"
    )

    print(f"Saved: {name} ({len(posts)} posts)")


def main():
    config = json.loads(
        CONFIG.read_text(encoding="utf-8")
    )

    failures = []

    for shop in config["shops"]:
        try:
            fetch_shop(shop)
        except (URLError, HTTPError, ET.ParseError,
                TimeoutError, ValueError, KeyError) as error:
            print(f"ERROR: {shop['name']} - {error}")
            failures.append(shop["name"])

        time.sleep(1)

    if failures:
        print("Failed shops:", ", ".join(failures))
        raise SystemExit(1)

    print("RSS collection completed!")


if __name__ == "__main__":
    main()
