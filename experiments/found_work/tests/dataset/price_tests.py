from shop.price import total


def test_every_price_counts():
    assert total([2, 3]) == 5


def test_one_price():
    assert total([2]) == 2
