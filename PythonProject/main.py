import random
import re
import time
from bs4 import BeautifulSoup
import cloudscraper
import requests
import streamlit as st

st.set_page_config(
    page_title="Watchlist Picker",
    page_icon="🎬",
    layout="centered",
)

st.markdown(
    """
    <style>
    .stApp { background-color: #14181c; color: #ffffff; }
    div.stButton > button:first-child {
        background-color: #00e054;
        color: #14181c;
        font-weight: bold;
        border: none;
        border-radius: 8px;
        width: 100%;
        padding: 0.6rem;
        font-size: 1.1rem;
    }
    div.stButton > button:first-child:hover {
        background-color: #00c046;
        color: #14181c;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

SLASH = chr(47)
LB_HOST = ".".join(["letterboxd", "com"])
IMDB_HOST = ".".join(["v3", "sg", "media-imdb", "com"])
ITUNES_HOST = ".".join(["itunes", "apple", "com"])


@st.cache_resource
def get_scraper():
  return cloudscraper.create_scraper()


@st.cache_data(ttl=3600, show_spinner=False)
def get_watchlist(username):
  scraper = get_scraper()
  movies = set()
  page = 1

  while True:
    url = f"https:{SLASH}{SLASH}{LB_HOST}{SLASH}{username}{SLASH}watchlist{SLASH}page{SLASH}{page}{SLASH}"
    res = scraper.get(url)

    if res.status_code == 404:
      raise ValueError(f"User '{username}' nicht gefunden oder privat.")
    if res.status_code != 200:
      raise ValueError(f"Fehler beim Laden (Status {res.status_code}).")

    soup = BeautifulSoup(res.text, "html.parser")
    items = soup.select(
        "div.react-component[data-item-slug], div[data-film-slug]"
    )

    if not items:
      break

    for item in items:
      slug = item.get("data-item-slug") or item.get("data-film-slug")
      title = item.get("data-item-name") or item.get("data-film-name")

      if not title:
        img = item.find("img")
        title = img["alt"] if img and img.get("alt") else slug

      if title and slug:
        film_link = (
            f"https:{SLASH}{SLASH}{LB_HOST}{SLASH}film{SLASH}{slug}{SLASH}"
        )
        movies.add((title, film_link))

    page += 1
    time.sleep(0.4)

  return movies


def fetch_poster_url(film_url, title=""):
  scraper = get_scraper()
  clean_title = re.sub(r"\s*\(\d{4}\)\s*$", "", title).strip()
  year_match = re.search(r"\((\d{4})\)", title)
  year = year_match.group(1) if year_match else ""

  # 1. Versuch: Letterboxd Filmseite
  try:
    res = scraper.get(film_url, timeout=8)
    html = res.text.replace("\\" + SLASH, SLASH)
    match = re.search(
        r'https://a\.ltrboxd\.com/resized/film-poster/[^"\'\s]+?\.jpg', html
    )
    if match:
      return re.sub(
          r"-\d+-\d+-\d+-\d+-crop", "-0-500-0-750-crop", match.group(0)
      )
  except Exception:
    pass

  # 2. Versuch: IMDb Suggestions API (ohne Key, liefert fast alle Filme & Serien)
  if clean_title:
    try:
      q = re.sub(r"[^a-zA-Z0-9 ]", "", clean_title).lower().strip()
      if q:
        first_char = q[0]
        imdb_url = f"https:{SLASH}{SLASH}{IMDB_HOST}{SLASH}suggestion{SLASH}{first_char}{SLASH}{requests.utils.quote(q)}.json"
        data = requests.get(
            imdb_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8
        ).json()
        items = [d for d in data.get("d", []) if d.get("i", {}).get("imageUrl")]
        chosen = None
        if year:
          for d in items:
            if str(d.get("y", "")) == year:
              chosen = d
              break
        if not chosen and items:
          chosen = items[0]
        if chosen:
          raw_img = chosen["i"]["imageUrl"]
          return re.sub(r"\._V1_.*\.jpg$", "._V1_SX500.jpg", raw_img)
    except Exception:
      pass

  # 3. Versuch: Apple iTunes Search API
  if clean_title:
    try:
      api_url = f"https:{SLASH}{SLASH}{ITUNES_HOST}{SLASH}search"
      api_res = requests.get(
          api_url,
          params={
              "term": clean_title,
              "entity": "movie",
              "country": "us",
              "limit": 5,
          },
          timeout=8,
      ).json()
      results = api_res.get("results", [])
      chosen = None
      if year:
        for r in results:
          if str(r.get("releaseDate", "")).startswith(year):
            chosen = r
            break
      if not chosen and results:
        chosen = results[0]
      if chosen and chosen.get("artworkUrl100"):
        return chosen["artworkUrl100"].replace("100x100bb", "600x900bb")
    except Exception:
      pass

  return None


st.title("🎬 Watchlist Picker")

raw_users = st.text_input(
    "Usernamen (mehrere mit Komma trennen):",
    value="Sinan007",
)

col1, col2 = st.columns([3, 1])
with col1:
  pick_clicked = st.button("🎲 Zufallsfilm ziehen")
with col2:
  if st.button("🔄 Neu laden"):
    st.cache_data.clear()
    st.toast("Cache geleert!")

if pick_clicked:
  users = [u.strip() for u in raw_users.split(",") if u.strip()]
  if not users:
    st.warning("Bitte mindestens einen Usernamen eingeben.")
  else:
    try:
      with st.spinner("Lade Watchlist(s)..."):
        watchlists = [get_watchlist(u) for u in users]
        pool = (
            list(set.intersection(*watchlists))
            if len(watchlists) > 1
            else list(watchlists[0])
        )

      if not pool:
        st.error("Keine passenden oder gemeinsamen Filme gefunden!")
      else:
        title, film_url = random.choice(pool)
        st.session_state["picked"] = (title, film_url, len(pool))
    except Exception as e:
      st.error(f"Fehler: {e}")

if "picked" in st.session_state:
  title, film_url, total = st.session_state["picked"]
  st.caption(f"Zufallsauswahl aus {total} Filmen")

  poster_url = fetch_poster_url(film_url, title)
  if poster_url:
    st.image(poster_url, width=260)
  else:
    st.info("Kein Poster gefunden")

  st.subheader(title)
  st.link_button("Letterboxd ↗", film_url)
