"""Normalização: transforma a vaga como veio da fonte em campos comparáveis.

Tudo aqui é por regras e determinístico. Quando a vaga não informa algo, o campo fica
None ("não informado") — nunca chutamos um valor.
"""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .keywords import contains, fold

# ---------------------------------------------------------------- texto

_BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")
            if tag == "li":
                self.parts.append("• ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(value: str) -> str:
    """HTML -> texto com quebras de linha. Texto puro passa quase intacto."""
    if "<" not in value or ">" not in value:
        text = html.unescape(value)
    else:
        p = _TextExtractor()
        p.feed(value)
        p.close()
        text = "".join(p.parts)
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in text.splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip()


# ---------------------------------------------------------------- URL

_TRACKING = re.compile(r"^(utm_.*|ref|refid|ref_id|trk|trkinfo|tracking.*|source|src|origin|gh_src|lever-source.*|"
                       r"fbclid|gclid|mc_.*|campaign.*|from|jobsearchid|position)$", re.I)


def canonical_url(url: str) -> str:
    """URL sem parâmetros de rastreamento, host minúsculo, sem barra final e sem fragmento."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False) if not _TRACKING.match(k)]
    path = parts.path.rstrip("/") or ""
    return urlunsplit((parts.scheme.lower() or "https", parts.netloc.lower(), path, urlencode(sorted(query)), ""))


_ATS_PATTERNS = [
    ("greenhouse", re.compile(r"(?:boards|job-boards)\.greenhouse\.io/([\w-]+)/jobs/(\d+)", re.I)),
    ("greenhouse", re.compile(r"greenhouse\.io/.*?[?&]gh_jid=(\d+)", re.I)),
    ("lever", re.compile(r"jobs\.lever\.co/([\w.-]+)/([0-9a-f-]{36})", re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([\w.-]+)/([0-9a-f-]{36})", re.I)),
    ("gupy", re.compile(r"([\w-]+)\.gupy\.io/(?:job|jobs)/(?:[\w-]*?)(\d{4,})", re.I)),
]


def ats_key(url: str) -> str | None:
    """Identidade da vaga no ATS de origem, quando dá para extrair da URL (ex.: 'greenhouse:empresa:123')."""
    for name, pat in _ATS_PATTERNS:
        m = pat.search(url)
        if m:
            return f"{name}:" + ":".join(g.lower() for g in m.groups())
    return None


def registrable_domain(host: str) -> str:
    """Aproximação do domínio registrável: 'vagas.empresa.com.br' -> 'empresa.com.br'."""
    labels = host.lower().split(":")[0].strip(".").split(".")
    if len(labels) >= 3 and labels[-2] in ("com", "net", "org", "gov", "edu") and len(labels[-1]) == 2:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


# ---------------------------------------------------------------- empresa e título

_COMPANY_SUFFIX = re.compile(r"\b(ltda|s\.?\s?a\.?|s/a|me|epp|eireli|inc|llc|ltd|limited|corp|corporation|"
                             r"gmbh|tecnologia da informacao|tecnologia|brasil|do brasil|group|grupo)\b\.?")


def company_norm(company: str) -> str:
    t = fold(company)
    t = re.sub(r"[^\w\s/.&-]", " ", t)
    t = _COMPANY_SUFFIX.sub(" ", t)
    return re.sub(r"[\s.&/-]+", " ", t).strip()


_TITLE_SUBS = [
    (r"\bjr\b\.?", "junior"), (r"\bsr\b\.?", "senior"), (r"\bpl\b(?!/)\.?", "pleno"),  # PL/SQL não é "pleno"
    (r"\bestagiari[oa]s?\b", "estagio"), (r"\bdev\b\.?", "desenvolvedor"), (r"\bdesenvolvedora\b", "desenvolvedor"),
]


def title_norm(title: str) -> str:
    t = fold(title)
    # Só parênteses de ruído: gênero "(a)" e modalidade "(Remoto)". "(C#)" × "(Java)" ou "(Modelagem de Crédito)"
    # distinguem vagas (calibrado com vagas reais em 07/12/2026).
    t = re.sub(r"\((?:\s*(?:a|o|as|os|remot[oa]|hibrid[oa]|presencial|home office|100% remoto)\s*)\)", " ", t)
    t = re.sub(r"\s[-|–—]\s*(remoto|hibrido|presencial|home office|[a-z]{2})\s*$", " ", t)
    t = re.sub(r"\b(vaga|oportunidade|vagas)\s+(de|para)\b", " ", t)
    for pat, rep in _TITLE_SUBS:
        t = re.sub(pat, rep, t)
    t = re.sub(r"[^\w\s#+.]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


_NO_PLACE = re.compile(r"\b(remot[oa]|remote|hibrid[oa]|hybrid|brasil|brazil|latam|anywhere)\b")


def place_key(city: str | None, location_raw: str) -> str:
    """Cidade reconhecida; senão o 1º trecho do local ("Natal", "ABC Paulista"); "" = não dá para comparar."""
    if city:
        return fold(city)
    head = re.sub(r"\s*[-/]\s*[a-z]{2}$", "", fold(location_raw or "").split(",")[0]).strip()
    return "" if not head or _NO_PLACE.search(head) else head


def fingerprint(company_n: str, title_n: str, place: str) -> str:
    """`place` = place_key(): duas vagas com local fora da lista de cidades ("Natal" × "Rio Grande do Sul") não
    podem cair no mesmo fingerprint."""
    if not company_n or not title_n:
        return ""
    return f"{company_n}|{title_n}|{place}"


def description_hash(text: str) -> str:
    return hashlib.sha256(fold(text).encode("utf-8")).hexdigest()[:32]


def simhash(text: str) -> int | None:
    """Simhash de 64 bits sobre trincas de palavras. None se o texto for curto demais para comparar."""
    words = re.findall(r"\w+", fold(text))
    if len(words) < 30:
        return None
    vec = [0] * 64
    for i in range(len(words) - 2):
        h = int.from_bytes(hashlib.blake2b(" ".join(words[i:i + 3]).encode(), digest_size=8).digest(), "big")
        for b in range(64):
            vec[b] += 1 if (h >> b) & 1 else -1
    value = sum(1 << b for b in range(64) if vec[b] > 0)
    return value - (1 << 64) if value >= (1 << 63) else value  # cabe no INTEGER do SQLite


def hamming(a: int, b: int) -> int:
    return bin((a ^ b) & ((1 << 64) - 1)).count("1")


# ---------------------------------------------------------------- local e modalidade

UFS = {"ac", "al", "ap", "am", "ba", "ce", "df", "es", "go", "ma", "mt", "ms", "mg", "pa", "pb", "pr", "pe", "pi",
       "rj", "rn", "rs", "ro", "rr", "sc", "sp", "se", "to"}

# Cidades reconhecidas sem UF explícita (nome dobrado -> (nome de exibição, UF)).
KNOWN_CITIES = {
    "sao paulo": ("São Paulo", "SP"), "barueri": ("Barueri", "SP"), "alphaville": ("Barueri", "SP"),
    "osasco": ("Osasco", "SP"), "santana de parnaiba": ("Santana de Parnaíba", "SP"),
    "carapicuiba": ("Carapicuíba", "SP"), "cotia": ("Cotia", "SP"), "jandira": ("Jandira", "SP"),
    "itapevi": ("Itapevi", "SP"), "guarulhos": ("Guarulhos", "SP"), "santo andre": ("Santo André", "SP"),
    "sao bernardo do campo": ("São Bernardo do Campo", "SP"), "sao caetano do sul": ("São Caetano do Sul", "SP"),
    "taboao da serra": ("Taboão da Serra", "SP"), "campinas": ("Campinas", "SP"), "jundiai": ("Jundiaí", "SP"),
    "sorocaba": ("Sorocaba", "SP"), "santos": ("Santos", "SP"), "sao jose dos campos": ("São José dos Campos", "SP"),
    "rio de janeiro": ("Rio de Janeiro", "RJ"), "belo horizonte": ("Belo Horizonte", "MG"),
    "curitiba": ("Curitiba", "PR"), "porto alegre": ("Porto Alegre", "RS"), "florianopolis": ("Florianópolis", "SC"),
    "recife": ("Recife", "PE"), "brasilia": ("Brasília", "DF"), "salvador": ("Salvador", "BA"),
    "fortaleza": ("Fortaleza", "CE"), "goiania": ("Goiânia", "GO"), "manaus": ("Manaus", "AM"),
    "belem": ("Belém", "PA"), "vitoria": ("Vitória", "ES"), "joinville": ("Joinville", "SC"),
    "blumenau": ("Blumenau", "SC"), "uberlandia": ("Uberlândia", "MG"), "londrina": ("Londrina", "PR"),
    "maringa": ("Maringá", "PR"), "ribeirao preto": ("Ribeirão Preto", "SP"), "sao carlos": ("São Carlos", "SP"),
}

_REMOTE = re.compile(r"\b(remot[oa]|remote|home ?office|trabalho remoto|100% remoto|anywhere|teletrabalho)\b")
_HYBRID = re.compile(r"\b(hibrid[oa]|hybrid|semipresencial)\b")
_ONSITE = re.compile(r"\b(presencial|on-?site|in office|no escritorio)\b")
_ABROAD = re.compile(
    r"(us only|usa only|u\.s\. only|eua apenas|must (?:be located|reside|live) in (?:the )?(?:us|usa|united states|"
    r"canada|europe|uk|united kingdom|portugal|germany|mexico|argentina)|eligible to work in (?:the )?(?:us|usa|"
    r"united states|uk|canada|eu)|residir em portugal|residente (?:em|no|na) (?:portugal|europa|eua|estados unidos)|"
    r"based in (?:the )?(?:us|usa|europe|uk|canada))")


@dataclass
class Place:
    city: str | None = None
    state: str | None = None
    modality: str | None = None  # presencial | hibrido | remoto | None (não informado)
    remote_abroad: bool = False


def _modality(text: str) -> str | None:
    t = fold(text)
    if _HYBRID.search(t):
        return "hibrido"
    remote, onsite = bool(_REMOTE.search(t)), bool(_ONSITE.search(t))
    if remote and not onsite:
        return "remoto"
    if onsite and not remote:
        return "presencial"
    if remote and onsite:
        return "hibrido"
    return None


# Estados por extenso (formato "Cidade, Estado, País" dos ATS).
STATE_NAMES = {
    "acre": "AC", "alagoas": "AL", "amapa": "AP", "amazonas": "AM", "bahia": "BA", "ceara": "CE",
    "distrito federal": "DF", "espirito santo": "ES", "goias": "GO", "maranhao": "MA", "mato grosso": "MT",
    "mato grosso do sul": "MS", "minas gerais": "MG", "para": "PA", "paraiba": "PB", "parana": "PR",
    "pernambuco": "PE", "piaui": "PI", "rio de janeiro": "RJ", "rio grande do norte": "RN",
    "rio grande do sul": "RS", "rondonia": "RO", "roraima": "RR", "santa catarina": "SC", "sao paulo": "SP",
    "sergipe": "SE", "tocantins": "TO",
}
_NOT_A_CITY = re.compile(r"\b(remot[oa]|remote|hibrid[oa]|hybrid|presencial|brasil|brazil|latam|anywhere)\b")


def _city_from_segments(text: str) -> tuple[str | None, str | None] | None:
    """"Campinas, São Paulo, Brasil": o 1º trecho é a cidade e o 2º o estado (calibrado em 07/12/2026 — antes
    "São Paulo" do estado vencia por ser o nome mais longo)."""
    raw = [x.strip() for x in text.split(",")]
    parts = [fold(x) for x in raw]
    if len(parts) < 2 or not parts[0] or _NOT_A_CITY.search(parts[0]):
        return None
    state = STATE_NAMES.get(parts[1]) or (parts[1].upper() if parts[1] in UFS else None)
    if not state and len(parts) == 2 and parts[1] in ("brasil", "brazil") and len(parts[0]) <= 40:
        return KNOWN_CITIES.get(parts[0], (raw[0], None))  # "Nova Lima, Brasil": cidade sem UF
    if not state:
        return None
    if parts[0] in KNOWN_CITIES:
        return KNOWN_CITIES[parts[0]]
    return (raw[0], state) if len(parts[0]) <= 40 else None


def _city(text: str) -> tuple[str | None, str | None]:
    t = fold(text)
    if (seg := _city_from_segments(text)) is not None:
        return seg
    for name in sorted(KNOWN_CITIES, key=len, reverse=True):
        if re.search(rf"(?<![a-z]){re.escape(name)}(?![a-z])", t):
            return KNOWN_CITIES[name]
    m = re.search(r"([a-z][a-z .'-]{2,40}?)\s*(?:-|,|/)\s*([a-z]{2})\b", t)
    if m and m.group(2) in UFS and m.group(1).strip() not in ("remoto", "hibrido", "presencial", "brasil", "brazil"):
        return m.group(1).strip().title(), m.group(2).upper()
    return None, None


def parse_place(location_raw: str, title: str, description: str) -> Place:
    head = f"{location_raw} \n {title}"
    city, state = _city(location_raw) if location_raw else (None, None)
    if city is None:
        city, state = _city(title)
    modality = _modality(head) or _modality(description[:3000])
    abroad = bool(_ABROAD.search(fold(f"{location_raw} {description}")))
    if city is None and modality != "remoto":
        city, state = _city(description[:1500])
    return Place(city=city, state=state, modality=modality, remote_abroad=abroad)


# ---------------------------------------------------------------- senioridade, contrato, experiência, salário

_SENIORITY_TITLE = [
    ("estagio", r"\b(estagio|estagiari[oa]|intern|internship)\b"),
    ("trainee", r"\btrainee\b"),
    ("senior_plus", r"\b(senior|sr|especialista|specialist|lead|leader|lider|lideranca|staff|principal|"
                    r"coordenador[a]?|supervisor[a]?|gerente|manager|head|diretor[a]?|director|chief|vp|expert|"
                    r"master(?!\s+data)|arquitet[oa]|architect)\b"),
    ("pleno", r"\b(?:pleno|mid[- ]?level|ii)\b|\bpl\b(?!/)"),
    ("junior", r"\b(junior|jr|entry[- ]level|i)\b"),
]
_SENIORITY_DESC = [
    ("estagio", r"\b(vaga de estagio|programa de estagio|bolsa[- ]auxilio)\b"),
    ("trainee", r"\bprograma de trainee\b"),
    ("junior", r"\b(nivel junior|nivel: junior|senioridade: junior|perfil junior|desenvolvedor[a]? junior)\b"),
    ("pleno", r"\b(nivel pleno|senioridade: pleno)\b"),
    ("senior_plus", r"\b(nivel senior|senioridade: senior)\b"),
]


def parse_seniority(title: str, description: str) -> str | None:
    t = fold(title)
    for level, pat in _SENIORITY_TITLE:
        if re.search(pat, t):
            return level
    d = fold(description[:4000])
    for level, pat in _SENIORITY_DESC:
        if re.search(pat, d):
            return level
    return None


def parse_contract(title: str, description: str, seniority: str | None) -> str | None:
    t = fold(f"{title}\n{description[:6000]}")
    if seniority == "estagio" or re.search(r"\b(estagio|bolsa[- ]auxilio)\b", fold(title)):
        return "estagio"
    if seniority == "trainee":
        return "trainee"
    if re.search(r"\b(temporari[oa]|contrato por prazo determinado)\b", t):
        return "temporario"
    pj = re.search(r"\b(pj|pessoa juridica|contrato pj|freelancer?|autonomo)\b", t)
    clt = re.search(r"\b(clt|efetivo|regime clt)\b", t)
    if clt and not pj:
        return "clt"
    if pj and not clt:
        return "pj"
    return None


_YEARS = [
    r"(\d{1,2})\s*\+?\s*anos? de (?:experiencia|atuacao|vivencia)",
    r"experiencia (?:minima )?de (?:pelo menos |no minimo )?(\d{1,2})\s*anos?",
    r"(?:minimo|pelo menos) (?:de )?(\d{1,2})\s*anos?",
    r"(\d{1,2})\+?\s*years? of (?:professional )?experience",
    r"at least (\d{1,2})\s*years?",
]


def parse_years(description: str) -> int | None:
    t = fold(description)
    found = [int(n) for pat in _YEARS for n in re.findall(pat, t)]
    found = [n for n in found if 0 < n <= 15]
    return max(found) if found else None


_MONEY = r"r\$\s*(\d{1,3}(?:\.\d{3})*(?:,\d{2})?|\d+(?:,\d{2})?)"


def _money(v: str) -> float:
    return float(v.replace(".", "").replace(",", "."))


def parse_salary(text: str) -> tuple[float | None, float | None]:
    t = fold(text)
    m = re.search(_MONEY + r"\s*(?:a|ate|-|–)\s*" + _MONEY, t)
    if m:
        return _money(m.group(1)), _money(m.group(2))
    m = re.search(_MONEY, t)
    if m:
        v = _money(m.group(1))
        return (v, v) if v >= 300 else (None, None)
    return None, None


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


# ---------------------------------------------------------------- seções e tecnologias

_SECTION_HEADS = {
    "responsibilities": r"(responsabilidades|atividades|atribuicoes|o que voce (?:vai|ira) fazer|suas atividades|"
                        r"desafios|no dia a dia|responsibilities|what you(?:'ll| will) do|the role)",
    "requirements": r"(requisitos|pre-?requisitos|qualificacoes|o que esperamos|o que buscamos|voce precisa|"
                    r"requirements|qualifications|must have|what we(?:'re| are) looking for|o que voce precisa)",
    "differentials": r"(diferenciais|desejavel|desejaveis|sera um diferencial|nice to have|bonus|plus|"
                     r"seria legal|conhecimentos desejaveis)",
    "benefits": r"(beneficios|o que oferecemos|benefits|we offer|remuneracao)",
    "about": r"(sobre (?:a|nos|o time|a empresa|a vaga)|quem somos|about (?:us|the company))",
}


@dataclass
class Sections:
    responsibilities: str = ""
    requirements: str = ""
    differentials: str = ""
    other: str = ""
    structured: bool = False


def split_sections(text: str) -> Sections:
    s = Sections()
    current = "other"
    buckets: dict[str, list[str]] = {k: [] for k in ("responsibilities", "requirements", "differentials", "other")}
    for line in text.splitlines():
        f = fold(line).strip(" :•-*#")
        head = None
        if 0 < len(f) <= 60:
            for name, pat in _SECTION_HEADS.items():
                if re.match(pat, f):
                    head = name
                    break
        if head:
            current = head if head in buckets else "other"
            s.structured = s.structured or head in ("responsibilities", "requirements", "differentials")
            continue
        buckets[current].append(line)
    s.responsibilities = "\n".join(buckets["responsibilities"]).strip()
    s.requirements = "\n".join(buckets["requirements"]).strip()
    s.differentials = "\n".join(buckets["differentials"]).strip()
    s.other = "\n".join(buckets["other"]).strip()
    return s


TECH_CATALOG = [
    "Python", "Java", "JavaScript", "TypeScript", "C#", ".NET", "C++", "Rust", "PHP", "Ruby", "Kotlin", "Swift",
    "Dart", "Flutter", "Scala", "Elixir", "SQL", "NoSQL", "PostgreSQL", "MySQL", "SQL Server", "Oracle", "SQLite",
    "MongoDB", "Redis", "Elasticsearch", "DynamoDB", "Firebase", "Supabase", "Prisma", "SQLAlchemy", "Django",
    "Flask", "FastAPI", "Pydantic", "Spring", "Spring Boot", "Node.js", "Express", "NestJS", "React", "Next.js",
    "Angular", "Vue.js", "Svelte", "React Native", "Expo", "HTML", "CSS", "Sass", "Tailwind", "Bootstrap", "jQuery",
    "Redux", "GraphQL", "APIs REST", "gRPC", "Microsserviços", "Docker", "Kubernetes", "AWS", "Azure", "GCP",
    "Linux", "Git", "GitHub", "GitLab", "CI/CD", "Jenkins", "Terraform", "Ansible", "Selenium", "Cypress",
    "Playwright", "Robot Framework", "Pytest", "JUnit", "Jest", "Postman", "JMeter", "Appium", "Cucumber", "BDD",
    "TDD", "Testes automatizados", "UiPath", "Automation Anywhere", "Blue Prism", "Power Automate", "Power BI",
    "Excel", "VBA", "Pandas", "NumPy", "Spark", "Airflow", "Kafka", "RabbitMQ", "Celery", "Scrum", "Kanban", "Jira",
    "Figma", "Vercel", "Webpack", "Vite", "Bash", "PowerShell", "RPA",
]
# Nomes que se confundem com palavras comuns: só contam escritos exatamente assim.
_CASE_SENSITIVE = {"Go": re.compile(r"(?<![A-Za-z0-9])(Go|Golang|golang)(?![A-Za-z0-9])")}


def find_techs(text: str) -> list[str]:
    if not text.strip():
        return []
    found = [t for t in TECH_CATALOG if contains(text, t)]
    found += [name for name, pat in _CASE_SENSITIVE.items() if pat.search(text)]
    # "Spring Boot" implica "Spring": não contar duas vezes.
    if "Spring Boot" in found and "Spring" in found:
        found.remove("Spring")
    return found


def is_mostly_english(text: str) -> bool:
    words = re.findall(r"[a-z]+", fold(text[:3000]))
    if len(words) < 40:
        return False
    en = sum(w in {"the", "and", "you", "with", "will", "our", "for", "are", "your", "we", "of", "to"} for w in words)
    pt = sum(w in {"de", "da", "do", "e", "com", "para", "voce", "que", "em", "os", "as", "nos"} for w in words)
    return en > pt * 1.5


# ---------------------------------------------------------------- resultado

@dataclass
class Normalized:
    title: str
    company: str
    company_norm: str
    title_norm: str
    fingerprint: str
    description: str
    description_hash: str
    simhash: int | None
    location_raw: str
    place: Place
    seniority: str | None
    contract: str | None
    years_required: int | None
    salary_min: float | None
    salary_max: float | None
    posted_at: str | None
    canonical_url: str
    ats_key: str | None
    sections: Sections = field(default_factory=Sections)
    required_techs: list[str] = field(default_factory=list)
    differential_techs: list[str] = field(default_factory=list)
    english: bool = False


def normalize(*, title: str, company: str, location: str, description: str, url: str,
              posted_at: str | None = None) -> Normalized:
    desc = html_to_text(description or "")
    title = re.sub(r"\s+", " ", html.unescape(title or "")).strip()
    company = re.sub(r"\s+", " ", html.unescape(company or "")).strip()
    location = re.sub(r"\s+", " ", html.unescape(location or "")).strip()
    place = parse_place(location, title, desc)
    seniority = parse_seniority(title, desc)
    cn, tn = company_norm(company), title_norm(title)
    sections = split_sections(desc)
    req_text = sections.requirements if sections.structured else (sections.other or desc)
    if sections.structured and not sections.requirements:
        req_text = sections.responsibilities
    required = find_techs(req_text)
    diff = [t for t in find_techs(sections.differentials) if t not in required]
    smin, smax = parse_salary(desc)
    posted = parse_date(posted_at)
    return Normalized(
        title=title, company=company, company_norm=cn, title_norm=tn,
        fingerprint=fingerprint(cn, tn, place_key(place.city, location)),
        description=desc, description_hash=description_hash(desc), simhash=simhash(desc), location_raw=location,
        place=place, seniority=seniority, contract=parse_contract(title, desc, seniority), years_required=parse_years(desc),
        salary_min=smin, salary_max=smax, posted_at=posted.isoformat(timespec="seconds") if posted else None,
        canonical_url=canonical_url(url), ats_key=ats_key(url), sections=sections, required_techs=required,
        differential_techs=diff, english=is_mostly_english(desc),
    )
