import hmac
from datetime import datetime
from html import escape

import pandas as pd
import streamlit as st

import calendario as cal_
import motore as mo
import notizie
from archivio import CONFIG, Archivio, segreto
from voti import leggi_excel, norma

st.set_page_config(page_title="Cemento Armato", page_icon="⚽", layout="centered")
st.markdown("""<style>
.block-container{padding-top:3.2rem;max-width:760px}
.g{display:flex;gap:.7rem;align-items:flex-start;padding:.55rem 0;border-bottom:1px solid #ffffff1c}
.r{flex:0 0 1.7rem;height:1.7rem;border-radius:50%;display:grid;place-items:center;font-weight:700;color:#10201a}
.rP{background:#f2b33d}.rD{background:#7fd35b}.rC{background:#7fb2ff}.rA{background:#ff8f86}
.c{flex:1;min-width:0;line-height:1.35}.c small{color:#b5c8bd;display:block}.c .w{color:#ffcf70}
.v{text-align:right;font-variant-numeric:tabular-nums;line-height:1.3;white-space:nowrap}.v small{color:#b5c8bd;display:block}
</style>""", unsafe_allow_html=True)

password = segreto("PASSWORD")
if password and not st.session_state.get("dentro"):
    st.title("Cemento Armato")
    with st.form("entra"):
        p = st.text_input("Password", type="password")
        if st.form_submit_button("Entra", type="primary", width="stretch"):
            if hmac.compare_digest(p.encode(), password.encode()):
                st.session_state.dentro = True
                st.rerun()
            st.error("Password sbagliata.")
    st.stop()

arc = Archivio()


@st.cache_data(ttl=600, show_spinner="Leggo i dati...")
def leggi(nome):
    return Archivio().leggi(nome)


@st.cache_resource(ttl=600, show_spinner="Faccio i conti...")
def prepara(_voti, _cal, firma):
    return mo.Dati(_voti, _cal)


def salva(nome, funzione, messaggio):
    try:
        arc.modifica(nome, funzione)
    except Exception as e:
        st.error(f"Non salvato: {e}")
        return
    st.cache_data.clear()
    st.session_state.messaggio = messaggio
    st.rerun()


num = lambda x, d=2: "-" if x is None else f"{x:.{d}f}".replace(".", ",")
FRECCIA = {"In crescita": "▲", "In calo": "▼", "Stabile": "=", "Pochi dati": "·"}


def scheda(g, destra=None, dettagli=True):
    f = g["forma"]
    riga = " · ".join(filter(None, [g["avversario"] or g["squadra"]] + (g["motivi"] if dettagli else [])))
    avv = "".join(f"<small class='w'>⚠ {escape(a)}</small>" for a in g["avvisi"]) if dettagli else ""
    destra = destra or f"{FRECCIA[f['trend']]} {num(f['ultime'])}<small>media {num(f['media'])}</small>"
    return (f"<div class='g'><div class='r r{g['ruolo']}'>{g['ruolo']}</div><div class='c'><b>{escape(g['nome'])}</b>"
            f"<small>{escape(riga)}</small>{avv}</div><div class='v'>{destra}</div></div>")


def html(pezzi):
    st.markdown("".join(pezzi), unsafe_allow_html=True)


try:
    voti, cal, rose, stati, formazioni = (leggi(x) for x in ("voti", "calendario", "rose", "stati", "formazioni"))
except Exception as e:
    st.error(f"Non riesco a leggere i dati salvati. {e}")
    st.stop()

st.title("Cemento Armato")
nome = st.segmented_control("Squadra", list(CONFIG["squadre"]), default=list(CONFIG["squadre"])[0], label_visibility="collapsed", required=True)
sq = CONFIG["squadre"][nome]
rosa, regole = rose.get(nome) or sq["rosa"], sq["regole"]
firma = (sum(len(v) for v in voti.values()), hash(str(sorted(voti)) + str([(r["n"], r["v"]) for v in voti.values() for r in v[:40]])), cal.get("aggiornato"))
dati = prepara(voti, cal, firma)

if st.session_state.get("messaggio"):
    st.success(st.session_state.pop("messaggio"))

if st.button("Aggiorna", type="primary", width="stretch", icon=":material/refresh:"):
    try:
        with st.spinner("Scarico calendario e risultati..."):
            nuovo = cal_.scarica()
            arc.modifica("calendario", lambda _: nuovo)
        st.cache_data.clear()
        ora = datetime.now(cal_.ROMA)
        st.session_state.messaggio = f"✅ Aggiornato il {ora:%d/%m} alle {ora:%H:%M}: calendario e risultati."
        st.rerun()
    except Exception as e:
        st.error(f"❌ NON aggiornato. {e}")

finite = {}
for m in cal.get("SA", []):
    finite.setdefault(m["g"], []).append(m["stato"] == "FINISHED")
mancano = [g for g, v in sorted(finite.items()) if g and sum(v) >= 9 and g not in dati.giornate]
if mancano:
    st.warning(f"Mancano i voti della giornata {', '.join(map(str, mancano))}. Caricali nella pagina Dati.")

pagina = st.segmented_control("Pagina", ["Formazione", "Giocatori", "Punteggi", "Mercato", "Dati"], default="Formazione", label_visibility="collapsed", required=True)
prossima = cal_.prossima_giornata(cal) or min((dati.giornate[-1] + 1) if dati.giornate else 1, 38)


def analisi(g):
    return [mo.analizza(p, dati, regole, g, stati.get(nome)) for p in rosa]


if pagina != "Dati" and not voti:
    st.info("Per cominciare apri la pagina Dati e carica i file Excel dei voti.")
    st.stop()

if pagina == "Formazione":
    giornata = st.number_input("Giornata", 1, 38, prossima)
    gio = analisi(giornata)
    per = {g["nome"]: g for g in gio}
    ore = [cal_.quando(m) for m in (cal_.partita(cal, giornata, p["squadra"]) for p in rosa) if m]
    if ore:
        st.caption(f"Prima partita con un tuo giocatore: {min(ore):%d/%m alle %H:%M}")
    else:
        st.caption("Avversari non disponibili: premi Aggiorna.")
    k = f"form|{nome}|{giornata}"
    salvata = formazioni.get(nome, {}).get(str(giornata))
    valida = lambda f: f and len(f["titolari"]) == 11 and set(f["titolari"] + f["panchina"]) == set(per)
    cons = mo.consiglia(gio, CONFIG["moduli"], sq["modificatore_difesa"])
    if not cons:
        st.error("La rosa non ha abbastanza giocatori per nessun modulo. Controllala nella pagina Dati.")
        st.stop()
    if not valida(st.session_state.get(k)):
        st.session_state[k] = salvata if valida(salvata) else cons
        if salvata and not valida(salvata):
            st.warning("La rosa è cambiata: la formazione salvata non vale più, ti ripropongo quella consigliata.")
    form = st.session_state[k]

    st.subheader(f"Modulo {'-'.join(form['modulo'])}")
    if form == salvata:
        st.caption("Questa è la formazione che hai salvato.")
    elif form == cons:
        st.caption("Questa è la formazione consigliata. A destra: media delle ultime partite e media stagionale.")
    else:
        st.caption("Formazione modificata da te, non ancora salvata.")
    html(scheda(per[n]) for n in form["titolari"])

    a, b = st.columns(2)
    if a.button("Salva formazione", type="primary", width="stretch"):
        salva("formazioni", lambda d: {**d, nome: {**d.get(nome, {}), str(giornata): form}}, f"✅ Formazione della giornata {giornata} salvata.")
    if b.button("Torna al consiglio", width="stretch", disabled=form == cons):
        st.session_state[k] = cons
        st.rerun()

    with st.expander("Cambia un giocatore", expanded=False):
        via = st.selectbox("Chi togli", form["titolari"], format_func=lambda n: f"{per[n]['ruolo']}  {n}")
        alt = sorted((g for g in gio if g["ruolo"] == per[via]["ruolo"] and g["nome"] not in form["titolari"]), key=lambda g: -g["valore"])
        if alt:
            st.caption("I sostituti sono in ordine, dal più consigliato.")
            html(scheda(g) for g in alt)
            dentro = st.selectbox("Chi metti", [g["nome"] for g in alt])
            if st.button("Fai il cambio", width="stretch"):
                tit = [dentro if n == via else n for n in form["titolari"]]
                st.session_state[k] = {"modulo": form["modulo"], "titolari": tit, "panchina": mo.panchina(gio, tit)}
                st.rerun()
        else:
            st.write("Non hai altri giocatori in quel ruolo.")

    with st.expander("Cambia modulo"):
        mod = st.selectbox("Modulo", CONFIG["moduli"], index=CONFIG["moduli"].index(form["modulo"]), format_func="-".join)
        if st.button("Usa questo modulo", width="stretch"):
            nuova = mo.consiglia(gio, CONFIG["moduli"], sq["modificatore_difesa"], mod)
            if nuova:
                st.session_state[k] = nuova
                st.rerun()
            st.error("Non hai abbastanza giocatori per questo modulo.")

    with st.expander("Panchina"):
        html(scheda(per[n]) for n in form["panchina"])

    with st.expander("Infortunati, squalificati e titolari"):
        st.caption("Leggi le probabili formazioni e segna qui chi non gioca: il consiglio si ricalcola.")
        st.link_button("Apri le probabili formazioni", "https://www.fantacalcio.it/probabili-formazioni-serie-a", width="stretch")
        ordine = [g["nome"] for g in gio]
        ed = st.data_editor(pd.DataFrame({"Giocatore": ordine, "Stato": [per[n]["stato"] for n in ordine]}), hide_index=True, width="stretch",
                            disabled=["Giocatore"], key=f"stati|{nome}|{giornata}",
                            column_config={"Stato": st.column_config.SelectboxColumn(options=mo.STATI, required=True)})
        if st.button("Salva stati", width="stretch"):
            nuovi = {norma(n): {"stato": s, "giornata": int(giornata)} for n, s in zip(ed["Giocatore"], ed["Stato"]) if s != "Automatico"}
            st.session_state.pop(k, None)
            salva("stati", lambda d: {**d, nome: nuovi}, "✅ Stati salvati.")

    with st.expander("Notizie su infortuni, allenamenti e turnover"):
        st.caption("Titoli degli ultimi 5 giorni. Leggili tu: non cambiano la formazione da soli.")
        if st.button("Cerca le notizie", width="stretch"):
            with st.spinner("Cerco le notizie dei 25 giocatori..."):
                st.session_state[f"news|{nome}"] = notizie.per_rosa(rosa)
        if f"news|{nome}" in st.session_state:
            trovate, errori = st.session_state[f"news|{nome}"]
            html(f"<div class='g'><div class='c'><b>{escape(n)}</b>" + "".join(
                f"<small><span class='w'>{t['tema']}</span> · <a href='{escape(t['link'], quote=True)}' target='_blank'>{escape(t['titolo'])}</a></small>" for t in tt)
                + "</div></div>" for n, tt in trovate.items())
            if errori:
                st.warning(f"La ricerca non è riuscita per {errori} giocatori.")
            elif not trovate:
                st.write("Nessuna notizia trovata.")

elif pagina == "Giocatori":
    gio = sorted(analisi(prossima), key=lambda g: ("PDCA".index(g["ruolo"]), -(g["forma"]["ultime"] or 0)))
    st.caption(f"Voti fino alla giornata {dati.giornate[-1]}. ▲ in crescita, ▼ in calo: ultime partite contro media stagionale.")
    chi = st.selectbox("Apri un giocatore", [g["nome"] for g in gio], index=None, placeholder="Scegli un giocatore")
    if chi:
        g = next(x for x in gio if x["nome"] == chi)
        html([scheda(g)])
        if g["serie"]:
            st.line_chart(pd.DataFrame({"Fantavoto": [s[1] for s in g["serie"]], "Voto": [s[2]["v"] for s in g["serie"]]},
                                       index=pd.Index([s[0] for s in g["serie"]], name="Giornata")), color=["#4fbf7a", "#7fb2ff"], height=240)
            st.dataframe(pd.DataFrame([{"Giornata": x[0], "Voto": x[2]["v"], "Fantavoto": x[1],
                                        "Gol": int(x[2].get("gol", 0) + x[2].get("rigore_segnato", 0)),
                                        "Assist": int(sum(x[2].get(a, 0) for a in ("assist_soft", "assist_standard", "assist_gold"))),
                                        "Gialli": int(x[2].get("ammonizione", 0)), "Rossi": int(x[2].get("espulsione", 0))} for x in reversed(g["serie"])]),
                         hide_index=True, width="stretch")
        else:
            st.write("Non ha ancora preso un voto nelle giornate caricate.")
    html(scheda(g) for g in gio)

elif pagina == "Punteggi":
    mie = formazioni.get(nome, {})
    righe, dettagli = [], {}
    for g in dati.giornate:
        best = mo.migliore_possibile(rosa, dati, sq, g, CONFIG["moduli"])
        f = mie.get(str(g))
        mio = mo.punteggio(f, rosa, dati, sq, g) if f else None
        dettagli[g] = (mio, best)
        righe.append({"Giornata": g, "I tuoi punti": mio and mio["totale"], "Migliore possibile": best and best["totale"]})
    fatti = [(m["totale"], b["totale"]) for m, b in dettagli.values() if m and b]
    if fatti:
        a, b, c = st.columns(3)
        a.metric("Totale", num(sum(x[0] for x in fatti), 1))
        b.metric("Media", num(sum(x[0] for x in fatti) / len(fatti), 1))
        c.metric("Lasciati in panchina", num(sum(x[1] - x[0] for x in fatti), 1))
    else:
        st.info("I tuoi punti compaiono per le giornate in cui salvi la formazione. Qui sotto vedi già la migliore possibile con la rosa di oggi.")
    st.dataframe(pd.DataFrame(righe[::-1]), hide_index=True, width="stretch")
    g = st.selectbox("Dettaglio giornata", dati.giornate[::-1])
    mio, best = dettagli[g]
    if mio:
        st.subheader(f"Giornata {g}: {num(mio['totale'], 1)} punti")
        if best:
            st.write(f"Con la formazione migliore, {'-'.join(best['modulo'])}, potevi fare {num(best['totale'], 1)}.")
        html(f"<div class='g'><div class='r r{r['r']}'>{r['r']}</div><div class='c'><b>{escape(n)}</b></div><div class='v'>{num(fv, 1)}<small>voto {num(r['v'], 1)}</small></div></div>" for n, r, fv in mio["giocatori"])
        for fuori, dentro in mio["cambi"]:
            st.write(f"Cambio: {dentro} per {fuori}")
        if mio["modificatore"]:
            st.write(f"Modificatore difesa: +{mio['modificatore']}")
        if mio["in_campo"] < 11:
            st.warning(f"Hai chiuso in {mio['in_campo']}.")
    if best:
        st.write("Migliore possibile: " + ", ".join(best["titolari"]))

elif pagina == "Mercato":
    occupati = leggi("occupati").get(nome, [])
    trovati = mo.mercato(dati, rosa, regole, prossima, occupati)
    miei = analisi(prossima)
    st.caption("I più in forma fuori dalla tua rosa. Il programma non conosce le rose degli avversari: se uno è già preso, segnalo qui e sparisce.")
    elenco = sorted({g["nome"] for v in trovati.values() for g in v} | set(occupati))
    presi = st.multiselect("Già presi da altri", elenco, default=occupati)
    if st.button("Salva i già presi", width="stretch"):
        salva("occupati", lambda d: {**d, nome: presi}, "✅ Lista aggiornata.")
    for r, titolo in zip("PDCA", ("Portieri", "Difensori", "Centrocampisti", "Attaccanti")):
        st.subheader(titolo)
        mio = sorted((g for g in miei if g["ruolo"] == r), key=lambda g: g["valore"])
        if trovati[r] and mio and trovati[r][0]["valore"] > mio[0]["valore"] + .3:
            st.write(f"Avviso: {trovati[r][0]['nome']} rende più di {mio[0]['nome']}, il tuo meno consigliato nel ruolo.")
        html(scheda(g) for g in trovati[r])

else:
    st.subheader("Voti")
    st.write("Giornate caricate: " + (", ".join(map(str, dati.giornate)) or "nessuna"))
    st.link_button("Apri i voti su Fantacalcio.it", f"https://www.fantacalcio.it/voti-fantacalcio-serie-a/{CONFIG['stagione']}", width="stretch")
    files = st.file_uploader("File Excel dei voti, anche tutti insieme", type="xlsx", accept_multiple_files=True)
    if files:
        pronti = {}
        for i, f in enumerate(files):
            try:
                g, righe, avv = leggi_excel(f.getvalue(), f.name)
            except Exception as e:
                st.error(f"{f.name}: {e}")
                continue
            if g is None:
                g = st.number_input(f"Che giornata è {f.name}?", 1, 38, value=None, key=f"g{i}{f.name}")
            if g is None:
                continue
            if str(g) in pronti:
                st.error(f"{f.name}: la giornata {g} è già in un altro file che hai scelto.")
                continue
            pronti[str(int(g))] = righe
            st.write(f"Giornata {g}: {len(righe)} giocatori, {sum(r['v'] is None for r in righe)} senza voto")
            for a in avv:
                st.warning(a)
        if pronti and st.button(f"Salva {len(pronti)} giornate" if len(pronti) > 1 else "Salva la giornata", type="primary", width="stretch"):
            salva("voti", lambda d: {**d, **pronti}, f"✅ Voti salvati: giornata {', '.join(sorted(pronti, key=int))}.")
    if voti:
        ignoti = [p["nome"] for p in rosa if not dati.righe(p)]
        if ignoti:
            st.caption("Mai trovati nei file voti: " + ", ".join(ignoti) + ". Se hanno giocato, correggi il nome qui sotto come è scritto nel file.")

    st.subheader(f"Rosa di {nome}")
    st.caption("Cambiala dopo il mercato: tocca una cella per correggerla, aggiungi o togli righe.")
    squadre = sorted({p["squadra"] for p in rosa} | {m["casa"] for m in cal.get("SA", [])} | {r["s"] for v in voti.values() for r in v})
    ed = st.data_editor(pd.DataFrame(rosa)[["ruolo", "nome", "squadra"]], hide_index=True, width="stretch", num_rows="dynamic", key=f"rosa|{nome}",
                        column_config={"ruolo": st.column_config.SelectboxColumn("Ruolo", options=list("PDCA"), required=True),
                                       "nome": st.column_config.TextColumn("Nome", required=True),
                                       "squadra": st.column_config.SelectboxColumn("Squadra", options=squadre, required=True)})
    if st.button("Salva la rosa", width="stretch"):
        nuova = [{k: str(v).strip() for k, v in r.items()} for r in ed.dropna().to_dict("records")]
        nomi = [norma(p["nome"]) for p in nuova]
        if len(set(nomi)) != len(nomi):
            st.error("C'è un nome ripetuto.")
        else:
            nuova.sort(key=lambda p: "PDCA".index(p["ruolo"]))
            salva("rose", lambda d: {**d, nome: nuova}, f"✅ Rosa salvata: {len(nuova)} giocatori.")

    ultimo = leggi("resoconti").get(nome)
    if ultimo:
        with st.expander(f"Ultimo resoconto automatico, giornata {ultimo['giornata']}"):
            st.text(ultimo["testo"])
    if not arc.online:
        st.warning("GitHub non è collegato: i dati restano solo su questo dispositivo e online si perderebbero.")
