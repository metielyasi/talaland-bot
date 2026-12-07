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
    cleaned = str(text).replace(",", "").replace("٬", "").replace(" ", "").strip()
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
        return " (بدون تغییر)"
    sign = "+" if diff > 0 else ""
    arrow = "▲" if diff > 0 else "▼"
    if is_int:
        diff_str = f"{sign}{int(round(diff)):,}"
    else:
        diff_str = f"{sign}{diff:,.2f}"
    return f" ({arrow} {diff_str} {unit})"


def get_btc_usd():
    try:
        r = requests.get(
            "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd",
            timeout=10,
        )
        r.raise_for_status()
        price = r.json()["bitcoin"]["usd"]
        val = float(price)
        return val, f"{val:,.2f}" if val % 1 != 0 else f"{int(val):,}"
    except Exception:
        return None, "نامشخص"


def get_market_prices():
    headers = {"User-Agent": "Mozilla/5.0"}
    res = requests.get("https://www.tgju.org/", headers=headers, timeout=15)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    def ex(slug):
        row = soup.find("tr", {"data-market-row": slug})
        if not row:
            return "نامشخص"
        td = row.find("td", {"class": "nf"})
        return td.get_text(strip=True) if td else "نامشخص"

    def tmn_val_and_str(v):
        num = parse_number(v)
        if num is not None:
            tmn = int(round(num)) // 10
            return tmn, f"{tmn:,}"
        return None, v

    prev = load_previous_prices()
    iran_dt = datetime.now(timezone(timedelta(hours=3, minutes=30)))
    now = jdatetime.datetime.fromgregorian(datetime=iran_dt).strftime("%Y/%m/%d - %H:%M")

    g18_val, g18_str = tmn_val_and_str(ex("geram18"))
    mes_val, mes_str = tmn_val_and_str(ex("mesghal"))
    seke_val, seke_str = tmn_val_and_str(ex("sekee"))
    nim_val, nim_str = tmn_val_and_str(ex("nim"))
    rob_val, rob_str = tmn_val_and_str(ex("rob"))
    dlr_val, dlr_str = tmn_val_and_str(ex("price_dollar_rl"))

    ons_raw = ex("ons")
    ons_val = parse_number(ons_raw)
    ons_str = f"{ons_val:,.2f}" if ons_val is not None else ons_raw

    btc_raw = ex("crypto-bitcoin")
    btc_val = parse_number(btc_raw)
    btc_str = f"{btc_val:,.2f}" if btc_val is not None else btc_raw
    if btc_val is None:
        btc_val, btc_str = get_btc_usd()

    current_state = {
        "geram18": g18_val,
        "mesghal": mes_val,
        "sekee": seke_val,
        "nim": nim_val,
        "rob": rob_val,
        "dollar": dlr_val,
        "ons": ons_val,
        "btc": btc_val,
    }
    save_current_prices(current_state, prev)

    channel_label = CHANNEL_ID if str(CHANNEL_ID).startswith("@") else "طلالند | TALALAND"

    lines = [
        "<b>نرخ لحظه ای بازار طلا، سکه و ارز | طلالند</b>",
        f"تاریخ و ساعت: {now}",
        "--------------------",
        f"طلای ۱۸ عیار (گرم): {g18_str} تومان{format_diff(g18_val, prev.get('geram18'), 'تومان', True)}",
        f"مثقال طلا (آبشده): {mes_str} تومان{format_diff(mes_val, prev.get('mesghal'), 'تومان', True)}",
        "--------------------",
        f"سکه امامی: {seke_str} تومان{format_diff(seke_val, prev.get('sekee'), 'تومان', True)}",
        f"نیم سکه: {nim_str} تومان{format_diff(nim_val, prev.get('nim'), 'تومان', True)}",
        f"ربع سکه: {rob_str} تومان{format_diff(rob_val, prev.get('rob'), 'تومان', True)}",
        "--------------------",
        f"دلار آزاد: {dlr_str} تومان{format_diff(dlr_val, prev.get('dollar'), 'تومان', True)}",
        f"اونس جهانی طلا: {ons_str} دلار{format_diff(ons_val, prev.get('ons'), 'دلار', False)}",
        f"بیت کوین: {btc_str} دلار{format_diff(btc_val, prev.get('btc'), 'دلار', False)}",
        "--------------------",
        f"کانال: {channel_label}",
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
        "دلار", "فدرال رزرو", "آبشده", "بیت کوین", "بیت‌کوین", "رمزارز",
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
