"""P10 learning: learning paths and the quiz questions written for the knowledge base articles.

Questions are written by hand, two per article, as a trainer would: each has one answer
that the article states and three wrong answers that sound plausible. Claude can draft more
when it is switched on; those are marked "claude" so a person can check them.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Q:
    article: str  # article title
    question: str
    right: str
    wrong: tuple[str, str, str]


QUESTIONS: list[Q] = [
    Q(
        "Chladiaci box nechladí: postup pred výjazdom",
        "Pri akej teplote v chladiacom boxe sa zakladá urgentný tiket?",
        "nad 8 °C",
        ("nad 4 °C", "nad 12 °C", "až pri 15 °C"),
    ),
    Q(
        "Chladiaci box nechladí: postup pred výjazdom",
        "Čo sa robí s mriežkou kondenzátora pred výjazdom?",
        "vyčistí sa",
        ("vymení sa", "odpojí sa", "netreba s ňou nič robiť"),
    ),
    Q(
        "Kódy chýb kávovaru Barista Pro",
        "Čo znamená chyba E12 na kávovare Barista Pro?",
        "nízky tlak vody",
        ("prehriatie bojlera", "chyba mlynčeka", "porucha elektroniky"),
    ),
    Q(
        "Kódy chýb kávovaru Barista Pro",
        "Pri ktorej chybe kávovaru Barista Pro je vždy potrebný výjazd?",
        "E30",
        ("E05", "E12", "E21"),
    ),
    Q(
        "Ročná prehliadka konvektomatu Vapor 10",
        "Ako dlho trvá ročná prehliadka konvektomatu Vapor 10?",
        "90 minút",
        ("30 minút", "60 minút", "3 hodiny"),
    ),
    Q(
        "Ročná prehliadka konvektomatu Vapor 10",
        "V akom stave musí byť konvektomat pred prehliadkou?",
        "vychladnutý",
        ("zahriaty na 100 °C", "bez vody v nádrži", "odpojený od siete na 24 hodín"),
    ),
    Q(
        "Výmena tesnenia dvierok Hydra 600",
        "Aké je číslo dielu tesnenia dvierok umývačky Hydra 600?",
        "HY-600-12",
        ("HY-600-21", "HD-600-12", "HY-60-12"),
    ),
    Q(
        "Výmena tesnenia dvierok Hydra 600",
        "Treba pri výmene tesnenia Hydra 600 vypúšťať nádrž?",
        "nie",
        ("áno, vždy", "len pri teplej vode", "len pri prvej výmene"),
    ),
    Q(
        "Ako evidovať reklamáciu opravy",
        "Ako dlho platí reklamácia opravy?",
        "90 dní od výjazdu",
        ("30 dní od výjazdu", "6 mesiacov", "2 roky"),
    ),
    Q(
        "Ako evidovať reklamáciu opravy",
        "Koľko zaplatí zákazník za výjazd pri uznanej reklamácii opravy?",
        "nič, je bezplatný",
        ("polovicu ceny", "len dopravu", "plnú cenu"),
    ),
    Q(
        "Rozdiely medzi zmluvami Business a Premium",
        "Do kedy musí technik zasiahnuť pri zmluve Premium?",
        "do 4 hodín, 24/7",
        ("do 8 hodín v pracovné dni", "do 24 hodín", "do 2 hodín v pracovné dni"),
    ),
    Q(
        "Rozdiely medzi zmluvami Business a Premium",
        "Ktorá zmluva má náhradné zariadenie zdarma?",
        "Premium",
        ("Business", "obe", "žiadna"),
    ),
    Q(
        "Pravidlá vernostného programu",
        "Koľko bodov treba na servisný výjazd zdarma?",
        "1 000",
        ("500", "2 000", "10 000"),
    ),
    Q(
        "Pravidlá vernostného programu",
        "Ako dlho platia vernostné body?",
        "24 mesiacov",
        ("12 mesiacov", "do konca roka", "natrvalo"),
    ),
    Q(
        "Ako odpovedať na sťažnosť",
        "Čo nesmie operátor pri sťažnosti urobiť bez schválenia vedúceho?",
        "sľúbiť kompenzáciu",
        ("ospravedlniť sa", "povedať termín riešenia", "poďakovať zákazníkovi"),
    ),
    Q(
        "Ako odpovedať na sťažnosť",
        "Čo má odpoveď na sťažnosť obsahovať okrem ospravedlnenia?",
        "čo urobíme a dokedy",
        (
            "zľavu na ďalší servis",
            "meno technika, ktorý chybu spravil",
            "odkaz na obchodné podmienky",
        ),
    ),
    Q(
        "Pokladnica T15 po výpadku prúdu nenabehne",
        "Ako dlho sa drží tlačidlo napájania pokladnice T15 po výpadku?",
        "15 sekúnd",
        ("3 sekundy", "30 sekúnd", "1 minútu"),
    ),
    Q(
        "Pokladnica T15 po výpadku prúdu nenabehne",
        "Čo urobiť, keď na pokladnici T15 svieti len modrá dióda?",
        "pripojiť sa na diaľku a spustiť opravu z menu Servis",
        ("poslať technika", "vymeniť zdroj", "obnoviť výrobné nastavenia"),
    ),
    Q(
        "Offline režim eKasa",
        "Ako dlho môže pokladnica blokovať v offline režime eKasa?",
        "až 48 hodín",
        ("12 hodín", "24 hodín", "7 dní"),
    ),
    Q(
        "Offline režim eKasa",
        "Je bloček vydaný offline platný?",
        "áno",
        ("nie, treba ho vystaviť znova", "len do 100 €", "len s pečiatkou"),
    ),
    Q(
        "Odporúčané nastavenie Wi-Fi v prevádzke",
        "Aké pásmo Wi-Fi odporúčame pre pokladnice?",
        "5 GHz",
        ("2,4 GHz", "6 GHz", "je to jedno"),
    ),
    Q(
        "Odporúčané nastavenie Wi-Fi v prevádzke",
        "Najviac ako ďaleko má byť prístupový bod od kuchynského displeja?",
        "10 m",
        ("3 m", "25 m", "50 m"),
    ),
    Q(
        "Obnova prístupu do zákazníckeho portálu",
        "Podľa čoho overíte totožnosť volajúceho pred obnovou prístupu do portálu?",
        "podľa kontaktnej osoby v zmluve",
        ("podľa čísla faktúry", "podľa hlasu", "netreba overovať"),
    ),
    Q(
        "Obnova prístupu do zákazníckeho portálu",
        "Kam sa posiela odkaz na obnovu hesla?",
        "na e-mail kontaktnej osoby",
        ("SMS na ľubovoľné číslo", "do chatu", "operátor povie heslo do telefónu"),
    ),
    Q(
        "Šablóna ponuky na vybavenie prevádzky",
        "Čo z tohto nemusí byť v ponuke na vybavenie prevádzky?",
        "referencie iných zákazníkov",
        ("zoznam zariadení", "servisná zmluva", "termín dodania"),
    ),
    Q(
        "Šablóna ponuky na vybavenie prevádzky",
        "Aké formy získania zariadení ponuka uvádza?",
        "prenájom alebo kúpu",
        ("len kúpu", "len prenájom", "leasing cez banku"),
    ),
    Q(
        "Zľavy pre siete prevádzok",
        "Akú zľavu dostane sieť so 4 prevádzkami?",
        "5 %",
        ("3 %", "8 %", "10 %"),
    ),
    Q(
        "Zľavy pre siete prevádzok",
        "Kto schvaľuje zľavu vyššiu ako 8 %?",
        "manažér obchodu",
        ("obchodník sám", "vedúca fakturácie", "konateľ"),
    ),
    Q(
        "Ako vystaviť dobropis",
        "Od akej sumy schvaľuje dobropis vedúca fakturácie?",
        "nad 500 €",
        ("nad 100 €", "nad 1 000 €", "vždy"),
    ),
    Q(
        "Ako vystaviť dobropis",
        "Kam sa píše dôvod dobropisu?",
        "do poznámky",
        ("do predmetu e-mailu", "do názvu súboru", "nikam"),
    ),
    Q(
        "Postup pri upomienkach",
        "Kedy sa posiela prvá upomienka?",
        "7 dní po splatnosti",
        ("v deň splatnosti", "14 dní po splatnosti", "30 dní po splatnosti"),
    ),
    Q(
        "Postup pri upomienkach",
        "Čo nasleduje po druhej upomienke?",
        "telefonát obchodníka",
        ("tretia upomienka", "exekúcia", "zastavenie servisu"),
    ),
    Q(
        "Sledovanie zásielky u dopravcu",
        "Kde nájdete číslo zásielky?",
        "v objednávke",
        ("na faktúre", "v e-maile dopravcu", "v sklade"),
    ),
    Q(
        "Sledovanie zásielky u dopravcu",
        "Pri akom meškaní kontaktujete dispečing dopravcu?",
        "nad 1 deň",
        ("hneď pri prvej hodine", "nad 3 dni", "nad týždeň"),
    ),
    Q(
        "Vrátenie dielu",
        "Do kedy si kuriér vyzdvihne vrátený diel?",
        "do 3 dní",
        ("v ten istý deň", "do 7 dní", "do 14 dní"),
    ),
    Q(
        "Vrátenie dielu",
        "V akom stave musí byť vrátený diel?",
        "nepoužitý, v pôvodnom obale",
        ("funkčný, obal nevadí", "aj použitý, ak je čistý", "v akomkoľvek stave"),
    ),
    Q(
        "Poškodenie pri preprave",
        "Do kedy musí zákazník poslať fotky poškodenej zásielky?",
        "do 48 hodín od doručenia",
        ("do 24 hodín", "do 7 dní", "do 30 dní"),
    ),
    Q(
        "Poškodenie pri preprave",
        "Akú kategóriu má tiket pri poškodení zásielky?",
        "Poškodenie",
        ("Reklamácia", "Doprava", "Vratky"),
    ),
]

# every path starts with what everyone in the company needs to know
SHARED = ["Rozdiely medzi zmluvami Business a Premium", "Ako odpovedať na sťažnosť"]
PATH_NAMES = {
    "TECH": "Technik: servis a diagnostika",
    "CUST": "Zákaznícke centrum: prvá línia",
    "IT": "IT podpora: pokladnice a siete",
    "SALES": "Obchod: ponuky a ceny",
    "BILL": "Fakturácia: doklady a pohľadávky",
    "LOG": "Logistika: zásielky a vratky",
}
