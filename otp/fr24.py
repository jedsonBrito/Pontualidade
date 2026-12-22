"""Cliente mínimo da API do Flightradar24 (endpoint Flight Summary light + Usage)."""
from __future__ import annotations

import time
from datetime import datetime, timezone

import requests

BASE_URL = "https://fr24api.flightradar24.com/api"


class SemCreditos(Exception):
    pass


class FR24:
    def __init__(self, token: str, base_url: str = BASE_URL, intervalo_s: float = 6.5):
        # Explorer: 10 consultas/minuto -> 1 a cada 6,5 s com folga
        self.base_url = base_url.rstrip("/")
        self.intervalo_s = intervalo_s
        self.sessao = requests.Session()
        self.sessao.headers.update({
            "Accept": "application/json",
            "Accept-Version": "v1",
            "Authorization": f"Bearer {token}",
        })
        self._ultima = 0.0
        self._fmt_z = True  # formato de data com 'Z'; alterna automaticamente se a API recusar
        self.chamadas = 0
        self.itens = 0

    def _fmt(self, dt: datetime) -> str:
        s = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        return s + "Z" if self._fmt_z else s

    def _get(self, caminho: str, params: dict) -> dict:
        espera = self.intervalo_s - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)
        for tentativa in range(3):
            self._ultima = time.monotonic()
            r = self.sessao.get(f"{self.base_url}{caminho}", params=params, timeout=30)
            if r.status_code == 429:  # limite por minuto
                time.sleep(15 * (tentativa + 1))
                continue
            if r.status_code == 402 or (r.status_code == 403 and "credit" in r.text.lower()):
                raise SemCreditos(r.text[:200])
            r.raise_for_status()
            return r.json()
        r.raise_for_status()
        return {}

    def resumo_voos(self, inicio: datetime | None = None, fim: datetime | None = None,
                    limite: int = 100, **filtros) -> list[dict]:
        """GET /flight-summary/light. Filtros: flights, flight_ids, airports, callsigns, registrations..."""
        params = {k: (",".join(v) if isinstance(v, (list, tuple, set)) else v)
                  for k, v in filtros.items() if v}
        params["limit"] = limite
        if inicio and fim:
            params["flight_datetime_from"] = self._fmt(inicio)
            params["flight_datetime_to"] = self._fmt(fim)
        try:
            dados = self._get("/flight-summary/light", params)
        except requests.HTTPError as e:
            # Se a API recusar o formato de data, tenta uma vez no outro formato.
            if e.response is not None and e.response.status_code == 400 and inicio and fim:
                self._fmt_z = not self._fmt_z
                params["flight_datetime_from"] = self._fmt(inicio)
                params["flight_datetime_to"] = self._fmt(fim)
                dados = self._get("/flight-summary/light", params)
            else:
                raise
        voos = dados.get("data", []) if isinstance(dados, dict) else []
        self.chamadas += 1
        self.itens += len(voos)
        return voos

    def creditos_30d(self) -> int | None:
        """Créditos consumidos nos últimos 30 dias, segundo a própria API (None se indisponível)."""
        try:
            dados = self._get("/usage", {"period": "30d"})
        except Exception:
            return None
        linhas = dados.get("data", []) if isinstance(dados, dict) else []
        try:
            return int(sum(float(l.get("credits", 0) or 0) for l in linhas))
        except (TypeError, ValueError):
            return None
