"""P8: building blocks for made-up sales call transcripts.

A transcript is put together from five parts of a sales call (opening, discovery, value,
objection, next step). Each part exists in three versions: 2 = done well, 1 = done
partly, 0 = missing or done badly. A rep's skill profile says how likely each version is,
so the demo reps differ the way real reps do. The reviewer never sees these levels: it
reads only the finished text.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

REP = "Obchodník"
CUSTOMER = "Zákazník"


@dataclass(frozen=True)
class Scenario:
    key: str
    label: str
    topic: str  # "o vybavenie novej prevádzky"
    product: str
    need_q: str
    need_a: str
    pain_q: str
    pain_a: str
    summary: str
    benefit: str
    features: str
    objection: str
    objection_probe: str
    objection_answer: str
    objection_reply: str
    next_good: str


SCENARIOS: list[Scenario] = [
    Scenario(
        key="new_site",
        label="Prvý hovor: nová prevádzka",
        topic="o vybavenie novej kaviarne",
        product="kávovar a chladiacu vitrínu",
        need_q="Koľko káv denne plánujete a koľko máte miesta za barom?",
        need_a="Rátame so 150 kávami denne, bar má asi tri metre.",
        pain_q="Čo vás na doterajšom kávovare trápilo najviac?",
        pain_a="Pokazil sa nám v sobotu a servis prišiel až v utorok. Prišli sme o celý víkend.",
        summary="Ak tomu dobre rozumiem, potrebujete stroj na 150 káv denne do troch metrov baru a hlavne istotu, že víkendová porucha vás nezastaví.",
        benefit="Pri 150 kávach denne vám stačí dvojpákový stroj. A so zmluvou Premium príde technik do 8 hodín aj v sobotu, takže víkend, aký ste zažili, sa nezopakuje.",
        features="Ten stroj má dva bojlery, PID reguláciu, 15 barov, LED displej, automatické čistenie, nerezové telo a tri programy na mlieko.",
        objection="Je to dosť drahé. Inde sme mali ponuku o 15 percent lacnejšie.",
        objection_probe="Rozumiem, cena je dôležitá. Môžem sa spýtať, čo bolo v tej lacnejšej ponuke zahrnuté? Bol tam aj servis a náhradný stroj?",
        objection_answer="Servis tam nebol, ten by sme riešili zvlášť.",
        objection_reply="Rozumiem. Keď k nej pripočítate servisnú zmluvu, vychádza to podobne. U nás je servis v cene a pri poruche dostanete náhradný stroj.",
        next_good="Pripravím ponuku v dvoch variantoch, kúpa a prenájom, a pošlem ju do štvrtka. V piatok o 10:00 vám zavolám a prejdeme ju spolu. Vyhovuje vám to?",
    ),
    Scenario(
        key="extension",
        label="Rozšírenie zmluvy",
        topic="o rozšírenie vašej zmluvy o umývačku riadu",
        product="umývačku riadu",
        need_q="Koľko jedál denne vydávate a ako dnes umývate riad?",
        need_a="Asi 200 obedov. Umývame ručne a dve kuchárky na to strácajú hodinu denne.",
        pain_q="Čo je pre vás pri umývaní najväčší problém?",
        pain_a="Cez obed nestíhame a chýbajú nám taniere.",
        summary="Ak to zhrniem, pri 200 obedoch vám ručné umývanie berie hodinu práce denne a cez obed vám chýbajú taniere.",
        benefit="Tunelová umývačka umyje kôš za 90 sekúnd, takže cez obed budete mať taniere stále k dispozícii a kuchárkam sa uvoľní tá hodina denne.",
        features="Umývačka má 90-sekundový cyklus, dvojitú stenu, zmäkčovač vody, dávkovač chémie, digitálny panel a spotrebu 2 litre na kôš.",
        objection="Neviem, či sa nám to teraz oplatí. Musím to prebrať so šéfom.",
        objection_probe="Chápem. Čo bude pre šéfa pri rozhodovaní najdôležitejšie: cena mesačne, alebo úspora práce?",
        objection_answer="Asi to, koľko to bude stáť mesačne oproti tomu, čo ušetríme.",
        objection_reply="Rozumiem. Pripravím mu jednoduchý prepočet: mesačná splátka oproti hodine práce denne. Bude to na jednej strane.",
        next_good="Prepočet pošlem zajtra do obeda. Môžeme si dať v utorok o 14:00 krátky hovor aj so šéfom? Platí?",
    ),
    Scenario(
        key="renewal",
        label="Obnova zmluvy",
        topic="o obnovu servisnej zmluvy, ktorá vám končí v januári",
        product="servisnú zmluvu Business",
        need_q="Ako ste boli tento rok spokojní so servisom a čo by ste chceli zmeniť?",
        need_a="Väčšinou dobre, ale dvakrát technik meškal a raz chýbal diel.",
        pain_q="Čo vám v tých prípadoch spôsobilo najväčšie problémy?",
        pain_a="Keď chýbal diel, konvektomat stál tri dni a museli sme zúžiť menu.",
        summary="Takže so servisom ste v zásade spokojní, ale tri dni bez konvektomatu kvôli chýbajúcemu dielu sú pre vás problém.",
        benefit="V novej zmluve držíme diely na váš konvektomat priamo na sklade v Žiline, takže oprava bude do 24 hodín a nebudete musieť meniť menu.",
        features="Zmluva Business obsahuje reakciu do 24 hodín, dve preventívne prehliadky, telefonickú podporu, zľavu 10 % na diely a online portál.",
        objection="Iná firma nám ponúkla servis lacnejšie. Zvažujeme, že prejdeme k nim.",
        objection_probe="Rozumiem, že to zvažujete. Môžem sa spýtať, akú reakčnú dobu vám garantujú a či majú diely na váš typ skladom?",
        objection_answer="To presne neviem, pýtali sme sa hlavne na cenu.",
        objection_reply="Odporúčam si to od nich vypýtať písomne. Pri vašom výpadku troch dní je reakčná doba a dostupnosť dielov dôležitejšia ako rozdiel v cene.",
        next_good="Pošlem vám dnes porovnanie oboch zmlúv po bodoch. Zavolám vo štvrtok o 9:30 a dohodneme sa. Vyhovuje?",
    ),
    Scenario(
        key="follow_up",
        label="Hovor po ukážke",
        topic="po minulotýždňovej ukážke konvektomatu",
        product="konvektomat Vapor 10",
        need_q="Ako sa konvektomat na ukážke osvedčil vašim kuchárom a čo by potrebovali inak?",
        need_a="Kuchárom sa páčil, len sa báli, že ho nebudú vedieť nastaviť.",
        pain_q="Ktoré jedlá sú pre vás najdôležitejšie, aby mu kuchári verili?",
        pain_a="Hlavne pečené mäso a ryby. Dnes ich robíme v rúre a často sú presušené.",
        summary="Ak tomu dobre rozumiem, konvektomat sa kuchárom páčil, ale potrebujú istotu pri mäse a rybách a pomoc s nastavením.",
        benefit="K Vapor 10 dodávame zaškolenie priamo u vás a nastavíme programy na vaše mäso a ryby. Kuchári potom len stlačia program a jedlo nebude presušené.",
        features="Vapor 10 má 10 zásuviek GN 1/1, vlhkostnú sondu, 100 programov, automatické umývanie, dotykový panel a Wi-Fi.",
        objection="Momentálne nemáme čas to riešiť, je pred Vianocami veľa práce.",
        objection_probe="Chápem, pred Vianocami je to náročné. Bolo by pre vás lepšie, keby sme inštaláciu naplánovali na január, keď je pokojnejšie?",
        objection_answer="Január by bol lepší, áno.",
        objection_reply="Dobre. Ponuku teda pripravíme s inštaláciou v januári a zaškolenie spravíme v deň inštalácie.",
        next_good="Pošlem ponuku s januárovým termínom do piatka a v pondelok o 11:00 sa ozvem. Platí?",
    ),
]

SCENARIO_LABEL = {sc.key: sc.label for sc in SCENARIOS}

# Probability of version 2 (good), 1 (partial), 0 (poor) for each part of the call.
Profile = dict[str, tuple[float, float, float]]
PROFILES: list[tuple[str, Profile]] = [
    (
        "Skúsený a vyvážený",
        {
            "opening": (0.8, 0.2, 0.0),
            "discovery": (0.7, 0.3, 0.0),
            "value": (0.7, 0.3, 0.0),
            "objection": (0.6, 0.35, 0.05),
            "next": (0.8, 0.2, 0.0),
        },
    ),
    (
        "Dobre sa pýta, slabšie uzatvára",
        {
            "opening": (0.6, 0.4, 0.0),
            "discovery": (0.85, 0.15, 0.0),
            "value": (0.6, 0.4, 0.0),
            "objection": (0.5, 0.4, 0.1),
            "next": (0.15, 0.45, 0.4),
        },
    ),
    (
        "Veľa rozpráva, málo sa pýta",
        {
            "opening": (0.7, 0.3, 0.0),
            "discovery": (0.05, 0.35, 0.6),
            "value": (0.1, 0.3, 0.6),
            "objection": (0.2, 0.4, 0.4),
            "next": (0.4, 0.4, 0.2),
        },
    ),
    (
        "Priemerný",
        {
            "opening": (0.4, 0.5, 0.1),
            "discovery": (0.35, 0.5, 0.15),
            "value": (0.35, 0.5, 0.15),
            "objection": (0.3, 0.5, 0.2),
            "next": (0.4, 0.45, 0.15),
        },
    ),
    (
        "Zlepšuje sa",  # starts weak, gets better call by call
        {
            "opening": (0.2, 0.5, 0.3),
            "discovery": (0.15, 0.45, 0.4),
            "value": (0.15, 0.45, 0.4),
            "objection": (0.1, 0.5, 0.4),
            "next": (0.2, 0.5, 0.3),
        },
    ),
]
IMPROVING = 4  # index in PROFILES


def _level(r: random.Random, p: tuple[float, float, float], boost: float = 0.0) -> int:
    good, part, _poor = p
    good = min(1.0, good + boost)
    part = min(1.0 - good, part)
    x = r.random()
    return 2 if x < good else 1 if x < good + part else 0


def build_transcript(
    r: random.Random,
    sc: Scenario,
    profile: Profile,
    *,
    rep_name: str,
    contact_name: str,
    boost: float = 0.0,
    objection: bool | None = None,
) -> tuple[str, dict[str, int]]:
    """A transcript and the hidden levels used to build it (for tests, never shown)."""
    rep_first = rep_name.split(" ")[0]
    lv = {k: _level(r, p, boost) for k, p in profile.items()}
    has_objection = r.random() < 0.75 if objection is None else objection
    lines: list[tuple[str, str]] = []

    def rep(t: str) -> None:
        lines.append((REP, t))

    def cus(t: str) -> None:
        lines.append((CUSTOMER, t))

    # opening
    if lv["opening"] == 2:
        rep(
            f"Dobrý deň, tu {rep_name} z Vektra Servis. Volám, lebo sme sa bavili {sc.topic}. "
            "Máte teraz desať minút? Spýtal by som sa pár otázok a potom navrhnem ďalší postup."
        )
        cus("Dobrý deň, áno, desať minút mám.")
    elif lv["opening"] == 1:
        rep(f"Dobrý deň, tu {rep_first}, Vektra Servis. Volám {sc.topic}.")
        cus("Dobrý deň.")
    else:
        rep(
            f"Dobrý deň, Vektra Servis. Máme teraz akciu na {sc.product}, chcel som vám to ponúknuť."
        )
        cus("Aha. A s kým hovorím?")
        rep(f"{rep_first}, z obchodu.")

    # discovery
    if lv["discovery"] == 2:
        rep(sc.need_q)
        cus(sc.need_a)
        rep(sc.pain_q)
        cus(sc.pain_a)
        rep(sc.summary)
        cus("Áno, presne tak.")
    elif lv["discovery"] == 1:
        rep(sc.need_q)
        cus(sc.need_a)
        rep("Dobre. A servis by ste chceli tiež?")
        cus("Asi áno.")
    else:
        rep(
            f"Tak vám poviem, čo ponúkame. {sc.features} Robíme to už pätnásť rokov, máme stovky "
            "zákazníkov po celom Slovensku a všetci sú spokojní. Dodávame aj inštaláciu a servis."
        )
        cus("Hm, dobre.")

    # value
    if lv["value"] == 2:
        rep(sc.benefit)
        cus("To znie dobre.")
    elif lv["value"] == 1:
        rep("Naše zariadenia sú spoľahlivé a máme dobrý servis, určite budete spokojní.")
        cus("Dobre.")
    else:
        rep(f"A ešte k tomu: {sc.features}")
        cus("Aha.")

    # objection
    if has_objection:
        cus(sc.objection)
        if lv["objection"] == 2:
            rep(sc.objection_probe)
            cus(sc.objection_answer)
            rep(sc.objection_reply)
            cus("Dobre, to dáva zmysel.")
        elif lv["objection"] == 1:
            rep("Rozumiem. Skúsim sa pozrieť, či by sa dala dať nejaká zľava.")
            cus("Dobre, uvidíme.")
        else:
            rep("No, lepšie to už nebude, to je naša cena a podmienky.")
            cus("Hm.")

    # next step
    if lv["next"] == 2:
        rep(sc.next_good)
        cus("Áno, platí.")
    elif lv["next"] == 1:
        rep("Pošlem vám ponuku e-mailom.")
        cus("Dobre, ďakujem.")
    else:
        rep("Tak si to premyslite a keď tak sa ozvite.")
        cus("Dobre, dovidenia.")

    text = "\n".join(f"{who}: {t}" for who, t in lines)
    return text, {**lv, "objection": lv["objection"] if has_objection else -1}
