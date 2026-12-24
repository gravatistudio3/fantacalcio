"""Punteggi, forma, formazione consigliata, avvisi. Usa solo voti e risultati veri caricati."""
from itertools import combinations
import calendario as cal_
from voti import norma

STATI = ["Automatico", "Titolare", "In dubbio", "Panchina", "Infortunato", "Squalificato"]
PROB = {"Titolare": 1.0, "In dubbio": .6, "Panchina": .3, "Infortunato": 0.0, "Squalificato": 0.0}
SOGLIE_GIALLI = {5, 10, 14, 17, 19}


def fantavoto(riga, regole):
    if riga is None or riga["v"] is None:
        return None
    t = riga["v"] + regole["gol"][riga["r"]] * riga.get("gol", 0)
    for k, v in regole.items():
        if k not in ("gol", "porta_inviolata"):
            t += v * riga.get(k, 0)
    if riga["r"] == "P" and not riga.get("gol_subito"):
        t += regole["porta_inviolata"]
    return round(t, 2)


class Dati:
    def __init__(self, voti, cal):
        self.cal, self.giornate = cal or {}, sorted(int(g) for g in (voti or {}))
        self.per_nome, self.squadre_giornata, self.rigori = {}, {}, {}
        for g in self.giornate:
            for r in voti[str(g)]:
                self.per_nome.setdefault((norma(r["n"]), r["r"]), {}).setdefault(g, []).append(r)
                sq = norma(r["s"])
                self.squadre_giornata.setdefault(g, set()).add(sq)
                self.rigori[sq] = self.rigori.get(sq, 0) + self.tiri(r)
        self.medie, self.media_lega = cal_.medie_gol(self.cal)
        self._base = {}

    @staticmethod
    def tiri(r):
        return r.get("rigore_segnato", 0) + r.get("rigore_sbagliato", 0)

    def righe(self, p):
        """giornata -> riga dei voti. Con due omonimi sceglie quello della stessa squadra."""
        out = {}
        for g, rr in self.per_nome.get((norma(p["nome"]), p["ruolo"]), {}).items():
            out[g] = rr[0] if len(rr) == 1 else next((r for r in rr if norma(r["s"]) == norma(p["squadra"])), rr[0])
        return out

    def serie(self, p, regole):
        return [(g, fantavoto(r, regole), r) for g, r in sorted(self.righe(p).items()) if r["v"] is not None]

    def media_ruolo(self, ruolo, regole):
        k = (ruolo, id(regole))
        if k not in self._base:
            v = [fantavoto(r, regole) for (n, ru), gg in self.per_nome.items() if ru == ruolo for rr in gg.values() for r in rr if r["v"] is not None]
            self._base[k] = sum(v) / len(v) if v else 6.0
        return self._base[k]

    def rigorista(self, p):
        """(calciati da lui, calciati dalla squadra) contando segnati e sbagliati."""
        suoi = sum(self.tiri(r) for r in self.righe(p).values() if norma(r["s"]) == norma(p["squadra"]))
        tutti = self.rigori.get(norma(p["squadra"]), 0)
        return int(suoi), int(tutti)


def media(x):
    return sum(x) / len(x) if x else None


def forma(serie):
    fv = [s[1] for s in serie]
    n = len(fv)
    if n < 4:
        return {"n": n, "media": media(fv), "ultime": media(fv), "delta": 0, "trend": "Pochi dati"}
    k = 5 if n >= 8 else max(2, n // 2)
    m, u = media(fv), media(fv[-k:])
    d = u - m
    return {"n": n, "media": m, "ultime": u, "delta": d, "trend": "In crescita" if d >= .3 else "In calo" if d <= -.3 else "Stabile"}


def stato_salvato(stati, nome, giornata):
    s = (stati or {}).get(norma(nome))
    if s and (s["giornata"] == giornata or (s["stato"] == "Infortunato" and (giornata or 0) >= (s["giornata"] or 0))):
        return s["stato"]
    return "Automatico"


def analizza(p, dati, regole, giornata, stati):
    serie = dati.serie(p, regole)
    f = forma(serie)
    righe = dati.righe(p)
    avvisi, motivi = [], []
    base = dati.media_ruolo(p["ruolo"], regole)
    grezza = base if not f["n"] else .45 * f["media"] + .55 * f["ultime"]
    atteso = (f["n"] * grezza + 3 * base) / (f["n"] + 3)
    voto_base = (sum(s[2]["v"] for s in serie) + 18) / (len(serie) + 3)

    # presenza: quante delle ultime 5 giornate ha preso voto
    ult = [g for g in dati.giornate if norma(p["squadra"]) in dati.squadre_giornata[g] or g in righe][-5:]
    prob = sum(1 for g in ult if g in righe and righe[g]["v"] is not None) / len(ult) if ult else .5
    if ult and prob <= .4:
        avvisi.append(f"Ha preso voto solo in {round(prob*len(ult))} delle ultime {len(ult)} giornate")

    gol = 0
    for g in reversed(dati.giornate):
        r = righe.get(g)
        if r is None or r["v"] is None:
            continue
        if r.get("gol", 0) + r.get("rigore_segnato", 0) > 0:
            gol += 1
        else:
            break
    if gol >= 2:
        motivi.append(f"a segno da {gol} partite di fila")
    if f["trend"] in ("In crescita", "In calo"):
        motivi.append(f"{f['trend'].lower()} ({f['delta']:+.1f} sulla media)".replace(".", ","))

    m = cal_.partita(dati.cal, giornata, p["squadra"]) if giornata else None
    avversario = None
    if m:
        casa = m["casa"] == p["squadra"]
        altra = m["fuori"] if casa else m["casa"]
        avversario = f"{altra} ({'casa' if casa else 'fuori'})"
        atteso += .15 if casa else -.1
        if altra in dati.medie:
            fatti, subiti = dati.medie[altra]
            if p["ruolo"] in "AC":
                d = subiti - dati.media_lega
                atteso += d * (.6 if p["ruolo"] == "A" else .35)
                if abs(d) >= .35:
                    motivi.append(f"{altra} subisce {'molto' if d > 0 else 'poco'} ({subiti:.1f} gol a partita)".replace(".", ","))
            else:
                d = fatti - dati.media_lega
                atteso -= d * (.7 if p["ruolo"] == "P" else .2)
                if abs(d) >= .35:
                    motivi.append(f"{altra} segna {'molto' if d > 0 else 'poco'} ({fatti:.1f} gol a partita)".replace(".", ","))
        if m["stato"] == "POSTPONED":
            avvisi.append("Partita rinviata")
        coppa = cal_.coppa_vicina(dati.cal, p["squadra"], cal_.quando(m))
        if coppa:
            prob *= .92
            avvisi.append(("Champions giocata il " if coppa[0] == "prima" else "Champions in arrivo il ") + coppa[1].strftime("%d/%m")
                          + ": potrebbe riposare o entrare nel secondo tempo")
    suoi, tutti = dati.rigorista(p)
    if suoi >= 1 and suoi / tutti >= .5:
        atteso += .2
        motivi.append(f"rigorista ({suoi} su {tutti} della squadra)")

    # cartellini: valgono solo se i voti sono aggiornati alla giornata precedente
    stato = stato_salvato(stati, p["nome"], giornata)
    fermo = False
    if giornata and dati.giornate and dati.giornate[-1] == giornata - 1:
        gialli = sum(int(r.get("ammonizione", 0)) for r in righe.values())
        ultima = righe.get(giornata - 1, {})
        if ultima.get("espulsione"):
            fermo = True; avvisi.append("Espulso nell'ultima giornata: probabile squalifica")
        elif ultima.get("ammonizione") and gialli in SOGLIE_GIALLI:
            fermo = True; avvisi.append(f"{gialli} ammonizioni: probabile squalifica")
        elif gialli + 1 in SOGLIE_GIALLI:
            avvisi.append(f"Diffidato ({gialli} ammonizioni)")
    if stato != "Automatico":
        prob = PROB[stato]
        if stato != "Titolare":
            avvisi.insert(0, f"{stato} (segnato da te)")
    elif fermo:
        prob = 0
    return {**p, "forma": f, "serie": serie, "atteso": atteso, "voto_atteso": voto_base, "prob": prob, "stato": stato,
            "valore": atteso - 2 * (1 - prob) if prob > 0 else -10, "avversario": avversario, "avvisi": avvisi, "motivi": motivi}


def modificatore(voto_portiere, voti_difensori, regola):
    if not regola or voto_portiere is None or len(voti_difensori) < regola["min_difensori"]:
        return 0
    m = media([voto_portiere] + sorted(voti_difensori, reverse=True)[:regola["migliori_difensori"]])
    return next((b for s, b in regola["soglie"] if m >= s), 0)


def consiglia(giocatori, moduli, regola_mod, modulo=None):
    """Migliore undici per somma dei valori; None se la rosa non basta per nessun modulo."""
    per = {r: sorted((g for g in giocatori if g["ruolo"] == r), key=lambda g: -g["valore"]) for r in "PDCA"}
    scelte = []
    for m in ([modulo] if modulo else moduli):
        n = {"P": 1, "D": int(m[0]), "C": int(m[1]), "A": int(m[2])}
        if any(len(per[r]) < n[r] for r in n):
            continue
        undici = [g for r in "PDCA" for g in per[r][:n[r]]]
        extra = modificatore(undici[0]["voto_atteso"], [g["voto_atteso"] for g in undici if g["ruolo"] == "D"], regola_mod)
        scelte.append((sum(g["valore"] for g in undici) + extra, m, undici))
    if not scelte:
        return None
    _, m, undici = max(scelte, key=lambda x: x[0])
    return {"modulo": m, "titolari": [g["nome"] for g in undici], "panchina": panchina(giocatori, [g["nome"] for g in undici])}


def panchina(giocatori, titolari):
    fuori = [g for g in giocatori if g["nome"] not in titolari]
    return [g["nome"] for r in "PDCA" for g in sorted((x for x in fuori if x["ruolo"] == r), key=lambda x: -x["valore"])]


def punteggio(formazione, rosa, dati, squadra, giornata):
    """Punteggio vero di una formazione schierata, con cambi ruolo per ruolo."""
    reg, ruolo = squadra["regole"], {p["nome"]: p for p in rosa}
    def riga(n):
        return dati.righe(ruolo[n]).get(giornata) if n in ruolo else None
    usati, campo, cambi = set(), [], []
    for n in formazione["titolari"]:
        r = riga(n)
        if r is None or r["v"] is None:
            sost = None
            if n in ruolo and len(cambi) < squadra["max_sostituzioni"]:
                sost = next((b for b in formazione["panchina"] if b not in usati and b in ruolo and ruolo[b]["ruolo"] == ruolo[n]["ruolo"]
                             and riga(b) and riga(b)["v"] is not None), None)
            if sost:
                usati.add(sost); cambi.append((n, sost)); campo.append((sost, riga(sost)))
            continue
        campo.append((n, r))
    fv = [(n, r, fantavoto(r, reg)) for n, r in campo]
    port = next((r["v"] for _, r in campo if r["r"] == "P"), None)
    mod = modificatore(port, [r["v"] for _, r in campo if r["r"] == "D"], squadra["modificatore_difesa"])
    return {"totale": round(sum(x[2] for x in fv) + mod, 2), "giocatori": fv, "cambi": cambi, "modificatore": mod, "in_campo": len(fv)}


def migliore_possibile(rosa, dati, squadra, giornata, moduli):
    reg, per = squadra["regole"], {r: [] for r in "PDCA"}
    for p in rosa:
        r = dati.righe(p).get(giornata)
        if r and r["v"] is not None:
            per[p["ruolo"]].append((fantavoto(r, reg), r["v"], p["nome"]))
    for r in per:
        per[r].sort(reverse=True)
    top = None
    for m in moduli:
        d, c, a = map(int, m)
        if not per["P"] or len(per["D"]) < d or len(per["C"]) < c or len(per["A"]) < a:
            continue
        resto = per["C"][:c] + per["A"][:a]
        for po in per["P"]:
            for dd in combinations(per["D"], d):
                t = po[0] + sum(x[0] for x in dd) + sum(x[0] for x in resto) + modificatore(po[1], [x[1] for x in dd], squadra["modificatore_difesa"])
                if top is None or t > top["totale"]:
                    top = {"totale": round(t, 2), "modulo": m, "titolari": [x[2] for x in (po, *dd, *resto)]}
    return top


def mercato(dati, rosa, regole, giornata, occupati, quanti=8):
    miei, presi = {norma(p["nome"]) for p in rosa}, {norma(x) for x in occupati}
    out = {r: [] for r in "PDCA"}
    recenti = set(dati.giornate[-3:])
    for (n, r), gg in dati.per_nome.items():
        if n in miei or n in presi or not recenti & set(gg):
            continue
        ult = gg[max(gg)][0]
        a = analizza({"nome": ult["n"], "squadra": ult["s"], "ruolo": r}, dati, regole, giornata, {})
        if a["forma"]["n"] >= min(4, len(dati.giornate)):
            out[r].append(a)
    return {r: sorted(v, key=lambda a: -a["valore"])[:quanti] for r, v in out.items()}


def resoconto(nome, giocatori, cons, giornata, inizio):
    per = {g["nome"]: g for g in giocatori}
    t = [f"{nome} - giornata {giornata}", f"Prima partita con un tuo giocatore: {inizio:%d/%m alle %H:%M}", "", f"Modulo consigliato: {'-'.join(cons['modulo'])}"]
    for n in cons["titolari"]:
        g = per[n]
        t.append(f"{g['ruolo']}  {n} - {g['avversario'] or 'avversario non disponibile'}" + (f" - {', '.join(g['motivi'])}" if g["motivi"] else ""))
    t += ["", "Panchina: " + ", ".join(cons["panchina"])]
    av = [f"- {g['nome']}: {'; '.join(g['avvisi'])}" for g in giocatori if g["avvisi"]]
    return "\n".join(t + (["", "Avvisi:"] + av if av else []))
