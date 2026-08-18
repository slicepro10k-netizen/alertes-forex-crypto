#!/usr/bin/env python3
# run_once.py (Kreyòl messages + explanations)
import os, sys, time, feedparser, requests
from datetime import datetime
from html import unescape

SOURCES = [
    "https://news.google.com/rss/search?q=forex%20OR%20currency&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=inflation%20OR%20CPI%20OR%20PPI&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=central%20bank%20OR%20fed%20OR%20ecb%20OR%20boj&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=gdp%20OR%20unemployment%20OR%20NFP%20OR%20payrolls&hl=en-US&gl=US&ceid=US:en",
    "https://www.forexlive.com/feed/news",
    "https://cointelegraph.com/rss",
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "https://www.cnbc.com/id/100003114/device/rss/rss.html"
]

SEEN_FILE = "seen_ids.txt"
MAX_PER_FEED = 6
SLEEP_BETWEEN_MSGS = 0.4

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
if not TELEGRAM_TOKEN or not CHAT_ID:
    print("ERROR: TELEGRAM_TOKEN and CHAT_ID must be set as environment variables.")
    sys.exit(1)

def load_seen():
    if not os.path.exists(SEEN_FILE):
        return set()
    with open(SEEN_FILE,"r",encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def save_seen(seen):
    with open(SEEN_FILE,"w",encoding="utf-8") as f:
        for s in sorted(seen):
            f.write(s+"\n")

# Event mapping (kle) pou eksplikasyon an Kreyòl
EVENT_MAP = {
    "cpi": {
        "name":"CPI / Enflasyon",
        "affects":"USD, lò (XAU), crypto",
        "explain":"CPI mezire chanjman pri konsomatè. Si CPI pi wo pase prevwa, bank santral ka pi sere (ogmante to), sa bay fòs USD epi fè mache risk tankou crypto oubyen aksyon soufri.",
        "timing":"Tann 1–5 min pou volatilite inisyal; pou pi gwo pozisyon tann 15–30 min pou konfime direksyon."
    },
    "nfp": {
        "name":"NFP / Rapò travay US",
        "affects":"USD, endis (S&P, Dow)",
        "explain":"NFP montre fòs mache travay. Yon NFP fò souvan ranfòse USD e ka mennen gwo mouvman sou endis finansye.",
        "timing":"Volatilite trè wo; si w pa eksperimante evite antre imedyatman."
    },
    "gdp": {
        "name":"GDP / Kwasi ekonomik",
        "affects":"Lajan nasyonal, endis",
        "explain":"GDP endike kwasans ekonomik. Rezilta pi wo kapab ranfòse lajan nasyonal la sou tan.",
        "timing":"Konfimasyon sou plizyè entèval (30–60 min)."
    },
    "rate": {
        "name":"Desizyon to enterè",
        "affects":"Lajan nasyonal, obligasyon, endis",
        "explain":"Desizyon to se pi gwo evènman pou lajan; yon ogmantasyon to bay lajan yon plis fòs imedya.",
        "timing":"Reyaksyon kapab dire plizyè èdtan; fè anpil prudans."
    },
    "speech": {
        "name":"Diskou bank santral",
        "affects":"Lajan nasyonal",
        "explain":"Diskou ka bay endikasyon sou politik monetè. Mensaj ton direksyon chanje atant sou to.",
        "timing":"Tann reyaksyon apre diskou."
    },
    "geopolitical": {
        "name":"Evènman Geopolitik",
        "affects":"Lò, safe-haven, crypto, oil",
        "explain":"Konflik oswa sanksyon ogmante risk e souvan fè lò monte pandan mache risk bese.",
        "timing":"Reyaksyon ka dire lontan."
    }
}

KEYWORDS = {
    "cpi":["cpi","inflation","consumer price","prix à la consommation"],
    "nfp":["nfp","nonfarm payroll","payroll","jobs report","employment"],
    "gdp":["gdp","gross domestic product","growth"],
    "rate":["rate decision","interest rate","hike","cut","bank rate","taux"],
    "speech":["speech","chairman","governor","powell","lagarde"],
    "geopolitical":["war","conflict","sanction","attack","invasion","trade deal","trade talks"]
}

def detect_event(title, summary):
    text = (title + " " + summary).lower()
    for ev, words in KEYWORDS.items():
        for w in words:
            if w in text:
                return ev
    return None

def build_kreyol_message(ev_key, title, summary, link, published):
    title = unescape(title or "")
    summary = unescape(summary or "")
    ev = EVENT_MAP.get(ev_key, {})
    evname = ev.get("name","Jeneral")
    affects = ev.get("affects","Plizyè mache")
    explain = ev.get("explain","Nouvèl sa ka gen enpak sou mache finansye; verifye plis sous.")
    timing = ev.get("timing","Tann kèk minit epi verifye mouvman.")
    parts = []
    parts.append(f"ALÈT: {title}")
    parts.append(f"Kalite: {evname}")
    if published:
        parts.append(f"Lè piblikasyon: {published}")
    if summary:
        # kout rezime an Kreyol: nou itilize explanation pou eksplike; summary kite an angle (oswa kout)
        if len(summary) > 600:
            summary = summary[:600] + "..."
        parts.append(f"Rezime (sous): {summary}")
    parts.append(f"Poukisa enpòtan (Kreyòl): {explain}")
    parts.append(f"Mache ki ka afekte: {affects}")
    parts.append(f"Rekòmandasyon tan: {timing}")
    parts.append(f"Lyen sous: {link}")
    parts.append("⚠️ Avètisman: Sa se enfòmasyon sèlman, se pa konsèy finansye. Fè tès sou demo.")
    return "\n\n".join(parts)

def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode":"HTML", "disable_web_page_preview":"false"}
    try:
        r = requests.post(url, json=payload, timeout=15)  # send JSON to ensure UTF-8
        if r.status_code != 200:
            print("Telegram error:", r.status_code, r.text)
            return False
        return True
    except Exception as e:
        print("Send error:", e)
        return False

def process_source(url, seen, new_seen, sent):
    try:
        feed = feedparser.parse(url)
    except Exception as e:
        print("Feed parse error:", url, e)
        return sent
    entries = getattr(feed,"entries",[]) or []
    for entry in entries[:MAX_PER_FEED]:
        aid = entry.get("id") or entry.get("guid") or entry.get("link") or entry.get("title")
        if not aid or aid in seen or aid in new_seen:
            continue
        title = entry.get("title","").strip()
        summary = entry.get("summary", entry.get("description","")).strip()
        link = entry.get("link","")
        published = entry.get("published", entry.get("updated", ""))
        ev = detect_event(title, summary)
        if not ev:
            lc = (title + " " + summary).lower()
            if ("gold" in lc) or ("bitcoin" in lc) or ("crypto" in lc) or ("forex" in lc) or ("trade" in lc):
                ev = "geopolitical"
            else:
                continue
        message = build_kreyol_message(ev, title, summary, link, published)
        ok = send_telegram_message(message)
        if ok:
            new_seen.add(aid)
            sent += 1
            time.sleep(SLEEP_BETWEEN_MSGS)
    return sent

def main():
    seen = load_seen()
    new_seen = set()
    sent = 0
    for src in SOURCES:
        try:
            sent = process_source(src, seen, new_seen, sent)
        except Exception as e:
            print("Error processing", src, e)
    if new_seen:
        seen.update(new_seen)
        save_seen(seen)
    print(f"Fini. Voye {sent} nouvo mesaj. Total seen: {len(seen)}")

if __name__ == "__main__":
    main()
