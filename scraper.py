import json
import os
import re
from datetime import datetime
import requests
from bs4 import BeautifulSoup

URL = "https://www.newenglandoil.com/rhodeisland/zone2.asp?x=0"
HISTORY_FILE = "history.json"


def fetch_prices():
  headers = {"User-Agent": "Mozilla/5.0 (compatible; OilPriceTracker/1.0)"}
  response = requests.get(URL, headers=headers, timeout=15)
  response.raise_for_status()

  soup = BeautifulSoup(response.text, "html.parser")
  dealers = []

  # Target table rows containing price values like $3.600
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
        })
  return dealers


def update_history():
  dealers = fetch_prices()
  if not dealers:
    raise ValueError("No dealer prices found—check page structure.")

  prices = sorted(d["price"] for d in dealers)
  today = datetime.now().strftime("%Y-%m-%d")

  entry = {
      "date": today,
      "min_price": prices[0],
      "max_price": prices[-1],
      "avg_price": round(sum(prices) / len(prices), 3),
      "median_price": prices[len(prices) // 2],
      "dealer_count": len(dealers),
      "dealers": dealers,
  }

  history = []
  if os.path.exists(HISTORY_FILE):
    with open(HISTORY_FILE, "r") as f:
      history = json.load(f)

  # Avoid duplicate entries for the same day
  history = [h for h in history if h["date"] != today]
  history.append(entry)

  with open(HISTORY_FILE, "w") as f:
    json.dump(history, f, indent=2)

  print(
      f"Saved {len(dealers)} dealers for {today}. Lowest:"
      f" ${entry['min_price']:.3f}"
  )


if __name__ == "__main__":
  update_history()
