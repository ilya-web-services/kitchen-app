import json

from kitchen.nuxt_parser import parse_nuxt_product


def _wrap_html(payload: object) -> str:
    encoded = json.dumps(payload, ensure_ascii=False)
    return (
        f'<html><script id="__NUXT_DATA__" type="application/json">'
        f"{encoded}</script></html>"
    )


def test_parse_valid_product() -> None:
    payload = [
        {"title": 1, "fullTitle": 2, "price": 3},
        "DELUXE Biber",
        "DELUXE Biber (Teli Čerri)",
        {"price": 4, "oldPrice": 5, "currencyCode": 6, "packaging": 7},
        499.99,
        599.99,
        "RSD",
        {"text": 8},
        "100 g",
    ]
    record = parse_nuxt_product(_wrap_html(payload), "https://www.lidl.rs/p/biber/p1")
    assert record.status == "ok"
    assert record.title == "DELUXE Biber"
    assert record.price_rsd == 499.99
    assert record.old_price_rsd == 599.99
    assert record.packaging == "100 g"
    assert record.currency == "RSD"


def test_parse_no_nuxt_script() -> None:
    record = parse_nuxt_product(
        "<html><body>empty</body></html>", "https://www.lidl.rs/p/x/p2"
    )
    assert record.status == "no_nuxt"


def test_parse_bad_json() -> None:
    html = '<script id="__NUXT_DATA__">{invalid</script>'
    record = parse_nuxt_product(html, "https://www.lidl.rs/p/x/p3")
    assert record.status == "bad_json"


def test_parse_no_title() -> None:
    html = _wrap_html([{"price": 120}])
    record = parse_nuxt_product(html, "https://www.lidl.rs/p/x/p4")
    assert record.status == "no_title"


def test_parse_erp_food_and_non_food_classification() -> None:
    food_payload = [
        [],
        {},
        {},
        {"&erp1": 4},
        {"category": 5, "meta": 6, "lidlPlus": 7},
        "Food",
        {"title": 8},
        [9],
        "Pomfrit | LIDL",
        {"price": 10},
        {"price": 11, "oldPrice": 12, "currencyCode": 13, "packaging": 14},
        139.99,
        169.99,
        "RSD",
        {"text": 15},
        "1 kg",
    ]
    food_record = parse_nuxt_product(
        _wrap_html(food_payload), "https://www.lidl.rs/p/pomfrit/p1"
    )
    assert food_record.status == "ok"
    assert food_record.category == "Food"
    assert food_record.title == "Pomfrit"
    assert food_record.price_rsd == 139.99
    assert food_record.old_price_rsd == 169.99
    assert food_record.packaging == "1 kg"

    non_food_payload = [
        [],
        {},
        {},
        {"&erp2": 4},
        {"category": 5, "meta": 6},
        "NonFood",
        {"title": 7},
        "CIEN Set za manikir | LIDL",
    ]
    non_food = parse_nuxt_product(
        _wrap_html(non_food_payload), "https://www.lidl.rs/p/cien/p2"
    )
    assert non_food.status == "non_food"
    assert non_food.category == "NonFood"


def test_parse_erp_fresh_produce_fv_is_food() -> None:
    payload = [
        [],
        {},
        {},
        {"&erp11029597": 4},
        {"category": 5, "meta": 6, "wonCategoryBreadcrumbs": 7},
        "F+V",
        {"title": 8},
        [[9]],
        "Domaći beli krompir | LIDL",
        {"id": 10, "name": 11},
        "10068374",
        "Hrana i piće",
    ]
    record = parse_nuxt_product(
        _wrap_html(payload),
        "https://www.lidl.rs/p/domaci-beli-krompir/p11029597",
    )
    assert record.status == "ok"
    assert record.category == "F+V"
    assert record.title == "Domaći beli krompir"


def test_parse_erp_regions_current_price_scalar() -> None:
    payload = [
        [],
        {},
        {},
        {"&erp11031204": 4},
        {"category": 5, "meta": 6, "price": 7, "regionsPrices": 8},
        "Food",
        {"title": 9},
        {"currencyCode": 10, "packaging": 11},
        {"1": 12},
        "DELUXE Panettone kolač | LIDL",
        "RSD",
        {"text": 13},
        {"currentPrice": 14},
        "750 g",
        {"price": 15, "currencyCode": 10, "packaging": 11},
        1599.99,
    ]
    record = parse_nuxt_product(
        _wrap_html(payload),
        "https://www.lidl.rs/p/deluxe-panettone-kolac/p11031204",
    )
    assert record.status == "ok"
    assert record.price_rsd == 1599.99
    assert record.packaging == "750 g"
    assert record.currency == "RSD"
