from io import BytesIO
import random
import re
import time
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import cloudscraper
from PIL import Image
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


@st.cache_resource
def get_scraper():
  return cloudscraper.create_scraper()


@st.cache_data(ttl=3600, show_spinner=False)
def get_watchlist(username):
  scraper = get_scraper()
  movies = set()
  page = 1

  while True:
    url = urljoin("https://letterboxd.com", f"/{username}/watchlist/page/{page}/")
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
        movies.add((title, urljoin("https://letterboxd.com", f"/film/{slug}/")))

    page += 1
    time.sleep(0.4)

  return movies


def fetch_poster_image(film_url, title=""):
  scraper = get_scraper()
  img_url = None

  # 1. Versuch: Letterboxd Filmseite
  try:
    res = scraper.get(film_url, timeout=8)
    html = res.text.replace("\\/", "/")
    match = re.search(
        r'https://a\.ltrboxd\.com/resized/film-poster/[^"\'\s]+?\.jpg', html
    )
    if match:
      img_url = re.sub(
          r"-\d+-\d+-\d+-\d+-crop", "-0-500-0-750-crop", match.group(0)
      )
  except Exception:
    pass

  # 2. Versuch: Offizielles Hochkant-Kinoplakat über iTunes Search API
  if not img_url and title:
    try:
      clean_title = re.sub(r"\s*\(\d{4}\)\s*$", "", title).strip()
      year_match = re.search(r"\((\d{4})\)", title)
      api_url = urljoin("https://itunes.apple.com", "/search")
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
      if year_match:
        y = year_match.group(1)
        for r in results:
          if str(r.get("releaseDate", "")).startswith(y):
            chosen = r
            break
      if not chosen and results:
        chosen = results[0]
      if chosen and chosen.get("artworkUrl100"):
        img_url = chosen["artworkUrl100"].replace("100x100bb", "600x900bb")
    except Exception:
      pass

  if not img_url:
    return None

  img_data = requests.get(img_url, timeout=8).content
  pil_img = Image.open(BytesIO(img_data))
  pil_img = pil_img.resize((260, 390), Image.Resampling.LANCZOS)
  return pil_img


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

  poster_img = fetch_poster_image(film_url, title)
  if poster_img:
    st.image(poster_img, width=260)
  else:
    st.info("Kein Poster gefunden")

  st.subheader(title)
  st.link_button("Letterboxd ↗", film_url)
