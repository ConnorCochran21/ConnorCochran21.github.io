import json
import re
from datetime import datetime, timezone
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def scrape_kurodyne():
    url = "https://kurodyne.com/store/Invader"
    items = []
    seen_urls = set()

    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Look for product/avatar cards or store links
        candidates = soup.select("a[href*='/store/'], .product-card, .card, article, .item")
        for el in candidates:
            link_tag = el if el.name == "a" else el.find("a", href=True)
            if not link_tag:
                continue

            href = link_tag.get("href", "").strip()
            full_url = urljoin("https://kurodyne.com", href)

            # Skip self-links to the creator profile page
            if full_url.rstrip("/") == url.rstrip("/") or full_url in seen_urls:
                continue

            title_el = el.find(["h1", "h2", "h3", "h4", "p", "span"])
            title = title_el.get_text(" ", strip=True) if title_el else link_tag.get_text(" ", strip=True)
            if not title or len(title) < 2:
                continue

            # Find price text (e.g., $25.00 or Free)
            full_text = el.get_text(" ", strip=True)
            price_match = re.search(r"(\$\d+(?:\.\d{2})?|Free)", full_text, re.IGNORECASE)
            price = price_match.group(1) if price_match else "View on Kurodyne"

            # Find thumbnail image
            img_tag = el.find("img")
            thumb = ""
            if img_tag:
                thumb = img_tag.get("src") or img_tag.get("data-src") or ""
                if thumb:
                    thumb = urljoin("https://kurodyne.com", thumb)

            seen_urls.add(full_url)
            items.append({
                "title": title,
                "price": price,
                "thumbnail": thumb,
                "url": full_url,
                "source": "Kurodyne",
                "category": "Avatar / Digital Asset",
            })
    except Exception as e:
        print(f"[Kurodyne] Error scraping: {e}")

    return items


def scrape_ebay_items():
    # eBay seller active listings search endpoint for concon30
    urls = [
        "https://www.ebay.com/sch/i.html?_ssn=concon30&_ipg=120",
        "https://www.ebay.com/usr/concon30",
    ]
    items = []
    seen_urls = set()

    for url in urls:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            for card in soup.select(".s-item, .str-item-card"):
                title_el = card.select_one(".s-item__title, .str-item-card__property-title")
                link_el = card.select_one("a.s-item__link, a[href*='/itm/']")
                price_el = card.select_one(".s-item__price, .str-item-card__property-displayPrice")
                img_el = card.select_one("img")

                if not title_el or not link_el:
                    continue

                title = title_el.get_text(" ", strip=True).replace("New Listing", "").strip()
                if not title or title.lower() == "shop on ebay":
                    continue

                clean_url = link_el.get("href", "").split("?")[0]
                if not clean_url or clean_url in seen_urls:
                    continue

                price = price_el.get_text(" ", strip=True) if price_el else "See eBay"
                thumb = ""
                if img_el:
                    thumb = img_el.get("src") or img_el.get("data-src") or ""

                seen_urls.add(clean_url)
                items.append({
                    "title": title,
                    "price": price,
                    "thumbnail": thumb,
                    "url": clean_url,
                    "source": "eBay",
                    "category": "eBay Listing",
                })

            if items:
                break
        except Exception as e:
            print(f"[eBay Items] Error scraping {url}: {e}")

    return items


def scrape_ebay_feedback():
    url = "https://www.ebay.com/usr/concon30?_tab=feedback"
    feedback_data = {
        "positive_percentage": "100%",
        "total_positive": 0,
        "entries": [],
    }

    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        page_text = soup.get_text(" ", strip=True)

        # Extract positive percentage if present (e.g., "100% positive")
        pct_match = re.search(r"(\d+(?:\.\d+)?%)\s*positive", page_text, re.IGNORECASE)
        if pct_match:
            feedback_data["positive_percentage"] = pct_match.group(1)

        # Extract individual feedback rows/cards
        cards = soup.select(
            "[data-test-id='feedback-card'], .card__feedback, .fdbk-container__details__comment, tr"
        )
        seen_comments = set()

        for card in cards:
            comment_el = card.select_one(
                "[data-test-id='feedback-comment'], .card__comment, .fdbk-container__details__comment"
            )
            comment = comment_el.get_text(" ", strip=True) if comment_el else ""

            if not comment or len(comment) < 4 or comment in seen_comments:
                continue

            # Skip negative/neutral if any exist; keep positive feedback
            card_html = str(card).lower()
            if "negative" in card_html or "neutral" in card_html:
                continue

            buyer_el = card.select_one("[data-test-id='feedback-buyer'], .card__buyer, .fdbk-container__details__info__username")
            date_el = card.select_one("[data-test-id='feedback-date'], .card__date, .fdbk-container__details__info__divide__time")

            seen_comments.add(comment)
            feedback_data["entries"].append({
                "rating": "Positive",
                "comment": comment,
                "buyer": buyer_el.get_text(" ", strip=True) if buyer_el else "Verified Buyer",
                "date": date_el.get_text(" ", strip=True) if date_el else "Verified eBay Transaction",
            })

        feedback_data["total_positive"] = len(feedback_data["entries"])
    except Exception as e:
        print(f"[eBay Feedback] Error scraping: {e}")

    return feedback_data


def main():
    kuro_items = scrape_kurodyne()
    ebay_items = scrape_ebay_items()
    feedback = scrape_ebay_feedback()

    # Load previous data.json if a scrape temporarily gets rate-limited so items don't vanish
    try:
        with open("data.json", "r", encoding="utf-8") as f:
            old_data = json.load(f)
    except Exception:
        old_data = {"items": [], "feedback": {"positive_percentage": "100%", "total_positive": 0, "entries": []}}

    combined_items = kuro_items + ebay_items
    if not combined_items and old_data.get("items"):
        combined_items = old_data["items"]

    if not feedback["entries"] and old_data.get("feedback", {}).get("entries"):
        feedback = old_data["feedback"]

    output = {
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "items": combined_items,
        "feedback": feedback,
    }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(combined_items)} items and {len(feedback['entries'])} positive feedback entries.")


if __name__ == "__main__":
    main()