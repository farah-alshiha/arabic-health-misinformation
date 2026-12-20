from __future__ import annotations

import os
import time
from typing import List, Dict, Any
import requests
import json

BASE_URL = "https://api.twitterapi.io/twitter/tweet/advanced_search"
BLIPBIRD_URL = "https://api.blipbird.com/twitter/tweet/advanced_search"


AR_HEALTH_QUERY = (
    '('
    '(صحة OR "الصحة" OR "صحة الأطفال" OR "وزارة الصحة" OR سكري OR "ضغط الدم" OR سمنة '
    'OR لقاح OR تطعيم OR "طب بديل" OR "وصفات طبيعية" OR خلطات OR "خل التفاح" '
    'OR "الحبة السوداء" OR الكركم OR "المكملات الغذائية" OR "الطب النبوي") '
    '(يشفي OR يعالج OR "يقضي على" OR "بدون دواء" OR "بدون أدوية" OR "بدون دكتور" '
    'OR "بدون طبيب" OR "بدون آثار جانبية" OR "طبيعي 100%" OR "مضمون 100%" '
    'OR "معجزة" OR "خلطة سحرية" OR "سر لا يريدونك أن تعرفه" '
    'OR "الحقيقة التي لا تخبرك بها وزارة الصحة" OR "خداع شركات الأدوية" '
    'OR "لقاح" NEAR "خطر" OR "سرطان" NEAR "لقاح")'
    ') lang:ar has:images -is:retweet -is:reply -is:quote -has:videos'
)

def fetch_all_tweets(
    query: str,
    target_n: int = 1000,
    max_pages: int = 50,
    *,
    blipbird: bool = False,
) -> List[Dict[str, Any]]:
    proxies = None
    if blipbird:
        key = os.getenv("BLIPBIRD_API_KEY", "").strip()
        if not key:
            raise RuntimeError("Set BLIPBIRD_API_KEY for --blipbird")
    else:
        from .config import TWITTERAPI_KEY, BRIGHT_DATA_AUTH

        key = TWITTERAPI_KEY
        if os.getenv("USE_BRIGHT_DATA_FOR_TWITTERAPI", "false").lower() == "true":
            proxy = f"http://{BRIGHT_DATA_AUTH}@brd.superproxy.io:22225"
            proxies = {"http": proxy, "https": proxy}

    headers = {"x-api-key": key}
    all_tweets: List[Dict[str, Any]] = []
    seen_ids = set()
    cursor = None
    page_count = 0
    max_retries = 1 if blipbird else 3
    seen_cursors = set()

    while len(all_tweets) < target_n and page_count < max_pages:
        params = {"query": query, "queryType": "Top"}
        if cursor:
            params["cursor"] = cursor

        retry = 0
        while retry < max_retries:
            try:
                resp = requests.get(
                    BLIPBIRD_URL if blipbird else BASE_URL,
                    headers=headers,
                    params=params,
                    proxies=proxies,
                    allow_redirects=False,
                    timeout=30,
                )

                if resp.status_code == 410 and not blipbird:
                    raise RuntimeError("TwitterAPI.io has shut down (HTTP 410)")
                resp.raise_for_status()
                if resp.status_code != 200:
                    raise RuntimeError(f"Unexpected HTTP {resp.status_code}")

                data = resp.json()
                if data.get("status") == "error" or (blipbird and not isinstance(data.get("tweets"), list)):
                    raise RuntimeError("Search failed or returned an invalid collection")

                tweets = (
                    data.get("tweets")
                    or data.get("data")
                    or data.get("results")
                    or data.get("statuses")
                    or []
                )

                cursor = (
                    data.get("next_cursor")
                    or data.get("next_token")
                    or data.get("next")
                )

                new_count = 0
                for tw in tweets:
                    tid = tw.get("id") or tw.get("tweet_id") or tw.get("rest_id")
                    if tid and tid not in seen_ids:
                        seen_ids.add(tid)
                        all_tweets.append(tw)
                        new_count += 1

                page_count += 1
                print(
                    f"Page {page_count}: raw={len(tweets)}, new={new_count}, "
                    f"total={len(all_tweets)}"
                )

                if len(all_tweets) >= target_n:
                    return all_tweets[:target_n]
                if not tweets or not cursor or data.get("has_next_page", data.get("has_next")) is False:
                    return all_tweets
                if cursor in seen_cursors:
                    raise RuntimeError("Search cursor repeated")
                seen_cursors.add(cursor)
                break

            except requests.exceptions.RequestException:
                retry += 1
                if retry == max_retries:
                    raise
                time.sleep(2 ** retry)

    return all_tweets


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--blipbird", action="store_true", help="Use paid search with BLIPBIRD_API_KEY")
    parser.add_argument("--max-pages", type=int, choices=range(1, 21), metavar="1-20")
    args = parser.parse_args()
    tweets = fetch_all_tweets(
        AR_HEALTH_QUERY, max_pages=args.max_pages or (1 if args.blipbird else 20),
        target_n=100, blipbird=args.blipbird,
    )
    if not tweets:
        print("No tweets collected. Keeping any existing dataset.")
        return
    print(f"Total tweets collected: {len(tweets)}")

    out_path = "raw_health_tweets.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(tweets, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(tweets)} tweets to {out_path}")


if __name__ == "__main__":
    main()
