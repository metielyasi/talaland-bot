import os
import json
import requests
import feedparser
import jdatetime
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]
STATE_FILE = "last_prices.json"

CONTACT_FOOTER = (
    "جهت خرید و استعلام و مشاوره طلا با این ایدی در ارتباط باشین:\n"
    "@Talaland_24"
)


def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    r = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=15,
    )
    print(datetime.now().strftime("%H:%M:%S"), r.status_code, r.text)


def parse_number(text):
    if not text:
        return None
    cleaned = (
        str(text)
        .replace(",", "")
        .replace("٬", "")
        .replace("ریال", "")
        .replace("تومان", "")
        .replace("دلار", "")
        .replace(" ", "")
        .strip()
    )
    try:
        return float(cleaned)
    except ValueError:
        return None


def load_previous_prices():
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception as err:
        print("خطا در خواندن last_prices.json:", err)
        return {}


def save_current_prices(new_data, prev_data):
    try:
        merged = dict(prev_data)
        for key, val in new_data.items():
            if val is not None:
                merged[key] = val
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
    except Exception as err:
        print("خطا در ذخیره last_prices.json:", err)


def format_diff(current_val, prev_val, unit="تومان", is_int=True):
    if current_val is None or prev_val is None:
        return ""
    try:
        curr = float(current_val)
        prev = float(prev_val)
    except (ValueError, TypeError):
        return ""

    diff = curr - prev
    if diff == 0:
        return " (—)"
    sign = "+" if diff > 0 else ""
    arrow = "▲" if diff > 0 else "▼"
    if is_int:
        diff_str = f"{sign}{int(round(diff)):,}"
    else:
        diff_str = f"{sign}{diff:,.2f}"
    return f" ({arrow} {diff_str} {unit})"


def get_crypto_fallback():
    """پشتیبان قیمت دلاری بیت‌کوین، تتر و اتریوم از CoinGecko"""
    result = {}
    try:
        r = requests.get(
            "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,tether,ethereum&vs_currencies=usd",
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
        for coin_id, key in [("bitcoin", "btc"), ("tether", "usdt"), ("ethereum", "eth")]:
            if coin_id in data and "usd" in data[coin_id]:
                val = float(data[coin_id]["usd"])
                fmt = f"{val:,.2f}" if val % 1 != 0 else f"{int(val):,}"
                result[key] = (val, fmt)
    except Exception as err:
        print("خطا در دریافت رمزارز از CoinGecko:", err)
    return result


def get_market_prices():
    headers = {"User-Agent": "Mozilla/5.0"}
    res = requests.get("https://www.tgju.org/", headers=headers, timeout=15)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    def ex_slugs(slugs, fallback_labels=None):
        if isinstance(slugs, str):
            slugs = [slugs]
        for slug in slugs:
            row = soup.find("tr", {"data-market-row": slug})
            if row:
                td = row.find("td", {"class": "nf"})
                if td and td.get_text(strip=True):
                    return td.get_text(strip=True)

        if fallback_labels:
            for tr in soup.find_all("tr"):
                row_text = tr.get_text(" ", strip=True)
                for lbl in fallback_labels:
                    if lbl in row_text:
                        td = tr.find("td", {"class": "nf"})
                        if td and td.get_text(strip=True):
                            return td.get_text(strip=True)
        return "نامشخص"

    def tmn_from_rial_or_toman(raw_str, assume_rial=True):
        num = parse_number(raw_str)
        if num is None:
            return None, raw_str
        val = int(round(num)) // 10 if assume_rial else int(round(num))
        return val, f"{val:,}"

    prev = load_previous_prices()
    iran_dt = datetime.now(timezone(timedelta(hours=3, minutes=30)))
    now = jdatetime.datetime.fromgregorian(datetime=iran_dt).strftime("%Y/%m/%d - %H:%M")

    # ارزها
    dlr_val, dlr_str = tmn_from_rial_or_toman(
        ex_slugs(["price_dollar_rl", "retail_dollar", "dollar"], ["دلار آزاد", "دلار آمریکا", "دلار"])
    )
    eur_val, eur_str = tmn_from_rial_or_toman(
        ex_slugs(["price_eur", "retail_eur", "eur"], ["یورو"])
    )
    gbp_val, gbp_str = tmn_from_rial_or_toman(
        ex_slugs(["price_gbp", "retail_gbp", "gbp"], ["پوند انگلیس", "پوند"])
    )
    try_val, try_str = tmn_from_rial_or_toman(
        ex_slugs(["price_try", "retail_try", "try"], ["لیر ترکیه", "لیر"])
    )
    aed_val, aed_str = tmn_from_rial_or_toman(
        ex_slugs(["price_aed", "retail_aed", "aed"], ["درهم امارات", "درهم"])
    )

    # طلا، سکه و نقره
    ons_raw = ex_slugs(["ons"], ["اونس جهانی طلا", "اونس طلا"])
    ons_val = parse_number(ons_raw)
    ons_str = f"{ons_val:,.2f}" if ons_val is not None else ons_raw

    g18_val, g18_str = tmn_from_rial_or_toman(
        ex_slugs(["geram18"], ["طلای ۱۸ عیار", "طلای 18 عیار"])
    )
    g24_val, g24_str = tmn_from_rial_or_toman(
        ex_slugs(["geram24"], ["طلای ۲۴ عیار", "طلای 24 عیار"])
    )
    mes_val, mes_str = tmn_from_rial_or_toman(
        ex_slugs(["mesghal"], ["مثقال طلا", "مثقال"])
    )
    seke_val, seke_str = tmn_from_rial_or_toman(
        ex_slugs(["sekee"], ["سکه امامی"])
    )
    bahar_val, bahar_str = tmn_from_rial_or_toman(
        ex_slugs(["sekeb"], ["سکه بهار آزادی", "سکه تمام بهار آزادی"])
    )
    nim_val, nim_str = tmn_from_rial_or_toman(
        ex_slugs(["nim", "nim_bahar", "nim_azadi", "sekeh_nim"], ["نیم سکه", "نیم‌سکه"])
    )
    rob_val, rob_str = tmn_from_rial_or_toman(
        ex_slugs(["rob", "rob_bahar", "rob_azadi", "sekeh_rob"], ["ربع سکه", "ربع‌سکه"])
    )
    silver999_val, silver999_str = tmn_from_rial_or_toman(
        ex_slugs(["silver_999", "silver"], ["نقره ۹۹۹", "نقره 999"])
    )

    # رمزارزها (بیت‌کوین، تتر، اتریوم)
    crypto_fb = get_crypto_fallback()

    btc_raw = ex_slugs(["crypto-bitcoin", "bitcoin"], ["بیت کوین", "بیت‌کوین"])
    btc_val = parse_number(btc_raw)
    btc_str = f"{btc_val:,.2f}" if btc_val is not None else btc_raw
    if btc_val is None and "btc" in crypto_fb:
        btc_val, btc_str = crypto_fb["btc"]

    usdt_raw = ex_slugs(["crypto-tether", "tether", "usdt"], ["تتر"])
    usdt_val = parse_number(usdt_raw)
    usdt_str = f"{usdt_val:,.2f}" if usdt_val is not None else usdt_raw
    if usdt_val is None and "usdt" in crypto_fb:
        usdt_val, usdt_str = crypto_fb["usdt"]

    eth_raw = ex_slugs(["crypto-ethereum", "ethereum", "eth"], ["اتریوم"])
    eth_val = parse_number(eth_raw)
    eth_str = f"{eth_val:,.2f}" if eth_val is not None else eth_raw
    if eth_val is None and "eth" in crypto_fb:
        eth_val, eth_str = crypto_fb["eth"]

    current_state = {
        "dollar": dlr_val,
        "eur": eur_val,
        "gbp": gbp_val,
        "try": try_val,
        "aed": aed_val,
        "ons": ons_val,
        "geram18": g18_val,
        "geram24": g24_val,
        "mesghal": mes_val,
        "sekee": seke_val,
        "bahar": bahar_val,
        "nim": nim_val,
        "rob": rob_val,
        "silver999": silver999_val,
        "btc": btc_val,
        "usdt": usdt_val,
        "eth": eth_val,
    }
    save_current_prices(current_state, prev)

    channel_label = CHANNEL_ID if str(CHANNEL_ID).startswith("@") else "طلالند | TALALAND"

    lines = [
        "💰 <b>قیمت لحظه‌ای ارز، طلا، سکه و رمزارز</b>",
        f"🕒 {now}",
        "--------------------",
        f"💵 دلار آزاد: {dlr_str} تومان{format_diff(dlr_val, prev.get('dollar'), 'تومان', True)}",
        f"💶 یورو: {eur_str} تومان{format_diff(eur_val, prev.get('eur'), 'تومان', True)}",
        f"💷 پوند انگلیس: {gbp_str} تومان{format_diff(gbp_val, prev.get('gbp'), 'تومان', True)}",
        f"🇹🇷 لیر ترکیه: {try_str} تومان{format_diff(try_val, prev.get('try'), 'تومان', True)}",
        f"🇦🇪 درهم امارات: {aed_str} تومان{format_diff(aed_val, prev.get('aed'), 'تومان', True)}",
        "--------------------",
        f"🌐 اونس جهانی طلا: {ons_str} دلار{format_diff(ons_val, prev.get('ons'), 'دلار', False)}",
        f"🟡 طلای ۱۸ عیار: {g18_str} تومان{format_diff(g18_val, prev.get('geram18'), 'تومان', True)}",
        f"🟡 طلای ۲۴ عیار: {g24_str} تومان{format_diff(g24_val, prev.get('geram24'), 'تومان', True)}",
        f"⚖️ مثقال طلا: {mes_str} تومان{format_diff(mes_val, prev.get('mesghal'), 'تومان', True)}",
        f"🪙 سکه امامی: {seke_str} تومان{format_diff(seke_val, prev.get('sekee'), 'تومان', True)}",
        f"🪙 سکه بهار آزادی: {bahar_str} تومان{format_diff(bahar_val, prev.get('bahar'), 'تومان', True)}",
        f"🪙 نیم‌سکه: {nim_str} تومان{format_diff(nim_val, prev.get('nim'), 'تومان', True)}",
        f"🪙 ربع‌سکه: {rob_str} تومان{format_diff(rob_val, prev.get('rob'), 'تومان', True)}",
        f"🥈 نقره ۹۹۹: {silver999_str} تومان{format_diff(silver999_val, prev.get('silver999'), 'تومان', True)}",
        "--------------------",
        f"₿ بیت‌کوین: {btc_str} دلار{format_diff(btc_val, prev.get('btc'), 'دلار', False)}",
        f"💵 تتر: {usdt_str} دلار{format_diff(usdt_val, prev.get('usdt'), 'دلار', False)}",
        f"⟠ اتریوم: {eth_str} دلار{format_diff(eth_val, prev.get('eth'), 'دلار', False)}",
        "--------------------",
        f"📢 کانال: {channel_label}",
        "",
        CONTACT_FOOTER,
    ]
    return "\n".join(lines)


def post_prices():
    m = get_market_prices()
    if m:
        send_telegram_message(m)


def post_news():
    feeds = [
        "https://www.eghtesadonline.com/fa/rss/allnews",
        "https://donya-e-eqtesad.com/fa/rss/allnews",
    ]
    keys = [
        "طلا", "سکه", "ربع سکه", "نیم سکه", "اونس", "انس",
        "دلار", "فدرال رزرو", "آبشده", "بیت کوین", "بیت‌کوین", "رمزارز", "اتریوم", "تتر",
    ]
    items = []
    seen_titles = set()

    for u in feeds:
        try:
            f = feedparser.parse(u)
            for e in f.entries:
                title = getattr(e, "title", "").strip()
                link = getattr(e, "link", "").strip()
                if title and link and title not in seen_titles and any(k in title for k in keys):
                    seen_titles.add(title)
                    items.append((title, link))
                if len(items) >= 3:
                    break
        except Exception as err:
            print("خطا در خواندن خبر:", err)
        if len(items) >= 3:
            break

    if items:
        iran_dt = datetime.now(timezone(timedelta(hours=3, minutes=30)))
        now = jdatetime.datetime.fromgregorian(datetime=iran_dt).strftime("%Y/%m/%d")
        channel_label = CHANNEL_ID if str(CHANNEL_ID).startswith("@") else "طلالند | TALALAND"
        lines = [f"<b>مهم ترین اخبار طلا، سکه و بازار ({now})</b>", "--------------------"]
        for i, (t, l) in enumerate(items, 1):
            lines.append(f"{i}. <b>{t}</b>")
            lines.append(f'<a href="{l}">مشاهده متن کامل خبر</a>')
            lines.append("")
        lines.append(f"کانال: {channel_label}")
        send_telegram_message("\n".join(lines))


if __name__ == "__main__":
    post_prices()
    iran_now = datetime.now(timezone(timedelta(hours=3, minutes=30)))
    if iran_now.hour in (11, 15, 20):
        post_news()
