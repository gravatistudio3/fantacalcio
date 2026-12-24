"""Salva e legge i dati: sul ramo "dati" di GitHub se c'è il token, altrimenti nella cartella ./dati."""
import base64, json, os, pathlib
import requests

QUI = pathlib.Path(__file__).parent
CONFIG = json.loads((QUI / "config.json").read_text(encoding="utf-8"))
RAMO = "dati"


def segreto(nome):
    if os.environ.get(nome):
        return os.environ[nome].strip()
    try:
        import streamlit as st
        return str(st.secrets.get(nome, "")).strip()
    except Exception:
        return ""


class Archivio:
    def __init__(self):
        self.token, self.repo = segreto("GITHUB_TOKEN"), segreto("GITHUB_REPO")
        self.online = bool(self.token and self.repo)

    def _api(self, metodo, percorso, accept="application/vnd.github+json", **kw):
        return requests.request(metodo, f"https://api.github.com/repos/{self.repo}{percorso}", timeout=25,
                                headers={"Authorization": f"Bearer {self.token}", "Accept": accept}, **kw)

    def leggi(self, nome, vuoto=None):
        vuoto = {} if vuoto is None else vuoto
        if not self.online:
            f = QUI / "dati" / f"{nome}.json"
            return json.loads(f.read_text(encoding="utf-8")) if f.exists() else vuoto
        r = self._api("GET", f"/contents/{nome}.json?ref={RAMO}", "application/vnd.github.raw+json")
        if r.status_code == 404:
            if self._api("GET", "").status_code != 200:
                raise RuntimeError("GitHub non trova il progetto: controlla GITHUB_REPO e il token.")
            return vuoto
        if r.status_code == 401:
            raise RuntimeError("Il token di GitHub non è valido o è scaduto.")
        r.raise_for_status()
        return json.loads(r.content.decode("utf-8"))

    def _crea_ramo(self):
        if self._api("GET", f"/git/ref/heads/{RAMO}").status_code == 200:
            return
        info = self._api("GET", ""); info.raise_for_status()
        base = self._api("GET", f"/git/ref/heads/{info.json()['default_branch']}"); base.raise_for_status()
        r = self._api("POST", "/git/refs", json={"ref": f"refs/heads/{RAMO}", "sha": base.json()["object"]["sha"]})
        if r.status_code in (403, 404):
            raise RuntimeError("Il token di GitHub non può scrivere: serve il permesso Contents, Read and write.")
        r.raise_for_status()

    def modifica(self, nome, funzione):
        """Rilegge il file, applica la funzione e salva. Riprova se qualcun altro ha salvato nel frattempo."""
        if not self.online:
            dati = funzione(self.leggi(nome))
            (QUI / "dati").mkdir(exist_ok=True)
            (QUI / "dati" / f"{nome}.json").write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")
            return dati
        self._crea_ramo()
        for _ in range(4):
            elenco = self._api("GET", f"/contents/?ref={RAMO}"); elenco.raise_for_status()
            sha = next((x["sha"] for x in elenco.json() if x["name"] == f"{nome}.json"), None)
            dati = funzione(self.leggi(nome))
            corpo = {"message": f"Aggiorna {nome}", "branch": RAMO,
                     "content": base64.b64encode(json.dumps(dati, ensure_ascii=False, separators=(",", ":")).encode()).decode()}
            if sha:
                corpo["sha"] = sha
            r = self._api("PUT", f"/contents/{nome}.json", json=corpo)
            if r.status_code in (200, 201):
                return dati
            if r.status_code not in (409, 422):
                raise RuntimeError(f"GitHub non ha salvato {nome} (errore {r.status_code}). Controlla i permessi del token.")
        raise RuntimeError(f"Non sono riuscito a salvare {nome}. Riprova.")
