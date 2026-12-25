"""Supabase e FR24 falsos para testar o coletor e o painel sem rede."""
from __future__ import annotations

import copy
import itertools


class _Resp:
    def __init__(self, data):
        self.data = data


class _Query:
    def __init__(self, db, tabela):
        self.db, self.tabela = db, tabela
        self.filtros, self.op, self.payload, self.opts = [], "select", None, {}
        self._range = None

    # operações
    def select(self, *_a, **_k):
        self.op = "select"; return self
    def insert(self, rows):
        self.op, self.payload = "insert", rows; return self
    def upsert(self, rows, on_conflict="", ignore_duplicates=False):
        self.op, self.payload = "upsert", rows
        self.opts = {"chave": [c.strip() for c in on_conflict.split(",") if c.strip()], "ignorar": ignore_duplicates}
        return self
    def update(self, campos):
        self.op, self.payload = "update", campos; return self
    def delete(self):
        self.op = "delete"; return self

    # filtros
    def _f(self, fn):
        self.filtros.append(fn); return self
    def eq(self, c, v): return self._f(lambda r: r.get(c) == v)
    def neq(self, c, v): return self._f(lambda r: r.get(c) != v)
    def in_(self, c, vs): return self._f(lambda r: r.get(c) in vs)
    def gte(self, c, v): return self._f(lambda r: r.get(c) is not None and str(r[c]) >= str(v))
    def lte(self, c, v): return self._f(lambda r: r.get(c) is not None and str(r[c]) <= str(v))
    def lt(self, c, v): return self._f(lambda r: r.get(c) is not None and str(r[c]) < str(v))
    def order(self, c, desc=False):
        self.opts["ordem"] = (c, desc); return self
    def range(self, a, b):
        self._range = (a, b); return self

    def execute(self):
        linhas = self.db.tabelas.setdefault(self.tabela, [])
        sel = [r for r in linhas if all(f(r) for f in self.filtros)]
        if self.op == "select":
            if "ordem" in self.opts:
                c, d = self.opts["ordem"]; sel = sorted(sel, key=lambda r: r.get(c), reverse=d)
            if self._range:
                sel = sel[self._range[0]:self._range[1] + 1]
            return _Resp(copy.deepcopy(sel))
        if self.op == "update":
            for r in sel: r.update(self.payload)
            return _Resp(copy.deepcopy(sel))
        if self.op == "delete":
            self.db.tabelas[self.tabela] = [r for r in linhas if r not in sel]
            return _Resp(copy.deepcopy(sel))
        rows = self.payload if isinstance(self.payload, list) else [self.payload]
        for row in rows:
            row = dict(row)
            chave = self.opts.get("chave") or self.db.pk.get(self.tabela, [])
            existente = next((r for r in linhas if chave and all(r.get(k) == row.get(k) for k in chave)), None)
            if existente is not None and self.op == "upsert":
                if not self.opts.get("ignorar"):
                    existente.update(row)
                continue
            if self.tabela in self.db.identidade:
                row.setdefault("id", next(self.db.ids))
            for k, v in self.db.padroes.get(self.tabela, {}).items():
                row.setdefault(k, v)
            linhas.append(row)
        return _Resp(rows)


class FakeSupabase:
    def __init__(self):
        self.tabelas = {}
        self.ids = itertools.count(1)
        self.identidade = {"malha", "coleta_log"}
        self.padroes = {"malha": {"status": "programado", "tentativas": 0, "proxima_tentativa": None, "fr24_id": None}}
        self.pk = {"aeroportos": ["iata"], "fr24_bruto": ["fr24_id"], "parametros": ["chave"]}

    def table(self, nome):
        return _Query(self, nome)


class FakeFR24:
    """Devolve voos de uma lista fixa aplicando os mesmos filtros da API."""
    def __init__(self, voos):
        self.voos = voos
        self.chamadas = 0
        self.itens = 0
        self.log = []

    def resumo_voos(self, inicio=None, fim=None, limite=100, **f):
        from otp.matching import normalizar_voo, parse_ts
        res = self.voos
        if f.get("flight_ids"):
            res = [v for v in res if v["fr24_id"] in f["flight_ids"]]
        if inicio and fim:
            res = [v for v in res if inicio <= parse_ts(v["first_seen"]) <= fim]
        if f.get("flights"):
            alvo = {normalizar_voo(x) for x in f["flights"]}
            res = [v for v in res if normalizar_voo(v.get("flight")) in alvo]
        if f.get("airports"):
            d, icao = f["airports"].split(":")
            campo = "dest_icao" if d == "inbound" else "orig_icao"
            res = [v for v in res if v.get(campo) == icao]
        self.chamadas += 1
        self.itens += len(res)
        self.log.append((f, len(res)))
        return copy.deepcopy(res[:limite])

    def creditos_30d(self):
        return None
