#!/usr/bin/env python3
import os, sys, time, feedparser, requests
from datetime import datetime

SOUS_NOUVEL = {
    "Forex & Ekonomi": "https://www.forexlive.com/feed/news",
    "Kripto (Bitcoin/Altcoins)": "https://cointelegraph.com/rss",
    "Finans Mondyal": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664",
}

MOT_KLE = {
    "XAUUSD": ["gold","xau","or","safe haven","war","russia","israel","middle east"],
    "USD": ["usd","fed","powell","inflation","cpi","nfp","biden","trump"],
    "EURUSD": ["eur","ecb","europe","lagarde","germany"],
    "BTCUSD": ["bitcoin","btc","crypto","sec","etf","binance"],
}

SEEN_FILE = "seen_ids.txt"
MAX_PER_FEED = 5
SLEEP_BETWEEN_MSGS = 0.5

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

if not TELEGRAM_TOKEN or not CHAT_ID:
    print("ERROR: TELEGRAM_TOKEN and CHAT_ID must be set as environment variables.")
    sys.exit(1)

def load_seen():
    if not os.path.exists(SEEN_FILE):
        return set()
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def save_seen(seen_set):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        for sid in sorted(seen_set):
            f.write(sid + "\n")

def analyze_enpak(title, summary):
    teks = (title + " " + summary).lower()
    mache_afekte = []
    for mache, mo_kle_yo in MOT_KLE.items():
        for mo in mo_kle_yo:
            if mo in teks:
                mache_afekte.append(mache)
                break
    if not mache_afekte:
        return "Mache Jeneral"
    return ", ".join(mache_afekte)

def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "false"}
    try:
        r = requests.post(url, data=payload, timeout=15)
        return r.status_code == 200
    except Exception:
        return False

def format_message(category, title, link, enpak):
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    msg = (
        f"ðŸš¨ ALERT: {category} ðŸš¨\n\n"
        f"ðŸ“° {title}\n\n"
        f"Market: {enpak}\n"
        f"Time: {now}\n"
        f"Link: {link}"
    )
    return msg

def main():
    seen = load_seen()
    new_seen = set()
    sent_count = 0
    for kategori, url in SOUS_NOUVEL.items():
        try:
            feed = feedparser.parse(url)
        except Exception:
            continue
        entries = getattr(feed, "entries", []) or []
        for entry in entries[:MAX_PER_FEED]:
            aid = entry.get("id") or entry.get("guid") or entry.get("link") or (entry.get("title") or "")[:200]
            if not aid: continue
            if aid in seen or aid in new_seen: continue
            title = entry.get("title","")
            summary = entry.get("summary", entry.get("description",""))
            enpak = analyze_enpak(title, summary)
            link = entry.get("link","")
            message = format_message(kategori, title, link, enpak)
            ok = send_telegram_message(message)
            if ok:
                new_seen.add(aid)
                sent_count += 1
                time.sleep(SLEEP_BETWEEN_MSGS)
    if new_seen:
        seen.update(new_seen)
        save_seen(seen)
    print(f"Done. Sent {sent_count} new messages. Total seen: {len(seen)}")

if __name__ == "__main__":
    main()
