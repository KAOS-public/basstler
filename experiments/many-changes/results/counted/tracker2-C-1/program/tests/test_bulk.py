import pytest

from bulk import bulk_of
from items import Items, Refused


def test_a_refused_bulk_leaves_no_trace():
    items = Items()
    items.create({"title": "a"})
    bulk = bulk_of({"close": Items.close})
    with pytest.raises(Refused) as refusal:
        bulk(items, {"items": [1, 2], "change": {"do": "close"}})
    assert (str(refusal.value), refusal.value.details) == ("unknown_item", {"item": 2})
    assert items.show({"item": 1})["state"] == "open"
