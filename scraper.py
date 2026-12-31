from datetime import datetime
import json
import os
import re
from bs4 import BeautifulSoup
import requests

ZONE2_URL = "https://www.newenglandoil.com/rhodeisland/zone2.asp?x=0"
GETNETFUELS_URL = "https://getnetfuels.com/order-oil-north-central-ri/?zip=02865"
HISTORY_FILE = "history.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; OilPriceTracker/1.0)"}


def fetch_zone2_prices():
  response = requests.get(ZONE2_URL, headers=HEADERS, timeout=15)
  response.raise_for_status()

  soup = BeautifulSoup(response.text, "html.parser")
  dealers = []

  for row in soup.find_all("tr"):
    cols = [td.get_text(" ", strip=True) for td in row.find_all("td")]
    if len(cols) >= 4:
      price_match = re.search(r"\$([0-9]+\.[0-9]+)", cols[2])
      if price_match:
        dealers.append({
            "company": cols[0],
            "town": cols[1],
            "price": float(price_match.group(1)),
            "updated": cols[3],
            "source": "NewEnglandOil",
        })
  return dealers


def fetch_getnetfuels_price():
  today = datetime.now().strftime("%Y-%m-%d")
  try:
    response = requests.get(GETNETFUELS_URL, headers=HEADERS, timeout=15)
    response.raise_for_status()
  except requests.RequestException as exc:
    print(f"Warning: could not fetch GetNetFuels ({exc})")
    return None

  soup = BeautifulSoup(response.text, "html.parser")
  text = " ".join(soup.get_text(" ", strip=True).split())

  # Match per-gallon prices like $3.949/gal or $3.65 / gal
  matches = re.findall(r"\$([3-9]\.[0-9]{2,3})\s*/?\s*gal", text, re.I)
  if not matches:
    print("Warning: no GetNetFuels per-gallon price matched; check page HTML.")
    return None

  prices = sorted(float(m) for m in matches)
  return {
      "company": "GetNetFuels (02865)",
      "town": "Lincoln / North-Central RI",
      "price": prices[0],
      "updated": today,
      "source": "GetNetFuels",
  }


def update_history():
  dealers = fetch_zone2_prices()
  if not dealers:
    raise ValueError("No dealer prices found—check page structure.")

  getnetfuels = fetch_getnetfuels_price()
  if getnetfuels:
    dealers.append(getnetfuels)

  prices = sorted(d["price"] for d in dealers)
  today = datetime.now().strftime("%Y-%m-%d")
  mid = len(prices) // 2
  median_price = (
      prices[mid] if len(prices) % 2 == 1 else (prices[mid - 1] + prices[mid]) / 2
  )

  entry = {
      "date": today,
      "min_price": prices[0],
      "max_price": prices[-1],
      "avg_price": round(sum(prices) / len(prices), 3),
      "median_price": round(median_price, 3),
      "dealer_count": len(dealers),
      "dealers": dealers,
  }

  history = []
  if os.path.exists(HISTORY_FILE):
    with open(HISTORY_FILE, "r") as f:
      history = json.load(f)

  history = [h for h in history if h["date"] != today]
  history.append(entry)

  with open(HISTORY_FILE, "w") as f:
    json.dump(history, f, indent=2)

  print(
      f"Saved {len(dealers)} dealers for {today}. Lowest: ${entry['min_price']:.3f}"
  )


if __name__ == "__main__":
  update_history()
