#!/usr/bin/env python3
# run_once.py
# Bot nouvèl pou Telegram: chèche RSS, detekte evènman macro, voye mesaj an Kreyòl.
# Pa mete token/chat id dirèk. Sèvi ak TELEGRAM_TOKEN & CHAT_ID kòm env vars (GitHub Secrets).

import os
import sys
import time
import feedparser
import requests
from datetime import datetime, timezone
from html import unescape

# Sous nouvèl (Google News queries + kèk feeds espesyal)
SOURCES = [
    # General searches via Google News (kouvri anpil sous)
    "https://news.google.com/rss/search?q=forex%20OR%20currency&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=inflation%20OR%20CPI%20OR%20PPI&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=central%20bank%20OR%20fed%20OR%20ecb%20OR%20boj&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=gdp%20OR%20unemployment%20OR%20NFP%20OR%20payrolls&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=gold%20OR%20XAU%20OR%20metals&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=bitcoin%20OR%20crypto%20OR%20btc%20OR%20eth&hl=en-US&gl=US&ceid=US:en",
    # Dedicated feeds
    "https://www.forexlive.com/feed/news",
    "https://cointelegraph.com/rss",
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "https://www.cnbc.com/id/100003114/device/rss/rss.html"
]

# Lis mache/popilè (sèlman pou referans/mesaj)
MAJORS = ["EURUSD","GBPUSD","USDJPY","USDCAD","AUDUSD","NZDUSD","USDCHF"]
METALS = ["XAUUSD","XAGUSD"]
CRYPTOS = ["BTCUSD","ETHUSD","LTCUSD","BNBUSD","ADAUSD","XRPUSD"]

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

# Mapping kle mo -> event type & Kreyòl explain + impacted markets + timing advice
EVENT_MAP = {
    "cpi": {
        "name":"CPI (Enflasyon)",
        "affects":["USD","Gold","Crypto"],
        "explain":"CPI mezire chanjman pri konsomatè. Yon CPI pi wo pase prevwa ka mennen bank santral (eg Fed) sere politik la => USD ka monte, mache risk ka febli.",
        "timing":"Tann 1-5 min pou volatilite inisyal; konfimasyon 15-30 min si w vle pozisyon pi gwo."
    },
    "inflation": {"alias":"cpi"},
    "nfp": {
        "name":"NFP (Nonfarm Payrolls)",
        "affects":["USD","Indices"],
        "explain":"NFP montre fòs mache travay Etazini. Rezilta pi fò kenbe USD epi gen gwo volatilite sou endis ak forex.",
        "timing":"Volatilite trè wo; evite antre imedyatman si w pa eksperyans."
    },
    "unemployment": {
        "name":"Chomaj / Unemployment",
        "affects":["USD","Labor-sensitive markets"],
        "explain":"Chomaj chanje konfyans sou ekonomi; yon chanjman enpòtan ka chanje atant sou rate.",
        "timing":"Tann rezilta oswa konpare ak previzyon; evaluate reyaksyon 10-30 min."
    },
    "gdp": {
        "name":"GDP (Kwasi ekonomi)",
        "affects":["Currency","Indices"],
        "explain":"GDP mezire kwasans ekonomik. Yon rekòlte pi wo/sou prevwa a kapab ranfòse lajan nasyonal la.",
        "timing":"Konfimasyon 30-60 min pafwa."
    },
    "rate": {
        "name":"Policy rate / Desizyon to enterè",
        "affects":["Currency","Bonds","Indices"],
        "explain":"Desizyon to enterè se trè enpòtan; si bank santral ogmante to a, lajan lokal la ka monte imedyatman.",
        "timing":"Volatilite ka dire anpil tan; prudans rekòmande."
    },
    "speech": {
        "name":"Central bank speech",
        "affects":["Currency","Bonds"],
        "explain":"Diskou ofisyèl ka bay endikasyon sou politik monetè. Li ka chanje atant sou to.",
        "timing":"Tann reyaksyon apre diskou; verifye quotes ak minutes."
    },
    "geopolitical": {
        "name":"Geopolitik / Lagè / Sanksyon",
        "affects":["Gold","Oil","Safe-haven currencies","Crypto"],
        "explain":"Evenman geo tankou konfli oswa sanksyon ogmante risk — gold souvan monte; risk-asset tankou crypto ka desann.",
        "timing":"Reyaksyon ka dire jiska plizyè èdtan/jou."
    },
    # ajoute lòt kle jan bezwen...
}

# Keywords list derived from EVENT_MAP
KEYWORDS = {
    "cpi":["cpi","inflation","consumer price","prix à la consommation","prix"],
    "nfp":["nfp","nonfarm payroll","payroll","jobs report"],
    "unemployment":["unemployment","jobless","chômage"],
    "gdp":["gdp","gross domestic product","growth"],
    "rate":["rate decision","interest rate","hike","cut","bank rate","taux"],
    "speech":["speech","chairman","governor","powell","lagarde"],
    "geopolitical":["war","conflict","sanction","attack","invasion"]
}

def detect_event(title, summary):
    text = (title + " " + summary).lower()
    for ev, variants in KEYWORDS.items():
        for v in variants:
            if v in text:
                return ev
    return None

def format_time(published):
    try:
        dt = None
        if isinstance(published, str):
            dt = feedparser._parse_date(published)
        if dt:
            # convert to ISO-ish string
            return published
        return str(published)
    except Exception:
        return str(published)

def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "false"}
    try:
        r = requests.post(url, data=payload, timeout=15)
        if r.status_code != 200:
            print("Telegram error:", r.status_code, r.text)
            return False
        return True
    except Exception as e:
        print("Send error:", e)
        return False

def build_message(category, title, summary, link, published, event_key):
    pub = published or ""
    ev_info = EVENT_MAP.get(event_key) or {}
    ev_name = ev_info.get("name", category)
    affects = ev_info.get("affects", [])
    explain = ev_info.get("explain", "")
    timing = ev_info.get("timing", "Tann kèk minit epi verifye mouvman.")
    # Compose Kreyòl message
    msg = []
    msg.append(f"🚨 <b>ALÈT: {unescape(title)}</b>")
    if ev_name:
        msg.append(f"📌 Kalite evènman: {ev_name}")
    if pub:
        msg.append(f"⏰ Lè: {pub}")
    summary_clean = unescape(summary or "")
    if summary_clean:
        # keep short summary
        if len(summary_clean) > 800:
            summary_clean = summary_clean[:800] + "..."
        msg.append(f"📰 Rezime: {summary_clean}")
    if explain:
        msg.append(f"🔎 Poukisa sa enpòtan: {explain}")
    if affects:
        msg.append(f"📈 Mache ki ka afekte: {', '.join(affects)}")
    msg.append(f"⏱ Rekòmandasyon tan: {timing}")
    msg.append("⚠️ Avètisman: Enfòmasyon sa yo pa konsèy finansye. Fè tès sou demo epi jere risk.")
    return "\n\n".join(msg)

def process_feed(url, seen, new_seen, sent_count):
    try:
        feed = feedparser.parse(url)
    except Exception as e:
        print("Feed parse error:", url, e)
        return sent_count
    entries = getattr(feed, "entries", []) or []
    for entry in entries[:MAX_PER_FEED]:
        aid = entry.get("id") or entry.get("guid") or entry.get("link") or entry.get("title")
        if not aid:
            continue
        if aid in seen or aid in new_seen:
            continue
        title = entry.get("title","").strip()
        summary = entry.get("summary", entry.get("description","")).strip()
        link = entry.get("link","")
        published = entry.get("published", entry.get("updated", ""))
        # detect event
        ev = detect_event(title, summary)
        if not ev:
            # still send general market-impact news if keyword currency/gold/bitcoin found
            lc = (title + " " + summary).lower()
            if ("gold" in lc) or ("bitcoin" in lc) or ("currency" in lc) or ("forex" in lc):
                ev = "geopolitical"  # fallback
            else:
                # skip news not relevant
                continue
        # build message in Kreyol
        message = build_message(ev, title, summary, link, published, ev)
        ok = send_telegram_message(message)
        if ok:
            new_seen.add(aid)
            sent_count += 1
            time.sleep(SLEEP_BETWEEN_MSGS)
    return sent_count

def main():
    seen = load_seen()
    new_seen = set()
    sent = 0
    for src in SOURCES:
        try:
            sent = process_feed(src, seen, new_seen, sent)
        except Exception as e:
            print("Error processing source:", src, e)
    if new_seen:
        seen.update(new_seen)
        save_seen(seen)
    print(f"Done. Sent {sent} new messages. Total seen: {len(seen)}")

if __name__ == "__main__":
    main()
