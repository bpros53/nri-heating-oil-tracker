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
HISTORY_FILE = "history.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; OilPriceTracker/1.0)"}


def normalize_name(name):
  """Normalize company/town names so minor spacing or punctuation doesn't create duplicates."""
  cleaned = re.sub(r"\(.*?\)", "", name)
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
    if len(cols) >= 3:
      price_match = None
      price_col_idx = None
      for i, col in enumerate(cols):
        m = re.search(r"\$([0-9]+\.[0-9]+)", col)
        if m:
          price_match = m
          price_col_idx = i
          break

      if price_match:
        # Look for a date like 1/2/2027 or 12/30/26 anywhere in the row
        updated = ""
        for col in cols:
          date_match = re.search(r"\b(\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)\b", col)
          if date_match:
            updated = date_match.group(1)
            break

        # Grab company & town from the first two non-empty columns before the price
        dealers.append({
            "company": cols[0],
            "town": cols[1] if len(cols) > 1 and price_col_idx != 1 else "",
            "price": float(price_match.group(1)),
            "updated": updated or "—",
            "source": zone_label,
        })

  print(f"Fetched {len(dealers)} dealers from {zone_label}")
  return dealers


def deduplicate_dealers(raw_dealers):
  """
  Remove duplicates matching strictly on normalized company name (ignoring town).
  If a duplicate exists, keep the entry with the lowest price
  and combine its source labels (e.g., 'Zone 2, Zone 4').
  """
  unique = {}
  for dealer in raw_dealers:
    key = normalize_name(dealer["company"])
    if key not in unique:
      unique[key] = dict(dealer)
    else:
      existing = unique[key]
      sources = [s.strip() for s in existing["source"].split(",")]
      if dealer["source"] not in sources:
        sources.append(dealer["source"])
      if dealer["price"] < existing["price"]:
        existing.update(dealer)
      existing["source"] = ", ".join(sources)

  return list(unique.values())


def update_history():
  raw_dealers = []
  for label, url in ZONE_URLS:
    raw_dealers.extend(fetch_zone_prices(label, url))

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
