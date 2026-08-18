#!/usr/bin/env python3
# run_once.py - v3: plis sous, deteksyon pi entèlijan, ekplikasyon Kreyòl pi eksplisit
import os
import re
import sys
import time
import feedparser
import requests
from html import unescape
from datetime import datetime

# ==========================================================
# SOUS NOUVÈL (RSS) — orijinal yo rete, mwen AJOUTE lòt sou anba a
# ==========================================================
SOURCES = [
    # --- orijinal ---
    "https://news.google.com/rss/search?q=forex%20OR%20currency&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=inflation%20OR%20CPI%20OR%20PPI&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=central%20bank%20OR%20fed%20OR%20ecb%20OR%20boj&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=gdp%20OR%20unemployment%20OR%20NFP%20OR%20payrolls&hl=en-US&gl=US&ceid=US:en",
    "https://www.forexlive.com/feed/news",
    "https://cointelegraph.com/rss",
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "https://www.cnbc.com/id/100003114/device/rss/rss.html",

    # --- nouvo sous mwen ajoute (verifye ke yo aktif) ---
    # Plis kouvèti Google News sou sijè ki ka bay chòk sou mache a
    "https://news.google.com/rss/search?q=oil%20price%20OR%20opec%20OR%20crude&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=stock%20market%20OR%20wall%20street%20OR%20s%26p%20500&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=crypto%20regulation%20OR%20SEC%20crypto%20OR%20bitcoin%20ETF&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=war%20OR%20geopolitical%20OR%20sanctions%20OR%20conflict&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=trump%20OR%20tariff%20OR%20trade%20war&hl=en-US&gl=US&ceid=US:en",
    # Investing.com — nouvèl Forex, Commodities (lò/lajan/petwòl) ak Crypto
    "https://www.investing.com/rss/news_1.rss",
    "https://www.investing.com/rss/news_11.rss",
    "https://www.investing.com/rss/news_301.rss",
    # FXStreet — analiz ak nouvèl forex/crypto
    "https://www.fxstreet.com/rss/news",
    "https://www.fxstreet.com/rss/analysis",
    "https://www.fxstreet.com/rss/crypto",
    # DailyForex — nouvèl ak analiz fondamantal
    "https://www.dailyforex.com/rss/forexnews.xml",
    "https://www.dailyforex.com/rss/fundamentalanalysis.xml",
]

SEEN_FILE = "seen_ids.txt"
MAX_PER_FEED = 6
SLEEP_BETWEEN_MSGS = 0.4
TELEGRAM_MAX_CHARS = 3900  # Telegram limite mesaj a 4096 karaktè — nou kite yon ti mago

# Segondè pou mòd "bot aktif" san ou pa oblije chanje kòd la:
#   LOOP_SECONDS=0 (default)  -> script la kouri YON SÈL FWA (ideyal pou cron / GitHub Actions chak 1-5 min)
#   LOOP_SECONDS=120          -> script la ap tounen tcheke chak 120 segonn poukont li
LOOP_SECONDS = int(os.getenv("LOOP_SECONDS", "0"))

# Sèy enpòtans — ou ka ajiste san touche kòd la (varyab anviwònman)
IMPORTANCE_THRESHOLD = int(os.getenv("IMPORTANCE_THRESHOLD", "3"))

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
if not TELEGRAM_TOKEN or not CHAT_ID:
    print("ERROR: TELEGRAM_TOKEN and CHAT_ID must be set as environment variables.")
    sys.exit(1)

# ==========================================================
# MO KLE — Kalite evènman + sa yo mansyone souvan nan tit/rezime a
# ==========================================================
PRIORITY_EVENTS = {"rate", "cpi", "nfp", "gdp", "unemployment", "recession", "default"}

KEYWORDS = {
    "cpi": ["cpi", "inflation", "consumer price", "inflation rate", "price index"],
    "nfp": ["nfp", "nonfarm payroll", "payroll", "jobs report", "employment change"],
    "gdp": ["gdp", "gross domestic product", "economic growth"],
    "rate": ["rate decision", "interest rate", "hike", "cut", "rate hike", "rate cut"],
    "unemployment": ["unemployment", "jobless", "claimant", "claims"],
    # Fikse: "recession" ak "default" te nan PRIORITY_EVENTS men pa t gen antre KEYWORDS
    # ki koresponn — sa te vle di bonis enpòtans lan pa t janm aplike pou yo. Korije la a.
    "recession": ["recession", "economic contraction", "economic slowdown"],
    "default": ["debt default", "sovereign default", "default on debt", "credit downgrade"],
    "speech": [
        "speech", "chair", "chairman", "governor", "powell", "lagarde", "speaker",
        "boe", "bank of england", "pboc", "people's bank of china",
        "rba", "reserve bank of australia", "snb", "swiss national bank",
        "boj", "bank of japan",
    ],
    "geopolitical": ["war", "conflict", "sanction", "attack", "invasion", "trade deal", "trade talks", "tariff"],
    "pmi": ["pmi", "purchasing managers", "manufacturing index", "services index"],
    "retail_sales": ["retail sales", "consumer spending"],
    "trade_balance": ["trade balance", "trade deficit", "trade surplus"],
    "housing": ["housing starts", "building permits", "home sales", "existing home sales"],
    "oil": ["oil", "crude", "opec", "wti", "brent", "barrel"],
    "stocks": ["stock market", "wall street", "s&p 500", "nasdaq", "dow jones", "earnings"],
    "crypto_reg": ["sec approves", "etf approval", "crypto regulation", "ban crypto", "crypto law", "sec lawsuit"],
    # fallback kategori ki toujou enpòtan menm si li pa antre nan yon kategori presi anwo a
    "market_move": [
        "surge", "jump", "plunge", "drop", "slump", "rally", "beats", "misses",
        "higher than expected", "lower than expected",
    ],
}

# Non yo an Kreyòl pou chak kalite evènman (itilize nan mesaj la)
EVENT_NAMES_HT = {
    "cpi": "CPI / Enflasyon",
    "nfp": "NFP / Rapò travay Ozetazini",
    "gdp": "GDP / Kwasans ekonomik",
    "rate": "Desizyon sou to enterè",
    "unemployment": "Chomaj / Demand pou alokasyon chomaj",
    "recession": "Resesyon ekonomik",
    "default": "Defo dèt / Krizfinansyè peyi",
    "speech": "Deklarasyon Bank Santral",
    "geopolitical": "Evènman jeopolitik",
    "pmi": "PMI / Endis aktivite endistriyèl",
    "retail_sales": "Vant Detay (Retail Sales)",
    "trade_balance": "Balans komèsyal",
    "housing": "Sektè lojman",
    "oil": "Petwòl / Enèji",
    "stocks": "Mache aksyon (Wall Street)",
    "crypto_reg": "Règleman sou kripto",
    "market_move": "Mouvman mache (pri oswa volatilite)",
}

# Deviz / mache espesifik yo mansyone
CURRENCY_WORDS = {
    "usd": ["usd", "dollar", "us dollar", "u.s. dollar"],
    "eur": ["eur", "euro"],
    "gbp": ["gbp", "pound", "sterling"],
    "jpy": ["jpy", "yen"],
    "aud": ["aud", "australian dollar"],
    "cad": ["cad", "canadian dollar"],
    "chf": ["chf", "swiss franc"],
    "nzd": ["nzd", "new zealand dollar"],
    "cny": ["cny", "yuan", "renminbi"],
}
METALS = ["gold", "xau", "silver", "xag", "xauusd", "xagusd", "platinum", "xpt", "palladium", "xpd"]
CRYPTOS = [
    "bitcoin", "btc", "ethereum", "eth", "litecoin", "ltc", "bnb", "cardano", "ada",
    "ripple", "xrp", "solana", "sol", "dogecoin", "doge", "polkadot", "dot",
    "tether", "usdt", "stablecoin",
]

# Detèkte pousantaj ak direksyon
percent_re = re.compile(r"(-?\d+(\.\d+)?)\s?%")
direction_words = {
    "up": ["rise", "rises", "rising", "surge", "surges", "gains", "gain", "jump", "jumps", "higher"],
    "down": ["fall", "falls", "falling", "drop", "drops", "plunge", "plunges", "loss", "losses", "lower", "sell-off"],
}


def clean_text(raw):
    """Retire tag HTML ak antite HTML (&amp; &#39; elatriye) ki souvan parèt nan
    rezime Google News/RSS, pou tit/deskripsyon yo pi klè epi pou deteksyon mo kle
    a pa manke okenn match akoz balis HTML."""
    if not raw:
        return ""
    text = unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def load_seen():
    if not os.path.exists(SEEN_FILE):
        return set()
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())


def save_seen(seen):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        for s in sorted(seen):
            f.write(s + "\n")


def detect_event_and_details(title, summary):
    text = (title + " " + summary).lower()
    for ev, words in KEYWORDS.items():
        for w in words:
            if w in text:
                pct = percent_re.search(text)
                num = pct.group(1) + "%" if pct else None
                direction = None
                for d, words_d in direction_words.items():
                    for wd in words_d:
                        if wd in text:
                            direction = d
                            break
                    if direction:
                        break
                currencies = []
                for k, synonyms in CURRENCY_WORDS.items():
                    for s in synonyms:
                        if s in text:
                            currencies.append(k.upper())
                            break
                metals = [m.upper() for m in METALS if m in text]
                cryptos = [c.upper() for c in CRYPTOS if c in text]
                score = 1
                if ev in PRIORITY_EVENTS:
                    score += 3
                if pct:
                    score += 2
                if direction:
                    score += 1
                if currencies or metals or cryptos:
                    score += 1
                return {
                    "event": ev, "pct": num, "direction": direction,
                    "currencies": currencies, "metals": metals, "cryptos": cryptos,
                    "score": score,
                }
    # fallback — mo direksyon jeneral san kategori presi
    for d, wlist in direction_words.items():
        for w in wlist:
            if w in text:
                currencies = []
                for k, synonyms in CURRENCY_WORDS.items():
                    for s in synonyms:
                        if s in text:
                            currencies.append(k.upper())
                            break
                metals = [m.upper() for m in METALS if m in text]
                cryptos = [c.upper() for c in CRYPTOS if c in text]
                pct = percent_re.search(text)
                num = pct.group(1) + "%" if pct else None
                score = 1 + (2 if pct else 0) + (1 if currencies or metals or cryptos else 0)
                return {
                    "event": "market_move", "pct": num, "direction": d,
                    "currencies": currencies, "metals": metals, "cryptos": cryptos,
                    "score": score,
                }
    return None


# Poukisa chak kalite evènman enpòtan — tèks pi long ak pi eksplisit pase orijinal la
WHY_IT_MATTERS_HT = {
    "cpi": (
        "CPI mezire jan pri byen ak sèvis yo ap monte nan yon peyi (enflasyon). "
        "Lè CPI soti PI WO pase sa yo te prevwa, bank santral la gen plis chans kenbe "
        "oswa ogmante to enterè pou frennen enflasyon — sa jeneralman ranfòse deviz "
        "peyi a. Lè CPI soti PI BA pase previzyon, bank santral la ka bese to enterè "
        "pita, sa ki jeneralman febli deviz la."
    ),
    "nfp": (
        "Rapò travay Ozetazini (NFP) montre konbyen nouvo travay ki kreye chak mwa. "
        "Yon rezilta ki depase previzyon montre ekonomi a solid — sa souvan ranfòse "
        "dola ameriken (USD) ak endis bous ameriken yo. Yon rezilta fèb ka febli USD "
        "epi pouse envestisè ale nan aktif ki gen mwens risk."
    ),
    "gdp": (
        "GDP montre si yon ekonomi ap grandi oswa ap redwi. Kwasans ki pi wo pase "
        "previzyon souvan ranfòse deviz peyi a; kwasans ki fèb oswa negatif (rale "
        "sou yon posib resesyon) souvan febli li e ogmante enkyetid sou mache a."
    ),
    "rate": (
        "Desizyon to enterè se yonn nan bagay ki gen PI GWO enpak sou tout mache "
        "finansye. Yon ogmantasyon to (hike) jeneralman ranfòse yon deviz paske li "
        "rann li pi atiran pou envestisè k ap chèche rannman; yon rediksyon (cut) "
        "jeneralman febli li."
    ),
    "unemployment": (
        "Nivo chomaj montre sante mache travay la. Chomaj k ap monte se yon siyal "
        "negatif pou ekonomi a e ka febli deviz peyi a; chomaj k ap bese se yon "
        "siyal pozitif."
    ),
    "recession": (
        "Yon resesyon vle di ekonomi a ap redwi pandan plizyè mwa dsuit. Sa "
        "jeneralman febli deviz peyi a, fè bous la bese, e pouse envestisè al "
        "chèche sekirite nan lò oswa lajan kach."
    ),
    "default": (
        "Yon defo dèt (peyi oswa gwo enstitisyon ki pa kapab peye dèt li) kreye "
        "gwo pè sou mache finansye yo — li ka lakòz gwo chit nan bous ak nan deviz "
        "peyi konsène a, e ogmante demand pou aktif refij tankou lò."
    ),
    "speech": (
        "Lè yon chèf bank santral (tankou Powell nan FED, Lagarde nan ECB, elatriye) "
        "pale, mo li chwazi yo ka bay endikasyon sou pwochen desizyon to enterè. "
        "Mache a ka reyaji byen vit menm san yo pa chanje anyen ofisyèlman."
    ),
    "geopolitical": (
        "Konfli, sanksyon, oswa tansyon jeopolitik ogmante ensètitid. Nan moman "
        "sa yo, envestisè souvan vann aktif riskan pou al mete lajan yo nan lò, "
        "dola ameriken, oswa yen japonè — sa yo konsidere kòm 'safe-haven'."
    ),
    "pmi": (
        "PMI montre si sektè endistriyèl oswa sèvis yo ap grandi (anwo 50) oswa "
        "ap redwi (anba 50). Se yon endikatè bonè sou direksyon ekonomi a, e "
        "mache a souvan reyaji vit lè li soti byen diferan de previzyon."
    ),
    "retail_sales": (
        "Vant Detay montre konbyen konsomatè ap depanse. Yon depans ki pi fò pase "
        "previ montre ekonomi a djanm e ka ranfòse deviz la; yon depans ki fèb "
        "montre konsomatè yo ap frennen, sa ki ka febli li."
    ),
    "trade_balance": (
        "Balans komèsyal montre si yon peyi ap ekspòte plis pase li ap enpòte "
        "(sipli) oswa opoze a (defisi). Yon gwo chanjman ka gen enpak sou valè "
        "deviz peyi a sou tan mwayen."
    ),
    "housing": (
        "Sektè lojman se yon bon endikatè sante ekonomik jeneral, paske li lye ak "
        "to enterè, anplwa, ak konfyans konsomatè. Chif ki sipriz yo ka bay yon "
        "ti mouvman sou deviz ak endis bous yo."
    ),
    "oil": (
        "Pri petwòl gen gwo enpak sou enflasyon ak sou deviz peyi ki ekspòte "
        "petwòl (tankou CAD, RUB, peyi Mwayen Oryan yo). Yon chòk sou pri "
        "petwòl ka pwopaje rapid sou tout lòt mache."
    ),
    "stocks": (
        "Gwo mouvman nan mache aksyon (Wall Street) montre jan apeti pou risk la "
        "chanje — lè bous yo ap monte, envestisè pi alèz pran risk (bon pou "
        "deviz risk tankou AUD/NZD); lè yo ap tonbe, yo kouri chèche sekirite."
    ),
    "crypto_reg": (
        "Desizyon regilasyon (apwobasyon yon ETF, entèdiksyon, oswa pwosè legal) "
        "ka fè pri kripto yo fè gwo mouvman rapid, ki gen kapasite pwopaje sou "
        "tout mache kripto a menm si se yon sèl monnen ki konsène dirèkteman."
    ),
    "market_move": (
        "Menm san yon evènman ekonomik ofisyèl, yon mouvman pri ki gwo (surge, "
        "plunge, rally...) ka montre yon chanjman nan santiman mache a ki merite "
        "atansyon, sitou si li mansyone yon deviz, metal, oswa kripto presi."
    ),
}


def explain_template(details, title):
    ev = details.get("event")
    pct = details.get("pct")
    dirn = details.get("direction")
    currs = details.get("currencies", [])
    metals = details.get("metals", [])
    cryptos = details.get("cryptos", [])

    parts = []
    parts.append(f"🚨 <b>ALÈT MACHE</b>\n📰 {title}")

    name = EVENT_NAMES_HT.get(ev, ev)
    parts.append(f"🏷️ <b>Kalite evènman:</b> {name}")

    assets = currs + metals + cryptos
    if assets:
        parts.append(f"🎯 <b>Mache ki ka afekte:</b> {', '.join(assets)}")
    else:
        parts.append("🎯 <b>Mache ki ka afekte:</b> Pa gen deviz/aktif espesifik ki idantifye — gade kontèks jeneral la")

    # Sa k pase a (chif + direksyon), an Kreyòl klè
    if pct and dirn == "up":
        sa_pase = f"Chif ki soti a monte {pct} — sa pi wo (oswa pi fò) pase sa mache a t ap tann."
    elif pct and dirn == "down":
        sa_pase = f"Chif ki soti a bese {pct} — sa pi ba (oswa pi fèb) pase sa mache a t ap tann."
    elif pct:
        sa_pase = f"Chif ki rapòte a se {pct}."
    elif dirn == "up":
        sa_pase = "Pri/valè a ap monte dapre nouvèl la — verifye si mouvman an konfime sou plizyè bouji anvan ou reyaji."
    elif dirn == "down":
        sa_pase = "Pri/valè a ap desann dapre nouvèl la — verifye si se yon senp koreksyon oswa yon chanjman direksyon reyèl."
    else:
        sa_pase = "Nouvèl la ka gen enpak sou mache a menm si pa gen chif presi ladan l — li tit la ak lyen an pou plis detay."
    parts.append(f"📊 <b>Sa k pase:</b> {sa_pase}")

    why = WHY_IT_MATTERS_HT.get(ev, "Nouvèl sa a ka kreye mouvman kout tèm sou mache a; verifye e pran prekosyon.")
    parts.append(f"💡 <b>Poukisa sa enpòtan:</b> {why}")

    parts.append(
        "⏱️ <b>Sa ou ka fè:</b> Tann 1–5 min pou premye volatilite a pase, epi gade "
        "grafik M5/M15 pou konfime direksyon reyèl la (pa antre imedyatman san konfimasyon). "
        "Pou pozisyon pi gwo, ou ka tann 15–30 min pou plis klète."
    )
    parts.append(
        "⚠️ <b>Avètisman:</b> Sa se enfòmasyon otomatik sèlman, li PA yon konsèy finansye "
        "oswa yon rekòmandasyon pou achte/vann. Toujou fè pwòp analiz ou epi jere risk ou byen."
    )
    return "\n\n".join(parts)


def truncate_for_telegram(text, limit=TELEGRAM_MAX_CHARS):
    if len(text) <= limit:
        return text
    return text[: limit - 30].rstrip() + "\n\n<i>(mesaj koupe — gade lyen an pou tout detay)</i>"


def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "false"}
    try:
        r = requests.post(url, json=payload, timeout=15)
        if r.status_code != 200:
            print("Telegram error:", r.status_code, r.text)
            return False
        return True
    except Exception as e:
        print("Send error:", e)
        return False


def process_feed(url, seen, new_seen, sent):
    try:
        feed = feedparser.parse(url)
    except Exception as e:
        print("Feed parse error:", url, e)
        return sent
    entries = getattr(feed, "entries", []) or []
    for entry in entries[:MAX_PER_FEED]:
        aid = entry.get("id") or entry.get("guid") or entry.get("link") or entry.get("title")
        if not aid or aid in seen or aid in new_seen:
            continue
        title = clean_text(entry.get("title", ""))
        summary = clean_text(entry.get("summary", entry.get("description", "")))
        link = entry.get("link", "")
        det = detect_event_and_details(title, summary)
        if not det:
            continue
        if det.get("score", 0) < IMPORTANCE_THRESHOLD:
            continue
        msg = explain_template(det, title)
        msg = msg + f"\n\n🔗 <i>Sous detay:</i> {link}"
        msg = truncate_for_telegram(msg)
        ok = send_telegram(msg)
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
            sent = process_feed(src, seen, new_seen, sent)
        except Exception as e:
            print("Error processing source:", src, e)
    if new_seen:
        seen.update(new_seen)
        save_seen(seen)
    print(f"[{datetime.now().isoformat(timespec='seconds')}] Fini. Voye {sent} nouvo mesaj. Total seen: {len(seen)}")


if __name__ == "__main__":
    if LOOP_SECONDS > 0:
        print(f"Mòd kontinyèl aktive — bot ap tcheke chak {LOOP_SECONDS} segonn (Ctrl+C pou kanpe).")
        while True:
            try:
                main()
            except Exception as e:
                print("Erè jeneral:", e)
            time.sleep(LOOP_SECONDS)
    else:
        main()
