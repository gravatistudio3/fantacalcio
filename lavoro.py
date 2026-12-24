"""Lavoro programmato su GitHub: aggiorna il calendario e, il giorno prima, prepara il resoconto."""
from datetime import datetime, timedelta, timezone
import requests
import calendario as c
import motore as mo
from archivio import CONFIG, Archivio, segreto


def telegram(testo):
    tok, chat = segreto("TELEGRAM_TOKEN"), segreto("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return False
    r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", json={"chat_id": chat, "text": testo[:4000]}, timeout=20)
    if r.status_code != 200:   # non stampare l'indirizzo: contiene il token
        raise RuntimeError(f"Telegram ha risposto {r.status_code}")
    return True


def esegui(arc, adesso=None, nuovo_cal=None):
    adesso = adesso or datetime.now(timezone.utc)
    cal = nuovo_cal or c.scarica()
    arc.modifica("calendario", lambda _: cal)
    g = c.prossima_giornata(cal, adesso)
    if not g:
        return "Nessuna giornata in programma."
    voti = arc.leggi("voti")
    if not voti:
        return "Calendario aggiornato. Nessun voto caricato: niente resoconto."
    dati, rose, stati, fatti, esito = mo.Dati(voti, cal), arc.leggi("rose"), arc.leggi("stati"), arc.leggi("resoconti"), []
    for nome, sq in CONFIG["squadre"].items():
        rosa = rose.get(nome) or sq["rosa"]
        ore = [c.quando(m) for m in (c.partita(cal, g, p["squadra"]) for p in rosa) if m and m["stato"] in ("SCHEDULED", "TIMED")]
        if not ore or not timedelta(0) < min(ore) - adesso <= timedelta(hours=27) or fatti.get(nome, {}).get("giornata") == g:
            continue
        gio = [mo.analizza(p, dati, sq["regole"], g, stati.get(nome)) for p in rosa]
        cons = mo.consiglia(gio, CONFIG["moduli"], sq["modificatore_difesa"])
        if not cons:
            continue
        testo = mo.resoconto(nome, gio, cons, g, min(ore))
        if dati.giornate[-1] < g - 1:
            testo += f"\n\nAttenzione: i voti caricati arrivano alla giornata {dati.giornate[-1]}."
        telegram(testo)
        arc.modifica("resoconti", lambda d, n=nome, t=testo: {**d, n: {"giornata": g, "testo": t}})
        esito.append(nome)
    return "Calendario aggiornato. Resoconti: " + (", ".join(esito) or "nessuno da preparare adesso")


if __name__ == "__main__":
    print(esegui(Archivio()))
