"""Fictional source material for the seed. No real people or companies.

The demo company is "Vektra Servis s.r.o.", a supplier of professional kitchen,
cooling and point-of-sale equipment with its own service, IT support and delivery.
"""

from __future__ import annotations

ORG_NAME = "Vektra Servis s.r.o."
ORG_DOMAIN = "vektra-servis.demo"

# code, name, mailbox, phone, description, teams
DEPARTMENTS: list[tuple[str, str, str, str, str, list[str]]] = [
    (
        "TECH",
        "Technické centrum",
        "servis",
        "+421 2 5000 1100",
        "Poruchy a servis zariadení, výjazdy technikov, inštalácie.",
        ["Servis v teréne", "Diagnostika", "Inštalácie"],
    ),
    (
        "CUST",
        "Zákaznícke centrum",
        "info",
        "+421 2 5000 1000",
        "Prvý kontakt, reklamácie, otázky k zmluvám a záruke.",
        ["Prvá línia", "Reklamácie", "Vernostný program"],
    ),
    (
        "IT",
        "IT podpora",
        "it",
        "+421 2 5000 1200",
        "Pokladnice, eKasa, siete, zákaznícky portál a softvér.",
        ["Helpdesk", "Siete a infraštruktúra", "Aplikácie"],
    ),
    (
        "SALES",
        "Obchodné centrum",
        "obchod",
        "+421 2 5000 1300",
        "Ponuky, nové zmluvy, rozšírenia a kľúčoví zákazníci.",
        ["Noví zákazníci", "Kľúčoví zákazníci"],
    ),
    (
        "BILL",
        "Fakturácia",
        "fakturacia",
        "+421 2 5000 1400",
        "Faktúry, dobropisy, platby a upomienky.",
        ["Fakturácia", "Pohľadávky"],
    ),
    (
        "LOG",
        "Logistika",
        "logistika",
        "+421 2 5000 1500",
        "Doručenie, preprava, sklad náhradných dielov, vratky.",
        ["Doprava", "Sklad dielov"],
    ),
]

FIRST_M = [
    "Peter",
    "Martin",
    "Tomáš",
    "Jakub",
    "Michal",
    "Lukáš",
    "Marek",
    "Juraj",
    "Ondrej",
    "Matej",
    "Filip",
    "Adam",
    "Róbert",
    "Pavol",
    "Ján",
    "Dávid",
    "Patrik",
    "Radoslav",
    "Igor",
    "Viktor",
    "Miroslav",
    "Stanislav",
    "Šimon",
    "Vojtěch",
    "Jiří",
    "Karel",
]
FIRST_F = [
    "Jana",
    "Lucia",
    "Zuzana",
    "Katarína",
    "Martina",
    "Simona",
    "Veronika",
    "Monika",
    "Andrea",
    "Eva",
    "Petra",
    "Barbora",
    "Kristína",
    "Natália",
    "Lenka",
    "Ivana",
    "Michaela",
    "Dominika",
    "Tereza",
    "Alžbeta",
    "Klára",
    "Soňa",
    "Silvia",
    "Hana",
]
# masculine surnames; the feminine form is derived
SURNAMES = [
    "Novák",
    "Kováč",
    "Horváth",
    "Varga",
    "Tóth",
    "Baláž",
    "Molnár",
    "Szabó",
    "Lukáč",
    "Kollár",
    "Šimko",
    "Kráľ",
    "Hudák",
    "Polák",
    "Gajdoš",
    "Oravec",
    "Bartoš",
    "Urban",
    "Benko",
    "Rusnák",
    "Mihálik",
    "Sedlák",
    "Ďurica",
    "Vlček",
    "Kubiš",
    "Hrušovský",
    "Bielik",
    "Masár",
    "Kvasnica",
    "Zelenák",
    "Dvořák",
    "Procházka",
    "Krejčí",
    "Holub",
    "Marek",
    "Šťastný",
    "Kopecký",
    "Fiala",
    "Hanák",
    "Ondruš",
    "Čierny",
    "Mráz",
    "Jurčo",
    "Paulík",
    "Tomko",
    "Hlinka",
]

CITIES_SK = [
    "Bratislava",
    "Košice",
    "Žilina",
    "Banská Bystrica",
    "Nitra",
    "Prešov",
    "Trnava",
    "Trenčín",
    "Poprad",
    "Martin",
    "Zvolen",
    "Piešťany",
]
CITIES_CZ = ["Brno", "Ostrava", "Olomouc", "Praha", "Zlín"]
STREETS = [
    "Hlavná",
    "Námestie SNP",
    "Štúrova",
    "Mlynská",
    "Záhradnícka",
    "Priemyselná",
    "Kpt. Nálepku",
    "Hviezdoslavova",
    "Dlhá",
    "Pražská",
    "Komenského",
    "Lipová",
]

# segment, prefixes used to build a company name, tag pool
SEGMENTS: list[tuple[str, list[str]]] = [
    ("Reštaurácia", ["Reštaurácia", "Bistro", "Krčma"]),
    ("Hotel", ["Hotel", "Penzión", "Horský hotel"]),
    ("Maloobchod", ["Potraviny", "Večierka", "Market"]),
    ("Jedáleň", ["Závodná jedáleň", "Školská jedáleň"]),
    ("Pekáreň", ["Pekáreň", "Cukráreň"]),
    ("Kaviareň", ["Kaviareň", "Espresso bar"]),
    ("Catering", ["Catering", "Gastro"]),
]
NAME_WORDS = [
    "Lipnica",
    "Brezina",
    "Jarabina",
    "Kalina",
    "Medovka",
    "Bystrina",
    "Skalka",
    "Rozálka",
    "Hôrka",
    "Javorina",
    "Kamenec",
    "Lúčka",
    "Vŕbovec",
    "Zlatá klas",
    "Pod Hájom",
    "Na Korze",
    "U Mlyna",
    "Pri Fontáne",
    "Stará pošta",
    "Modrý dvor",
    "Tri lipy",
    "Mlynárka",
    "Kvetná",
    "Slnečnica",
    "Severka",
    "Zelený vŕšok",
    "Biela veža",
    "Kotva",
    "Jazierko",
    "Orech",
    "Vinica",
    "Dubina",
    "Studnička",
    "Kaštieľ",
    "Hrebienok",
    "Sokolík",
    "Strážca",
    "Rybárska bašta",
    "Polárka",
    "Ranná rosa",
    "Sedem duchov",
    "Vlčí kút",
    "Pri bráne",
    "Mestský park",
    "Nová stanica",
    "Kamenný most",
    "Starý trh",
    "Breznica",
    "Halka",
    "Vatra",
    "Kopanica",
    "Medzi mostami",
    "Pod Zámkom",
    "Rozkvet",
    "Klások",
    "Čajka",
    "Lesná",
    "Údolie",
    "Hviezdička",
    "Zlatý kohút",
]
LEGAL = ["s.r.o.", "s.r.o.", "s.r.o.", "a.s.", "spol. s r.o."]
COMPANY_TAGS = [
    "VIP",
    "nový zákazník",
    "sieť prevádzok",
    "sezónny",
    "rizikový",
    "platí neskoro",
    "referencia",
    "expanzia",
    "renegociácia",
    "sťažnosti",
]
CONTACT_POSITIONS = [
    "konateľ",
    "prevádzkový manažér",
    "šéfkuchár",
    "vedúci prevádzky",
    "nákupca",
    "účtovníčka",
    "IT správca",
    "majiteľ",
    "zástupca vedúceho",
    "technik údržby",
]

PRODUCTS = [
    ("Servisná zmluva Premium (24/7)", 389.0),
    ("Servisná zmluva Business", 189.0),
    ("Prenájom chladiacej techniky", 245.0),
    ("Kávovar Barista Pro, prenájom", 129.0),
    ("POS pokladnica a eKasa, licencia s podporou", 59.0),
    ("Managed IT Basic", 149.0),
    ("Umývačka riadu Hydra 600, prenájom", 98.0),
    ("Konvektomat Vapor 10, servisný balík", 75.0),
]
ORDER_ITEMS = [
    ("Tesnenie dverí chladiaceho boxu, 2 ks", 84.0),
    ("Kávovar Barista Pro", 4890.0),
    ("Termotlačiareň bločkov TP-80", 219.0),
    ("Mlynček na kávu Gran 64", 1190.0),
    ("Chladiaca vitrína Arktis 1200", 3650.0),
    ("Odvápňovacie tablety, 10 balení", 69.0),
    ("Konvektomat Vapor 10", 7900.0),
    ("Dotykový POS terminál T15", 1290.0),
    ("Filter na vodu AquaClean, 6 ks", 132.0),
    ("Umývačka riadu Hydra 600", 3280.0),
    ("Servisný výjazd a práca technika", 145.0),
    ("Kompresor pre chladiaci box", 760.0),
]

# Ticket scenarios per department code:
# (category, subject, customer message, priority weights low/normal/high/urgent, tags)
TICKET_SCENARIOS: dict[str, list[tuple[str, str, str, tuple[int, int, int, int], list[str]]]] = {
    "TECH": [
        (
            "Porucha chladenia",
            "Chladiaci box nechladí, teplota 11 °C",
            "Dobrý deň, od rána nám chladiaci box v kuchyni drží len 11 °C. Máme v ňom mäso na "
            "obed. Kompresor sa podľa zvuku zapína a vypína. Viete poslať technika ešte dnes?",
            (0, 1, 4, 5),
            ["výjazd", "potraviny v ohrození"],
        ),
        (
            "Kávovary",
            "Kávovar hlási chybu E12",
            "Kávovar Barista Pro pri príprave espressa ukáže chybu E12 a zastaví sa. Reštart "
            "pomohol na pár minút. Ráno máme najväčší nápor, prosím o rýchle riešenie.",
            (0, 3, 5, 2),
            ["kávovar"],
        ),
        (
            "Umývačky",
            "Umývačke riadu tečie voda spod dvierok",
            "Pod umývačkou Hydra 600 je po každom cykle mláka vody. Vyzerá to na tesnenie dvierok.",
            (1, 5, 3, 0),
            ["tesnenie"],
        ),
        (
            "Servisná prehliadka",
            "Pravidelná ročná prehliadka konvektomatu",
            "Blíži sa termín ročnej prehliadky konvektomatu podľa zmluvy. Vyhovuje nám utorok "
            "alebo štvrtok dopoludnia.",
            (4, 5, 0, 0),
            ["prehliadka", "plánované"],
        ),
        (
            "Inštalácia",
            "Inštalácia novej chladiacej vitríny",
            "Objednali sme chladiacu vitrínu Arktis 1200. Potrebujeme dohodnúť termín inštalácie "
            "a zistiť, či treba samostatný okruh elektriny.",
            (2, 6, 1, 0),
            ["inštalácia"],
        ),
        (
            "Konvektomaty",
            "Konvektomat nezohrieva na nastavenú teplotu",
            "Konvektomat Vapor 10 sa pri 180 °C zastaví na 140 °C a ďalej nehreje. Pečieme v ňom "
            "denne, bez neho nevieme variť obedové menu.",
            (0, 2, 5, 3),
            ["konvektomat"],
        ),
        (
            "Porucha chladenia",
            "Výrobník ľadu nevyrába ľad",
            "Výrobník ľadu na bare od včera nevyrába. Voda doň tečie, svetlo svieti.",
            (1, 5, 3, 0),
            ["bar"],
        ),
    ],
    "CUST": [
        (
            "Reklamácia",
            "Reklamácia opravy, porucha sa vrátila",
            "Pred dvoma týždňami u nás bol technik kvôli kávovaru. Tá istá chyba sa vrátila. "
            "Žiadam bezplatnú opravu v rámci reklamácie.",
            (0, 3, 5, 1),
            ["reklamácia", "opakovaná porucha"],
        ),
        (
            "Zmena údajov",
            "Zmena kontaktnej osoby na zmluve",
            "Od budúceho mesiaca preberá prevádzku nová vedúca. Prosím o zmenu kontaktnej osoby "
            "a e-mailu pre servisné hlásenia.",
            (5, 4, 0, 0),
            ["zmena údajov"],
        ),
        (
            "Záruka",
            "Platí ešte záruka na umývačku?",
            "Umývačku sme kupovali predvlani na jeseň. Platí na ňu ešte záruka, ak by sa "
            "pokazilo čerpadlo?",
            (5, 4, 0, 0),
            ["záruka"],
        ),
        (
            "Sťažnosť",
            "Technik neprišiel v dohodnutom čase",
            "Technik mal prísť medzi 8:00 a 10:00, prišiel o 13:30 a nikto nám nezavolal. Celé "
            "dopoludnie sme nemohli používať kuchyňu.",
            (0, 2, 5, 1),
            ["sťažnosť"],
        ),
        (
            "Vernostný program",
            "Uplatnenie vernostných bodov",
            "Nazbierali sme vyše 2 000 bodov. Dajú sa použiť na servisný výjazd alebo na "
            "spotrebný materiál?",
            (6, 3, 0, 0),
            ["vernostný program"],
        ),
        (
            "Zmluvy",
            "Predĺženie servisnej zmluvy",
            "Servisná zmluva nám končí koncom mesiaca. Chceme pokračovať, ale radi by sme prešli "
            "na verziu so zásahom do 4 hodín.",
            (2, 6, 1, 0),
            ["zmluva", "predĺženie"],
        ),
        (
            "Všeobecné",
            "Otázka k návodu na čistenie kávovaru",
            "Kde nájdeme návod na denné čistenie kávovaru? Nový personál si nie je istý postupom.",
            (7, 2, 0, 0),
            ["návod"],
        ),
    ],
    "IT": [
        (
            "Pokladnice",
            "POS pokladnica sa nezapne",
            "Dotyková pokladnica T15 po výpadku prúdu nenabehne, svieti len modrá dióda. "
            "Bez nej nevieme blokovať, máme otvorené.",
            (0, 1, 3, 6),
            ["pokladnica", "výpadok"],
        ),
        (
            "eKasa",
            "eKasa hlási chybu spojenia so serverom",
            "Pri tlači bločku pokladnica píše, že sa nevie spojiť so serverom eKasa a bloček "
            "ostáva v offline režime. Je to v poriadku?",
            (0, 3, 5, 2),
            ["ekasa"],
        ),
        (
            "Tlačiarne",
            "Tlačiareň bločkov tlačí prázdne papiere",
            "Termotlačiareň TP-80 vytlačí prázdny bloček. Kotúč sme vymenili, nepomohlo.",
            (1, 5, 3, 0),
            ["tlačiareň"],
        ),
        (
            "Portál",
            "Nefunguje prihlásenie do zákazníckeho portálu",
            "Po zmene hesla sa nevieme prihlásiť do portálu. Stránka vráti prihlasovací formulár "
            "bez chybovej hlášky.",
            (2, 6, 1, 0),
            ["portál", "prístup"],
        ),
        (
            "Siete",
            "Wi-Fi v prevádzke vypadáva",
            "Wi-Fi pre pokladnice a kuchynský displej vypadáva niekoľkokrát za hodinu. "
            "Objednávky z čašníckych terminálov potom neprídu do kuchyne.",
            (0, 2, 5, 2),
            ["wifi", "sieť"],
        ),
        (
            "Softvér",
            "Žiadosť o aktualizáciu cenníka v pokladnici",
            "Od pondelka meníme ceny v menu. Viete nám nahrať nový cenník do všetkých troch "
            "pokladníc naraz?",
            (4, 5, 0, 0),
            ["cenník"],
        ),
        (
            "Prístupy",
            "Nový používateľ pre vedúcu zmeny",
            "Prosím o vytvorenie nového používateľa v pokladničnom systéme pre vedúcu zmeny "
            "s právom stornovať položky.",
            (5, 4, 0, 0),
            ["prístup"],
        ),
    ],
    "SALES": [
        (
            "Cenová ponuka",
            "Cenová ponuka na vybavenie novej prevádzky",
            "Otvárame druhú prevádzku. Potrebujeme ponuku na kávovar, chladiacu vitrínu a dve "
            "pokladnice vrátane servisu.",
            (1, 5, 3, 0),
            ["nová prevádzka", "ponuka"],
        ),
        (
            "Rozšírenie zmluvy",
            "Rozšírenie zmluvy o umývačku riadu",
            "Chceli by sme do existujúcej zmluvy pridať prenájom umývačky riadu. Aká by bola "
            "nová mesačná splátka?",
            (2, 6, 1, 0),
            ["rozšírenie"],
        ),
        (
            "Prezentácia",
            "Záujem o ukážku konvektomatu",
            "Zaujal nás konvektomat Vapor 10. Dá sa dohodnúť ukážka varenia priamo u nás?",
            (3, 6, 0, 0),
            ["demo"],
        ),
        (
            "Prenájom",
            "Krátkodobý prenájom chladenia na letnú sezónu",
            "Na leto otvárame terasu. Potrebujeme na tri mesiace dve chladiace vitríny.",
            (2, 5, 2, 0),
            ["sezónny", "prenájom"],
        ),
    ],
    "BILL": [
        (
            "Faktúra",
            "Duplicitná faktúra za servis",
            "Za októbrový servis nám prišli dve faktúry s rovnakou sumou a rôznym číslom. "
            "Prosím o storno jednej z nich.",
            (1, 6, 2, 0),
            ["duplicita"],
        ),
        (
            "Dobropis",
            "Žiadosť o dobropis za nevykonaný výjazd",
            "Vo faktúre je výjazd technika zo 14. dňa, ale technik vtedy nebol u nás. Žiadame "
            "dobropis.",
            (1, 5, 3, 0),
            ["dobropis"],
        ),
        (
            "Fakturačné údaje",
            "Zmena fakturačnej adresy",
            "Presťahovali sme sídlo firmy. Nové faktúry posielajte na novú adresu, IČ DPH ostáva.",
            (5, 4, 0, 0),
            ["zmena údajov"],
        ),
        (
            "Upomienka",
            "Prišla nám upomienka, faktúru sme zaplatili",
            "Dostali sme upomienku na faktúru, ktorú sme uhradili pred týždňom. Prikladám výpis.",
            (1, 4, 4, 0),
            ["upomienka"],
        ),
        (
            "Splátky",
            "Žiadosť o rozloženie platby na splátky",
            "Kvôli slabšej sezóne by sme radi rozložili poslednú faktúru na tri splátky.",
            (2, 5, 2, 0),
            ["splátky"],
        ),
    ],
    "LOG": [
        (
            "Meškanie dodávky",
            "Objednaný tovar neprišiel v termíne",
            "Objednávka mala prísť v pondelok, dnes je streda a tovar stále nemáme. Kde je "
            "zásielka?",
            (0, 3, 5, 1),
            ["meškanie"],
        ),
        (
            "Poškodenie",
            "Vitrína prišla s prasknutým sklom",
            "Pri vybaľovaní chladiacej vitríny sme zistili prasknuté bočné sklo. Fotky prikladám.",
            (0, 2, 6, 1),
            ["poškodenie", "preprava"],
        ),
        (
            "Zmena termínu",
            "Presun termínu doručenia na piatok",
            "Vo štvrtok máme zatvorené pre súkromnú akciu. Viete doručenie presunúť na piatok?",
            (4, 5, 0, 0),
            ["termín"],
        ),
        (
            "Vratka",
            "Vrátenie nesprávne dodaného dielu",
            "Prišlo nám iné tesnenie, než sme objednali. Ako ho môžeme vrátiť?",
            (3, 6, 0, 0),
            ["vratka"],
        ),
        (
            "Náhradné diely",
            "Dostupnosť kompresora na sklade",
            "Technik povedal, že treba vymeniť kompresor. Máte ho skladom, alebo sa objednáva?",
            (1, 5, 3, 0),
            ["diely"],
        ),
    ],
}

# Agent replies used in seeded conversations, per department.
REPLIES: dict[str, list[str]] = {
    "TECH": [
        "Dobrý deň, ďakujeme za nahlásenie. Technik k vám vyrazí dnes, príchod očakávame do "
        "dvoch hodín. Prosím, zatiaľ preložte potraviny do inej chladničky.",
        "Dobrý deň, chyba E12 znamená nízky tlak vody. Skontrolujte, prosím, či je otvorený "
        "prívodný ventil. Ak to nepomôže, pošleme technika.",
        "Dobrý deň, termín prehliadky sme naplánovali na štvrtok o 9:00. Technik zavolá "
        "pol hodiny pred príchodom.",
    ],
    "CUST": [
        "Dobrý deň, mrzí nás to. Reklamáciu sme zaevidovali a technik príde bezplatne. "
        "Ozveme sa s termínom do konca dňa.",
        "Dobrý deň, kontaktnú osobu sme zmenili. Potvrdenie príde aj na nový e-mail.",
        "Dobrý deň, záruka na čerpadlo platí 36 mesiacov od dodania, takže ešte trvá.",
    ],
    "IT": [
        "Dobrý deň, pripojil som sa na pokladnicu na diaľku. Po výpadku sa poškodil "
        "systémový súbor, opravu spúšťam teraz. Pokladnica sa reštartuje do 10 minút.",
        "Dobrý deň, offline režim eKasa je v poriadku, bločky sa odošlú po obnovení spojenia. "
        "Na serveri finančnej správy bol krátky výpadok.",
        "Dobrý deň, nový používateľ je vytvorený. Prihlasovacie údaje dostane vedúca SMS správou.",
    ],
    "SALES": [
        "Dobrý deň, ďakujem za záujem. Ponuku pripravím do piatka a pošlem ju e-mailom.",
        "Dobrý deň, ukážku vieme spraviť u vás budúci týždeň. Vyhovuje vám streda popoludní?",
    ],
    "BILL": [
        "Dobrý deň, duplicitnú faktúru sme stornovali, opravný doklad je v prílohe.",
        "Dobrý deň, platbu sme dohľadali, upomienka bola odoslaná omylom. Ospravedlňujeme sa.",
    ],
    "LOG": [
        "Dobrý deň, zásielka je u dopravcu a doručenie je naplánované na zajtra dopoludnia. "
        "Číslo zásielky posielame SMS správou.",
        "Dobrý deň, poškodenie sme nahlásili dopravcovi. Nové sklo pošleme do troch pracovných dní.",
    ],
}
CUSTOMER_FOLLOWUPS = [
    "Ďakujem, technik práve odišiel a zariadenie funguje.",
    "Ešte stále to nefunguje, prosím o ďalšiu pomoc.",
    "Vyhovuje, budeme na mieste.",
    "Ďakujeme za rýchlu odpoveď.",
    "Posielam fotku typového štítku, ako ste žiadali.",
]
INTERNAL_NOTES = [
    "Zákazník je v Premium zmluve, výjazd bez poplatku.",
    "Volal som zákazníkovi, nedvíha. Skúsim znova o hodinu.",
    "Diel objednaný zo skladu Žilina, príde zajtra.",
    "Pozor, druhá porucha za mesiac. Navrhujem výmenu zariadenia.",
    "Podľa logu pokladnice išlo o výpadok napájania o 6:42.",
    "Konzultované s vedúcim zmeny, schválená zľava 10 % na výjazd.",
]

SMS_TEXTS = [
    (
        "Výjazd technika",
        "Vektra Servis: technik k Vam pride {date} medzi 8:00 a 10:00. Tiket {ticket}.",
    ),
    (
        "Potvrdenie tiketu",
        "Vektra Servis: Vase hlasenie sme prijali pod cislom {ticket}. Ozveme sa do 2 hodin.",
    ),
    ("Zásielka", "Vektra Servis: zasielka k objednavke {order} bola odoslana. Dorucenie zajtra."),
    (
        "Upomienka",
        "Vektra Servis: faktura {invoice} je po splatnosti. Ak ste uz platili, spravu ignorujte.",
    ),
    (
        "Uzavretie tiketu",
        "Vektra Servis: tiket {ticket} sme uzavreli. Ako sme Vam pomohli? Odpovedzte cislom 1 az 5.",
    ),
]
SMS_INBOUND = [
    "5",
    "4",
    "Ďakujem, funguje to.",
    "Môže technik prísť až o 11:00?",
    "OK",
    "Prosím zavolajte mi.",
    "3",
]

CALL_NOTES = {
    "answered": [
        "Zákazník potvrdil termín výjazdu.",
        "Vysvetlený postup reštartu pokladnice.",
        "Dohodnutá ukážka u zákazníka.",
        "Zákazník žiada písomnú ponuku.",
        "Overená platba, upomienka stornovaná.",
        "Nahlásená porucha, založený tiket.",
    ],
    "no_answer": ["Nedvíha, skúsiť poobede."],
    "voicemail": ["Nechaný odkaz v hlasovej schránke."],
    "busy": ["Obsadené."],
    "callback": ["Zákazník žiada spätné volanie po 14:00."],
}

KB_ARTICLES: list[tuple[str, str, str, str]] = [
    # department code, category, title, body
    (
        "TECH",
        "Chladenie",
        "Chladiaci box nechladí: postup pred výjazdom",
        "1. Overte teplotu na displeji a teplomerom vo vnútri.\n2. Skontrolujte, či dvere tesnia "
        "a nie sú zamrznuté.\n3. Vyčistite mriežku kondenzátora.\n4. Ak teplota stúpa nad 8 °C, "
        "založte tiket s prioritou urgentná a ponúknite náhradné chladenie.",
    ),
    (
        "TECH",
        "Kávovary",
        "Kódy chýb kávovaru Barista Pro",
        "E05 prehriatie bojlera. E12 nízky tlak vody, skontrolovať ventil a filter. E21 chyba "
        "mlynčeka. E30 porucha elektroniky, vždy výjazd.",
    ),
    (
        "TECH",
        "Konvektomaty",
        "Ročná prehliadka konvektomatu Vapor 10",
        "Prehliadka trvá 90 minút. Zahŕňa odvápnenie, kontrolu tesnení, test sondy a kalibráciu "
        "teploty. Zákazník musí mať zariadenie vychladnuté.",
    ),
    (
        "TECH",
        "Umývačky",
        "Výmena tesnenia dvierok Hydra 600",
        "Diel č. HY-600-12. Výmena trvá 20 minút, netreba vypúšťať nádrž.",
    ),
    (
        "CUST",
        "Reklamácie",
        "Ako evidovať reklamáciu opravy",
        "Reklamácia opravy platí 90 dní od výjazdu. Do tiketu uveďte číslo pôvodného tiketu a "
        "kategóriu Reklamácia. Výjazd je bezplatný.",
    ),
    (
        "CUST",
        "Zmluvy",
        "Rozdiely medzi zmluvami Business a Premium",
        "Business: zásah do 8 hodín v pracovné dni. Premium: zásah do 4 hodín, 24/7, náhradné "
        "zariadenie zdarma.",
    ),
    (
        "CUST",
        "Vernostný program",
        "Pravidlá vernostného programu",
        "1 bod za každé 1 € fakturácie. 1 000 bodov = servisný výjazd zdarma. Body platia 24 mesiacov.",
    ),
    (
        "CUST",
        "Komunikácia",
        "Ako odpovedať na sťažnosť",
        "Poďakovať, ospravedlniť sa za konkrétnu vec, povedať, čo urobíme a dokedy. Nesľubovať "
        "kompenzáciu bez schválenia vedúceho.",
    ),
    (
        "IT",
        "Pokladnice",
        "Pokladnica T15 po výpadku prúdu nenabehne",
        "Podržte tlačidlo napájania 15 sekúnd. Ak svieti len modrá dióda, pripojte sa na diaľku "
        "a spustite opravu systému z menu Servis.",
    ),
    (
        "IT",
        "eKasa",
        "Offline režim eKasa",
        "Pokladnica môže blokovať offline až 48 hodín. Bločky sa odošlú po obnovení spojenia. "
        "Zákazníka upozornite, že offline bloček je platný.",
    ),
    (
        "IT",
        "Siete",
        "Odporúčané nastavenie Wi-Fi v prevádzke",
        "Samostatná sieť pre pokladnice, pásmo 5 GHz, pevný kanál, prístupový bod najviac 10 m "
        "od kuchynského displeja.",
    ),
    (
        "IT",
        "Portál",
        "Obnova prístupu do zákazníckeho portálu",
        "Overte totožnosť volajúceho podľa kontaktnej osoby v zmluve. Potom odošlite odkaz na "
        "obnovu hesla na jeho e-mail.",
    ),
    (
        "SALES",
        "Ponuky",
        "Šablóna ponuky na vybavenie prevádzky",
        "Ponuka obsahuje zoznam zariadení, prenájom alebo kúpu, servisnú zmluvu a termín dodania.",
    ),
    (
        "SALES",
        "Cenník",
        "Zľavy pre siete prevádzok",
        "3 až 5 prevádzok: 5 %. 6 a viac prevádzok: 8 %. Vyššiu zľavu schvaľuje manažér obchodu.",
    ),
    (
        "BILL",
        "Faktúry",
        "Ako vystaviť dobropis",
        "Dobropis sa vystavuje k pôvodnej faktúre. Dôvod uveďte do poznámky. Nad 500 € schvaľuje "
        "vedúca fakturácie.",
    ),
    (
        "BILL",
        "Pohľadávky",
        "Postup pri upomienkach",
        "1. upomienka 7 dní po splatnosti, 2. upomienka po 21 dňoch, potom telefonát obchodníka.",
    ),
    (
        "LOG",
        "Doprava",
        "Sledovanie zásielky u dopravcu",
        "Číslo zásielky je v objednávke. Pri meškaní nad 1 deň kontaktujte dispečing dopravcu.",
    ),
    (
        "LOG",
        "Vratky",
        "Vrátenie dielu",
        "Diel musí byť nepoužitý, v pôvodnom obale. Zákazník dostane štítok e-mailom, kuriér si ho "
        "vyzdvihne do 3 dní.",
    ),
    (
        "LOG",
        "Poškodenie",
        "Poškodenie pri preprave",
        "Zákazník pošle fotky do 48 hodín od doručenia. Založte tiket kategórie Poškodenie a "
        "nahláste škodu dopravcovi.",
    ),
]

# channel, name, subject, body, department code (None = all)
TEMPLATES: list[tuple[str, str, str, str, str | None]] = [
    (
        "reply",
        "Potvrdenie prijatia",
        "",
        "Dobrý deň {{contact.first_name}},\n\nďakujeme za správu. Vaše hlásenie má číslo "
        "{{ticket.number}} a riešime ho.\n\nS pozdravom\n{{agent.name}}\n{{org.name}}",
        None,
    ),
    (
        "reply",
        "Výjazd technika",
        "",
        "Dobrý deň {{contact.first_name}},\n\ntechnik k vám príde {{date}} dopoludnia. "
        "Zavolá pol hodiny pred príchodom.\n\nS pozdravom\n{{agent.name}}",
        "TECH",
    ),
    (
        "reply",
        "Žiadosť o doplnenie",
        "",
        "Dobrý deň {{contact.first_name}},\n\nprosím, pošlite nám fotku typového štítku "
        "zariadenia a popis, kedy porucha nastala.\n\nĎakujeme\n{{agent.name}}",
        None,
    ),
    (
        "reply",
        "Uzavretie tiketu",
        "",
        "Dobrý deň {{contact.first_name}},\n\ntiket {{ticket.number}} považujeme za vyriešený. "
        "Ak problém pretrváva, stačí odpovedať na tento e-mail.\n\nS pozdravom\n{{agent.name}}",
        None,
    ),
    (
        "reply",
        "Reset pokladnice na diaľku",
        "",
        "Dobrý deň,\n\npokladnicu sme opravili na diaľku. Prosím, vytlačte skúšobný bloček a "
        "dajte nám vedieť, či je všetko v poriadku.\n\n{{agent.name}}, IT podpora",
        "IT",
    ),
    (
        "email",
        "Ponuka na vybavenie prevádzky",
        "Ponuka pre {{company.name}}",
        "Dobrý deň {{contact.first_name}},\n\nv prílohe posielam ponuku podľa nášho rozhovoru. "
        "Platí 30 dní.\n\nS pozdravom\n{{agent.name}}\nObchodné centrum, {{org.name}}",
        "SALES",
    ),
    (
        "email",
        "Upomienka 1",
        "Upomienka k faktúre",
        "Dobrý deň,\n\nevidujeme neuhradenú faktúru po splatnosti. Ak ste už platili, správu "
        "prosím ignorujte.\n\nFakturácia, {{org.name}}",
        "BILL",
    ),
    (
        "email",
        "Pozvánka na prehliadku",
        "Ročná servisná prehliadka",
        "Dobrý deň {{contact.first_name}},\n\nblíži sa termín ročnej prehliadky vašich zariadení. "
        "Navrhnite nám, prosím, vhodný termín.\n\n{{agent.name}}",
        "TECH",
    ),
    (
        "email",
        "Uvítanie nového zákazníka",
        "Vitajte vo Vektra Servis",
        "Dobrý deň {{contact.first_name}},\n\nďakujeme za dôveru. Servis hláste na čísle "
        "+421 2 5000 1100 alebo e-mailom.\n\n{{agent.name}}",
        None,
    ),
    (
        "email",
        "Oznámenie o doručení",
        "Doručenie objednávky",
        "Dobrý deň,\n\nvaša objednávka bude doručená zajtra medzi 8:00 a 12:00.\n\nLogistika, "
        "{{org.name}}",
        "LOG",
    ),
    (
        "sms",
        "Výjazd technika",
        "",
        "Vektra Servis: technik k Vam pride {{date}} medzi 8:00 a 10:00. Tiket {{ticket.number}}.",
        "TECH",
    ),
    (
        "sms",
        "Potvrdenie tiketu",
        "",
        "Vektra Servis: Vase hlasenie sme prijali pod cislom {{ticket.number}}. Ozveme sa do 2 hodin.",
        None,
    ),
    (
        "sms",
        "Zásielka odoslaná",
        "",
        "Vektra Servis: Vasa zasielka bola odoslana, dorucenie zajtra medzi 8:00 a 12:00.",
        "LOG",
    ),
    (
        "sms",
        "Upomienka",
        "",
        "Vektra Servis: evidujeme fakturu po splatnosti. Ak ste uz platili, spravu ignorujte.",
        "BILL",
    ),
    (
        "sms",
        "Hodnotenie",
        "",
        "Vektra Servis: tiket {{ticket.number}} je vyrieseny. Ohodnotte nas cislom 1 az 5.",
        None,
    ),
    (
        "sms",
        "Pripomienka stretnutia",
        "",
        "Dobrý deň, pripomíname zajtrajšie stretnutie s obchodníkom {{agent.name}}. Vektra Servis",
        "SALES",
    ),
]

# tier, priority, first response minutes, resolution minutes
SLA_RULES: list[tuple[str, str, int, int]] = [
    ("premium", "urgent", 15, 4 * 60),
    ("premium", "high", 30, 8 * 60),
    ("premium", "normal", 60, 24 * 60),
    ("premium", "low", 4 * 60, 72 * 60),
    ("business", "urgent", 30, 8 * 60),
    ("business", "high", 60, 16 * 60),
    ("business", "normal", 4 * 60, 48 * 60),
    ("business", "low", 8 * 60, 120 * 60),
    ("standard", "urgent", 60, 16 * 60),
    ("standard", "high", 4 * 60, 24 * 60),
    ("standard", "normal", 8 * 60, 72 * 60),
    ("standard", "low", 24 * 60, 168 * 60),
]

# Premium contracts are served around the clock, the others in business hours.
SLA_CALENDAR = {"premium": "24x7", "business": "business", "standard": "business"}

# keyword, department code, category, priority
ROUTING_RULES: list[tuple[str, str, str, str]] = [
    ("nechladí", "TECH", "Porucha chladenia", "urgent"),
    ("kávovar", "TECH", "Kávovary", "high"),
    ("konvektomat", "TECH", "Konvektomaty", "high"),
    ("pokladnic", "IT", "Pokladnice", "high"),
    ("ekasa", "IT", "eKasa", "high"),
    ("wi-fi", "IT", "Siete", "normal"),
    ("faktúr", "BILL", "Faktúra", "normal"),
    ("upomienk", "BILL", "Upomienka", "normal"),
    ("zásielk", "LOG", "Meškanie dodávky", "normal"),
    ("ponuk", "SALES", "Cenová ponuka", "normal"),
    ("reklamáci", "CUST", "Reklamácia", "high"),
]

DEAL_TITLES = [
    "Vybavenie novej prevádzky",
    "Prechod na Premium zmluvu",
    "Prenájom chladenia na sezónu",
    "Výmena pokladníc za T15",
    "Kávovary pre sieť prevádzok",
    "Managed IT pre 3 prevádzky",
    "Konvektomat a servisný balík",
    "Rozšírenie o umývačku riadu",
    "Rekonštrukcia kuchyne",
    "Chladiace vitríny do predajne",
]
DEAL_SOURCES = ["odporúčanie", "web", "veľtrh", "telefonát", "existujúci zákazník", "kampaň"]
LOST_REASONS = ["cena", "vybrali konkurenciu", "odložené na budúci rok", "bez rozpočtu"]

TASK_TITLES = {
    "call": [
        "Zavolať kvôli termínu výjazdu",
        "Spätné volanie zákazníkovi",
        "Overiť spokojnosť po oprave",
    ],
    "email": ["Poslať ponuku", "Poslať opravnú faktúru", "Poslať návod na čistenie"],
    "meeting": ["Stretnutie u zákazníka", "Ukážka konvektomatu", "Ročné hodnotenie zmluvy"],
    "todo": [
        "Objednať náhradný diel",
        "Skontrolovať sklad dielov",
        "Aktualizovať cenník v pokladnici",
    ],
    "follow_up": ["Pripomenúť ponuku", "Overiť doručenie", "Skontrolovať úhradu"],
}

COMPANY_NOTES = [
    "Zákazník preferuje výjazdy dopoludnia, poobede majú nápor.",
    "Konateľ rozhoduje o všetkých nákupoch nad 1 000 €.",
    "Pri vstupe sa hláste na bare, kuchyňa má zadný vchod z dvora.",
    "Zvažujú rozšírenie o druhú prevádzku na jar.",
    "Minulý rok reklamovali dve opravy, komunikovať opatrne.",
    "Platia vždy načas, možné ponúknuť dlhšiu splatnosť.",
    "Kľúč od technickej miestnosti má len vedúci prevádzky.",
]
