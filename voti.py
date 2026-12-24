"""Legge il file Excel dei voti di Fantacalcio.it."""
import io, re, unicodedata
from functools import lru_cache
from openpyxl import load_workbook

COLONNE = {"gf": "gol", "gs": "gol_subito", "rp": "rigore_parato", "rs": "rigore_sbagliato", "r-": "rigore_sbagliato",
           "rf": "rigore_segnato", "r+": "rigore_segnato", "au": "autogol", "amm": "ammonizione", "esp": "espulsione",
           "ass": "assist_standard", "asf": "assist_standard", "assoft": "assist_soft", "assgold": "assist_gold",
           "potm": "player_of_the_match", "mvp": "player_of_the_match"}
NOTE = {"cod", "codice", "id", "ruolo", "r", "nome", "voto", "squadra", "fv", "fantavoto"}


@lru_cache(20000)
def norma(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def _testa(s):
    return re.sub(r"[^a-z+-]", "", str(s or "").lower())


def _numero(x):
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


def leggi_excel(contenuto, nome_file=""):
    """Restituisce (giornata o None, righe, avvisi). Voto None = senza voto."""
    try:
        wb = load_workbook(io.BytesIO(contenuto), data_only=True)
    except Exception:
        raise ValueError("non è un file Excel .xlsx leggibile")
    foglio = next((wb[n] for n in wb.sheetnames if norma(n).startswith("fantacalcio")), wb.worksheets[0])
    m = re.search(r"giornata[ _-]*(\d{1,2})", nome_file, re.I)
    giornata = int(m.group(1)) if m else None
    righe, testa, squadra, strane = [], None, None, set()
    for riga in foglio.iter_rows(values_only=True):
        piene = [c for c in riga if c not in (None, "")]
        if not piene:
            continue
        nomi = [_testa(c) for c in riga]
        if "nome" in nomi and "voto" in nomi:
            testa = {n: i for i, n in enumerate(nomi) if n}
            strane |= {n for n in testa if n not in COLONNE and n not in NOTE}
            continue
        if len(piene) == 1:
            t = str(piene[0]).strip()
            m = re.search(r"(\d{1,2})\s*[ªa°^]?\s*giornata|giornata\s*(\d{1,2})", t, re.I)
            if m:
                giornata = giornata or int(m.group(1) or m.group(2))
            elif len(t) < 30:
                squadra = t.title()
            continue
        if not testa:
            continue
        cella = lambda n: riga[testa[n]] if n in testa and testa[n] < len(riga) else None
        ruolo = str(cella("ruolo") or cella("r") or "").strip().upper()
        if ruolo not in ("P", "D", "C", "A") or not cella("nome"):
            continue
        grezzo = str(cella("voto") or "").strip()
        voto = None if "*" in grezzo else _numero(grezzo)   # 6* = senza voto
        p = {"n": str(cella("nome")).strip(), "s": str(cella("squadra") or squadra or "").strip().title(), "r": ruolo, "v": voto}
        for col, chiave in COLONNE.items():
            q = _numero(cella(col)) if col in testa else None
            if q:
                p[chiave] = p.get(chiave, 0) + q
        righe.append(p)
    if len(righe) < 100:
        raise ValueError(f"ho trovato solo {len(righe)} giocatori: non sembra il file voti di una giornata intera")
    if giornata is not None and not 1 <= giornata <= 38:
        giornata = None
    avvisi = [f"Colonne che non conosco: {', '.join(sorted(strane))}"] if strane else []
    return giornata, righe, avvisi
