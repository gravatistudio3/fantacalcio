"""Titoli recenti su un giocatore (Google News). Sono titoli da leggere, non cambiano la formazione da soli."""
import re
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree
import requests

TEMI = [("Infortunio", r"infortun|lesion|\bstop\b|\bko\b|si ferma|stiramento|distorsion"), ("Squalifica", r"squalific|giudice sportivo"),
        ("A parte", r"differenziat|a parte|personalizzat"), ("Allenamento", r"allenament|in gruppo|rifinitura|recuper|convocat"),
        ("Turnover", r"turnover|riposo|panchina|ballottaggio")]


def tema(titolo):
    return next((n for n, r in TEMI if re.search(r, titolo, re.I)), None)


def cerca(p):
    nome = re.sub(r"\s+[A-Z][a-z]?\.([A-Z]\.)?$", "", p["nome"])
    r = requests.get("https://news.google.com/rss/search", timeout=15,
                     params={"q": f'"{nome}" {p["squadra"]} calcio when:5d', "hl": "it", "gl": "IT", "ceid": "IT:it"})
    r.raise_for_status()
    out = []
    for it in ElementTree.fromstring(r.content).iter("item"):
        t, l = it.findtext("title") or "", it.findtext("link") or ""
        if nome.lower() in t.lower() and tema(t) and l.startswith("https://"):
            out.append({"tema": tema(t), "titolo": t, "link": l})
    return out[:3]


def per_rosa(rosa):
    def uno(p):
        try:
            return p["nome"], cerca(p), None
        except Exception as e:
            return p["nome"], [], str(e)
    with ThreadPoolExecutor(5) as ex:
        ris = list(ex.map(uno, rosa))
    return {n: t for n, t, _ in ris if t}, sum(1 for x in ris if x[2])
