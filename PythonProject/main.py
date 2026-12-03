import random
import re
import time
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import cloudscraper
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
    time.sleep(0.3)

  return movies


def fetch_poster_url(film_url):
  scraper = get_scraper()
  res = scraper.get(film_url)
  html = res.text

  match = re.search(
      r'https://a\.ltrboxd\.com/resized/film-poster/[^"\'\s]+?\.jpg', html
  )
  if match:
    return re.sub(
        r"-\d+-\d+-\d+-\d+-crop", "-0-500-0-750-crop", match.group(0)
    )

  soup = BeautifulSoup(html, "html.parser")
  og = soup.find("meta", property="og:image")
  if og and og.get("content") and "default-share" not in og["content"]:
    return og["content"]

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

  poster_url = fetch_poster_url(film_url)
  if poster_url:
    st.image(poster_url, width=280)

  st.subheader(title)
  st.link_button("Letterboxd ↗", film_url)
