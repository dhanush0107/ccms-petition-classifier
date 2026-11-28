"""Domain knowledge: the 38 departments, their aliases/old names, and a gazetteer
that tells whether a respondent is a State, Central or Private party.

Everything here is plain data + regex so an officer (or reviewer) can read and
extend it without touching the model.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

_HERE = Path(__file__).resolve().parent

with open(_HERE / "departments.csv", newline="", encoding="utf-8") as fh:
    DEPARTMENTS: list[str] = [row["department"].strip() for row in csv.DictReader(fh)]
DEPARTMENT_SET = set(DEPARTMENTS)


def norm(text: str) -> str:
    """Lower-case, unify '&'/'and', 'Dept.' -> 'department', collapse whitespace."""
    t = text.replace("’", "'").replace("‘", "'")
    t = t.lower()
    t = re.sub(r"\s*&\s*", " and ", t)
    t = re.sub(r"\bdept\b\.?", "department", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def slug(name: str) -> str:
    """Department name -> token-safe slug (letters + underscore only)."""
    return re.sub(r"[^a-z]+", "_", name.lower()).strip("_")


# ---------------------------------------------------------------------------
# Department names: official name + variants + names used before renaming.
# Each alias is matched only when it sits next to the word "Department"
# ("X Department" / "Department of X"), so "Public" does not fire inside
# "Public Works" or "Public Service Commission".
# ---------------------------------------------------------------------------
RENAMED: dict[str, str] = {
    # old / informal name                                   -> current name
    "revenue": "Revenue and Disaster Management",
    "agriculture": "Agriculture and Farmers Welfare",
    "labour and employment": "Labour Welfare and Skill Development",
    "personnel and administrative reforms": "Human Resource Management",
    "social welfare and nutritious meal programme": "Social Welfare and Women Empowerment",
    "backward classes, most backward classes and minorities welfare": "Backward Classes and Minorities Welfare",
    "environment and forests": "Environment, Climate Change and Forests",
    "environment": "Environment, Climate Change and Forests",
    "food and consumer protection": "Co-operation, Food and Consumer Protection",
    "co-operation": "Co-operation, Food and Consumer Protection",
    "home": "Home, Prohibition and Excise",
    "tourism": "Tourism, Culture and Religious Endowments",
    "hindu religious and charitable endowments": "Tourism, Culture and Religious Endowments",
    "animal husbandry": "Animal Husbandry, Dairying and Fisheries",
    "information technology": "Information Technology and Digital Services",
    "msme": "Micro, Small and Medium Enterprises",
    "housing": "Housing and Urban Development",
    "municipal administration": "Municipal Administration and Water Supply",
    "rural development": "Rural Development and Panchayat Raj",
    "highways": "Highways and Minor Ports",
    "handlooms": "Handlooms and Textiles",
    "commercial taxes": "Commercial Taxes and Registration",
    "personnel": "Human Resource Management",
    "labour": "Labour Welfare and Skill Development",
    "youth welfare": "Youth Welfare and Sports Development",
    "tamil development": "Tamil Development and Information",
}

# "Industries Department" is an old name that was split. Mines/quarries went to
# Natural Resources; the rest stayed with Industries, Investment Promotion and
# Commerce. Resolved by subject matter in classify.py.
AMBIGUOUS_OLD = {"industries": ["Industries, Investment Promotion and Commerce", "Natural Resources"]}

_ALIASES: dict[str, str] = {norm(d): d for d in DEPARTMENTS}
_ALIASES.update({norm(k): v for k, v in RENAMED.items()})
for k in AMBIGUOUS_OLD:
    _ALIASES[k] = "AMBIGUOUS:" + k
# longest alias first so "public works" wins over "public"
_ALIAS_KEYS = sorted(_ALIASES, key=len, reverse=True)
_ALIAS_ALT = "|".join(re.escape(a) for a in _ALIAS_KEYS)
_DEPT_RE = re.compile(
    rf"(?:\bdepartment of (?P<a>{_ALIAS_ALT})\b)|(?:\b(?P<b>{_ALIAS_ALT}) department\b)"
)


def departments_named(text: str) -> list[tuple[str, str]]:
    """Return [(canonical department or 'AMBIGUOUS:x', matched text)] in order."""
    out = []
    for m in _DEPT_RE.finditer(norm(text)):
        alias = m.group("a") or m.group("b")
        out.append((_ALIASES[alias], m.group(0)))
    return out


# ---------------------------------------------------------------------------
# Gazetteer. Order matters: first match wins.
#   CENTRAL_BODIES  -> bodies of the Union (incl. PSUs, public sector banks)
#   STATE_BODIES    -> named State bodies (boards/corporations), with department
#   PRIVATE_MARKERS -> companies, associations, trusts, private schools
#   STATE_OFFICES   -> generic State offices, with department where clear
# ---------------------------------------------------------------------------
CENTRAL_BODIES = [
    r"union of india", r"government of india", r"\bministry of\b", r"central government",
    r"railway", r"life insurance corporation", r"\blic\b", r"state bank of india",
    r"indian bank\b", r"indian overseas bank", r"canara bank", r"bank of baroda",
    r"punjab national bank", r"bank of india", r"union bank", r"nationali[sz]ed bank",
    r"indian oil", r"bharat petroleum", r"hindustan petroleum", r"\bongc\b", r"\bgail\b",
    r"bharat sanchar", r"\bbsnl\b", r"national highways authority", r"\bnhai\b",
    r"airports authority", r"post ?master", r"department of posts", r"india post",
    r"kendriya vidyalaya", r"central university", r"indian institute of technology",
    r"national institute of technology", r"\baiims\b", r"provident fund", r"\bepfo\b",
    r"employees' state insurance", r"\besic\b", r"income tax", r"\bcustoms\b",
    r"central goods and services", r"\bcgst\b", r"\bcbic\b", r"passport", r"\bcbse\b",
    r"food corporation of india", r"\bfci\b", r"cantonment", r"\barmy\b", r"\bdefence\b",
    r"reserve bank", r"\bsebi\b", r"securities and exchange board", r"\bugc\b",
    r"university grants commission", r"\bcentral\b.*\bboard\b", r"\bunion territory\b",
    r"accountant general", r"election commission of india", r"\bnabard\b", r"neyveli lignite", r"\bnlc\b",
    r"\bbhel\b", r"chennai port", r"port trust", r"\bisro\b", r"atomic energy",
    r"\bcsir\b", r"\bicar\b", r"\bcpwd\b", r"central public works",
]

# (pattern, department or None)
STATE_BODIES = [
    (r"pollution control board|\btnpcb\b", "Environment, Climate Change and Forests"),
    (r"water supply and drainage board|\btwad\b", "Municipal Administration and Water Supply"),
    (r"metro ?water|chennai metropolitan water", "Municipal Administration and Water Supply"),
    (r"tamil nadu housing board|\btnhb\b|slum clearance|urban habitat development board", "Housing and Urban Development"),
    (r"chennai metropolitan development authority|\bcmda\b|town and country planning|local planning authority", "Housing and Urban Development"),
    (r"\btasmac\b|state marketing corporation", "Home, Prohibition and Excise"),
    (r"\btangedco\b|\btneb\b|electricity board|generation and distribution corporation|\btantransco\b|electricity distribution|\btnpdcl\b", "Energy"),
    (r"\bsipcot\b|\btidco\b|guidance tamil nadu|industrial development corporation", "Industries, Investment Promotion and Commerce"),
    (r"\baavin\b|milk producers", "Animal Husbandry, Dairying and Fisheries"),
    (r"public service commission|\btnpsc\b", "Human Resource Management"),
    (r"state transport corporation|transport corporation", "Transport"),
    (r"tamil nadu civil supplies corporation|\btncsc\b", "Co-operation, Food and Consumer Protection"),
    (r"\belcot\b|\btnega\b|e-governance agency|arasu cable", "Information Technology and Digital Services"),
    (r"tamil nadu small industries|\btansidco\b|\btiic\b", "Micro, Small and Medium Enterprises"),
    (r"construction workers welfare board|unorganised workers", "Labour Welfare and Skill Development"),
    (r"sports development authority|\bsdat\b", "Youth Welfare and Sports Development"),
    (r"tamil nadu tourism development corporation|\bttdc\b", "Tourism, Culture and Religious Endowments"),
    (r"\btamil nadu minerals\b|\btamin\b", "Natural Resources"),
    (r"legislative assembly", "Legislative Assembly Secretariat"),
    (r"anna university", "Higher Education"),
    (r"medical services corporation", "Health and Family Welfare"),
    (r"cooptex|co-optex|handloom weavers", "Handlooms and Textiles"),
]

PRIVATE_MARKERS = [
    r"\bm/s\b", r"\bpvt\b", r"private limited", r"\bassociation\b", r"\btrust\b",
    r"\bcorrespondent\b", r"matriculation", r"\bbank ltd\b", r"\bbank limited\b",
    r"\bltd\b", r"\blimited\b", r"\bllp\b", r"\bsociety\b(?!.*co-operative societies)",
    r"\bclub\b", r"\bchit\b", r"\bfinance\b.*\bltd\b", r"\bhospital pvt\b",
    r"\bbuilders\b",
    r"\bagencies\b", r"\btraders\b", r"\benterprises\b", r"\bconstructions?\b",
]

STATE_OFFICES = [
    (r"commissioner,? (?:of )?(?:greater chennai|[a-z]+ )?(?:city )?(?:municipal )?corporation|greater chennai corporation|\bmunicipality\b|town panchayat|municipal", "Municipal Administration and Water Supply"),
    (r"superintendent of police|inspector of police|commissioner of police|police station|director general of police|\bprison|prohibition enforcement|deputy superintendent of police", "Home, Prohibition and Excise"),
    (r"sub[- ]registrar|registration department|inspector general of registration|assistant commissioner \(st\)|commercial tax|\bgst\b|deputy commissioner \(st\)", "Commercial Taxes and Registration"),
    (r"tahsildar|revenue divisional officer|village administrative officer|district revenue officer|commissioner of revenue administration|disaster management", "Revenue and Disaster Management"),
    (r"block development officer|panchayat union|district panchayat officer|village panchayat|panchayat president|director of rural development|assistant director \(panchayats\)", "Rural Development and Panchayat Raj"),
    (r"\bpwd\b|public works department|executive engineer \(buildings\)", "Public Works"),
    (r"water resources", "Water Resources"),
    (r"district educational officer|chief educational officer|director of school education|public instruction|\bdpi\b|elementary education|government (?:higher )?(?:secondary|high|primary) school|samagra shiksha|directorate of government examinations", "School Education"),
    (r"collegiate education|technical education|government arts college|government college|\buniversity\b|registrar of [a-z ]*university", "Higher Education"),
    (r"medical college|joint director of health services|director of public health|director of medical|\bdean\b|primary health cent|government hospital|health services", "Health and Family Welfare"),
    (r"district social welfare officer|social welfare|social defence|noon meal", "Social Welfare and Women Empowerment"),
    (r"adi dravidar|tribal welfare", "Adi Dravidar and Tribal Welfare"),
    (r"differently abled", "Welfare of Differently Abled Persons"),
    (r"\bhr ?and ?ce\b|hindu religious|arulmigu|temple", "Tourism, Culture and Religious Endowments"),
    (r"co-operative societies|cooperative societies|district supply officer|civil supplies|fair price", "Co-operation, Food and Consumer Protection"),
    (r"regional transport officer|transport commissioner|\brto\b", "Transport"),
    (r"highways", "Highways and Minor Ports"),
    (r"district forest officer|conservator of forests|wildlife warden|\bforest\b", "Environment, Climate Change and Forests"),
    (r"labour officer|commissioner of labour|employment and training|inspector of factories|industrial safety", "Labour Welfare and Skill Development"),
    (r"geology and mining|\bmines\b|\bquarry\b", "Natural Resources"),
    (r"agricultur|horticulture", "Agriculture and Farmers Welfare"),
    (r"veterinary|fisheries|animal husbandry", "Animal Husbandry, Dairying and Fisheries"),
    (r"backward classes|minorities welfare", "Backward Classes and Minorities Welfare"),
    (r"advocate general|public prosecutor|government pleader", "Law"),
    (r"treasur|pension", "Finance"),
    (r"district collector|\bcollector\b|state of tamil nadu|government of tamil nadu|secretary to government|chief secretary|tamil nadu|\bgovernment\b|\bdirector of\b|\bcommissioner\b", None),
]

_INDIVIDUAL_RE = re.compile(r"^(?:dr\.?\s*|mr\.?\s*|mrs\.?\s*|ms\.?\s*|thiru\.?\s*|tmt\.?\s*)?(?:[A-Z]\.\s*){1,3}[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?\.?(?:,|$)")


@dataclass
class Entity:
    text: str                 # respondent as written
    sector: str               # State | Central | Private | Unknown
    department: str | None    # canonical department hint (State only)
    basis: str                # why: which rule fired
    named_departments: list   # departments explicitly named in the text


def classify_entity(text: str) -> Entity:
    t = norm(text)
    named = departments_named(text)
    # 1. Central bodies (checked first: "Central University of Tamil Nadu", "State Bank of India")
    for pat in CENTRAL_BODIES:
        if re.search(pat, t):
            return Entity(text, "Central", None, f"central body ({pat})", named)
    # 2. Named State bodies (some carry "Ltd.", e.g. TASMAC, Aavin)
    for pat, dept in STATE_BODIES:
        if re.search(pat, t):
            return Entity(text, "State", dept, f"state body ({pat})", named)
    # 3. Explicit Tamil Nadu department named -> State, that department
    if named and re.search(r"government|secretary|state of tamil nadu|department", t):
        dept = named[0][0]
        return Entity(text, "State", dept, f"names department '{named[0][1]}'", named)
    # 4. Private markers (company / association / trust / private school ...)
    for pat in PRIVATE_MARKERS:
        if re.search(pat, t):
            return Entity(text, "Private", None, f"private marker ({pat})", named)
    # 5. Generic State offices
    for pat, dept in STATE_OFFICES:
        if re.search(pat, t):
            return Entity(text, "State", dept, f"state office ({pat})", named)
    # 6. A natural person ("K. Rajammal.")
    if _INDIVIDUAL_RE.match(text.strip()):
        return Entity(text, "Private", None, "individual", named)
    return Entity(text, "Unknown", None, "no rule matched", named)


# ---------------------------------------------------------------------------
# Subject lexicon: what each department deals with. Used when the respondents
# do not name a department (e.g. only "The District Collector" is sued), the
# way a CCMS officer would reason from the subject of the case.
# ---------------------------------------------------------------------------
SUBJECTS: dict[str, str] = {
    "Adi Dravidar and Tribal Welfare": r"adi dravidar|scheduled castes?|scheduled tribes?|tribal|panchami",
    "Agriculture and Farmers Welfare": r"crop insurance|farm machinery|agricultur|horticultur|seeds?\b|fertili[sz]er|uzhavar",
    "Animal Husbandry, Dairying and Fisheries": r"\bmilk\b|dairy|cattle|veterinar|fisher|fishing|livestock|poultry|aavin",
    "Backward Classes and Minorities Welfare": r"backward class|most backward|\bmbc\b|minorit|denotified",
    "Commercial Taxes and Registration": r"\bgst\b|commercial tax|sales tax|\bvat\b|settlement deed|sale deed|register the document|encumbrance|guideline value|stamp duty|registration of the document",
    "Co-operation, Food and Consumer Protection": r"ration card|family card|fair price|public distribution|co-?operative|crop loan|civil supplies|consumer",
    "Energy": r"electricity|service connection|power supply|high-tension|\bht line|back-billing|transformer|\btangedco\b",
    "Environment, Climate Change and Forests": r"pollution|effluent|dyeing unit|\bforest|wildlife|elephant|wild animal|tree felling|climate|environmental clearance",
    "Finance": r"pension commutation|treasury|general provident fund|\bgpf\b|dearness allowance|pay commission|contributory pension",
    "Handlooms and Textiles": r"handloom|weaver|textile|powerloom|co-?optex",
    "Health and Family Welfare": r"hospital|medical|\bnurse|doctor|scan centre|clinical establishment|\bhealth\b|treatment|ambulance|vaccin",
    "Higher Education": r"universit|\bcollege\b|degree|ph\.?\s?d|guest lecturer|assistant professor|arrear exam|semester|engineering exam|\bugc\b",
    "Highways and Minor Ports": r"state highway|highway|road widening|\bbridge\b|minor port",
    "Home, Prohibition and Excise": r"police|\bfir\b|police protection|liquor|tasmac|prohibition|seized|prison|arms licen|excise",
    "Housing and Urban Development": r"tenement|resettlement|housing board|layout|building plan|planning permission|unapproved plot|\bcmda\b|flat allotted|town planning",
    "Human Resource Management": r"seniority|promotion|group (?:i|ii|iv)\b|\btnpsc\b|service commission|charge memo|discipline and appeal|temporary service|selection list|secretariat service",
    "Industries, Investment Promotion and Commerce": r"\bsipcot\b|industrial plot|industrial estate|investment promotion|single window",
    "Information Technology and Digital Services": r"e-sevai|e-governance|digital|\bit park\b|\belcot\b",
    "Labour Welfare and Skill Development": r"construction workers?|\blabour\b|factory|industrial dispute|minimum wages|skill development|\biti\b|employment exchange|unorganised",
    "Law": r"law department|legal aid|government pleader|public prosecutor|advocate general|notary",
    "Micro, Small and Medium Enterprises": r"\bmsme\b|small industr|micro enterprise|capital subsidy",
    "Municipal Administration and Water Supply": r"property tax|water tax|drainage|sewer|municipal|\bward\b|trade licen|water connection",
    "Natural Resources": r"quarr|mining|mineral|granite|sand\b|geology",
    "Planning and Development": r"state planning|district planning|statistics|evaluation and applied research|constituency development",
    "Public": r"protocol|freedom fighter|ex-servicemen|chief minister|government guest house|honours",
    "Public Works": r"public works|government building|\bpwd\b|building work|contractor",
    "Revenue and Disaster Management": r"\bpatta\b|house-site|land acquisition|old age pension|social security|disaster|flood|cyclone|crop loss|encroachment|chitta|legal heir|nativity|income certificate|land records",
    "Rural Development and Panchayat Raj": r"panchayat|rural housing|rural employment guarantee|village road|cement road|block development|self help group",
    "School Education": r"(?<!driving )\bschool\b|teacher|b\.t\. assistant|secondary grade|right to education|\brte\b|headmaster|m\.ed\b",
    "Social Welfare and Women Empowerment": r"noon meal|nutritious meal|marriage assistance|anganwadi|\bwomen\b|widow|destitute|social welfare|transgender",
    "Special Programme Implementation": r"breakfast scheme|special programme",
    "Tamil Development and Information": r"tamil development|tamil scholar|information and public relations|press accreditation",
    "Tourism, Culture and Religious Endowments": r"temple|hr\s?&\s?ce|religious endowment|trust board|tourism|\bculture\b|archaeolog|museum",
    "Transport": r"conductor|\bdriver\b|driving school|goods vehicle|overloading|transport corporation|\bbus\b|\bpermit\b|regional transport|driving licen|vehicle registration",
    "Water Resources": r"\bdam\b|\btank\b|canal|irrigation|reservoir|\blake\b|\briver\b|desilting",
    "Welfare of Differently Abled Persons": r"differently abled|disab|tricycle|wheelchair|hearing aid",
    "Youth Welfare and Sports Development": r"\bsports?\b|athlete|\byouth\b|stadium",
    "Legislative Assembly Secretariat": r"legislative assembly|assembly secretariat",
}
assert set(SUBJECTS) == DEPARTMENT_SET, set(DEPARTMENT_SET) ^ set(SUBJECTS)
_SUBJECT_RE = {d: re.compile(p, re.I) for d, p in SUBJECTS.items()}


def subject_departments(relief: str) -> dict[str, int]:
    """Departments whose subject keywords appear in the relief, with hit counts."""
    hits = {}
    for d, rx in _SUBJECT_RE.items():
        n = len(rx.findall(relief or ""))
        if n:
            hits[d] = n
    return hits
