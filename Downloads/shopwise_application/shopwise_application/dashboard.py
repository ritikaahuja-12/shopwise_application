import base64
import html
import io
import re
from collections import Counter

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from wordcloud import STOPWORDS, WordCloud

st.set_page_config(page_title="ShopWise Dashboard", page_icon="🛍️", layout="wide")

INK = "#1F2A44"
MUTED = "#6B7690"
LINE = "#E3E7EE"
GOLD = "#F2A900"
POS = "#1B7F79"
NEG = "#C0504D"
SEGMENT_COLOURS = {"Budget-friendly": "#1B7F79", "Mid-range": "#4457A6", "Premium": "#8A3F72"}
SEGMENT_ORDER = ["Budget-friendly", "Mid-range", "Premium"]
ACCESSORY_WORDS = ["case", "cover", "pouch", "protector", "strap", "holder", "sleeve", "skin", "guard"]


def seg_colour(name):
    return SEGMENT_COLOURS.get(name, "#5B6B8C")


# ------------------------------------------------------------------ styling
st.markdown(
    f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stMarkdown, button, input {{ font-family: 'Manrope', sans-serif; }}
.block-container {{ padding-top: 1.6rem; max-width: 1280px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.hero {{ background: {INK}; color: #fff; border-radius: 18px; padding: 26px 32px; margin-bottom: 20px; }}
.hero h1 {{ color: #fff; font-size: 2rem; font-weight: 800; margin: 0 0 6px 0; padding: 0; }}
.hero p {{ color: #C9D1E3; margin: 0; font-size: 0.98rem; max-width: 700px; line-height: 1.5; }}
.tiles {{ display: flex; gap: 14px; margin-bottom: 20px; flex-wrap: wrap; }}
.tile {{ flex: 1; min-width: 150px; background: #fff; border: 1px solid {LINE}; border-radius: 14px; padding: 15px 18px; }}
.tile .num {{ font-size: 1.6rem; font-weight: 800; color: {INK}; line-height: 1.1; }}
.tile .lbl {{ font-size: 0.82rem; color: {MUTED}; margin-top: 4px; }}
.insights {{ background: #fff; border: 1px solid {LINE}; border-left: 6px solid {GOLD}; border-radius: 14px;
            padding: 14px 20px; margin-bottom: 18px; }}
.insights b {{ color: {INK}; }}
.insights ul {{ margin: 6px 0 0 0; padding-left: 20px; color: {INK}; line-height: 1.7; }}
.card {{ display: flex; gap: 18px; background: #fff; border: 1px solid {LINE}; border-left-width: 6px;
        border-radius: 14px; padding: 16px 18px; margin-bottom: 12px; align-items: center; }}
.card .rank {{ font-size: 1.5rem; font-weight: 800; color: {MUTED}; width: 28px; text-align: center; flex-shrink: 0; }}
.card.first .rank {{ color: {GOLD}; }}
.card img {{ width: 78px; height: 78px; object-fit: contain; border-radius: 8px; background: #F6F7F9; flex-shrink: 0; }}
.card .body {{ flex: 1; min-width: 0; }}
.card .name {{ font-weight: 700; color: {INK}; font-size: 1rem; line-height: 1.35; }}
.card .meta {{ color: {MUTED}; font-size: 0.85rem; margin-top: 4px; }}
.chip {{ display: inline-block; color: #fff; font-size: 0.75rem; font-weight: 600; padding: 2px 10px; border-radius: 999px; margin-right: 8px; }}
.card .bar {{ height: 7px; background: {LINE}; border-radius: 999px; margin-top: 10px; max-width: 320px; overflow: hidden; }}
.card .bar span {{ display: block; height: 100%; background: {POS}; border-radius: 999px; }}
.card .side {{ text-align: right; flex-shrink: 0; min-width: 110px; }}
.card .price {{ font-size: 1.35rem; font-weight: 800; color: {INK}; }}
.card .side a {{ font-size: 0.82rem; color: #4457A6; text-decoration: none; font-weight: 600; }}
.stTabs [data-baseweb="tab"] {{ font-weight: 600; }}
section[data-testid="stSidebar"] {{ border-right: 1px solid {LINE}; }}
@media (max-width: 700px) {{ .card {{ flex-wrap: wrap; }} .card .side {{ text-align: left; }} }}
</style>
""",
    unsafe_allow_html=True,
)

PLACEHOLDER = "data:image/svg+xml;base64," + base64.b64encode(
    b"<svg xmlns='http://www.w3.org/2000/svg' width='78' height='78'>"
    b"<rect width='78' height='78' rx='8' fill='#EEF1F6'/>"
    b"<path d='M27 34h24l2 20H25z' fill='none' stroke='#9AA5BD' stroke-width='3' stroke-linejoin='round'/>"
    b"<path d='M32 34v-4a7 7 0 0 1 14 0v4' fill='none' stroke='#9AA5BD' stroke-width='3'/></svg>"
).decode()


@st.cache_data(show_spinner=False, ttl=3600)
def fetch_image(url):
    try:
        resp = requests.get(url, timeout=5, headers={"User-Agent": "Mozilla/5.0"})
        ctype = resp.headers.get("Content-Type", "image/jpeg").split(";")[0]
        if resp.status_code == 200 and ctype.startswith("image/") and len(resp.content) > 500:
            return f"data:{ctype};base64," + base64.b64encode(resp.content).decode()
    except Exception:
        pass
    return PLACEHOLDER


@st.cache_data
def load():
    products = pd.read_csv("products_scored.csv")
    reviews = pd.read_csv("reviews_scored.csv")
    return products, reviews


def style(fig, height=360):
    fig.update_layout(
        template="simple_white",
        font_family="Manrope",
        margin=dict(t=30, b=10, l=10, r=10),
        legend_title_text="",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
    )
    return fig


def wc_image(text, cmap):
    wc = WordCloud(width=640, height=360, mode="RGBA", background_color=None, colormap=cmap,
                   stopwords=set(STOPWORDS) | {"product", "one", "will", "get", "use", "also", "really", "bought", "buy"}).generate(text)
    fig, ax = plt.subplots()
    fig.patch.set_alpha(0)
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return buf


def distinctive_terms(rv, top=12, min_total=40):
    stop = (set(STOPWORDS) | {"product", "one", "will", "get", "use", "also", "really", "bought", "buy", "would", "could"}) - {
        "not", "no", "never", "nor"}
    pos, neg = Counter(), Counter()
    for txt, s in zip(rv["text"].astype(str), rv["sentiment"]):
        words = [w for w in re.findall(r"[a-z']+", txt.lower()) if len(w) >= 3 and w not in stop]
        (pos if s == "Positive" else neg).update(words)
    P, N = sum(pos.values()) + 1, sum(neg.values()) + 1
    rows = []
    for w in set(pos) | set(neg):
        if pos[w] + neg[w] >= min_total:
            rows.append((w, pos[w], neg[w], np.log((pos[w] + 1) / P) - np.log((neg[w] + 1) / N)))
    t = pd.DataFrame(rows, columns=["word", "pos", "neg", "lift"]).sort_values("lift")
    return t.tail(top).iloc[::-1], t.head(top)


def score_frame(d):
    pop = np.log1p(d["rating_count"])
    pop = (pop - pop.min()) / (pop.max() - pop.min() + 1e-9)
    return d.assign(popularity=pop, score=(0.4 * d["rating"] / 5 + 0.4 * d["positive_pct"] + 0.2 * pop).round(3))


products, reviews = load()

# ------------------------------------------------------------------ sidebar filters (apply to every tab)
st.sidebar.markdown("### Dashboard filters")
cats = sorted(products["main_category"].dropna().unique().tolist())
sel_cats = st.sidebar.multiselect("Category", cats, default=cats)
max_price = int(np.ceil(products["discounted_price"].max() / 100.0) * 100)
price_lo, price_hi = st.sidebar.slider("Price range (₹)", 0, max_price, (0, max_price), step=100)
segs = [s for s in SEGMENT_ORDER if s in products["segment"].unique()] + [
    s for s in products["segment"].unique() if s not in SEGMENT_ORDER]
sel_segs = st.sidebar.multiselect("Segment", segs, default=segs)

f = products[
    products["main_category"].isin(sel_cats)
    & products["discounted_price"].between(price_lo, price_hi)
    & products["segment"].isin(sel_segs)
].copy()
rv = reviews[reviews["product_id"].isin(f["product_id"])]

st.sidebar.caption(f"{len(f):,} of {len(products):,} products selected")

# ------------------------------------------------------------------ hero
st.markdown(
    """
<div class="hero">
  <h1>ShopWise Dashboard</h1>
  <p>Product segments from K-Means, review sentiment from Naive Bayes, and a recommender that combines them.
  Use the filters on the left to explore any part of the catalogue.</p>
</div>
""",
    unsafe_allow_html=True,
)

if f.empty:
    st.info("No products match the current filters. Widen the price range or select more categories or segments.")
    st.stop()

pos_share = (rv["sentiment"] == "Positive").mean() * 100 if len(rv) else 0
st.markdown(
    f"""
<div class="tiles">
  <div class="tile"><div class="num">{len(f):,}</div><div class="lbl">products</div></div>
  <div class="tile"><div class="num">{f['main_category'].nunique()}</div><div class="lbl">categories</div></div>
  <div class="tile"><div class="num">₹{f['discounted_price'].median():,.0f}</div><div class="lbl">median price</div></div>
  <div class="tile"><div class="num">{f['rating'].mean():.2f} ★</div><div class="lbl">average rating</div></div>
  <div class="tile"><div class="num">{f['discount_percentage'].mean():.0f}%</div><div class="lbl">average discount</div></div>
  <div class="tile"><div class="num">{pos_share:.0f}%</div><div class="lbl">of {len(rv):,} review sentences are positive</div></div>
</div>
""",
    unsafe_allow_html=True,
)

tab_over, tab_seg, tab_sent, tab_rec, tab_cmp, tab_data = st.tabs(
    ["Overview", "Segments", "Review sentiment", "Recommender", "Compare products", "All products"]
)

# ================================================================== OVERVIEW
with tab_over:
    bullets = []
    cat_stats = f.groupby("main_category").agg(n=("product_id", "count"), rating=("rating", "mean"),
                                               pos=("positive_pct", "mean"), price=("discounted_price", "median"))
    big = cat_stats[cat_stats["n"] >= 20]
    if len(big):
        best = big["rating"].idxmax()
        bullets.append(f"Highest-rated category (20+ products): <b>{html.escape(best)}</b> ({big.loc[best, 'rating']:.2f} average rating).")
    seg_stats = f.groupby("segment").agg(n=("product_id", "count"), pos=("positive_pct", "mean"), rating=("rating", "mean"),
                                         disc=("discount_percentage", "mean"), price=("discounted_price", "median"))
    if len(seg_stats):
        bullets.append(f"Segment with the most positive review text: <b>{seg_stats['pos'].idxmax()}</b> "
                       f"({seg_stats['pos'].max() * 100:.0f}% positive).")
        bullets.append(f"Segment with the lowest average rating: <b>{seg_stats['rating'].idxmin()}</b> "
                       f"({seg_stats['rating'].min():.2f}).")
    bullets.append(f"<b>{(f['rating'] >= 4).mean() * 100:.0f}%</b> of products are rated 4.0 or higher, "
                   "so the star rating alone separates products poorly.")
    if len(f) > 5:
        c = np.corrcoef(np.log1p(f["discounted_price"]), f["rating"])[0, 1]
        bullets.append(f"Correlation between price and rating is <b>{c:.2f}</b>: paying more does not reliably mean a better rating.")
    st.markdown("<div class='insights'><b>Key insights for the current selection</b><ul>"
                + "".join(f"<li>{b}</li>" for b in bullets) + "</ul></div>", unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Share of products by segment**")
        sc = f["segment"].value_counts().reset_index()
        sc.columns = ["segment", "products"]
        fig = px.pie(sc, names="segment", values="products", hole=0.55, color="segment", color_discrete_map=SEGMENT_COLOURS)
        fig.update_traces(textinfo="percent+label")
        st.plotly_chart(style(fig), width="stretch")
    with c2:
        st.markdown("**Products per category (colour = average rating)**")
        cs = cat_stats.reset_index().sort_values("n")
        fig = px.bar(cs, x="n", y="main_category", orientation="h", color="rating",
                     color_continuous_scale="Teal", labels={"n": "Products", "main_category": "", "rating": "Avg rating"})
        st.plotly_chart(style(fig), width="stretch")

    c3, c4 = st.columns(2)
    with c3:
        st.markdown("**Price distribution (log scale)**")
        # Bin in Python on log-spaced edges (plotly's browser-side binning is unreliable on a log axis)
        prices = f["discounted_price"].clip(lower=1)
        edges = np.logspace(np.log10(prices.min()), np.log10(prices.max() + 1), 31)
        rows = []
        for seg_name, g in f.assign(_p=prices).groupby("segment"):
            counts, _ = np.histogram(g["_p"], bins=edges)
            for i, n in enumerate(counts):
                rows.append({"segment": seg_name, "Price (₹)": float(np.sqrt(edges[i] * edges[i + 1])),
                             "Products": int(n)})
        fig = px.bar(pd.DataFrame(rows), x="Price (₹)", y="Products", color="segment",
                     color_discrete_map=SEGMENT_COLOURS, log_x=True)
        st.plotly_chart(style(fig), width="stretch")
    with c4:
        st.markdown("**Rating distribution**")
        fig = px.histogram(f, x="rating", nbins=25, color="segment", color_discrete_map=SEGMENT_COLOURS,
                           labels={"rating": "Rating"})
        st.plotly_chart(style(fig), width="stretch")

    if len(f) > 5:
        st.markdown("**How the numeric features relate (correlation)**")
        cm = pd.DataFrame({
            "Price (log)": np.log1p(f["discounted_price"]),
            "Rating": f["rating"],
            "Rating count (log)": np.log1p(f["rating_count"]),
            "Discount %": f["discount_percentage"],
            "Positive review %": f["positive_pct"],
        }).corr()
        fig = px.imshow(cm, text_auto=".2f", color_continuous_scale="RdBu_r", zmin=-1, zmax=1, aspect="auto")
        st.plotly_chart(style(fig, 380), width="stretch")

    st.markdown("**Category summary**")
    ct = cat_stats.reset_index().rename(columns={"main_category": "Category", "n": "Products", "rating": "Avg rating",
                                                 "pos": "Avg positive %", "price": "Median price (₹)"})
    ct["Avg positive %"] = (ct["Avg positive %"] * 100).round(1)
    ct["Avg rating"] = ct["Avg rating"].round(2)
    ct["Median price (₹)"] = ct["Median price (₹)"].round(0)
    st.dataframe(ct.sort_values("Products", ascending=False), width="stretch", hide_index=True)

# ================================================================== SEGMENTS
with tab_seg:
    st.caption("Segments come from K-Means on log price, rating, log rating count and discount %, after standardising.")
    prof = f.groupby("segment").agg(
        Products=("product_id", "count"),
        Median_price=("discounted_price", "median"),
        Median_rating=("rating", "median"),
        Median_rating_count=("rating_count", "median"),
        Avg_discount=("discount_percentage", "mean"),
        Avg_positive=("positive_pct", "mean"),
    )
    prof["Share"] = prof["Products"] / prof["Products"].sum() * 100
    prof = prof.reindex([s for s in SEGMENT_ORDER if s in prof.index] + [s for s in prof.index if s not in SEGMENT_ORDER])
    show = pd.DataFrame({
        "Segment": prof.index,
        "Products": prof["Products"].values,
        "Share %": prof["Share"].round(1).values,
        "Median price (₹)": prof["Median_price"].round(0).values,
        "Median rating": prof["Median_rating"].round(2).values,
        "Median rating count": prof["Median_rating_count"].round(0).values,
        "Avg discount %": prof["Avg_discount"].round(1).values,
        "Avg positive review %": (prof["Avg_positive"] * 100).round(1).values,
    })
    st.markdown("**Segment profiles**")
    st.dataframe(show, width="stretch", hide_index=True)

    st.markdown("**Every product: price vs rating**")
    fig = px.scatter(f, x="discounted_price", y="rating", color="segment", size="rating_count", size_max=28,
                     hover_name="product_name", log_x=True, color_discrete_map=SEGMENT_COLOURS,
                     category_orders={"segment": SEGMENT_ORDER},
                     labels={"discounted_price": "Price (₹, log scale)", "rating": "Rating"})
    st.plotly_chart(style(fig, 440), width="stretch")

    b1, b2, b3 = st.columns(3)
    with b1:
        st.markdown("**Rating by segment**")
        fig = px.box(f, x="segment", y="rating", color="segment", color_discrete_map=SEGMENT_COLOURS,
                     category_orders={"segment": SEGMENT_ORDER}, labels={"segment": "", "rating": "Rating"})
        fig.update_layout(showlegend=False)
        st.plotly_chart(style(fig, 330), width="stretch")
    with b2:
        st.markdown("**Price by segment (log scale)**")
        fig = px.box(f, x="segment", y="discounted_price", color="segment", log_y=True, color_discrete_map=SEGMENT_COLOURS,
                     category_orders={"segment": SEGMENT_ORDER}, labels={"segment": "", "discounted_price": "Price (₹)"})
        fig.update_layout(showlegend=False)
        st.plotly_chart(style(fig, 330), width="stretch")
    with b3:
        st.markdown("**Positive review share by segment**")
        fig = px.box(f.assign(pct=f["positive_pct"] * 100), x="segment", y="pct", color="segment",
                     color_discrete_map=SEGMENT_COLOURS, category_orders={"segment": SEGMENT_ORDER},
                     labels={"segment": "", "pct": "Positive reviews (%)"})
        fig.update_layout(showlegend=False)
        st.plotly_chart(style(fig, 330), width="stretch")

    st.markdown("**Segment fingerprint (each feature scaled 0 to 1 across all products)**")
    feats = pd.DataFrame({
        "Price": np.log1p(products["discounted_price"]),
        "Rating": products["rating"],
        "Popularity": np.log1p(products["rating_count"]),
        "Discount": products["discount_percentage"],
        "Positive reviews": products["positive_pct"],
    })
    scaled = (feats - feats.min()) / (feats.max() - feats.min())
    scaled["segment"] = products["segment"]
    fp = scaled[scaled["segment"].isin(sel_segs)].groupby("segment").mean()
    fig = go.Figure()
    cols = list(fp.columns)
    for sname in fp.index:
        vals = fp.loc[sname].tolist()
        fig.add_trace(go.Scatterpolar(r=vals + vals[:1], theta=cols + cols[:1], fill="toself", name=sname,
                                      line=dict(color=seg_colour(sname)), opacity=0.55))
    fig.update_layout(polar=dict(radialaxis=dict(range=[0, 1], showticklabels=False)))
    st.plotly_chart(style(fig, 420), width="stretch")

# ================================================================== SENTIMENT
with tab_sent:
    st.caption("Each review is split into sentences and classified by the Naive Bayes model trained on the UCI dataset.")
    if rv.empty:
        st.info("No review text for the current selection.")
    else:
        s1, s2 = st.columns(2)
        with s1:
            st.markdown("**Review sentences by sentiment**")
            sc = rv["sentiment"].value_counts().reset_index()
            sc.columns = ["sentiment", "count"]
            fig = px.pie(sc, names="sentiment", values="count", hole=0.55, color="sentiment",
                         color_discrete_map={"Positive": POS, "Negative": NEG})
            fig.update_traces(textinfo="percent+label")
            st.plotly_chart(style(fig, 330), width="stretch")
        with s2:
            st.markdown("**How positive are products? (share of positive sentences per product)**")
            fig = px.histogram(f.assign(pct=f["positive_pct"] * 100), x="pct", nbins=25, color_discrete_sequence=[POS],
                               labels={"pct": "Positive reviews (%)"})
            st.plotly_chart(style(fig, 330), width="stretch")

        st.markdown("**Words most strongly linked to each sentiment**")
        tp, tn = distinctive_terms(rv)
        w1, w2 = st.columns(2)
        with w1:
            fig = px.bar(tp.iloc[::-1], x="lift", y="word", orientation="h", color_discrete_sequence=[POS],
                         labels={"lift": "Stronger link to positive", "word": ""})
            st.plotly_chart(style(fig, 380), width="stretch")
        with w2:
            fig = px.bar(tn, x=-tn["lift"], y="word", orientation="h", color_discrete_sequence=[NEG],
                         labels={"x": "Stronger link to negative", "word": ""})
            fig.update_yaxes(autorange="reversed")
            st.plotly_chart(style(fig, 380), width="stretch")
        st.caption("Strength is the log-ratio of how often a word appears in positive versus negative sentences. Words used fewer than 40 times are ignored.")

        c1, c2 = st.columns(2)
        for col, label, cmap in [(c1, "Positive", "Greens"), (c2, "Negative", "Reds")]:
            with col:
                st.markdown(f"**{label} word cloud**")
                txt = " ".join(rv.loc[rv["sentiment"] == label, "text"].astype(str))
                if len(txt.split()) < 5:
                    st.info(f"Not enough {label.lower()} text.")
                else:
                    st.image(wc_image(txt, cmap))

        st.markdown("**Positive review share by category**")
        cp = f.groupby("main_category").agg(n=("product_id", "count"), pos=("positive_pct", "mean")).reset_index()
        cp = cp[cp["n"] >= 5].sort_values("pos")
        cp["pos"] = cp["pos"] * 100
        fig = px.bar(cp, x="pos", y="main_category", orientation="h", color_discrete_sequence=[POS],
                     labels={"pos": "Positive reviews (%)", "main_category": ""})
        st.plotly_chart(style(fig, 320), width="stretch")

        st.markdown("**Where stars and review text disagree**")
        st.caption("High star rating but a low share of positive review text. Treat these with caution.")
        gap = f[(f["rating"] >= 4.2) & (f["n_reviews_analysed"] >= 5)].sort_values("positive_pct").head(8)
        if len(gap):
            g = pd.DataFrame({
                "Product": gap["product_name"].str.slice(0, 80),
                "Segment": gap["segment"],
                "Rating": gap["rating"],
                "Positive review %": (gap["positive_pct"] * 100).round(1),
                "Sentences analysed": gap["n_reviews_analysed"].astype(int),
            })
            st.dataframe(g, width="stretch", hide_index=True)
        else:
            st.info("No products meet this condition in the current selection.")

# ================================================================== RECOMMENDER
with tab_rec:
    st.markdown("Score = 40% rating + 40% positive review share + 20% popularity (log of rating count).")
    r1, r2, r3, r4 = st.columns([2, 2, 2, 1])
    keyword = r1.text_input("What are you looking for?", "headphone", help="Try: headphone, cable, charger, tv, mixer")
    budget = r2.slider("Maximum price (₹)", 100, max_price, 3000, step=100)
    min_rating = r3.slider("Minimum rating", 1.0, 5.0, 4.0, step=0.1)
    top_n = r4.slider("Results", 3, 10, 5)
    o1, o2, _ = st.columns([1, 1, 2])
    hide_acc = o1.checkbox("Hide accessories", True, help="Hides cases, covers, pouches and similar items unless you search for them")
    merge_var = o2.checkbox("Merge colour variants", True, help="Shows one entry per model instead of one per colour")

    d = f[(f["discounted_price"] <= budget) & (f["rating"] >= min_rating)]
    d = d[d["product_name"].str.contains(keyword, case=False, na=False, regex=False)
          | d["category"].str.contains(keyword, case=False, na=False, regex=False)]
    if hide_acc:
        words = [w for w in ACCESSORY_WORDS if w not in keyword.lower()]
        if words:
            d = d[~d["product_name"].str.lower().str.contains(r"\b(?:" + "|".join(words) + r")\b", regex=True, na=False)]

    if d.empty:
        st.info("No products match. Raise the maximum price, lower the minimum rating, widen the sidebar filters, or try another word such as cable, charger or tv.")
    else:
        d = score_frame(d).sort_values("score", ascending=False)
        if merge_var:
            d = d.assign(_k=d["product_name"].str.replace(r"\([^)]*\)", "", regex=True).str.lower().str.strip())
            d = d.drop_duplicates("_k").drop(columns="_k")
        top = d.head(top_n)

        cards = []
        for i, (_, r) in enumerate(top.iterrows(), start=1):
            name = html.escape(str(r["product_name"]))
            if len(name) > 95:
                name = name[:92] + "..."
            colour = seg_colour(r["segment"])
            pos = float(r["positive_pct"]) * 100
            src = PLACEHOLDER
            if isinstance(r.get("img_link"), str) and r["img_link"].startswith("http"):
                src = fetch_image(r["img_link"])
            link = ""
            if isinstance(r.get("product_link"), str) and r["product_link"].startswith("http"):
                link = f'<a href="{html.escape(r["product_link"])}" target="_blank">View on Amazon</a>'
            first = " first" if i == 1 else ""
            cards.append(
                f'<div class="card{first}" style="border-left-color:{colour}">'
                f'<div class="rank">{i}</div><img src="{src}" alt="">'
                f'<div class="body"><div class="name">{name}</div>'
                f'<div class="meta"><span class="chip" style="background:{colour}">{html.escape(str(r["segment"]))}</span>'
                f'★ {r["rating"]:.1f} from {int(r["rating_count"]):,} ratings · score {r["score"]:.3f}</div>'
                f'<div class="bar"><span style="width:{pos:.0f}%"></span></div>'
                f'<div class="meta">{pos:.0f}% of review text is positive</div></div>'
                f'<div class="side"><div class="price">₹{r["discounted_price"]:,.0f}</div>{link}</div></div>'
            )
        st.markdown(f"### Top {len(top)} of {len(d)} matching products")
        st.markdown("".join(cards), unsafe_allow_html=True)

        fig = px.scatter(d, x="discounted_price", y="rating", color="segment", size="rating_count", size_max=26,
                         hover_name="product_name", log_x=True, color_discrete_map=SEGMENT_COLOURS,
                         labels={"discounted_price": "Price (₹, log scale)", "rating": "Rating"})
        fig.add_scatter(x=top["discounted_price"], y=top["rating"], mode="markers", name="Top picks",
                        hovertext=top["product_name"].str.slice(0, 60),
                        marker=dict(symbol="star", size=15, color=GOLD, line=dict(width=1, color=INK)))
        st.plotly_chart(style(fig, 380), width="stretch")

# ================================================================== COMPARE
with tab_cmp:
    st.caption("Pick two to four products to compare side by side.")
    pool = score_frame(f).sort_values("score", ascending=False).head(400).copy()
    pool["label"] = pool["product_name"].str.slice(0, 60) + "  (₹" + pool["discounted_price"].round(0).astype(int).astype(str) + ")"
    pool = pool.drop_duplicates("label")
    choices = st.multiselect("Products (the 400 highest-scoring in your filters)", pool["label"].tolist(),
                             default=pool["label"].tolist()[:3], max_selections=4)
    if len(choices) < 2:
        st.info("Select at least two products.")
    else:
        sel = pool[pool["label"].isin(choices)]
        price_pct = f["discounted_price"].rank(pct=True)
        afford = 1 - price_pct.loc[sel.index]
        axes = ["Rating", "Positive reviews", "Popularity", "Discount", "Affordability"]
        fig = go.Figure()
        palette = ["#1B7F79", "#4457A6", "#8A3F72", GOLD]
        for k, (_, r) in enumerate(sel.iterrows()):
            vals = [r["rating"] / 5, r["positive_pct"], r["popularity"], r["discount_percentage"] / 100, afford.loc[r.name]]
            fig.add_trace(go.Scatterpolar(r=vals + vals[:1], theta=axes + axes[:1], fill="toself", name=r["label"][:40],
                                          line=dict(color=palette[k % 4]), opacity=0.5))
        fig.update_layout(polar=dict(radialaxis=dict(range=[0, 1], showticklabels=False)))
        c1, c2 = st.columns([1, 1])
        with c1:
            st.plotly_chart(style(fig, 420), width="stretch")
        with c2:
            comp = pd.DataFrame({
                "Product": sel["product_name"].str.slice(0, 60).values,
                "Segment": sel["segment"].values,
                "Price (₹)": sel["discounted_price"].round(0).values,
                "Rating": sel["rating"].values,
                "Ratings": sel["rating_count"].astype(int).values,
                "Discount %": sel["discount_percentage"].round(0).values,
                "Positive %": (sel["positive_pct"] * 100).round(1).values,
                "Score": sel["score"].values,
            })
            st.dataframe(comp.set_index("Product").astype(str).T, width="stretch")
            st.caption("Affordability = how cheap the product is compared with all products in your filters (1 = cheapest).")

# ================================================================== DATA
with tab_data:
    cols = ["product_name", "main_category", "sub_category", "segment", "discounted_price", "actual_price",
            "discount_percentage", "rating", "rating_count", "positive_pct", "n_reviews_analysed"]
    view = f[cols].copy()
    view["positive_pct"] = (view["positive_pct"] * 100).round(1)
    q = st.text_input("Search product names", "")
    if q:
        view = view[view["product_name"].str.contains(q, case=False, na=False, regex=False)]
    st.dataframe(view.sort_values("rating_count", ascending=False), width="stretch", hide_index=True)
    st.download_button("Download this table as CSV", view.to_csv(index=False).encode("utf-8"),
                       file_name="shopwise_filtered.csv", mime="text/csv")
