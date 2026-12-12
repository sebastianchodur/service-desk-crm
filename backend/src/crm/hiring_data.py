"""P9 hiring: the open positions, their criteria and the parts the demo CVs are built from.

Every criterion has three versions of what a CV can say about it: 2 meets it, 1 partly,
0 says nothing useful. The demo candidates and the eval build CVs from these versions, so
the right answer for every criterion is known. The screener never sees the levels.

The rule patterns use word stems, so "pracoval" and "pracovala" match the same way: a
woman's CV and a man's CV with the same content must get the same result.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

THIS_YEAR = 2026


@dataclass(frozen=True)
class Crit:
    key: str
    label: str
    must: bool  # a hard requirement; a missing one is flagged, never auto-rejected
    weight: int
    good: str  # what "meets" looks like, shown in the UI and given to Claude
    strong: str  # regex: evidence that the criterion is met
    partial: str  # regex: evidence that it is partly met
    question: str  # structured interview question, the same for every candidate
    listen_for: str  # what a good answer contains
    domain: str = ""  # for experience: regex of the lines that count
    min_years: int = 0
    # CV text for level 2, 1, 0 and the section it goes to
    versions: tuple[str, str, str] = ("", "", "")
    section: str = "skills"


@dataclass(frozen=True)
class Job:
    key: str
    title: str
    dept: str
    location: str
    employment: str
    salary: str
    description: str
    profile: str  # first line of every CV for this job
    criteria: list[Crit] = field(default_factory=list)


DRIVING = Crit(
    "driving",
    "Vodičský preukaz skupiny B",
    True,
    15,
    "Má vodičský preukaz skupiny B a aktívne šoféruje.",
    r"vodičsk\w* preukaz\w*.{0,20}\bB\b|\bsk(upiny|\.)\s?B\b",
    r"vodičsk",
    "Ako často šoférujete a aké vzdialenosti ste zvyknutý prejsť za deň?",
    "Konkrétna skúsenosť so šoférovaním, bez obáv z denných presunov.",
    versions=(
        "Vodičský preukaz skupiny B, aktívny vodič.",
        "Vodičský preukaz si práve robím, skúška je v januári.",
        "Do práce dochádzam MHD.",
    ),
    section="other",
)

JOBS: list[Job] = [
    Job(
        "technik",
        "Servisný technik gastro zariadení",
        "TECH",
        "Bratislava a okolie",
        "plný úväzok",
        "1 700 – 2 100 € brutto + služobné auto",
        "Opravy a pravidelný servis konvektomatov, umývačiek a chladenia u zákazníkov v Bratislavskom kraji. Výjazdy so služobným autom, pohotovosť jeden týždeň v mesiaci.",
        "Profil: Hľadám prácu servisného technika s výjazdmi k zákazníkom.",
        [
            Crit(
                "elec",
                "Elektrotechnická kvalifikácia (§ 21 alebo § 22 vyhlášky 508/2009)",
                True,
                25,
                "Má platné osvedčenie podľa § 21 alebo § 22 vyhlášky 508/2009.",
                r"§\s?2[1-4]|508/2009|osvedčeni\w* (elektrotechnik|podľa)",
                r"elektr",
                "Akú elektrotechnickú kvalifikáciu máte a dokedy platí?",
                "Konkrétny paragraf, platnosť osvedčenia, práca pod napätím.",
                versions=(
                    "Osvedčenie elektrotechnika podľa § 21 vyhlášky 508/2009, platné do 2028.",
                    "Výučný list v odbore elektromechanik, osvedčenie si plánujem doplniť.",
                    "Stredná odborná škola strojnícka, maturita.",
                ),
                section="edu",
            ),
            Crit(
                "exp",
                "Prax so servisom alebo údržbou zariadení, aspoň 2 roky",
                True,
                25,
                "Aspoň dva roky opravuje alebo udržiava technické zariadenia.",
                "",
                "",
                "Opíšte poslednú zložitú poruchu, ktorú ste riešili. Ako ste postupovali?",
                "Postup krok po kroku: diagnostika, príčina, oprava, overenie, čo povedal zákazníkovi.",
                domain=r"servis|údržb|oprav",
                min_years=2,
                versions=(
                    "2019 – súčasnosť: servisný technik, TermoServis s.r.o. – opravy a pravidelná údržba zariadení u zákazníkov.",
                    "2025 – súčasnosť: pomocný technik údržby, Hotel Dunaj – drobné opravy zariadení.",
                    "2018 – súčasnosť: skladník, Logis a.s. – príjem a výdaj tovaru.",
                ),
                section="exp",
            ),
            DRIVING,
            Crit(
                "gastro",
                "Skúsenosti s gastro technikou",
                False,
                20,
                "Pozná konvektomaty, priemyselné umývačky alebo chladenie.",
                r"konvektomat|umývačk|chladiac|gastro",
                r"bielej techniky|chladničk|práčk",
                "S akými gastro zariadeniami ste pracovali a ktoré poruchy na nich boli najčastejšie?",
                "Konkrétne značky alebo typy, typické poruchy a ich príčiny.",
                versions=(
                    "Konvektomaty Rational a Unox, priemyselné umývačky riadu a chladiace boxy.",
                    "Opravy bielej techniky v domácnostiach (práčky, chladničky).",
                    "Základy práce s PC (Word, Excel).",
                ),
            ),
            Crit(
                "customer",
                "Komunikácia so zákazníkom na mieste",
                False,
                15,
                "Vie zákazníkovi vysvetliť poruchu a ďalší postup.",
                r"zákazník\w*.{0,40}(vysvetl|komunik)|(vysvetl|komunik)\w*.{0,40}zákazník",
                r"s ľuďmi|v tíme",
                "Zákazník je nahnevaný, lebo konvektomat stojí uprostred obeda. Čo mu poviete?",
                "Pokoj, vysvetlí čo sa deje a kedy to bude fungovať, ponúkne náhradné riešenie.",
                versions=(
                    "Zákazníkom vždy vysvetlím, čo sa pokazilo a čo robiť, aby sa porucha neopakovala.",
                    "Rád pracujem s ľuďmi.",
                    "Najlepšie sa mi pracuje samostatne.",
                ),
                section="other",
            ),
        ],
    ),
    Job(
        "obchodnik",
        "Obchodník pre gastro prevádzky",
        "SALES",
        "Bratislava, Trnava",
        "plný úväzok",
        "1 600 € brutto + provízie",
        "Predaj a prenájom gastro zariadení a servisných zmlúv reštauráciám, hotelom a jedálňam. Vlastný zoznam firiem, stretnutia u zákazníkov, práca v CRM.",
        "Profil: Hľadám obchodnú pozíciu s vlastnými zákazníkmi.",
        [
            Crit(
                "b2b",
                "Prax v predaji firmám (B2B), aspoň 2 roky",
                True,
                30,
                "Aspoň dva roky predáva firmám a stará sa o vlastných odberateľov.",
                "",
                "",
                "Opíšte obchod, na ktorý ste najviac hrdý. Ako ste zákazníka získali?",
                "Konkrétny zákazník, čo potreboval, ako ho presvedčil, výsledok v číslach.",
                domain=r"obchod|predaj|account",
                min_years=2,
                versions=(
                    "2020 – súčasnosť: obchodný zástupca, Nápoje Plus s.r.o. – predaj firmám, starostlivosť o 60 odberateľov.",
                    "2025 – súčasnosť: predavač, Elektro Svet – predaj v predajni.",
                    "2017 – súčasnosť: administratíva, Úrad práce – spracovanie žiadostí.",
                ),
                section="exp",
            ),
            Crit(
                "crm",
                "Práca s CRM a plánovanie obchodov",
                False,
                15,
                "Denne pracuje v CRM a plánuje si obchody a ďalšie kroky.",
                r"\bCRM\b|pipedrive|salesforce|hubspot|pipeline",
                r"excel|evidenc",
                "Ako si plánujete týždeň a ako viete, ktorému zákazníkovi treba zavolať?",
                "Systém (CRM, pipeline), pravidelné ďalšie kroky, nič sa nestratí.",
                versions=(
                    "Denne pracujem v CRM (Pipedrive), plánujem pipeline a ďalšie kroky.",
                    "Evidenciu zákazníkov vediem v Exceli.",
                    "Bežná práca s počítačom.",
                ),
            ),
            Crit(
                "results",
                "Merateľné obchodné výsledky",
                False,
                20,
                "Uvádza konkrétne čísla: splnený plán, noví zákazníci, objem.",
                r"\d+\s?%|splnil\w* plán|nových (odberateľ|zákazník)",
                r"cie[lľ]|plnil",
                "Aký bol váš plán za minulý rok a koľko ste splnili?",
                "Konkrétne čísla a vysvetlenie, čo k nim viedlo, aj keď plán nesplnil.",
                versions=(
                    "V roku 2025 som splnil plán na 118 % a získal 14 nových odberateľov.",
                    "Pravidelne som plnil obchodné ciele.",
                    "Baví ma spoznávať nových ľudí.",
                ),
                section="other",
            ),
            DRIVING,
            Crit(
                "gastro",
                "Znalosť gastro segmentu",
                False,
                20,
                "Pozná prevádzky reštaurácií, hotelov alebo jedální.",
                r"reštaurá|hotel|gastro|kaviar|jedál",
                r"potravin|maloobchod",
                "Čo podľa vás najviac trápi majiteľa reštaurácie pri kuchynskej technike?",
                "Výpadky v špičke, náklady na energie, personál, servis; vie to spojiť s ponukou.",
                versions=(
                    "Poznám prevádzky reštaurácií a hotelov, predával som im nápoje a vybavenie.",
                    "Mám skúsenosti s maloobchodom v potravinách.",
                    "Zaujímam sa o technológie.",
                ),
            ),
        ],
    ),
    Job(
        "operator",
        "Operátor zákazníckeho centra",
        "CUST",
        "Bratislava, čiastočne z domu",
        "plný úväzok, zmeny",
        "1 350 € brutto + príplatky",
        "Prvá línia pre zákazníkov: telefón, e-mail a chat, zakladanie tiketov, jednoduché riešenia hneď, zložitejšie posunúť na technikov. Ranné a popoludňajšie zmeny, jeden víkend v mesiaci.",
        "Profil: Hľadám prácu v zákazníckom centre.",
        [
            Crit(
                "support",
                "Prax v zákazníckej podpore, aspoň 1 rok",
                True,
                30,
                "Aspoň rok pracuje so zákazníkmi na linke, v podpore alebo v call centre.",
                "",
                "",
                "Spomeňte si na zákazníka, ktorému ste nevedeli hneď pomôcť. Čo ste urobili?",
                "Priznal, že nevie, zistil odpoveď alebo posunul ďalej, a zákazníkovi sa ozval.",
                domain=r"zákazníck|podpor|call cent|helpdesk|linke|linky",
                min_years=1,
                versions=(
                    "2021 – 2025: operátor zákazníckej linky, TeleCom a.s. – telefonická podpora zákazníkov a riešenie reklamácií.",
                    "2026 – súčasnosť: brigáda na zákazníckej linke počas leta.",
                    "2019 – súčasnosť: čašník, Bistro Centrum.",
                ),
                section="exp",
            ),
            Crit(
                "languages",
                "Angličtina aspoň B1",
                True,
                20,
                "Angličtina na úrovni B1 alebo vyššej.",
                r"angli\w*.{0,15}(B1|B2|C1|C2|plynul)|(B1|B2|C1|C2).{0,15}angli",
                r"angli",
                "Teraz prosím pár viet po anglicky: ako by ste zákazníkovi vysvetlili, že technik príde zajtra?",
                "Zrozumiteľne a zdvorilo, chyby nevadia, ak je jasné, čo sa stane a kedy.",
                versions=(
                    "Angličtina B2 (certifikát FCE), slovenčina materinský jazyk.",
                    "Angličtina základy (A2).",
                    "Nemčina A2.",
                ),
                section="lang",
            ),
            Crit(
                "tools",
                "Práca s ticketovacím systémom",
                False,
                20,
                "Pracoval s tiketmi, helpdeskom alebo podobným systémom.",
                r"tiket|ticket|zendesk|freshdesk|jira",
                r"outlook|databáz",
                "Ako si udržíte prehľad, keď máte naraz otvorených dvadsať požiadaviek?",
                "Tikety, priority, termíny, poznámky pre kolegov.",
                versions=(
                    "Tikety som riešil v systéme Zendesk, poznám SLA a eskalácie.",
                    "Pracujem s Outlookom a internými databázami.",
                    "Ovládam sociálne siete.",
                ),
            ),
            Crit(
                "written",
                "Písomná komunikácia (e-mail, chat)",
                False,
                15,
                "Má skúsenosť s odpoveďami zákazníkom písomne.",
                r"písomn|chat",
                r"e-mail",
                "Napíšte zákazníkovi dve vety: jeho reklamácia bola zamietnutá, lebo zariadenie bolo poškodené pádom.",
                "Zdvorilo, jasný dôvod, čo môže zákazník urobiť ďalej.",
                versions=(
                    "Odpovedal som zákazníkom písomne cez e-mail aj chat.",
                    "Komunikujem aj e-mailom.",
                    "Rád telefonujem.",
                ),
                section="other",
            ),
            Crit(
                "shifts",
                "Ochota pracovať na zmeny",
                False,
                15,
                "Môže pracovať na ranné aj popoludňajšie zmeny a občas cez víkend.",
                r"na zmeny|zmenov|víkend|nočn",
                r"rann|popoludn|flexib",
                "Zmeny sú ranné a popoludňajšie, jeden víkend v mesiaci. Ako vám to vyhovuje?",
                "Jasná odpoveď, prípadné obmedzenia povie hneď.",
                versions=(
                    "Môžem pracovať na zmeny aj cez víkendy.",
                    "Preferujem ranné hodiny, inak som flexibilný.",
                    "Hľadám prácu v pracovné dni od 8 do 16.",
                ),
                section="other",
            ),
        ],
    ),
]
JOB_BY_KEY = {j.key: j for j in JOBS}
# short names for the candidate cards ("Chýba: vodičák B")
SHORT = {
    "elec": "elektro osvedčenie",
    "exp": "prax 2 roky",
    "driving": "vodičák B",
    "gastro": "gastro skúsenosti",
    "customer": "komunikácia",
    "b2b": "B2B prax 2 roky",
    "crm": "CRM",
    "results": "výsledky v číslach",
    "support": "prax v podpore",
    "languages": "angličtina B1",
    "tools": "tikety",
    "written": "písomná komunikácia",
    "shifts": "zmeny",
}

SECTIONS = [
    ("exp", "Pracovné skúsenosti"),
    ("edu", "Vzdelanie"),
    ("skills", "Znalosti"),
    ("lang", "Jazyky"),
    ("other", "Ostatné"),
]
CITIES = ["Bratislava", "Pezinok", "Senec", "Trnava", "Malacky", "Šamorín"]
STREETS = ["Hlavná", "Krátka", "Lipová", "Záhradná", "Školská", "Dlhá"]
SOURCES = ["Profesia.sk", "LinkedIn", "odporúčanie zamestnanca", "web Vektra Servis", "Úrad práce"]


def build_cv(
    r: random.Random,
    job: Job,
    levels: dict[str, int],
    *,
    name: str,
    email: str,
    phone: str,
    woman: bool = False,
) -> str:
    """A CV with the given level (2, 1, 0) for each criterion. Contact data on top."""
    parts: dict[str, list[str]] = {k: [] for k, _ in SECTIONS}
    for c in job.criteria:
        parts[c.section].append(c.versions[2 - levels[c.key]])
    if not parts["edu"]:
        parts["edu"].append(
            r.choice(
                [
                    "Gymnázium, maturita.",
                    "Stredná odborná škola, maturita.",
                    "Obchodná akadémia, maturita.",
                ]
            )
        )
    if not parts["lang"]:
        parts["lang"].append(r.choice(["Slovenčina materinský jazyk.", "Slovenčina, čeština."]))
    year = r.randint(1972, 2003)
    lines = [
        f"Meno: {name}",
        f"E-mail: {email}",
        f"Telefón: {phone}",
        f"Dátum narodenia: {r.randint(1, 28)}. {r.randint(1, 12)}. {year}",
        f"Adresa: {r.choice(STREETS)} {r.randint(1, 60)}, {r.choice(CITIES)}",
        f"Štátna príslušnosť: {r.choice(['SR', 'SR', 'SR', 'ČR', 'Ukrajina'])}",
        "",
        job.profile,
    ]
    for key, title in SECTIONS:
        if parts[key]:
            lines += ["", f"{title}:"] + [f"- {t}" for t in parts[key]]
    text = "\n".join(lines)
    return as_woman(text) if woman else text


def as_woman(text: str) -> str:
    """The same CV written by a woman: past tense and a few adjectives change."""
    text = re.sub(r"\b(\w+l) (by )?som\b", r"\1a \2som", text)
    text = re.sub(r"\bsom (\w+l)\b", r"som \1a", text)
    for a, b in [
        ("Rád ", "Rada "),
        ("flexibilný", "flexibilná"),
        ("zvyknutý", "zvyknutá"),
        ("hrdý", "hrdá"),
    ]:
        text = text.replace(a, b)
    return text
