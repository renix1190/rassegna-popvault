#!/usr/bin/env python3
"""Rassegna di redazione PopVault.

Legge i feed RSS elencati in fonti.json, tiene le notizie delle ultime 36 ore,
mette insieme gli articoli che parlano della stessa notizia, li ordina per
quante fonti ne parlano e genera la pagina in sito/index.html.

Variabili d'ambiente (facoltative):
  RASSEGNA_PASSWORD  password di redazione; senza, la pagina è aperta a tutti
  FIREBASE_URL       indirizzo del Realtime Database per "La prendo io"
"""
import calendar
import hashlib
import html
import json
import math
import os
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import feedparser
import requests

QUI = Path(__file__).resolve().parent
USCITA = QUI / "sito"
FINESTRA_ORE = 36
TOP, ALTRE = 5, 10
SALE = "popvault-rassegna-v1"
AGENTE = "Mozilla/5.0 (compatible; RassegnaPopVault/1.0; +https://popvault.it)"

# ---------------------------------------------------------------- lettura feed

def leggi_fonte(fonte):
    try:
        r = requests.get(fonte["url"], headers={"User-Agent": AGENTE}, timeout=25)
        r.raise_for_status()
        feed = feedparser.parse(r.content)
        if not feed.entries and feed.bozo:
            raise ValueError("feed non leggibile")
        return fonte, feed.entries, None
    except Exception as e:  # una fonte giù non deve fermare la rassegna
        return fonte, [], str(e)[:120] or "errore"


def testo_pulito(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def senza_firma(s):
    """Toglie le frasi automatiche dei feed ("The post ... appeared first on ...", "Read more")."""
    s = re.sub(r"\s*The post .{0,300}? appeared first on .{0,80}$", "", s)
    s = re.sub(r"\s*(Continue reading|Read more|Read the full article).{0,80}$", "", s, flags=re.I)
    return s.strip()


def accorcia(s, n=220):
    if len(s) <= n:
        return s
    taglio = s[:n].rsplit(" ", 1)[0].rstrip(",;:.-–—")
    return taglio + "…"


def immagine(e):
    for chiave in ("media_content", "media_thumbnail"):
        for m in e.get(chiave) or []:
            u = m.get("url")
            if u and (m.get("medium") in (None, "image") or chiave == "media_thumbnail"):
                return u
    for l in e.get("links") or []:
        if l.get("rel") == "enclosure" and str(l.get("type", "")).startswith("image"):
            return l.get("href")
    corpo = " ".join(c.get("value", "") for c in e.get("content") or []) + (e.get("summary") or "")
    m = re.search(r"<img[^>]+src=[\"']([^\"']+)", corpo)
    return html.unescape(m.group(1)) if m else None


def data_di(e):
    for chiave in ("published_parsed", "updated_parsed"):
        t = e.get(chiave)
        if t:
            return int(calendar.timegm(t))
    return None

# ------------------------------------------------------- sezione di un articolo

# Parole che, nell'indirizzo o nelle categorie, dicono la sezione. Si guardano
# anche i pezzi dei nomi composti: "fantasy-movies" conta come "movies".
INDIZI = {
    "serie-tv": {"tv", "television", "series", "shows", "streaming"},
    "film": {"movies", "movie", "film", "films", "cinema", "box-office"},
    "fumetti": {"comics", "comic", "graphic-novels"},
    "anime-manga": {"anime", "manga"},
    "videogiochi": {"games", "gaming", "videogames", "video-games", "playstation", "xbox", "nintendo",
                    "esports", "ps5", "switch"},
    "tecnologia": {"tech", "technology", "gadgets", "hardware", "apple", "ai", "science", "phones"},
    "giochi-da-tavolo": {"tabletop", "board-games", "boardgames", "warhammer", "dnd", "rpg",
                         "miniatures", "dungeons-dragons"},
}
# Per le fonti miste, articoli su argomenti che la rassegna non copre.
FUORI = {"music", "politics", "sports", "sport", "lifestyle", "fashion", "style", "real-estate",
         "business", "awards-circuit", "obituaries", "theater", "legal", "food", "deals",
         "pop-culture", "collectibles", "toys"}


def norma(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def indizi(etichetta):
    """Le sezioni suggerite da un pezzo di indirizzo o da una categoria."""
    trovate = set()
    pezzi = {etichetta, *etichetta.split("-")}
    for sez, parole in INDIZI.items():
        if pezzi & parole:
            trovate.add(sez)
    return trovate


def sezione_di(fonte, link, categorie):
    """Ritorna (sezione, quanto è sicura): 2 se lo dice l'indirizzo o la categoria,
    1 se è la sezione abituale della fonte."""
    if not fonte.get("mista"):
        return fonte["sezione"], 1
    percorso = re.sub(r"^https?://[^/]+", "", link or "").lower()
    pezzi = [p for p in re.split(r"[/?#]", percorso) if p][:-1]
    if any(p in FUORI for p in pezzi[:2]):
        return None, 0
    punti = Counter()
    for p in pezzi:
        for sez in indizi(p):
            punti[sez] += 3
    for c in categorie:
        for sez in indizi(norma(c)):
            punti[sez] += 1
    if punti:
        return punti.most_common(1)[0][0], 2
    return fonte["sezione"], 1

# ------------------------------------------------------------ stessa notizia

VUOTE = set("""
a an the and or but if of to in on at by for with from into onto over under about as is are was were be been being
it its it's this that these those his her their our your my he she they we you i me him them who whom whose which what
when where why how all any both each few more most other some such no nor not only own same so than too very can will
just should now up down out off again further then once here there also new news first look looks reveals revealed reveal
says said report reports reportedly official officially gets get got may might could would after before amid during
while just shows show showing watch exclusive update updates confirms confirmed announces announced announcement
details detail everything know need release date dates returns return coming finally gives give review reviews
best top ranked ranking every one two three way like big why
""".split())


def parole(titolo):
    t = re.sub(r"['’ʼ]s\b", "", titolo)
    t = re.sub(r"['’ʼ]", "", t)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    toks = re.findall(r"[a-z0-9]+", t)
    return [w for w in toks if w not in VUOTE and (len(w) >= 3 or (w.isdigit() and len(w) == 4))]


def raggruppa(articoli):
    """Mette insieme gli articoli sulla stessa notizia. Ritorna liste di articoli."""
    df = Counter()
    for a in articoli:
        a["parole"] = set(parole(a["titolo"]))
        df.update(a["parole"])
    n = max(len(articoli), 1)
    idf = {w: math.log(1 + n / c) for w, c in df.items()}
    peso = lambda ws: sum(idf[w] for w in ws)

    gruppi = []  # ciascuno: {"art": [...], "conta": Counter}
    for a in sorted(articoli, key=lambda x: x["data"]):
        if not a["parole"]:
            gruppi.append({"art": [a], "conta": Counter()})
            continue
        migliore, punteggio = None, 0
        for g in gruppi:
            if not g["conta"]:
                continue
            soglia = max(1, len(g["art"]) / 2)
            centro = {w for w, c in g["conta"].items() if c >= soglia}
            comuni = a["parole"] & centro
            if len(comuni) < 2:
                continue
            s = peso(comuni) / max(1e-9, min(peso(a["parole"]), peso(centro)))
            for m in g["art"]:  # oppure molto simile a uno degli articoli già dentro
                c2 = a["parole"] & m["parole"]
                if len(c2) >= 3:
                    s = max(s, peso(c2) / max(1e-9, min(peso(a["parole"]), peso(m["parole"]))))
            rare = [w for w in comuni if df[w] <= max(3, n * 0.02)]
            if s >= 0.5 and rare and s > punteggio:
                migliore, punteggio = g, s
        if migliore is None:
            migliore = {"art": [], "conta": Counter()}
            gruppi.append(migliore)
        migliore["art"].append(a)
        migliore["conta"].update(a["parole"])
    return [g["art"] for g in gruppi]


def id_di(link):
    return hashlib.sha1(link.encode()).hexdigest()[:16]


def notizia(gruppo):
    primo = gruppo[0]  # il più vecchio: chi l'ha data per primo
    fonti, viste = [], set()
    for a in gruppo:
        if a["fonte"] in viste:
            continue
        viste.add(a["fonte"])
        fonti.append({"nome": a["fonte"], "link": a["link"], "id": a["id"]})
    img, viste_img = [], set()
    for a in gruppo:
        if a["img"] and a["img"] not in viste_img and len(img) < 4:
            viste_img.add(a["img"])
            img.append({"url": a["img"], "fonte": a["fonte"]})
    voti = Counter()
    for a in gruppo:
        voti[a["sezione"]] += a["certezza"]
    sez = voti.most_common(1)[0][0]
    return {
        "id": primo["id"], "titolo": primo["titolo"], "link": primo["link"],
        "sommario": next((a["sommario"] for a in gruppo if a["sommario"]), ""),
        "fonti": fonti, "data": max(a["data"] for a in gruppo), "img": img, "_sez": sez,
        "_parole": [parole(a["titolo"]) for a in gruppo], "_titoli": [a["titolo"] for a in gruppo],
    }

# ------------------------------------------------------- argomenti di sezione

GENERICHE = {"trailer", "season", "movie", "film", "series", "game", "games", "episode", "finale",
             "cast", "sequel", "netflix", "disney", "marvel", "star", "box", "office", "edition",
             "switch", "playstation", "xbox", "steam", "deal", "deals", "sale", "price", "apple",
             "update", "patch", "version", "anime", "manga", "comic", "comics", "issue", "part",
             "years", "later", "getting", "hit", "boss", "releases", "player", "count", "mode", "app",
             "achievement", "thoughts", "critics", "fans", "actor", "voice", "teaser", "streaming",
             "horror", "thriller", "christmas", "holiday", "gift", "gifts", "guide", "explained",
             "ending", "director", "stars", "show", "shows", "tv", "debut", "premiere",
             "january", "february", "march", "april", "june", "july", "august", "september",
             "october", "november", "december", "launches", "launch", "next", "year", "extra", "plus",
             "low", "effort", "online", "remake", "dlc", "trailers", "fan", "worst", "trophy"}


def argomenti(notizie):
    """Notizie diverse sullo stesso argomento (es. due notizie su Avengers: Doomsday)."""
    coppie = defaultdict(set)
    for i, n in enumerate(notizie):
        for ws in n["_parole"]:
            for a, b in zip(ws, ws[1:]):
                if a in GENERICHE or b in GENERICHE or a.isdigit() or b.isdigit():
                    continue
                coppie[(a, b)].add(i)
    scelte = sorted(((len(v), k) for k, v in coppie.items() if len(v) >= 2), reverse=True)
    elenco, assegnate = [], {}
    for _, (a, b) in scelte:
        membri = [i for i in coppie[(a, b)] if i not in assegnate]
        if len(membri) < 2:
            continue
        nome = nome_argomento(a, b, [notizie[i]["_titoli"] for i in membri])
        for i in membri:
            assegnate[i] = len(elenco)
        elenco.append({"nome": nome})
    for i, k in assegnate.items():
        notizie[i]["arg"] = k
    return elenco


def nome_argomento(a, b, titoli):
    """Il nome dell'argomento come compare nei titoli, allargato ai nomi propri vicini
    (es. "theft auto" diventa "Grand Theft Auto")."""
    nucleo = re.compile(rf"\b{a}(?:['’ʼ]?s)?[\W_]+(?:\w{{1,4}}[\W_]+){{0,2}}?{b}(?:['’ʼ]s)?\b", re.I)
    grande = re.compile(r"[A-Z0-9][\w'’ʼ.&-]*$")
    conta = Counter()
    for gruppo in titoli:
        for t in gruppo:
            t = t.replace("‘", "").replace("“", "").replace("”", "").replace('"', "")
            m = nucleo.search(t)
            if not m:
                continue
            prima, dopo = t[:m.start()].split(), t[m.end():].split()
            sinistra = []
            for w in reversed(prima[-2:]):
                if not grande.match(w) or norma(w) in VUOTE or re.search(r"[:,;!?–—'’]$", w):
                    break
                sinistra.insert(0, w)
            destra = []
            if not re.search(r"['’ʼ]s$|[:,;!?]$", m.group(0)):
                for w in dopo[:2]:
                    pulita = w.rstrip(":,;!?–—")
                    if not grande.match(pulita) or norma(pulita) in VUOTE:
                        break
                    destra.append(re.sub(r"['’ʼ]s$", "", pulita))
                    if pulita != w or re.search(r"['’ʼ]s$", pulita):
                        break
            centro = re.sub(r"['’ʼ]s$", "", m.group(0))
            for x in range(len(sinistra) + 1):
                for y in range(len(destra) + 1):
                    conta[" ".join(sinistra[x:] + [centro] + destra[:y])] += 1
    if not conta:
        return f"{a} {b}".title()
    return max(conta, key=lambda f: (conta[f], len(f)))


# ------------------------------------------------------------------ pagina

def accesso(password):
    if not password:
        return None
    bits = hashlib.pbkdf2_hmac("sha256", password.encode(), SALE.encode(), 200_000, 48).hex()
    return {"sale": SALE, "verifica": bits[:32]}


def main():
    cfg = json.loads((QUI / "fonti.json").read_text(encoding="utf-8"))
    ora = int(time.time())
    limite = ora - FINESTRA_ORE * 3600
    articoli, stato_fonti = [], []

    with ThreadPoolExecutor(12) as ex:
        for fonte, voci, errore in ex.map(leggi_fonte, cfg["fonti"]):
            stato_fonti.append({"nome": fonte["nome"], "voci": len(voci), "errore": errore})
            for e in voci:
                link = e.get("link")
                titolo = testo_pulito(e.get("title"))
                data = data_di(e) or ora
                if not link or not titolo or data < limite:
                    continue
                cat = [t.get("term", "") for t in e.get("tags") or []]
                sez, certezza = sezione_di(fonte, link, cat)
                if not sez:
                    continue
                articoli.append({
                    "id": id_di(link), "fonte": fonte["nome"], "link": link, "titolo": titolo,
                    "sommario": accorcia(senza_firma(testo_pulito(e.get("summary")))), "data": min(data, ora),
                    "img": immagine(e), "sezione": sez, "certezza": certezza,
                })

    # niente doppioni dello stesso indirizzo
    unici = {}
    for a in articoli:
        unici.setdefault(a["link"], a)
    gruppi = raggruppa(list(unici.values()))
    tutte = [notizia(g) for g in gruppi]

    sezioni = []
    for s in cfg["sezioni"]:
        mie = [n for n in tutte if n.get("_sez") == s["slug"]]
        mie.sort(key=lambda n: (len(n["fonti"]), n["data"]), reverse=True)
        arg = argomenti(mie)
        for n in mie:
            for k in ("_sez", "_parole", "_titoli"):
                n.pop(k, None)
        sezioni.append({**s, "top": mie[:TOP], "altre": mie[TOP:TOP + ALTRE],
                        "resto": mie[TOP + ALTRE:], "argomenti": arg, "totale": len(mie)})

    dati = {"aggiornato": ora, "ore": FINESTRA_ORE, "sezioni": sezioni,
            "fonti": sorted(stato_fonti, key=lambda f: f["nome"].lower())}
    config = {"accesso": accesso(os.environ.get("RASSEGNA_PASSWORD", "").strip()),
              "db": os.environ.get("FIREBASE_URL", "").strip().rstrip("/")}

    USCITA.mkdir(exist_ok=True)
    modello = (QUI / "modello.html").read_text(encoding="utf-8")
    sicuro = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
    pagina = modello.replace("/*DATI*/null", sicuro(dati)).replace("/*CONFIG*/null", sicuro(config))
    (USCITA / "index.html").write_text(pagina, encoding="utf-8")
    (USCITA / "versione.json").write_text(json.dumps({"aggiornato": ora}), encoding="utf-8")

    giu = [f["nome"] for f in stato_fonti if f["errore"]]
    print(f"{len(unici)} articoli, {len(tutte)} notizie, {len(stato_fonti) - len(giu)} fonti lette"
          + (f", non raggiunte: {', '.join(giu)}" if giu else ""))
    for s in sezioni:
        print(f"  {s['nome']}: {s['totale']} notizie, {len(s['argomenti'])} argomenti")
    return 0


if __name__ == "__main__":
    sys.exit(main())
