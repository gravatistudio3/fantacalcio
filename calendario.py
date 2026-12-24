"""Calendario e risultati di Serie A e Champions da football-data.org (chiave gratuita)."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import requests
from archivio import segreto
from voti import norma

ROMA = ZoneInfo("Europe/Rome")
ALIAS = {"internazionale": "Inter", "inter": "Inter", "hellas": "Verona"}


def squadra_breve(t):
    parole = norma(f"{t.get('shortName') or ''} {t.get('name') or ''}").split()
    for p in parole:
        if p in ALIAS:
            return ALIAS[p]
    nomi = "Atalanta Bologna Cagliari Como Cremonese Empoli Fiorentina Frosinone Genoa Juventus Lazio Lecce Milan Monza Napoli Palermo Parma Pisa Roma Sassuolo Torino Udinese Venezia Verona".split()
    return next((n for n in nomi if n.lower() in parole), t.get("shortName") or t.get("name") or "?")


def scarica():
    chiave = segreto("FOOTBALL_DATA_KEY")
    if not chiave:
        raise RuntimeError("Manca la chiave FOOTBALL_DATA_KEY.")
    fuori = {}
    for comp in ("SA", "CL"):
        r = requests.get(f"https://api.football-data.org/v4/competitions/{comp}/matches",
                         headers={"X-Auth-Token": chiave}, timeout=30)
        if r.status_code in (400, 401, 403):
            raise RuntimeError("football-data.org non accetta la chiave: controlla FOOTBALL_DATA_KEY.")
        if r.status_code == 429:
            raise RuntimeError("Troppe richieste a football-data.org: riprova tra un minuto.")
        r.raise_for_status()
        fuori[comp] = [{"g": m.get("matchday"), "ora": m["utcDate"], "stato": m["status"],
                        "casa": squadra_breve(m["homeTeam"]), "fuori": squadra_breve(m["awayTeam"]),
                        "gc": m["score"]["fullTime"]["home"], "gf": m["score"]["fullTime"]["away"]}
                       for m in r.json()["matches"]]
    if not fuori["SA"]:
        raise RuntimeError("football-data.org ha risposto senza partite.")
    fuori["aggiornato"] = datetime.now(timezone.utc).isoformat()
    return fuori


def quando(m):
    return datetime.fromisoformat(m["ora"].replace("Z", "+00:00")).astimezone(ROMA)


def prossima_giornata(cal, adesso=None):
    adesso = adesso or datetime.now(timezone.utc)
    conta = {}
    for m in cal.get("SA", []):
        if m["stato"] in ("SCHEDULED", "TIMED") and quando(m) > adesso:
            conta.setdefault(m["g"], []).append(quando(m))
    piene = {g: v for g, v in conta.items() if len(v) >= 5} or conta   # i recuperi isolati non contano
    return min(piene, key=lambda g: min(piene[g])) if piene else None


def partita(cal, giornata, squadra):
    return next((m for m in cal.get("SA", []) if m["g"] == giornata and squadra in (m["casa"], m["fuori"])), None)


def giocata(m):
    return m["stato"] == "FINISHED" and m["gc"] is not None


def medie_gol(cal):
    """squadra -> (gol fatti, gol subiti) a partita, più la media del campionato."""
    t = {}
    for m in cal.get("SA", []):
        if giocata(m):
            for s, f, c in ((m["casa"], m["gc"], m["gf"]), (m["fuori"], m["gf"], m["gc"])):
                x = t.setdefault(s, [0, 0, 0]); x[0] += f; x[1] += c; x[2] += 1
    tot = sum(x[2] for x in t.values())
    return {s: (x[0] / x[2], x[1] / x[2]) for s, x in t.items()}, (sum(x[0] for x in t.values()) / tot if tot else 1.3)


def coppa_vicina(cal, squadra, ora):
    for m in cal.get("CL", []):
        if squadra in (m["casa"], m["fuori"]):
            d = quando(m) - ora
            if timedelta(days=-5) <= d < timedelta(0):
                return "prima", quando(m)
            if timedelta(0) < d <= timedelta(days=4):
                return "dopo", quando(m)
    return None
