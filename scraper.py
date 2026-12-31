from datetime import datetime
import json
import os
import re
from bs4 import BeautifulSoup
import requests

ZONE_URLS = [
    ("Zone 2", "https://www.newenglandoil.com/rhodeisland/zone2.asp?x=0"),
    ("Zone 4", "https://www.newenglandoil.com/rhodeisland/zone4.asp?x=0"),
]
GETNETFUELS_URL = "https://getnetfuels.com/order-oil-north-central-ri/?zip=02865"
HISTORY_FILE = "history.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; OilPriceTracker/1.0)"}


def normalize_name(name):
  """Normalize company/town names so minor spacing or punctuation doesn't create duplicates."""
  cleaned = re.sub(r"\(.*?\)", "", name)  # drop parenthetical labels like "(150+ gal)"
  cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned.lower()).strip()
  return cleaned


def fetch_zone_prices(zone_label, url):
  try:
    response = requests.get(url, headers=HEADERS, timeout=15)
    response.raise_for_status()
  except requests.RequestException as exc:
    print(f"Warning: could not fetch {zone_label} ({exc})")
    return []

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
            "source": zone_label,
        })
  print(f"Fetched {len(dealers)} dealers from {zone_label}")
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

  match = re.search(
      r"Order\s+150\+\s+Gallons.{0,80}?\$([0-9]+\.[0-9]{2,3})\s*/?\s*gal",
      text,
      re.I,
  )
  if not match:
    matches = re.findall(r"\$([3-9]\.[0-9]{2,3})\s*/?\s*gal", text, re.I)
    if not matches:
      print("Warning: no GetNetFuels 150+ gallon price matched.")
      return None
    price = min(float(m) for m in matches)
  else:
    price = float(match.group(1))

  return {
      "company": "GetNetFuels (150+ gal)",
      "town": "Lincoln / North-Central RI",
      "price": price,
      "updated": today,
      "source": "GetNetFuels",
  }


def deduplicate_dealers(raw_dealers):
  """
  Remove duplicates matching on normalized company name + town.
  If a duplicate exists, keep the entry with the lowest price
  and combine its source labels (e.g., 'Zone 2, Zone 4').
  """
  unique = {}
  for dealer in raw_dealers:
    key = (normalize_name(dealer["company"]), normalize_name(dealer["town"]))
    if key not in unique:
      unique[key] = dict(dealer)
    else:
      existing = unique[key]
      sources = [s.strip() for s in existing["source"].split(",")]
      if dealer["source"] not in sources:
        sources.append(dealer["source"])
      # Keep the lower price if the two zones disagree
      if dealer["price"] < existing["price"]:
        existing.update(dealer)
      existing["source"] = ", ".join(sources)

  return list(unique.values())


def update_history():
  raw_dealers = []
  for label, url in ZONE_URLS:
    raw_dealers.extend(fetch_zone_prices(label, url))

  getnetfuels = fetch_getnetfuels_price()
  if getnetfuels:
    raw_dealers.append(getnetfuels)

  if not raw_dealers:
    raise ValueError("No dealer prices found from any source.")

  dealers = deduplicate_dealers(raw_dealers)
  removed = len(raw_dealers) - len(dealers)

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
      f"Saved {len(dealers)} unique dealers ({removed} duplicates removed) for"
      f" {today}. Lowest: ${entry['min_price']:.3f}"
  )


if __name__ == "__main__":
  update_history()
