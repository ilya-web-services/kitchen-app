"""Deterministic Serbian-to-Russian translator for Lidl product titles."""

from __future__ import annotations

import re

from kitchen.catalog import fold_text

_PAREN_RE = re.compile(r"\([^)]*\)")
_BRAND_PREFIX_RE = re.compile(r"^(?:[A-ZČĆŽŠĐÉÁÍÓÚÜ0-9&'.-]{2,}\s+)+")
_WORD_RE = re.compile(r"[a-z0-9]+")

_PHRASES_SR_RU: tuple[tuple[str, str], ...] = (
    ("cokolada za kuvanje", "шоколад для готовки"),
    ("mlecna cokolada", "молочный шоколад"),
    ("tamna cokolada", "тёмный шоколад"),
    ("bela cokolada", "белый шоколад"),
    ("cajni keksici", "чайное печенье"),
    ("kafa u zrnu", "кофе в зернах"),
    ("instant kafa", "растворимый кофе"),
    ("mlevena kafa", "молотый кофе"),
    ("kikiriki puter", "арахисовая паста"),
    ("orasasti plodovi", "орехи"),
    ("miks orasastih plodova i susenog voca", "смесь орехов и сухофруктов"),
    ("suseno voce", "сухофрукты"),
    ("paradajz sos za paste", "томатный соус для пасты"),
    ("paradajz sos", "томатный соус"),
    ("pesto sos", "соус песто"),
    ("sos za grill", "соус для гриля"),
    ("ulje sa zacinima", "ароматизированное масло"),
    ("maslinovo ulje", "оливковое масло"),
    ("suncokretovo ulje", "подсолнечное масло"),
    ("kisela pavlaka", "сметана"),
    ("krem sir", "сливочный сыр"),
    ("feta sir", "сыр фета"),
    ("pileci file", "куриное филе"),
    ("mleveno meso", "фарш"),
    ("crni luk", "репчатый лук"),
    ("beli luk", "чеснок"),
    ("dimljeni losos", "копчёный лосось"),
    ("slana karamela", "солёная карамель"),
    ("rizoto na italijanski nacin", "ризотто по-итальянски"),
    ("punjene ceri papricice", "фаршированный перец черри"),
    ("sladoled praline", "мороженое пралине"),
    ("moci sladoled", "моти-мороженое"),
    ("nugat kockice", "кубики с нугой"),
    ("zvezdice sa cimetom", "звёздочки с корицей"),
    ("krem od pistaca i lesnika", "крем из фисташек и фундука"),
    ("marcipan deblo", "марципановое полено"),
    ("marcipan bar", "марципановый батончик"),
    ("desert specijalitet", "фирменный десерт"),
    ("cokoladne lizalice", "шоколадные леденцы"),
    ("advent kalendar", "адвент-календарь"),
    ("ovsene pahuljice", "овсяные хлопья"),
    ("psenicno brasno", "пшеничная мука"),
    ("svetlo pivo", "светлое пиво"),
    ("tamno pivo", "тёмное пиво"),
    ("duo namaz", "двойная паста"),
    ("keks sa ukusom", "печенье со вкусом"),
    ("wudy classico", "сосиски куриные классик"),
    ("cureca prsa", "грудка индейки"),
    ("cureca krila", "крылья индейки"),
    ("panirani cureci nuggets", "наггетсы из индейки"),
    ("svinjska plecka", "свиная лопатка"),
    ("svinjsko pecenje", "свиное жаркое"),
    ("domaca sveza prasetina", "свежая свинина"),
    ("kiseli krastavci", "маринованные огурцы"),
    ("proteinski puding", "протеиновый пудинг"),
    ("fileti skuse", "филе скумбрии"),
    ("bele kozice", "белые креветки"),
    ("argentinske crvene kozice", "красные креветки"),
    ("lisnato testo", "слоёное тесто"),
    ("lazanje bolognese", "лазанья болоньезе"),
    ("bele profiterole", "профитроли в белой глазури"),
    ("govedja bresaola", "говяжья брезаола"),
    ("bavarska pereca", "баварский брецель"),
    ("skotski viski", "шотландский виски"),
    ("sirni namaz", "сливочный сыр"),
    ("pasirani paradajz", "протёртые томаты"),
    ("pasirani spanac", "пюре из шпината"),
    ("kukuruz secerac", "сладкая кукуруза"),
    ("kukuruzni hleb", "кукурузный хлеб"),
    ("grill kobasica", "колбаски гриль"),
    ("kraljevska kobasica", "королевская колбаса"),
    ("fuet kobasica", "колбаса фуэт"),
    ("leskovacka kobasica", "лесковацкая колбаса"),
    ("trapist sir", "сыр траппист"),
    ("dimljeni losos", "копчёный лосось"),
    ("domaci beli krompir", "молодой белый картофель"),
    ("belo grozde", "белый виноград"),
    ("domaca crvena jabuka", "красные яблоки"),
    ("domace borovnice", "голубика / черника"),
    ("ceri paradajz", "помидоры черри"),
    ("crvena paprika silja", "красный сладкий перец"),
    ("domaci beli i braon sampinjoni", "шампиньоны (белые и коричневые)"),
    ("zuta boranija", "жёлтая стручковая фасоль"),
    ("iceberg salata", "салат айсберг"),
)

_WORDS_SR_RU: dict[str, str] = {
    "biber": "перец",
    "so": "соль",
    "secer": "сахар",
    "med": "мёд",
    "dzem": "джем",
    "marmelada": "мармелад",
    "namaz": "паста",
    "puter": "масло",
    "maslac": "сливочное масло",
    "ulje": "масло",
    "mleko": "молоко",
    "jogurt": "йогурт",
    "kefir": "кефир",
    "pavlaka": "сливки",
    "sir": "сыр",
    "jaja": "яйца",
    "jaje": "яйцо",
    "hleb": "хлеб",
    "baget": "багет",
    "tost": "тост",
    "pecivo": "выпечка",
    "krofna": "пончик",
    "kolac": "пирожное",
    "torta": "торт",
    "keks": "печенье",
    "keksici": "печенье",
    "vafl": "вафли",
    "cokolada": "шоколад",
    "cokoladica": "шоколадка",
    "cokoladne": "шоколадные",
    "marcipan": "марципан",
    "karamela": "карамель",
    "vanila": "ваниль",
    "kakao": "какао",
    "cimet": "корица",
    "kafa": "кофе",
    "caj": "чай",
    "sok": "сок",
    "voda": "вода",
    "vino": "вино",
    "pivo": "пиво",
    "sladoled": "мороженое",
    "desert": "десерт",
    "sos": "соус",
    "pesto": "песто",
    "kecap": "кетчуп",
    "majonez": "майонез",
    "senf": "горчица",
    "sirce": "уксус",
    "pasta": "паста",
    "paste": "пасты",
    "spagete": "спагетти",
    "makarone": "макароны",
    "rizoto": "ризотто",
    "pirinac": "рис",
    "brasno": "мука",
    "oats": "овёс",
    "pahuljice": "хлопья",
    "krompir": "картофель",
    "pomfrit": "картофель фри",
    "paradajz": "томат",
    "krastavac": "огурец",
    "paprika": "перец",
    "papricice": "перчики",
    "luk": "лук",
    "sargarepa": "морковь",
    "kupus": "капуста",
    "spanac": "шпинат",
    "spargle": "спаржа",
    "brokoli": "брокколи",
    "pecurke": "грибы",
    "masline": "оливки",
    "pasulj": "фасоль",
    "grasak": "горошек",
    "kukuruz": "кукуруза",
    "limun": "лимон",
    "pomorandza": "апельсин",
    "jabuka": "яблоко",
    "banana": "банан",
    "jagoda": "клубника",
    "malina": "малина",
    "borovnica": "черника",
    "visnja": "вишня",
    "grozdje": "виноград",
    "voce": "фрукты",
    "vocem": "фруктами",
    "lesnik": "фундук",
    "lesnika": "фундука",
    "lesnici": "фундук",
    "badem": "миндаль",
    "orah": "грецкий орех",
    "orasi": "орехи",
    "pistac": "фисташка",
    "pistaca": "фисташек",
    "kikiriki": "арахис",
    "kasu": "кешью",
    "meso": "мясо",
    "piletina": "курица",
    "pileci": "куриное",
    "govedina": "говядина",
    "junetina": "говядина",
    "svinjetina": "свинина",
    "sunka": "ветчина",
    "kobasica": "колбаса",
    "salama": "салями",
    "slanina": "бекон",
    "pasteta": "паштет",
    "riba": "рыба",
    "losos": "лосось",
    "tunjevina": "тунец",
    "tuna": "тунец",
    "cips": "чипсы",
    "krem": "крем",
    "grickalice": "снеки",
    "mesavina": "смесь",
    "sa": "с",
    "od": "из",
    "za": "для",
    "bez": "без",
    "beli": "белый",
    "bela": "белая",
    "crni": "чёрный",
    "zeleni": "зелёный",
    "crveni": "красный",
    "slani": "солёный",
    "slana": "солёная",
    "slatki": "сладкий",
    "ljuti": "острый",
    "dimljeni": "копчёный",
    "suseni": "сушёный",
    "susenog": "сушёных",
    "mlecna": "молочный",
    "tamna": "тёмный",
    "grill": "гриль",
    "ruzmarin": "розмарин",
    "bosiljak": "базилик",
    "origano": "орегано",
    "peršun": "петрушка",
    "persun": "петрушка",
    "djumbir": "имбирь",
    "medenjak": "пряник",
    "medenjaka": "пряников",
    "prasetina": "свинина",
    "cureca": "индейка",
    "cureci": "из индейки",
    "bekon": "бекон",
    "panceta": "панчетта",
    "bresaola": "брезаола",
    "kozice": "креветки",
    "skuse": "скумбрия",
    "praline": "пралине",
    "puding": "пудинг",
    "profiterole": "профитроли",
    "strudla": "штрудель",
    "fokaca": "фокачча",
    "lazanje": "лазанья",
    "knedle": "кнедли",
    "mantije": "манты",
    "pereca": "брецель",
    "mandarine": "мандарины",
    "ajvar": "айвар",
    "burrata": "буррата",
    "fusilli": "фузилли",
    "panettone": "панеттоне",
    "pandoro": "пандоро",
    "viski": "виски",
    "vinjak": "виньяк",
    "trapist": "траппист",
    "kiseli": "маринованные",
    "krastavci": "огурцы",
    "secerac": "сладкая",
    "avokado": "авокадо",
    "sampinjoni": "шампиньоны",
    "boranija": "стручковая фасоль",
    "salata": "салат",
    "grozde": "виноград",
    "jabuke": "яблоки",
    "jagode": "клубника",
    "borovnice": "черника",
}

_CATEGORY_SR_RU: dict[str, str] = {
    "meso i zivina": "Мясо и птица",
    "suhomesnato i kobasice": "Колбасы и нарезки",
    "svezе meso": "Свежее мясо",
    "sveze meso": "Свежее мясо",
    "riba i morski plodovi": "Рыба и морепродукты",
    "zamrznuto": "Заморозка",
    "smrznuto voce i povrce": "Замороженные овощи и фрукты",
    "smrznuti obroci": "Замороженные блюда",
    "sladoled": "Мороженое",
    "mlecni proizvodi": "Молочные продукты",
    "sirevi": "Сыры",
    "voce i povrce": "Овощи и фрукты",
    "voce": "Фрукты",
    "povrce": "Овощи",
    "pekara": "Выпечка и хлеб",
    "hleb i peciva": "Хлеб и выпечка",
    "slatkisi i grickalice": "Сладости и снеки",
    "slatkisi": "Сладости",
    "cokolada": "Шоколад",
    "keks": "Печенье",
    "grickalice": "Снеки",
    "pica": "Напитки",
    "pice": "Напитки",
    "alkoholna pica": "Алкоголь",
    "pivo": "Пиво",
    "vino": "Вино",
    "bezalkoholna pica": "Безалкогольные напитки",
    "kafa i caj": "Кофе и чай",
    "kafa": "Кофе",
    "caj": "Чай",
    "osnovne namirnice": "Бакалея",
    "testenina": "Паста и макароны",
    "konzerve": "Консервы",
    "sosevi i zacini": "Соусы и специи",
    "sosevi": "Соусы",
    "zacini": "Специи",
    "ulje i sirce": "Масло и уксус",
    "dorucak": "Завтрак",
    "namazi": "Пасты и намазки",
    "sirevi mlecni proizvodi i jaja": "Сыры, молочка и яйца",
    "ostava": "Кладовая и бакалея",
    "vino pivo i zestoka pica": "Вино, пиво и крепкое",
    "ulja zacini i sosevi": "Масла, специи и соусы",
    "gotova jela": "Готовые блюда",
    "kafa caj i kakao": "Кофе, чай и какао",
    "zitarice i namazi": "Злаки и намазки",
}


def translate_category_path(path: str) -> str:
    """Translate a Serbian Lidl category breadcrumb path into Russian.

    Args:
        path: Subcategory path segments joined by `` › ``.

    Returns:
        Russian translated breadcrumb path, preserving original segments when
        no mapping exists.
    """
    if not path.strip():
        return ""
    segments: list[str] = []
    for raw_seg in path.split("›"):
        seg = raw_seg.strip()
        if not seg:
            continue
        folded = " ".join(_WORD_RE.findall(fold_text(seg)))
        segments.append(_CATEGORY_SR_RU.get(folded, seg))
    return " › ".join(segments)


def translate_sr_to_ru(title: str) -> str:
    """Translate a Serbian Lidl product title into readable Russian.

    Matches common multi-word culinary phrases first, then falls back to
    word-level glossary substitution while ignoring uppercase brand prefixes.

    Args:
        title: Raw Serbian product title from Lidl.

    Returns:
        Best-effort Russian name, or an empty string if no terms matched.
    """
    no_parens = _PAREN_RE.sub(" ", title).strip()
    without_brand = _BRAND_PREFIX_RE.sub("", no_parens).strip()
    candidate = without_brand if without_brand else no_parens
    folded = fold_text(candidate)

    normalized = " ".join(_WORD_RE.findall(folded))
    if not normalized:
        return ""

    for phrase, ru_phrase in _PHRASES_SR_RU:
        if phrase in normalized:
            return ru_phrase.capitalize()

    translated_tokens: list[str] = []
    matched_any = False
    for token in normalized.split():
        ru_word = _WORDS_SR_RU.get(token)
        if ru_word is not None:
            translated_tokens.append(ru_word)
            matched_any = True
        elif len(token) > 2:
            translated_tokens.append(token)

    if not matched_any:
        return ""

    result = " ".join(translated_tokens).strip()
    return result[0].upper() + result[1:] if result else ""
