#!/usr/bin/env python3
"""Gera as páginas estáticas do Brasileirão em Números (para o Google indexar).

Lê data/jogos.csv e escreve, na raiz do repositório:
  classificacao/index.html          lista de temporadas
  classificacao/<ano>/index.html    classificação final (ou atual) de cada temporada
  time/index.html                   lista de times
  time/<time>/index.html            histórico de cada time
  campeoes/index.html               campeões e ranking de títulos
  confrontos/index.html             lista dos clássicos
  confrontos/<a>-x-<b>/index.html   histórico de cada clássico (veja CONFRONTOS abaixo)
  estatico.css                      estilo das páginas acima
  sitemap.xml                       sitemap completo

As regras de punições (PEN), desempates manuais (DESEMPATES) e vagas continentais (VAGAS)
são lidas do próprio app.js, para existir uma única fonte da verdade.
Só usa a biblioteca padrão do Python. Uso: python scripts/gerar_paginas.py [pasta_raiz]
"""
import csv
import functools
import html
import io
import json
import re
import shutil
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

DOMINIO = "https://brasileiraoemnumeros.com.br"
RAIZ = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
NOME_SITE = "Brasileirão em Números"

# Clássicos que ganham página própria. Para incluir outro, basta adicionar aqui
# (nomes como aparecem no CSV, sem se preocupar com acentos/maiúsculas).
GRUPOS_CONFRONTOS = [
    ("Rio de Janeiro", ["Flamengo", "Botafogo", "Fluminense", "Vasco"]),   # todas as combinações
    ("São Paulo", ["Palmeiras", "Corinthians", "Santos", "São Paulo"]),     # todas as combinações
]
PARES_CONFRONTOS = [
    ("Bahia", "Vitória"), ("Athletico-PR", "Coritiba"), ("Fortaleza", "Ceará"),
    ("Grêmio", "Internacional"), ("Atlético-MG", "Cruzeiro"),
]
# apelidos dos clássicos (chave = par ordenado por nome normalizado)
APELIDOS = {
    ("flamengo", "fluminense"): "Fla-Flu",
    ("flamengo", "vasco"): "Clássico dos Milhões",
    ("flamengo", "botafogo"): "Clássico da Rivalidade",
    ("botafogo", "fluminense"): "Clássico Vovô",
    ("botafogo", "vasco"): "Clássico da Amizade",
    ("fluminense", "vasco"): "Clássico dos Gigantes",
    ("corinthians", "palmeiras"): "Derby Paulista",
    ("corinthians", "são paulo"): "Majestoso",
    ("corinthians", "santos"): "Clássico Alvinegro",
    ("palmeiras", "santos"): "Clássico da Saudade",
    ("palmeiras", "são paulo"): "Choque-Rei",
    ("santos", "são paulo"): "San-São",
    ("bahia", "vitória"): "Ba-Vi",
    ("athletico-pr", "coritiba"): "Atletiba",
    ("ceará", "fortaleza"): "Clássico-Rei",
    ("grêmio", "internacional"): "Gre-Nal",
    ("atletico-mg", "cruzeiro"): "Clássico Mineiro",
}

# as chaves de APELIDOS podem ser escritas com acento/hífen: aqui viram a forma normalizada usada na busca
APELIDOS_NK = {tuple(sorted(re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", x.lower()).encode("ascii", "ignore").decode())
                            for x in k)): v for k, v in APELIDOS.items()}

CSP = ("default-src 'self'; script-src 'self' https://gc.zgo.at; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: https://crests.football-data.org https://brasileiraoemnumeros.goatcounter.com; "
       "connect-src 'self' https://brasileiraoemnumeros.goatcounter.com; manifest-src 'self'; worker-src 'self'; "
       "frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
GOATCOUNTER = ('<script data-goatcounter="https://brasileiraoemnumeros.goatcounter.com/count" async '
               'src="https://gc.zgo.at/count.v5.js" crossorigin="anonymous" '
               'integrity="sha384-atnOLvQb9t+jTSipvd75X2yginT4PjVbqDdlJAmxMm+wYElFmeR6EmLP5bYeoRVQ"></script>')

ALIASES = {
    "r": ["rodada", "round"], "d": ["data", "date"],
    "h": ["mandante", "home", "time_mandante"], "a": ["visitante", "away", "time_visitante"],
    "hg": ["mandante_placar", "gols_mandante", "home_goals", "mandante_gols"],
    "ag": ["visitante_placar", "gols_visitante", "away_goals", "visitante_gols"],
    "y": ["ano_campeonato", "ano", "season", "temporada"],
}


# ---------------------------------------------------------------- utilidades
def sem_acento(s):
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()


def nk(s):
    return re.sub(r"[^a-z0-9]", "", sem_acento(s.lower()))


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", sem_acento(s.lower())).strip("-") or "time"


def esc(s):
    return html.escape(str(s), quote=True)


def limpa_nome(s):
    s = unicodedata.normalize("NFC", str(s or ""))
    s = re.sub(r"[^\w .\-]|_", "", s)
    return re.sub(r"\s+", " ", s).strip()[:40]


def dec(x, casas=1):
    return f"{x:.{casas}f}".replace(".", ",")


def plural(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def lista_pt(itens):
    itens = list(itens)
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + " e " + itens[-1]


def ordinal_pos(n):
    return f"{n}º"


# ---------------------------------------------------------------- leitura dos dados
def norm_cab(s):
    return sem_acento(s.strip().lower())


def iso(s):
    s = (s or "").strip()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    return m[0] if m else ""


def ler_jogos(caminho):
    texto = caminho.read_text(encoding="utf-8-sig")
    primeira = texto.split("\n", 1)[0]
    delim = ";" if primeira.count(";") > primeira.count(",") else ","
    leitor = csv.reader(io.StringIO(texto), delimiter=delim)
    linhas = list(leitor)
    cab = [norm_cab(c) for c in linhas[0]]
    ix = {}
    for k, nomes in ALIASES.items():
        ix[k] = next((i for i, c in enumerate(cab) if c in nomes), -1)
    for k in ("r", "d", "h", "a", "hg", "ag"):
        if ix[k] < 0:
            raise SystemExit(f"Coluna não encontrada: {ALIASES[k][0]}")
    jogos = []
    for r in linhas[1:]:
        if len(r) < len(cab) - 2:
            continue
        d = iso(r[ix["d"]])
        try:
            rodada = int(r[ix["r"]])
        except ValueError:
            continue
        if not d or not rodada:
            continue
        ano = 0
        if ix["y"] >= 0:
            try:
                ano = int(r[ix["y"]])
            except ValueError:
                ano = 0
        if not ano:
            ano = int(d[:4])
            if ano == 2021 and int(d[5:7]) <= 2:
                ano = 2020

        def gol(v):
            v = (v or "").strip()
            try:
                return int(v) if v != "" else None
            except ValueError:
                return None

        h, a = limpa_nome(r[ix["h"]]), limpa_nome(r[ix["a"]])
        if not h or not a or h == a:
            continue
        jogos.append({"y": ano, "r": rodada, "d": d, "h": h, "a": a,
                      "hg": gol(r[ix["hg"]]), "ag": gol(r[ix["ag"]])})
    if not jogos:
        raise SystemExit("Nenhum jogo válido em data/jogos.csv")
    return jogos


def ler_regras(app_js):
    """Lê PEN, DESEMPATES e VAGAS do app.js (fonte única das regras)."""
    pen, desempates, vagas = [], [], {}
    if not app_js.exists():
        return pen, desempates, vagas
    t = app_js.read_text(encoding="utf-8")
    m = re.search(r"const PEN=\[(.*?)\];", t, re.S)
    if m:
        for e in re.finditer(r"\{y:(\d+),t:'([^']*)',p:(\d+),r:(\d+),m:'([^']*)'\}", m[1]):
            pen.append({"y": int(e[1]), "t": e[2], "p": int(e[3]), "r": int(e[4]), "m": e[5]})
    m = re.search(r"const DESEMPATES=\[(.*?)\];", t, re.S)
    if m:
        for e in re.finditer(r"\{y:(\d+),a:'([^']*)',b:'([^']*)',m:'([^']*)'\}", m[1]):
            desempates.append({"y": int(e[1]), "a": e[2], "b": e[3], "m": e[4]})
    for e in re.finditer(r"VAGAS\[(\d{4})\]=\{lg:'([^']*)',lp:'([^']*)',sa:'([^']*)'(?:,nota:'([^']*)')?\}", t):
        vagas[int(e[1])] = {"lg": e[2], "lp": e[3], "sa": e[4], "nota": e[5] or ""}
    return pen, desempates, vagas


def pos_set(txt):
    s = set()
    for p in (txt or "").split(","):
        m = re.match(r"^\s*(\d+)(?:\s*-\s*(\d+))?\s*$", p)
        if m:
            s.update(range(int(m[1]), int(m[2] or m[1]) + 1))
    return s


# ---------------------------------------------------------------- cálculo
def tabela(jogos, ano, pen, desempates, lado="t"):
    """Classificação de uma temporada. lado: t (geral), h (casa), a (fora)."""
    T = {}

    def get(n):
        return T.setdefault(n, {"n": n, "P": 0, "J": 0, "V": 0, "E": 0, "D": 0, "GP": 0, "GC": 0, "pen": 0})

    for g in jogos:
        if g["y"] != ano or g["hg"] is None or g["ag"] is None:
            continue
        for n, f, c, s in ((g["h"], g["hg"], g["ag"], "h"), (g["a"], g["ag"], g["hg"], "a")):
            if lado != "t" and lado != s:
                continue
            t = get(n)
            t["J"] += 1
            t["GP"] += f
            t["GC"] += c
            if f > c:
                t["V"] += 1
                t["P"] += 3
            elif f == c:
                t["E"] += 1
                t["P"] += 1
            else:
                t["D"] += 1
    if lado == "t":
        for p in pen:
            if p["y"] == ano:
                for t in T.values():
                    if nk(t["n"]) == nk(p["t"]):
                        t["P"] -= p["p"]
                        t["pen"] += p["p"]
    for t in T.values():
        t["SG"] = t["GP"] - t["GC"]

    def manual(a, b):
        if lado != "t":
            return 0
        for d in desempates:
            if d["y"] == ano:
                A, B = nk(d["a"]), nk(d["b"])
                if nk(a["n"]) == A and nk(b["n"]) == B:
                    return -1
                if nk(a["n"]) == B and nk(b["n"]) == A:
                    return 1
        return 0

    def cmp(a, b):
        for k in ("P", "V", "SG", "GP"):
            if a[k] != b[k]:
                return -1 if a[k] > b[k] else 1
        m = manual(a, b)
        if m:
            return m
        return -1 if a["n"] < b["n"] else (1 if a["n"] > b["n"] else 0)

    rows = sorted(T.values(), key=functools.cmp_to_key(cmp))
    for i, t in enumerate(rows):
        t["pos"] = i + 1
    return rows


def zona(vagas, ano, pos, n):
    v = vagas.get(ano, {"lg": "1-4", "lp": "", "sa": ""})
    if pos in pos_set(v["lg"]):
        return "lg"
    if pos in pos_set(v["lp"]):
        return "lp"
    if pos in pos_set(v["sa"]):
        return "sa"
    return "dn" if pos > n - 4 and n >= 16 else ""


def ap(t):
    return f"{100 * t['P'] / (3 * t['J']):.1f}".replace(".", ",") + "%" if t["J"] else "–"


def sgs(v):
    return f"+{v}" if v > 0 else str(v)


# ---------------------------------------------------------------- HTML
IBCSS = '.ib{display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;padding:0;border-radius:10px;background:#ffffff26;color:#fff!important;border:1px solid #ffffff77;font-size:18px;line-height:1;text-decoration:none!important;cursor:pointer;flex:none;box-sizing:border-box;font-family:inherit;opacity:1!important}.ib:hover{background:#ffffff40}.ib:focus-visible{outline:2px solid #fff;outline-offset:2px}'
CSS = """\
:root{--bg:#eef2ef;--fg:#18221d;--card:#fff;--mut:#5a675f;--line:#e3e9e5;--acc:#0e6f7e;--lg:#dcf5e3;--lp:#e4f1fb;--sa:#fdf3d6;--dn:#fde2e2;color-scheme:light}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--bg:#0f1512;--fg:#e8eeea;--card:#18211d;--mut:#8fa197;--line:#26332d;--acc:#3fbfd4;--lg:#143324;--lp:#12303f;--sa:#3a3114;--dn:#3d1a1a}}
:root[data-theme="dark"]{color-scheme:dark;--bg:#0f1512;--fg:#e8eeea;--card:#18211d;--mut:#8fa197;--line:#26332d;--acc:#3fbfd4;--lg:#143324;--lp:#12303f;--sa:#3a3114;--dn:#3d1a1a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;padding:0 16px 32px}
a{color:var(--acc)}
header{margin:0 -16px 18px;padding:18px 20px;background:linear-gradient(135deg,#0e6f7e,#0b5563 60%,#083c46);color:#fff}
header>div{max-width:1000px;margin:0 auto;display:flex;flex-wrap:wrap;gap:8px 24px;align-items:center;justify-content:space-between}
header a{color:#fff;text-decoration:none}.logo{font-size:20px;font-weight:700;letter-spacing:-.3px}
header nav{display:flex;gap:6px 16px;flex-wrap:wrap;font-size:14px;align-items:center}header nav a{opacity:.9}header nav a:hover{text-decoration:underline}
main{max-width:1000px;margin:0 auto}
.bc{font-size:13px;color:var(--mut);margin:0 0 6px}.bc a{color:var(--mut)}
h1{font-size:28px;line-height:1.2;margin:6px 0 12px;letter-spacing:-.4px}
h2{font-size:20px;margin:26px 0 8px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:14px 0}
.sc{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:7px 8px;text-align:center;border-bottom:1px solid var(--line);white-space:nowrap}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut)}
td.t,th.t{text-align:left}td.t a{color:var(--fg);text-decoration:none;font-weight:600}td.t a:hover{text-decoration:underline}
td.p{font-weight:700}
tr.lg td:first-child{box-shadow:inset 4px 0 #16a34a;background:var(--lg)}tr.lp td:first-child{box-shadow:inset 4px 0 #0ea5e9;background:var(--lp)}
tr.sa td:first-child{box-shadow:inset 4px 0 #eab308;background:var(--sa)}tr.dn td:first-child{box-shadow:inset 4px 0 #dc2626;background:var(--dn)}
.tb{width:18px;height:18px;object-fit:contain;vertical-align:-4px;margin-right:6px}
.leg{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--mut);margin-top:10px}.leg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
.mut{color:var(--mut);font-size:14px}
.cta{display:inline-block;margin:6px 8px 6px 0;padding:10px 16px;border-radius:10px;background:var(--acc);color:#fff;text-decoration:none;font-weight:600}
.cta.sec{background:transparent;color:var(--acc);border:1px solid var(--acc)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:8px}
.grid a{display:block;padding:10px;border:1px solid var(--line);border-radius:10px;text-decoration:none;text-align:center;background:var(--card)}
.grid a small{display:block;color:var(--mut)}
.grid.wide{grid-template-columns:repeat(auto-fill,minmax(200px,1fr))}
.pn{display:flex;justify-content:space-between;gap:12px;margin:18px 0;font-size:15px}
footer{max-width:1000px;margin:28px auto 0;padding:16px 0 4px;border-top:1px solid var(--line);text-align:center;color:var(--mut);font-size:13px;line-height:1.7}
footer nav{display:flex;gap:6px 18px;justify-content:center;flex-wrap:wrap;margin-bottom:6px}
"""+IBCSS+"""
@media(max-width:600px){h1{font-size:23px}th,td{padding:6px 5px}}
"""


import hashlib
# número de versão dos arquivos de apoio: muda quando o conteúdo muda e força o navegador a baixar de novo
VER_CSS = hashlib.md5(CSS.encode("utf-8")).hexdigest()[:8]
_tb = RAIZ / "tema-botao.js"
VER_JS = hashlib.md5(_tb.read_bytes()).hexdigest()[:8] if _tb.exists() else "0"


class Pagina:
    def __init__(self, caminho, titulo, descricao, corpo, profundidade, lastmod, prioridade="0.6", freq="weekly"):
        self.caminho = caminho  # ex.: "classificacao/2019/"
        self.titulo = titulo
        self.descricao = descricao
        self.corpo = corpo
        self.prof = profundidade
        self.lastmod = lastmod
        self.prioridade = prioridade
        self.freq = freq

    def html(self):
        base = "../" * self.prof
        url = f"{DOMINIO}/{self.caminho}"
        t, d = esc(self.titulo), esc(self.descricao)
        return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<title>{t}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0e6f7e">
<meta name="description" content="{d}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{NOME_SITE}">
<meta property="og:locale" content="pt_BR">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{DOMINIO}/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{t}">
<meta name="twitter:description" content="{d}">
<meta name="twitter:image" content="{DOMINIO}/og-image.png">
<link rel="icon" href="{base}icons/icon-192.png">
<link rel="stylesheet" href="{base}estatico.css?v={VER_CSS}">
<script src="{base}tema.js"></script>
<script src="{base}tema-botao.js?v={VER_JS}" defer></script>
</head><body>
<header><div><a class="logo" href="{base}">⚽ {NOME_SITE}</a>
<nav aria-label="Seções"><a href="{base}">Aplicativo</a><a href="{base}classificacao/">Classificações</a><a href="{base}time/">Times</a><a href="{base}campeoes/">Campeões</a><a href="{base}confrontos/">Confrontos</a><a class="ib" href="https://www.instagram.com/brasileiraoemnumeros?avpt=bGMxeng1Nm51YWNs" target="_blank" rel="noopener noreferrer me" aria-label="Instagram @brasileiraoemnumeros" title="Instagram @brasileiraoemnumeros"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4.2"/><circle cx="17.3" cy="6.7" r="1.1" fill="currentColor" stroke="none"/></svg></a><button id="thm" type="button" class="ib" aria-label="Alternar entre tema claro e escuro" title="Tema claro / escuro">☀️</button></nav></div></header>
<main>
{self.corpo}
</main>
<footer><nav aria-label="Informações do site"><a href="{base}sobre.html">Sobre</a><a href="{base}privacidade.html">Política de privacidade</a><a href="{base}contato.html">Contato</a></nav>
<div>Football data provided by the <a href="https://www.football-data.org" target="_blank" rel="noopener">Football-Data.org</a> API</div>
<div>Site independente, sem vínculo com a CBF ou com os clubes. © Victor Orrico</div></footer>
{GOATCOUNTER}
</body></html>
"""


def ler_escudos(raiz):
    mapa = {}
    f = raiz / "data" / "escudos.json"
    if f.exists():
        try:
            for k, v in json.loads(f.read_text(encoding="utf-8")).items():
                v = str(v)
                if re.fullmatch(r"data/escudos/[\w.\-]+", v) or re.fullmatch(r"https://crests\.football-data\.org/[\w.\-/]+", v):
                    mapa[nk(k)] = v
        except (ValueError, OSError):
            pass
    return mapa


def main():
    jogos = ler_jogos(RAIZ / "data" / "jogos.csv")
    pen, desempates, vagas = ler_regras(RAIZ / "app.js")
    escudos = ler_escudos(RAIZ)

    anos = sorted({g["y"] for g in jogos})
    por_ano = defaultdict(list)
    for g in jogos:
        por_ano[g["y"]].append(g)

    def prof_url(prof, alvo):
        return "../" * prof + alvo

    def escudo(nome, prof):
        u = escudos.get(nk(nome))
        if not u:
            return ""
        if u.startswith("data/"):
            u = "../" * prof + u
        return f'<img class="tb" src="{esc(u)}" alt="" loading="lazy" width="18" height="18">'

    # nome de exibição de cada time (o do ano mais recente) e slug único
    exib = {}
    for y in anos:
        for g in por_ano[y]:
            exib[nk(g["h"])] = g["h"]
            exib[nk(g["a"])] = g["a"]
    slugs, usados = {}, set()
    for k, nome in sorted(exib.items()):
        s = slug(nome)
        base_s, i = s, 2
        while s in usados:
            s = f"{base_s}-{i}"
            i += 1
        usados.add(s)
        slugs[k] = s

    # ---- resumo de cada temporada
    temps = {}
    for y in anos:
        rows = tabela(jogos, y, pen, desempates)
        gs = por_ano[y]
        jogados = [g for g in gs if g["hg"] is not None and g["ag"] is not None]
        completa = len(jogados) == len(gs) and len(gs) > 0
        ult = max((g["r"] for g in jogados), default=0)
        temps[y] = {"rows": rows, "gs": gs, "jogados": jogados, "completa": completa, "rodada": ult,
                    "data": max((g["d"] for g in gs), default="2006-01-01")}

    paginas = []
    hoje_mod = max(g["d"] for g in jogos)

    # ============================================================ páginas de temporada
    for y in anos:
        T = temps[y]
        rows, jog = T["rows"], T["jogados"]
        n = len(rows)
        if not rows:
            continue
        lider = rows[0]
        prof = 2
        partes = []
        # resumo
        if T["completa"]:
            vice = rows[1] if n > 1 else None
            marg = lider["P"] - vice["P"] if vice else 0
            txt = (f"O <strong>{esc(lider['n'])}</strong> foi o campeão do Campeonato Brasileiro Série A de {y}, "
                   f"com {lider['P']} pontos em {lider['J']} jogos ({plural(lider['V'], 'vitória', 'vitórias')}, "
                   f"{plural(lider['E'], 'empate', 'empates')} e {plural(lider['D'], 'derrota', 'derrotas')})")
            if vice:
                if marg == 0:
                    txt += f", empatado em pontos com o vice, {esc(vice['n'])}"
                else:
                    txt += f", {plural(marg, 'ponto', 'pontos')} à frente do vice-campeão, {esc(vice['n'])}"
            txt += "."
        else:
            txt = (f"O Campeonato Brasileiro Série A de {y} está em andamento (rodada {T['rodada']}). "
                   f"Líder até agora: <strong>{esc(lider['n'])}</strong>, com {lider['P']} pontos em {lider['J']} jogos.")
        partes.append(f"<p>{txt}</p>")

        extra = []
        if T["completa"] and n >= 16:
            baixos = [r["n"] for r in rows[-4:]]
            extra.append(f"Foram rebaixados para a Série B: {esc(lista_pt(baixos))}.")
        if jog:
            ma = max(r["GP"] for r in rows)
            md = min(r["GC"] for r in rows)
            atq = [r["n"] for r in rows if r["GP"] == ma]
            dfs = [r["n"] for r in rows if r["GC"] == md]
            extra.append(f"O melhor ataque foi o de {esc(lista_pt(atq))}, com {plural(ma, 'gol', 'gols')}; "
                         f"a melhor defesa, a de {esc(lista_pt(dfs))}, com {plural(md, 'gol sofrido', 'gols sofridos')}.")
            casa = tabela(jogos, y, pen, desempates, "h")
            fora = tabela(jogos, y, pen, desempates, "a")
            if casa and fora:
                mc = max(r["P"] for r in casa)
                mf = max(r["P"] for r in fora)
                bc = [r["n"] for r in casa if r["P"] == mc]
                bf = [r["n"] for r in fora if r["P"] == mf]
                extra.append(f"Melhor mandante: {esc(lista_pt(bc))} ({plural(mc, 'ponto', 'pontos')} em casa). "
                             f"Melhor visitante: {esc(lista_pt(bf))} ({plural(mf, 'ponto', 'pontos')} fora).")
            tot = sum(g["hg"] + g["ag"] for g in jog)
            vm = sum(1 for g in jog if g["hg"] > g["ag"])
            em = sum(1 for g in jog if g["hg"] == g["ag"])
            gl = max(jog, key=lambda g: (abs(g["hg"] - g["ag"]), g["hg"] + g["ag"], [-ord(c) for c in g["d"]]))
            extra.append(f"Foram {tot} gols em {len(jog)} jogos, média de {dec(tot / len(jog), 2)} por partida. "
                         f"Vitórias do mandante: {dec(100 * vm / len(jog), 0)}%; empates: {dec(100 * em / len(jog), 0)}%.")
            dt = gl["d"].split("-")
            extra.append(f"Maior goleada: {esc(gl['h'])} {gl['hg']} x {gl['ag']} {esc(gl['a'])}, "
                         f"na rodada {gl['r']} ({dt[2]}/{dt[1]}/{dt[0]}).")
        if extra:
            partes.append("<p>" + " ".join(extra) + "</p>")

        # tabela
        linhas = []
        for r in rows:
            z = zona(vagas, y, r["pos"], n)
            k = nk(r["n"])
            pn = f'<sup title="Perdeu {r["pen"]} pts por punição">*</sup>' if r["pen"] else ""
            linhas.append(
                f'<tr class="{z}"><td>{r["pos"]}</td><td class="t">{escudo(r["n"], prof)}'
                f'<a href="{prof_url(prof, "time/" + slugs[k] + "/")}">{esc(r["n"])}</a></td>'
                f'<td class="p">{r["P"]}{pn}</td><td>{r["J"]}</td><td>{r["V"]}</td><td>{r["E"]}</td><td>{r["D"]}</td>'
                f'<td>{r["GP"]}</td><td>{r["GC"]}</td><td>{sgs(r["SG"])}</td><td>{ap(r)}</td></tr>')
        v = vagas.get(y, {"lg": "1-4", "lp": "", "sa": "", "nota": ""})
        leg = []
        if v["lg"]:
            leg.append('<span><i style="background:#16a34a"></i>Libertadores (fase de grupos)</span>')
        if v["lp"]:
            leg.append('<span><i style="background:#0ea5e9"></i>Libertadores (fase preliminar)</span>')
        if v["sa"]:
            leg.append('<span><i style="background:#eab308"></i>Sul-Americana</span>')
        if n >= 16:
            leg.append('<span><i style="background:#dc2626"></i>Rebaixamento</span>')
        notas = []
        if v.get("nota"):
            notas.append(f"Vagas: {esc(v['nota'])}.")
        pens = [p for p in pen if p["y"] == y]
        if pens:
            notas.append("* Punições: " + "; ".join(f"{esc(p['t'])} −{p['p']} pts ({esc(p['m'])})" for p in pens) + ".")
        for d in desempates:
            if d["y"] == y:
                A = next((r for r in rows if nk(r["n"]) == nk(d["a"])), None)
                B = next((r for r in rows if nk(r["n"]) == nk(d["b"])), None)
                if A and B and all(A[k] == B[k] for k in ("P", "V", "SG", "GP")):
                    notas.append(f"Desempate: {esc(A['n'])} à frente de {esc(B['n'])} por {esc(d['m'])}.")
        titulo_t = "Classificação final" if T["completa"] else "Classificação atual"
        partes.append(
            f'<h2>{titulo_t} do Brasileirão {y}</h2><div class="card"><div class="sc"><table>'
            '<thead><tr><th>#</th><th class="t">Time</th><th>P</th><th>J</th><th>V</th><th>E</th><th>D</th>'
            '<th>GP</th><th>GC</th><th>SG</th><th>Aprov.</th></tr></thead><tbody>' + "".join(linhas) +
            '</tbody></table></div>'
            f'<div class="leg">{"".join(leg)}</div>' +
            ("".join(f'<p class="mut">{x}</p>' for x in notas)) +
            '<p class="mut">P = pontos, J = jogos, V = vitórias, E = empates, D = derrotas, GP = gols pró, '
            'GC = gols contra, SG = saldo de gols. Critérios: pontos, vitórias, saldo de gols e gols pró.</p></div>')

        # perguntas frequentes (texto curto, bom para buscas)
        faq = []
        if T["completa"]:
            faq.append((f"Quem foi o campeão do Brasileirão {y}?", f"{lider['n']}, com {lider['P']} pontos."))
            if n >= 16:
                faq.append((f"Quem foi rebaixado no Brasileirão {y}?", lista_pt([r["n"] for r in rows[-4:]]) + "."))
            if n >= 4:
                faq.append((f"Quais times se classificaram para a Libertadores pelo Brasileirão {y}?",
                            lista_pt([r["n"] for r in rows if zona(vagas, y, r["pos"], n) in ("lg", "lp")]) + "."))
        if faq:
            partes.append("<h2>Perguntas rápidas</h2><div class='card'>" +
                          "".join(f"<p><strong>{esc(q)}</strong><br>{esc(a)}</p>" for q, a in faq) + "</div>")

        partes.append(
            f'<p><a class="cta" href="{prof_url(prof, "#t=c&y=" + str(y))}">Abrir {y} no aplicativo interativo</a>'
            f'<a class="cta sec" href="{prof_url(prof, "#t=e&y=" + str(y))}">Ver a evolução rodada a rodada</a></p>'
            '<p class="mut">No aplicativo você filtra por jogos em casa e fora, por turno e por rodada, '
            'compara temporadas e simula os jogos restantes.</p>')

        i = anos.index(y)
        ant = f'<a href="{prof_url(1, str(anos[i - 1]) + "/")}">← {anos[i - 1]}</a>' if i > 0 else "<span></span>"
        prox = f'<a href="{prof_url(1, str(anos[i + 1]) + "/")}">{anos[i + 1]} →</a>' if i < len(anos) - 1 else "<span></span>"
        partes.append(f'<div class="pn">{ant}<a href="../">Todas as temporadas</a>{prox}</div>')

        corpo = (f'<p class="bc"><a href="{prof_url(prof, "")}">Início</a> › <a href="../">Classificações</a> › {y}</p>'
                 f"<h1>Classificação do Campeonato Brasileiro {y} (Série A)</h1>" + "\n".join(partes))
        titulo = f"Classificação do Brasileirão {y}: tabela completa, campeão e rebaixados" if T["completa"] \
            else f"Classificação do Brasileirão {y}: tabela atualizada | {NOME_SITE}"
        if T["completa"]:
            desc = (f"Tabela final do Brasileirão Série A {y}: campeão {lider['n']} com {lider['P']} pontos, "
                    f"rebaixados, melhor ataque e defesa, melhor mandante e visitante.")
        else:
            desc = (f"Classificação atualizada do Brasileirão Série A {y} após a rodada {T['rodada']}: "
                    f"líder {lider['n']}, pontos, vitórias, saldo de gols e vagas continentais.")
        paginas.append(Pagina(f"classificacao/{y}/", titulo, desc, corpo, prof, T["data"],
                              "0.8" if not T["completa"] else "0.7", "daily" if not T["completa"] else "monthly"))

    # ============================================================ índice de temporadas
    cards = []
    for y in reversed(anos):
        T = temps[y]
        if not T["rows"]:
            continue
        sub = T["rows"][0]["n"] if T["completa"] else "em andamento"
        cards.append(f'<a href="{y}/"><strong>{y}</strong><small>{esc(sub)}</small></a>')
    corpo = ('<p class="bc"><a href="../">Início</a> › Classificações</p>'
             "<h1>Classificação do Brasileirão por temporada (desde 2006)</h1>"
             f"<p>Escolha uma temporada para ver a tabela completa, o campeão, os rebaixados, o melhor ataque, a melhor defesa e as "
             f"vagas para Libertadores e Sul-Americana. São {len(anos)} temporadas da era dos pontos corridos "
             f"({anos[0]}–{anos[-1]}).</p>"
             f'<div class="grid">{"".join(cards)}</div>'
             '<p><a class="cta" href="../">Abrir o aplicativo interativo</a></p>')
    paginas.append(Pagina("classificacao/", "Classificação do Brasileirão por temporada, de 2006 até hoje",
                          f"Tabelas finais e atuais do Campeonato Brasileiro Série A de {anos[0]} a {anos[-1]}: campeões, "
                          "rebaixados e vagas continentais de cada ano.", corpo, 1, hoje_mod, "0.8", "daily"))

    # ============================================================ times
    hist = defaultdict(list)
    for y in anos:
        T = temps[y]
        for r in T["rows"]:
            hist[nk(r["n"])].append({**r, "y": y, "nt": len(T["rows"]), "completa": T["completa"]})
    titulos = defaultdict(list)
    for y in anos:
        T = temps[y]
        if T["completa"] and T["rows"]:
            titulos[nk(T["rows"][0]["n"])].append(y)

    for k, H in hist.items():
        nome = exib[k]
        prof = 2
        tot = {f: sum(r[f] for r in H) for f in ("P", "J", "V", "E", "D", "GP", "GC")}
        best = min(r["pos"] for r in H)
        worst = max(r["pos"] for r in H)
        tit = titulos.get(k, [])
        rebx = [r["y"] for r in H if r["completa"] and r["nt"] >= 16 and r["pos"] > r["nt"] - 4]
        melhores = [r["y"] for r in H if r["pos"] == best]
        piores = [r["y"] for r in H if r["pos"] == worst]
        ys_txt = f"{H[0]['y']}" if len(H) == 1 else f"{H[0]['y']}–{H[-1]['y']}"
        partes = []
        t1 = (f"O <strong>{esc(nome)}</strong> disputou {plural(len(H), 'edição', 'edições')} do Brasileirão Série A "
              f"entre {ys_txt} (dados da era dos pontos corridos): {plural(tot['J'], 'jogo', 'jogos')}, "
              f"{plural(tot['V'], 'vitória', 'vitórias')}, {plural(tot['E'], 'empate', 'empates')} e "
              f"{plural(tot['D'], 'derrota', 'derrotas')}, com {tot['GP']} gols marcados e {tot['GC']} sofridos "
              f"e {dec(100 * tot['P'] / (3 * tot['J']))}% de aproveitamento." if tot["J"] else "")
        partes.append(f"<p>{t1}</p>")
        t2 = []
        if tit:
            t2.append(f"Títulos nesse período: {len(tit)} ({', '.join(map(str, tit))}).")
        else:
            t2.append("Não foi campeão nesse período.")
        t2.append(f"Melhor colocação: {ordinal_pos(best)} ({', '.join(map(str, melhores))}). "
                  f"Pior colocação: {ordinal_pos(worst)} ({', '.join(map(str, piores))}).")
        if rebx:
            t2.append(f"Rebaixado em {', '.join(map(str, rebx))}.")
        partes.append("<p>" + " ".join(t2) + "</p>")

        linhas = []
        for r in reversed(H):
            z = zona(vagas, r["y"], r["pos"], r["nt"])
            pn = f'<sup title="Perdeu {r["pen"]} pts por punição">*</sup>' if r["pen"] else ""
            linhas.append(
                f'<tr class="{z}"><td><a href="{prof_url(prof, "classificacao/" + str(r["y"]) + "/")}">{r["y"]}</a></td>'
                f'<td>{r["pos"]}º</td><td class="p">{r["P"]}{pn}</td><td>{r["J"]}</td><td>{r["V"]}</td><td>{r["E"]}</td>'
                f'<td>{r["D"]}</td><td>{r["GP"]}</td><td>{r["GC"]}</td><td>{sgs(r["SG"])}</td><td>{ap(r)}</td></tr>')
        partes.append(
            f"<h2>{esc(nome)} no Brasileirão, ano a ano</h2><div class='card'><div class='sc'><table>"
            "<thead><tr><th>Ano</th><th>Pos.</th><th>P</th><th>J</th><th>V</th><th>E</th><th>D</th><th>GP</th><th>GC</th>"
            "<th>SG</th><th>Aprov.</th></tr></thead><tbody>" + "".join(linhas) + "</tbody></table></div>"
            "<p class='mut'>Cores: verde = Libertadores, azul = pré-Libertadores, amarelo = Sul-Americana, vermelho = rebaixamento. "
            "* = pontos perdidos por punição. A temporada em andamento (se houver) mostra a posição atual.</p></div>")

        # maior vitória e maior derrota
        mjs = [g for g in jogos if g["hg"] is not None and g["ag"] is not None and k in (nk(g["h"]), nk(g["a"]))]
        if mjs:
            def saldo(g):
                return (g["hg"] - g["ag"]) if nk(g["h"]) == k else (g["ag"] - g["hg"])
            mv = max(mjs, key=lambda g: (saldo(g), g["hg"] + g["ag"]))
            md_ = min(mjs, key=lambda g: (saldo(g), -(g["hg"] + g["ag"])))

            def fmt(g):
                d = g["d"].split("-")
                return f"{esc(g['h'])} {g['hg']} x {g['ag']} {esc(g['a'])} ({d[2]}/{d[1]}/{d[0]})"
            ex = []
            if saldo(mv) > 0:
                ex.append(f"Maior vitória: {fmt(mv)}.")
            if saldo(md_) < 0:
                ex.append(f"Maior derrota: {fmt(md_)}.")
            if ex:
                partes.append("<h2>Maior vitória e maior derrota</h2><div class='card'><p>" + " ".join(ex) + "</p></div>")

        partes.append(
            f'<p><a class="cta" href="{prof_url(prof, "#t=p&fx=" + quote(nome))}">Abrir {esc(nome)} no aplicativo</a>'
            f'<a class="cta sec" href="../">Todos os times</a></p>')
        corpo = (f'<p class="bc"><a href="{prof_url(prof, "")}">Início</a> › <a href="../">Times</a> › {esc(nome)}</p>'
                 f"<h1>{esc(nome)} no Campeonato Brasileiro: histórico desde {H[0]['y']}</h1>" + "\n".join(partes))
        desc = (f"Histórico do {nome} no Brasileirão Série A: posição, pontos, vitórias, empates, derrotas e gols em cada "
                f"temporada de {H[0]['y']} a {H[-1]['y']}" + (f"; {len(tit)} título(s)." if tit else "."))
        paginas.append(Pagina(f"time/{slugs[k]}/", f"{nome} no Brasileirão: histórico, posições e campanhas por ano",
                              desc, corpo, prof, max(temps[r["y"]]["data"] for r in H), "0.6", "weekly"))

    # índice de times
    ordem = sorted(hist, key=lambda k: sem_acento(exib[k].lower()))
    cards = [f'<a href="{slugs[k]}/"><strong>{esc(exib[k])}</strong><small>{len(hist[k])} temporadas</small></a>' for k in ordem]
    corpo = ('<p class="bc"><a href="../">Início</a> › Times</p>'
             "<h1>Times do Brasileirão: histórico de cada clube</h1>"
             f"<p>{len(ordem)} clubes já disputaram a Série A desde {anos[0]}. Escolha um time para ver a posição, os pontos e "
             "o desempenho em cada temporada.</p>"
             f'<div class="grid">{"".join(cards)}</div>')
    paginas.append(Pagina("time/", "Times do Brasileirão Série A: histórico de cada clube desde 2006",
                          f"Lista dos {len(ordem)} clubes que disputaram o Brasileirão desde {anos[0]}, com posição e campanha "
                          "em cada temporada.", corpo, 1, hoje_mod, "0.7", "weekly"))

    # ============================================================ campeões
    camp = [(y, temps[y]["rows"][0], temps[y]["rows"][1] if len(temps[y]["rows"]) > 1 else None)
            for y in anos if temps[y]["completa"] and temps[y]["rows"]]
    linhas = []
    for y, c, v in reversed(camp):
        linhas.append(
            f'<tr><td><a href="../classificacao/{y}/">{y}</a></td><td class="t">{escudo(c["n"], 1)}'
            f'<a href="../time/{slugs[nk(c["n"])]}/">{esc(c["n"])}</a></td><td class="p">{c["P"]}</td>'
            f'<td class="t">{esc(v["n"]) if v else "–"}</td><td>{v["P"] if v else "–"}</td></tr>')
    cont = defaultdict(list)
    for y, c, v in camp:
        cont[nk(c["n"])].append(y)
    rank = sorted(cont.items(), key=lambda kv: (-len(kv[1]), kv[1][-1]))
    rl = [f'<tr><td>{i + 1}</td><td class="t"><a href="../time/{slugs[k]}/">{esc(exib[k])}</a></td>'
          f'<td class="p">{len(ys)}</td><td class="t">{", ".join(map(str, ys))}</td></tr>' for i, (k, ys) in enumerate(rank)]
    if camp:
        topn = len(rank[0][1])
        topk = [exib[k] for k, ys in rank if len(ys) == topn]
        per = str(camp[0][0]) if len(camp) == 1 else f"{camp[0][0]}–{camp[-1][0]}"
        intro = (f"Em {plural(len(camp), 'temporada completa', 'temporadas completas')} ({per}), o maior campeão foi "
                 f"{esc(lista_pt(topk))}, com {plural(topn, 'título', 'títulos')}. O campeão mais recente é o "
                 f"{esc(camp[-1][1]['n'])} ({camp[-1][0]}).")
    else:
        intro = "Ainda não há temporadas completas nos dados."
    corpo = ('<p class="bc"><a href="../">Início</a> › Campeões</p>'
             f"<h1>Campeões do Brasileirão Série A desde {anos[0]}</h1><p>{intro}</p>"
             "<h2>Campeão de cada ano</h2><div class='card'><div class='sc'><table><thead><tr><th>Ano</th><th class='t'>Campeão</th>"
             "<th>Pontos</th><th class='t'>Vice</th><th>Pontos</th></tr></thead><tbody>" + "".join(linhas) + "</tbody></table></div></div>"
             "<h2>Quem tem mais títulos</h2><div class='card'><div class='sc'><table><thead><tr><th>#</th><th class='t'>Time</th>"
             "<th>Títulos</th><th class='t'>Anos</th></tr></thead><tbody>" + "".join(rl) + "</tbody></table></div></div>"
             '<p><a class="cta" href="../">Abrir o aplicativo interativo</a></p>')
    paginas.append(Pagina("campeoes/", f"Campeões do Brasileirão desde {anos[0]}: lista por ano e ranking de títulos",
                          "Quem foi campeão brasileiro em cada temporada da era dos pontos corridos, com pontuação do vice "
                          "e ranking de títulos.", corpo, 1, hoje_mod, "0.8", "monthly"))

    # ============================================================ confrontos (clássicos)
    pares = []
    for _, ts in GRUPOS_CONFRONTOS:
        for i in range(len(ts)):
            for j in range(i + 1, len(ts)):
                pares.append((ts[i], ts[j]))
    pares += PARES_CONFRONTOS
    cards_conf = []
    vistos = set()
    for na, nb in pares:
        ka, kb = nk(na), nk(nb)
        if ka not in exib or kb not in exib or (ka, kb) in vistos:
            continue
        vistos.add((ka, kb))
        A, B = exib[ka], exib[kb]
        apel = APELIDOS_NK.get(tuple(sorted((ka, kb))))
        jj = sorted((g for g in jogos if g["hg"] is not None and g["ag"] is not None
                     and {nk(g["h"]), nk(g["a"])} == {ka, kb}), key=lambda g: (g["d"], g["r"]), reverse=True)
        if not jj:
            continue
        prof = 2
        sl = f"{slugs[ka]}-x-{slugs[kb]}"

        def pov(g, k):  # (gols pró, gols contra) do ponto de vista de k
            return (g["hg"], g["ag"]) if nk(g["h"]) == k else (g["ag"], g["hg"])
        vA = sum(1 for g in jj if pov(g, ka)[0] > pov(g, ka)[1])
        vB = sum(1 for g in jj if pov(g, kb)[0] > pov(g, kb)[1])
        em = len(jj) - vA - vB
        gA = sum(pov(g, ka)[0] for g in jj)
        gB = sum(pov(g, kb)[0] for g in jj)
        n = len(jj)
        apA = 100 * (3 * vA + em) / (3 * n)
        apB = 100 * (3 * vB + em) / (3 * n)

        def fmtj(g):
            d = g["d"].split("-")
            return f"{esc(g['h'])} {g['hg']} x {g['ag']} {esc(g['a'])} ({d[2]}/{d[1]}/{d[0]})"

        def maior(k):
            c = [g for g in jj if pov(g, k)[0] > pov(g, k)[1]]
            if not c:
                return None
            return max(c, key=lambda g: (pov(g, k)[0] - pov(g, k)[1], g["hg"] + g["ag"], g["d"]))
        mA, mB = maior(ka), maior(kb)
        y0, y1 = min(g["y"] for g in jj), max(g["y"] for g in jj)
        per = f"{y0}–{y1}" if y0 != y1 else str(y0)
        if vA == vB:
            lider = "Os dois times estão empatados no número de vitórias"
        else:
            L, vl, vp = (A, vA, vB) if vA > vB else (B, vB, vA)
            lider = f"O {esc(L)} leva vantagem, com {plural(vl, 'vitória', 'vitórias')} contra {vp}"
        titulo_h1 = f"{A} x {B}" + (f" ({apel})" if apel else "")
        partes = []
        partes.append(
            f"<p>{'O ' + esc(apel) + ' (' if apel else ''}<strong>{esc(A)} x {esc(B)}</strong>{')' if apel else ''} aconteceu {plural(n, 'vez', 'vezes')} "
            f"no Campeonato Brasileiro Série A entre {per} (dados da era dos pontos corridos). {lider}; "
            f"{plural(em, 'empate', 'empates')}. {esc(A)} marcou {gA} gols e {esc(B)} marcou {gB}, "
            f"média de {dec((gA + gB) / n, 2)} gols por jogo.</p>")
        ex = []
        if mA:
            ex.append(f"Maior vitória do {esc(A)}: {fmtj(mA)}.")
        if mB:
            ex.append(f"Maior vitória do {esc(B)}: {fmtj(mB)}.")
        if ex:
            partes.append("<p>" + " ".join(ex) + "</p>")
        partes.append(
            f"<h2>Resumo do confronto</h2><div class='card'><div class='sc'><table><thead><tr><th class='t'></th>"
            f"<th>{esc(A)}</th><th>{esc(B)}</th></tr></thead><tbody>"
            f"<tr><td class='t'>Vitórias</td><td class='p'>{vA}</td><td class='p'>{vB}</td></tr>"
            f"<tr><td class='t'>Empates</td><td>{em}</td><td>{em}</td></tr>"
            f"<tr><td class='t'>Gols marcados</td><td>{gA}</td><td>{gB}</td></tr>"
            f"<tr><td class='t'>Gols por jogo</td><td>{dec(gA / n, 2)}</td><td>{dec(gB / n, 2)}</td></tr>"
            f"<tr><td class='t'>Aproveitamento</td><td>{dec(apA)}%</td><td>{dec(apB)}%</td></tr>"
            "</tbody></table></div></div>")
        # por mando
        lin = []
        for k, nome in ((ka, A), (kb, B)):
            for lado, rot in (("h", "mandante"), ("a", "visitante")):
                sel = [g for g in jj if (nk(g["h"]) == k) == (lado == "h")]
                if not sel:
                    continue
                v_ = sum(1 for g in sel if pov(g, k)[0] > pov(g, k)[1])
                d_ = sum(1 for g in sel if pov(g, k)[0] < pov(g, k)[1])
                e_ = len(sel) - v_ - d_
                gp = sum(pov(g, k)[0] for g in sel)
                gc = sum(pov(g, k)[1] for g in sel)
                lin.append(f"<tr><td class='t'>{esc(nome)} {rot}</td><td>{len(sel)}</td><td>{v_}</td><td>{e_}</td><td>{d_}</td><td>{gp}–{gc}</td></tr>")
        partes.append("<h2>Por mando de campo</h2><div class='card'><div class='sc'><table><thead><tr><th class='t'></th>"
                      "<th>J</th><th>V</th><th>E</th><th>D</th><th>Gols</th></tr></thead><tbody>" + "".join(lin) +
                      "</tbody></table></div></div>")
        # lista de jogos
        ljs = []
        for g in jj:
            d = g["d"].split("-")
            ljs.append(f"<tr><td>{d[2]}/{d[1]}/{d[0]}</td><td>{g['y']} • R{g['r']}</td>"
                       f"<td class='t'>{esc(g['h'])}</td><td class='p'>{g['hg']} x {g['ag']}</td><td class='t'>{esc(g['a'])}</td></tr>")
        partes.append(f"<h2>Todos os jogos entre {esc(A)} e {esc(B)}</h2><div class='card'><div class='sc'><table><thead><tr>"
                      "<th>Data</th><th>Temporada</th><th class='t'>Mandante</th><th>Placar</th><th class='t'>Visitante</th></tr></thead><tbody>"
                      + "".join(ljs) + "</tbody></table></div><p class='mut'>Do mais recente para o mais antigo.</p></div>")
        # perguntas rápidas
        faq = [(f"Quem tem mais vitórias no confronto {A} x {B} no Brasileirão?",
                ("Os dois estão empatados" if vA == vB else (A if vA > vB else B) + " lidera") +
                f": {A} {vA} vitórias, {em} empates e {B} {vB} vitórias em {n} jogos ({per}).")]
        partes.append("<h2>Perguntas rápidas</h2><div class='card'>" +
                      "".join(f"<p><strong>{esc(q)}</strong><br>{esc(a)}</p>" for q, a in faq) + "</div>")
        partes.append(
            f'<p><a class="cta" href="{prof_url(prof, "#t=v&va=" + quote(A) + "&vb=" + quote(B))}">Abrir {esc(A)} x {esc(B)} no aplicativo</a>'
            f'<a class="cta sec" href="{prof_url(prof, "time/" + slugs[ka] + "/")}">Histórico do {esc(A)}</a>'
            f'<a class="cta sec" href="{prof_url(prof, "time/" + slugs[kb] + "/")}">Histórico do {esc(B)}</a></p>'
            '<p class="mut">No aplicativo você filtra só os jogos em que um dos times foi mandante ou visitante e escolhe o período.</p>'
            "@@RELACIONADOS@@")
        corpo = (f'<p class="bc"><a href="{prof_url(prof, "")}">Início</a> › <a href="../">Confrontos</a> › {esc(A)} x {esc(B)}</p>'
                 f"<h1>{esc(titulo_h1)}: histórico no Brasileirão</h1>" + "\n".join(partes))
        desc = (f"Retrospecto de {A} x {B} no Brasileirão Série A ({per}): {vA} vitórias do {A}, {em} empates e {vB} do {B}; "
                f"gols, maiores vitórias e todos os jogos.")
        pg = Pagina(f"confrontos/{sl}/", f"{A} x {B}" + (f" ({apel})" if apel else "") + ": retrospecto, gols e todos os jogos no Brasileirão",
                    desc, corpo, prof, max(g["d"] for g in jj), "0.6", "weekly")
        pg.ka, pg.kb, pg.sl = ka, kb, sl
        pg.nome = f"{A} x {B}"
        pg.sub = (apel + " • " if apel else "") + f"{n} jogos"
        paginas.append(pg)
        cards_conf.append(pg)
    # links entre confrontos relacionados (mesmo time) e índice
    for pg in cards_conf:
        rel = [q for q in cards_conf if q is not pg and (q.ka in (pg.ka, pg.kb) or q.kb in (pg.ka, pg.kb))]
        bloco_rel = ""
        if rel:
            bloco_rel = ("<h2>Outros clássicos dos mesmos times</h2><div class='grid'>" +
                         "".join(f'<a href="../{q.sl}/"><strong>{esc(q.nome)}</strong><small>{esc(q.sub)}</small></a>' for q in rel) +
                         "</div>")
        pg.corpo = pg.corpo.replace("@@RELACIONADOS@@", bloco_rel)
    if cards_conf:
        g_html = []
        for rot, ts in GRUPOS_CONFRONTOS + [("Outros clássicos regionais", None)]:
            if ts is None:
                lst = [q for q in cards_conf if (q.ka, q.kb) in {(nk(a), nk(b)) for a, b in PARES_CONFRONTOS}]
            else:
                ks = {nk(t) for t in ts}
                lst = [q for q in cards_conf if q.ka in ks and q.kb in ks]
            if lst:
                g_html.append(f"<h2>{esc(rot)}</h2><div class='grid wide'>" +
                              "".join(f'<a href="{q.sl}/"><strong>{esc(q.nome)}</strong><small>{esc(q.sub)}</small></a>' for q in lst) + "</div>")
        corpo = ('<p class="bc"><a href="../">Início</a> › Confrontos</p>'
                 "<h1>Clássicos do Brasileirão: retrospecto de cada confronto</h1>"
                 f"<p>Vitórias, empates, gols e todos os jogos dos grandes clássicos da Série A desde {anos[0]}: "
                 "Fla-Flu, Gre-Nal, Derby Paulista, Majestoso, Ba-Vi e outros.</p>" + "".join(g_html) +
                 '<p><a class="cta" href="../#t=v">Comparar quaisquer dois times no aplicativo</a></p>')
        paginas.append(Pagina("confrontos/", "Clássicos do Brasileirão: retrospecto de Fla-Flu, Gre-Nal, Derby e mais",
                              "Histórico dos principais clássicos do Campeonato Brasileiro desde 2006: vitórias, empates, "
                              "gols e todos os jogos de cada confronto.", corpo, 1, hoje_mod, "0.7", "weekly"))

    # ============================================================ escrita
    for pasta in ("classificacao", "time", "campeoes", "confrontos"):
        alvo = RAIZ / pasta
        if alvo.exists():
            shutil.rmtree(alvo)
    for p in paginas:
        d = RAIZ / p.caminho
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(p.html(), encoding="utf-8", newline="\n")
    (RAIZ / "estatico.css").write_text(CSS, encoding="utf-8", newline="\n")

    # sitemap
    fixas = [("", "daily", "1.0", None), ("sobre.html", "monthly", "0.5", None),
             ("privacidade.html", "yearly", "0.3", None), ("contato.html", "yearly", "0.3", None)]
    xml = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, freq, pri, lm in fixas:
        xml += ["  <url>", f"    <loc>{DOMINIO}/{loc}</loc>"] + ([f"    <lastmod>{hoje_mod}</lastmod>"] if loc == "" else []) + [
                f"    <changefreq>{freq}</changefreq>", f"    <priority>{pri}</priority>", "  </url>"]
    for p in paginas:
        xml += ["  <url>", f"    <loc>{DOMINIO}/{p.caminho}</loc>", f"    <lastmod>{p.lastmod}</lastmod>",
                f"    <changefreq>{p.freq}</changefreq>", f"    <priority>{p.prioridade}</priority>", "  </url>"]
    xml.append("</urlset>")
    (RAIZ / "sitemap.xml").write_text("\n".join(xml) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(paginas)} páginas geradas ({len(anos)} temporadas, {len(hist)} times).")


if __name__ == "__main__":
    main()
