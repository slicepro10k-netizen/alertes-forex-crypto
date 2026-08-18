#!/usr/bin/env python3
# run_once.py - v4: MACRO/FONDAMANTAL — deteksyon pi laj, AI (Claude) ki li e konprann
# chak atik pou yon eksplikasyon INIQUE (pa gen 2 mesaj ki idantik ankò), ak
# dedup ant sous pou menm evènman an pa voye plizyè fwa.
import os
import re
import sys
import time
import json
import difflib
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

    # --- ajoute nan vèsyon anvan an (rete) ---
    "https://news.google.com/rss/search?q=oil%20price%20OR%20opec%20OR%20crude&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=stock%20market%20OR%20wall%20street%20OR%20s%26p%20500&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=crypto%20regulation%20OR%20SEC%20crypto%20OR%20bitcoin%20ETF&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=war%20OR%20geopolitical%20OR%20sanctions%20OR%20conflict&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=trump%20OR%20tariff%20OR%20trade%20war&hl=en-US&gl=US&ceid=US:en",
    "https://www.investing.com/rss/news_1.rss",
    "https://www.investing.com/rss/news_11.rss",
    "https://www.investing.com/rss/news_301.rss",
    "https://www.fxstreet.com/rss/news",
    "https://www.fxstreet.com/rss/analysis",
    "https://www.fxstreet.com/rss/crypto",
    "https://www.dailyforex.com/rss/forexnews.xml",
    "https://www.dailyforex.com/rss/fundamentalanalysis.xml",

    # --- NOUVO nan vèsyon sa a: sous OFISYÈL "bank/prezidan" ---
    # Sa yo se pi bon fason pou jwenn deklarasyon bank santral/prezidan bank yo VIT
    # e SIS (san Twitter/X), paske se dirèkteman sou sit ofisyèl yo mesaj yo soti
    # anvan menm yo poste sou X — pi rapid e pi serye pase eseye li X dirèkteman.
    "https://www.federalreserve.gov/feeds/press_all.xml",       # Tout kominike FED
    "https://www.federalreserve.gov/feeds/press_monetary.xml",  # Desizyon FOMC / to enterè
    "https://www.federalreserve.gov/feeds/speeches_and_testimony.xml",  # Diskou Powell ak lòt Gouvènè
    "https://www.ecb.europa.eu/rss/press.xml",                  # Kominike + diskou Lagarde (ECB)
    # Plis kouvèti politik/makro jeneral ki gen enpak sou mache a
    "https://news.google.com/rss/search?q=white%20house%20OR%20president%20economy%20OR%20government%20shutdown&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=china%20economy%20OR%20china%20stimulus%20OR%20yuan&hl=en-US&gl=US&ceid=US:en",
]

SEEN_FILE = "seen_ids.txt"
RECENT_TITLES_FILE = "recent_titles.json"  # pou dedup ant plizyè sous ki rapòte MENM evènman an
MAX_PER_FEED = 6
SLEEP_BETWEEN_MSGS = 0.5
TELEGRAM_MAX_CHARS = 3900  # Telegram limite mesaj a 4096 karaktè — nou kite yon ti mago

LOOP_SECONDS = int(os.getenv("LOOP_SECONDS", "0"))
IMPORTANCE_THRESHOLD = int(os.getenv("IMPORTANCE_THRESHOLD", "3"))

# Dedup ant sous: si 2 atik gen tit ki sanble anpil (>= sèy la) nan dènye X èdtan,
# nou konsidere yo se MENM evènman an epi nou voye l YON SÈL FWA.
DEDUP_WINDOW_HOURS = float(os.getenv("DEDUP_WINDOW_HOURS", "6"))
DEDUP_SIMILARITY = float(os.getenv("DEDUP_SIMILARITY", "0.72"))

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
if not TELEGRAM_TOKEN or not CHAT_ID:
    print("ERROR: TELEGRAM_TOKEN and CHAT_ID must be set as environment variables.")
    sys.exit(1)

# --- AI (Claude) — OPSYONÈL. San kle a, bot la ap kontinye mache ak modèl lokal
# la (pi vye vèsyon an), men ANRICHI (li itilize chif/deviz yo reyèlman detekte).
# Ak yon kle, bot la reyèlman "li" tit + rezime chak atik e ekri yon analiz
# ORIJINAL — se sa ki korije pwoblèm "menm mesaj la" yon fwa pou tout.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")

SYSTEM_PROMPT_HT = (
    "Ou se yon analis makwo-ekonomik ki espesyalize nan Forex, Metal (lò/lajan), ak "
    "Kriptomonnè, e ki ekri pou moun ki li Kreyòl ayisyen. Pou chak nouvèl mwen ba ou, "
    "ekri yon EKSPLIKASYON KOU (4-6 fraz maksimòm), an Kreyòl ayisyen klè, ki dwe "
    "SPESIFIK a fè yo mansyone nan nouvèl SA A — pa itilize fraz jenerik ki ka aplike a "
    "nenpòt lòt nouvèl menm kategori a. Baze analiz ou dirèkteman sou chif, non moun, "
    "non peyi/enstitisyon, ak kontèks presi ki nan tit/rezime a. Estriktire repons ou "
    "konsa: (1) yon fraz ki rezime FÈ prensipal la an Kreyòl senp, (2) ki deviz/metal/"
    "kripto ki gen plis chans afekte e nan ki direksyon (monte/desann/ensèten), "
    "(3) yon rezon kout POUKISA sa ka pase. Pa bay konsèy achte/vann, pa envante chif "
    "ki pa nan tèks orijinal la. Reponn SÈLMAN ak tèks eksplikasyon an, san tit, san "
    "entwodiksyon, san bracket."
)

# ==========================================================
# MO KLE — Kalite evènman + sa yo mansyone souvan nan tit/rezime a
# ==========================================================
PRIORITY_EVENTS = {"rate", "cpi", "nfp", "gdp", "unemployment", "recession", "default"}

KEYWORDS = {
    "cpi": ["cpi", "inflation", "consumer price", "inflation rate", "price index"],
    "nfp": ["nfp", "nonfarm payroll", "payroll", "jobs report", "employment change"],
    "gdp": ["gdp", "gross domestic product", "economic growth"],
    "rate": ["rate decision", "interest rate", "hike", "cut", "rate hike", "rate cut", "fomc"],
    "unemployment": ["unemployment", "jobless", "claimant", "claims"],
    "recession": ["recession", "economic contraction", "economic slowdown"],
    "default": ["debt default", "sovereign default", "default on debt", "credit downgrade"],
    "speech": [
        "speech", "chair", "chairman", "governor", "powell", "lagarde", "speaker",
        "boe", "bank of england", "pboc", "people's bank of china",
        "rba", "reserve bank of australia", "snb", "swiss national bank",
        "boj", "bank of japan", "testimony", "remarks",
    ],
    "geopolitical": ["war", "conflict", "sanction", "attack", "invasion", "trade deal", "trade talks", "tariff"],
    "politics": ["white house", "president", "government shutdown", "election", "congress", "senate"],
    "pmi": ["pmi", "purchasing managers", "manufacturing index", "services index"],
    "retail_sales": ["retail sales", "consumer spending"],
    "trade_balance": ["trade balance", "trade deficit", "trade surplus"],
    "housing": ["housing starts", "building permits", "home sales", "existing home sales"],
    "oil": ["oil", "crude", "opec", "wti", "brent", "barrel"],
    "stocks": ["stock market", "wall street", "s&p 500", "nasdaq", "dow jones", "earnings"],
    "crypto_reg": ["sec approves", "etf approval", "crypto regulation", "ban crypto", "crypto law", "sec lawsuit"],
    "market_move": [
        "surge", "jump", "plunge", "drop", "slump", "rally", "beats", "misses",
        "higher than expected", "lower than expected",
    ],
}

EVENT_NAMES_HT = {
    "cpi": "CPI / Enflasyon",
    "nfp": "NFP / Rapò travay Ozetazini",
    "gdp": "GDP / Kwasans ekonomik",
    "rate": "Desizyon sou to enterè",
    "unemployment": "Chomaj",
    "recession": "Resesyon ekonomik",
    "default": "Defo dèt / Kriz finansyè peyi",
    "speech": "Deklarasyon Bank Santral",
    "geopolitical": "Evènman jeopolitik",
    "politics": "Politik / Gouvènman",
    "pmi": "PMI / Endis aktivite endistriyèl",
    "retail_sales": "Vant Detay (Retail Sales)",
    "trade_balance": "Balans komèsyal",
    "housing": "Sektè lojman",
    "oil": "Petwòl / Enèji",
    "stocks": "Mache aksyon (Wall Street)",
    "crypto_reg": "Règleman sou kripto",
    "market_move": "Mouvman mache (pri oswa volatilite)",
}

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

percent_re = re.compile(r"(-?\d+(\.\d+)?)\s?%")
direction_words = {
    "up": ["rise", "rises", "rising", "surge", "surges", "gains", "gain", "jump", "jumps", "higher"],
    "down": ["fall", "falls", "falling", "drop", "drops", "plunge", "plunges", "loss", "losses", "lower", "sell-off"],
}


def clean_text(raw):
    if not raw:
        return ""
    text = unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_title(t):
    """Sipoze retire ponktyasyon/kazye pou konpare 2 tit ant plizyè sous."""
    t = t.lower()
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def load_seen():
    if not os.path.exists(SEEN_FILE):
        return set()
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())


def save_seen(seen):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        for s in sorted(seen):
            f.write(s + "\n")


def load_recent_titles():
    if not os.path.exists(RECENT_TITLES_FILE):
        return []
    try:
        with open(RECENT_TITLES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        cutoff = time.time() - DEDUP_WINDOW_HOURS * 3600
        return [e for e in data if e.get("ts", 0) >= cutoff]
    except Exception as e:
        print("Erè lekti recent_titles:", e)
        return []


def save_recent_titles(entries):
    try:
        with open(RECENT_TITLES_FILE, "w", encoding="utf-8") as f:
            json.dump(entries, f)
    except Exception as e:
        print("Erè lè n ap sove recent_titles:", e)


def is_near_duplicate(norm_title, recent_entries):
    for e in recent_entries:
        ratio = difflib.SequenceMatcher(None, norm_title, e.get("title", "")).ratio()
        if ratio >= DEDUP_SIMILARITY:
            return True
    return False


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


WHY_IT_MATTERS_HT = {
    "cpi": (
        "CPI mezire jan pri byen ak sèvis yo ap monte nan yon peyi (enflasyon). Lè CPI "
        "soti PI WO pase previzyon, bank santral la gen plis chans kenbe/ogmante to "
        "enterè pou frennen enflasyon — sa jeneralman ranfòse deviz peyi a. Lè li soti "
        "PI BA, bank santral la ka bese to enterè pita, sa ki jeneralman febli deviz la."
    ),
    "nfp": (
        "Rapò travay Ozetazini (NFP) montre konbyen nouvo travay ki kreye chak mwa. Yon "
        "rezilta ki depase previzyon montre ekonomi a solid — sa souvan ranfòse dola "
        "ameriken (USD). Yon rezilta fèb ka febli USD."
    ),
    "gdp": (
        "GDP montre si yon ekonomi ap grandi oswa ap redwi. Kwasans ki pi wo pase "
        "previzyon souvan ranfòse deviz peyi a; kwasans fèb oswa negatif ogmante "
        "enkyetid sou mache a."
    ),
    "rate": (
        "Desizyon to enterè se yonn nan bagay ki gen PI GWO enpak sou mache finansye "
        "yo. Ogmantasyon to (hike) jeneralman ranfòse yon deviz; rediksyon (cut) "
        "jeneralman febli li."
    ),
    "unemployment": (
        "Nivo chomaj montre sante mache travay la. Chomaj k ap monte se yon siyal "
        "negatif pou ekonomi a; chomaj k ap bese se yon siyal pozitif."
    ),
    "recession": (
        "Yon resesyon vle di ekonomi a ap redwi pandan plizyè mwa dsuit. Sa jeneralman "
        "febli deviz peyi a e pouse envestisè al chèche sekirite nan lò."
    ),
    "default": (
        "Yon defo dèt kreye gwo pè sou mache finansye yo — li ka lakòz gwo chit nan "
        "bous ak nan deviz peyi konsène a."
    ),
    "speech": (
        "Lè yon chèf bank santral pale, mo li chwazi yo ka bay endikasyon sou pwochen "
        "desizyon to enterè. Mache a ka reyaji byen vit menm san chanjman ofisyèl."
    ),
    "geopolitical": (
        "Konfli, sanksyon, oswa tansyon jeopolitik ogmante ensètitid. Envestisè souvan "
        "vann aktif riskan pou al mete lajan yo nan lò, USD, oswa yen (safe-haven)."
    ),
    "politics": (
        "Desizyon politik (gouvènman, prezidan, kongrè) ka chanje politik fiskal oswa "
        "komèsyal yon peyi, sa ki gen enpak dirèk sou konfyans envestisè yo."
    ),
    "pmi": (
        "PMI montre si sektè endistriyèl/sèvis yo ap grandi (anwo 50) oswa redwi (anba "
        "50). Se yon endikatè bonè sou direksyon ekonomi a."
    ),
    "retail_sales": (
        "Vant Detay montre konbyen konsomatè ap depanse — yon endikatè bonè sou fòs "
        "ekonomi a."
    ),
    "trade_balance": (
        "Balans komèsyal montre si yon peyi ap ekspòte plis pase li ap enpòte, sa ki "
        "gen enpak sou valè deviz li sou tan mwayen."
    ),
    "housing": (
        "Sektè lojman se yon bon endikatè sante ekonomik jeneral, lye ak to enterè ak "
        "konfyans konsomatè."
    ),
    "oil": (
        "Pri petwòl gen gwo enpak sou enflasyon ak sou deviz peyi ki ekspòte petwòl "
        "(CAD, peyi Mwayen Oryan yo)."
    ),
    "stocks": (
        "Gwo mouvman nan Wall Street montre jan apeti pou risk la chanje, ki gen "
        "enpak sou deviz risk tankou AUD/NZD."
    ),
    "crypto_reg": (
        "Desizyon regilasyon (ETF, entèdiksyon, pwosè) ka fè pri kripto yo fè gwo "
        "mouvman rapid ki ka pwopaje sou tout mache a."
    ),
    "market_move": (
        "Yon mouvman pri ki gwo ka montre yon chanjman nan santiman mache a ki merite "
        "atansyon."
    ),
}


def ai_explain(title, summary, event_name_ht, assets_str):
    """Mande Claude li tit + rezime a e ekri yon analiz ORIJINAL an Kreyòl.
    Retounen None si pa gen kle API a, oswa si rekèt la echwe (fallback otomatik)."""
    if not ANTHROPIC_API_KEY:
        return None
    try:
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        user_msg = (
            f"TIT NOUVÈL: {title}\n\n"
            f"REZIME: {summary[:800] if summary else '(pa gen rezime)'}\n\n"
            f"Kategori deja detekte otomatikman (verifye l, korije l si li pa kòrèk): {event_name_ht}\n"
            f"Mache ki ka gen rapò (deteksyon otomatik, ka enkonplè): {assets_str or 'pa idantifye'}"
        )
        payload = {
            "model": ANTHROPIC_MODEL,
            "max_tokens": 400,
            "system": SYSTEM_PROMPT_HT,
            "messages": [{"role": "user", "content": user_msg}],
        }
        r = requests.post(url, headers=headers, json=payload, timeout=20)
        if r.status_code != 200:
            print("Claude API error:", r.status_code, r.text[:300])
            return None
        data = r.json()
        parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
        text = "\n".join(p for p in parts if p).strip()
        return text or None
    except Exception as e:
        print("Claude API exception:", e)
        return None


def explain_template(details, title, summary):
    ev = details.get("event")
    pct = details.get("pct")
    dirn = details.get("direction")
    currs = details.get("currencies", [])
    metals = details.get("metals", [])
    cryptos = details.get("cryptos", [])

    name = EVENT_NAMES_HT.get(ev, ev)
    assets = currs + metals + cryptos
    assets_str = ", ".join(assets)

    parts = []
    parts.append(f"🚨 <b>ALÈT MACHE</b>\n📰 {title}")
    parts.append(f"🏷️ <b>Kalite evènman:</b> {name}")
    parts.append(f"🎯 <b>Mache ki ka afekte:</b> {assets_str if assets_str else 'Pa gen deviz/aktif espesifik ki idantifye — gade kontèks jeneral la'}")

    # 1) Eseye analiz AI (INIQUE pou chak atik) — sa a rezoud pwoblèm "menm mesaj la"
    ai_text = ai_explain(title, summary, name, assets_str)

    if ai_text:
        parts.append(f"🧠 <b>Analiz:</b> {ai_text}")
    else:
        # 2) Fallback lokal (si pa gen kle API oswa rekèt la echwe) — pi rich pase anvan
        # paske li itilize chif/direksyon REYÈLMAN detekte nan atik la.
        if pct and dirn == "up":
            sa_pase = f"Chif ki soti a monte {pct} — pi wo pase sa mache a t ap tann."
        elif pct and dirn == "down":
            sa_pase = f"Chif ki soti a bese {pct} — pi ba pase sa mache a t ap tann."
        elif pct:
            sa_pase = f"Chif ki rapòte a se {pct}."
        elif dirn == "up":
            sa_pase = "Pri/valè a ap monte dapre nouvèl la — verifye si mouvman an konfime sou plizyè bouji."
        elif dirn == "down":
            sa_pase = "Pri/valè a ap desann dapre nouvèl la — verifye si se yon koreksyon oswa yon chanjman direksyon."
        else:
            sa_pase = "Nouvèl la ka gen enpak sou mache a; li tit la ak lyen an pou plis detay."
        why = WHY_IT_MATTERS_HT.get(ev, "Nouvèl sa a ka kreye mouvman kout tèm sou mache a; verifye e pran prekosyon.")
        parts.append(f"📊 <b>Sa k pase:</b> {sa_pase}\n💡 <b>Poukisa sa enpòtan:</b> {why}")

    parts.append(
        "⏱️ <b>Sa ou ka fè:</b> Tann 1–5 min pou premye volatilite a pase, epi gade "
        "grafik M5/M15 pou konfime direksyon reyèl la anvan ou antre."
    )
    parts.append(
        "⚠️ <b>Avètisman:</b> Sa se enfòmasyon otomatik sèlman, li PA yon konsèy "
        "finansye. Toujou fè pwòp analiz ou epi jere risk ou byen."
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


def process_feed(url, seen, new_seen, recent_titles, sent):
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

        norm = normalize_title(title)
        if norm and is_near_duplicate(norm, recent_titles):
            # Menm evènman an deja rapòte pa yon lòt sous — pa doub voye l.
            new_seen.add(aid)
            continue

        det = detect_event_and_details(title, summary)
        if not det:
            continue
        if det.get("score", 0) < IMPORTANCE_THRESHOLD:
            continue

        msg = explain_template(det, title, summary)
        msg = msg + f"\n\n🔗 <i>Sous detay:</i> {link}"
        msg = truncate_for_telegram(msg)
        ok = send_telegram(msg)
        if ok:
            new_seen.add(aid)
            if norm:
                recent_titles.append({"title": norm, "ts": time.time()})
            sent += 1
            time.sleep(SLEEP_BETWEEN_MSGS)
    return sent


def main():
    seen = load_seen()
    recent_titles = load_recent_titles()
    new_seen = set()
    sent = 0
    for src in SOURCES:
        try:
            sent = process_feed(src, seen, new_seen, recent_titles, sent)
        except Exception as e:
            print("Error processing source:", src, e)
    if new_seen:
        seen.update(new_seen)
        save_seen(seen)
    save_recent_titles(recent_titles)
    ai_status = "AKTIVE (Claude)" if ANTHROPIC_API_KEY else "DEZAKTIVE (mete ANTHROPIC_API_KEY pou aktive l)"
    print(f"[{datetime.now().isoformat(timespec='seconds')}] Fini. Voye {sent} nouvo mesaj. "
          f"Total seen: {len(seen)}. AI: {ai_status}.")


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
