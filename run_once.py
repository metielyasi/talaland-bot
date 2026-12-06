import os
import requests
import feedparser
import jdatetime
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]

def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    r = requests.post(url, data={"chat_id": CHANNEL_ID, "text": text, "parse_mode": "HTML"}, timeout=15)
    print(datetime.now().strftime("%H:%M:%S"), r.status_code, r.text)

def get_btc_usd():
    try:
        r = requests.get("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd", timeout=10)
        price = r.json()["bitcoin"]["usd"]
        return f"{int(price):,}"
    except Exception:
        return "نامشخص"

def get_market_prices():
    headers = {"User-Agent": "Mozilla/5.0"}
    res = requests.get("https://www.tgju.org/", headers=headers, timeout=15)
    soup = BeautifulSoup(res.text, "html.parser")

    def ex(slug):
        row = soup.find("tr", {"data-market-row": slug})
        td = row.find("td", {"class": "nf"}) if row else None
        return td.text.strip() if td else "نامشخص"

    def tmn(v):
        c = v.replace(",", "")
        return f"{int(c)//10:,}" if c.isdigit() else v

    now = jdatetime.datetime.now().strftime("%Y/%m/%d - %H:%M")
    g18 = tmn(ex("geram18"))
    mes = tmn(ex("mesghal"))
    seke = tmn(ex("sekee"))
    nim = tmn(ex("nim"))
    rob = tmn(ex("rob"))
    dlr = tmn(ex("price_dollar_rl"))
    ons = ex("ons")
    btc = ex("crypto-bitcoin")
    if btc == "نامشخص":
        btc = get_btc_usd()

    lines = [
        "<b>نرخ لحظه ای بازار طلا، سکه و ارز | طلالند</b>",
        f"تاریخ و ساعت: {now}",
        "--------------------",
        f"طلای ۱۸ عیار (گرم): {g18} تومان",
        f"مثقال طلا (آبشده): {mes} تومان",
        "--------------------",
        f"سکه امامی: {seke} تومان",
        f"نیم سکه: {nim} تومان",
        f"ربع سکه: {rob} تومان",
        "--------------------",
        f"دلار آزاد: {dlr} تومان",
        f"اونس جهانی طلا: {ons} دلار",
        f"بیت کوین: {btc} دلار",
        "--------------------",
        f"کانال: {CHANNEL_ID}"
    ]
    return "\n".join(lines)

def post_prices():
    m = get_market_prices()
    if m:
        send_telegram_message(m)

def post_news():
    feeds = [
        "https://www.eghtesadonline.com/fa/rss/allnews",
        "https://donya-e-eqtesad.com/fa/rss/allnews"
    ]
    keys = ["طلا", "سکه", "ربع سکه", "نیم سکه", "اونس", "انس", "دلار", "فدرال رزرو", "آبشده", "بیت کوین", "بیت‌کوین", "رمزارز"]
    items = []
    for u in feeds:
        try:
            f = feedparser.parse(u)
            for e in f.entries:
                if any(k in e.title for k in keys) and e.title not in [x[0] for x in items]:
                    items.append((e.title, e.link))
                if len(items) >= 3:
                    break
        except Exception as err:
            print("خطا در خواندن خبر:", err)
        if len(items) >= 3:
            break

    if items:
        now = jdatetime.datetime.now().strftime("%Y/%m/%d")
        lines = [f"<b>مهم ترین اخبار طلا، سکه و بازار ({now})</b>", "--------------------"]
        for i, (t, l) in enumerate(items, 1):
            lines.append(f"{i}. <b>{t}</b>")
            lines.append(f'<a href="{l}">مشاهده متن کامل خبر</a>')
            lines.append("")
        lines.append(f"کانال: {CHANNEL_ID}")
        send_telegram_message("\n".join(lines))

if __name__ == "__main__":
    post_prices()
    iran_now = datetime.now(timezone(timedelta(hours=3, minutes=30)))
    if iran_now.hour in (11, 15, 20):
        post_news()
