from kitchen.translate import translate_sr_to_ru


def test_translate_phrases() -> None:
    assert (
        translate_sr_to_ru("FIN CARRÉ Čokolada za kuvanje (Čokolada za kuvanje)")
        == "Шоколад для готовки"
    )
    assert translate_sr_to_ru("FAVORINA Čajni keksići (m. lešnici)") == "Чайное печенье"
    assert translate_sr_to_ru("MARIBEL Kikiriki puter (Crunchy)") == "Арахисовая паста"
    assert translate_sr_to_ru("DELUXE Kafa u zrnu (Kostarika)") == "Кофе в зернах"


def test_translate_words() -> None:
    assert "Сыр" in translate_sr_to_ru("Sir") or "сыр" in translate_sr_to_ru("Sir")
    assert translate_sr_to_ru("DELUXE Biber (Teli)") == "Перец"
    assert translate_sr_to_ru("XYZ UnknownToken") == ""
