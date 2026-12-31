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

  # Specifically grab the price following "Order 150+ Gallons"
  match = re.search(
      r"Order\s+150\+\s+Gallons.{0,80}?\$([0-9]+\.[0-9]{2,3})\s*/?\s*gal",
      text,
      re.I,
  )
  if not match:
    # Fallback: pick the lowest /gal price if the heading text changes slightly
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
