from kitchen.catalog import (
    build_canonical_key,
    extract_product_urls,
    is_non_food_url,
)


def test_is_non_food_url_filters_household() -> None:
    assert is_non_food_url("https://www.lidl.rs/p/parkside-busilica/p1")
    assert is_non_food_url("https://www.lidl.rs/p/fairy-detergent/p2")
    assert not is_non_food_url("https://www.lidl.rs/p/deluxe-biber/p3")
    assert not is_non_food_url("https://www.lidl.rs/p/iceberg-salata/p11151017")
    assert not is_non_food_url("https://www.lidl.rs/p/domaca-zelena-salata/p1")
    assert not is_non_food_url("https://www.lidl.rs/p/frikom-miks-za-rusku-salatu/p2")
    assert not is_non_food_url("https://www.lidl.rs/p/nautica-dimljeni-slani-losos/p3")


def test_extract_product_urls_deduplicates() -> None:
    xml = (
        "<loc>https://www.lidl.rs/p/a/p1</loc>"
        "<loc>https://www.lidl.rs/p/b/p2</loc>"
        "<loc>https://www.lidl.rs/p/a/p1</loc>"
    )
    assert extract_product_urls(xml) == [
        "https://www.lidl.rs/p/a/p1",
        "https://www.lidl.rs/p/b/p2",
    ]


def test_build_canonical_key_strips_brand_and_diacritics() -> None:
    assert build_canonical_key("FAVORINA Čajni keksići (m. lešnici)") == "cajni_keksici"
    assert (
        build_canonical_key("FIN CARRÉ Čokolada za kuvanje (Čokolada)")
        == "cokolada_za_kuvanje"
    )
