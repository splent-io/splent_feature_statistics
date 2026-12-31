"""Each batch the search indexes gets its own figures."""

from splent_io.splent_feature_statistics import search_fields


def test_a_list_in_the_place_of_another_is_not_taken_for_it(monkeypatch):
    monkeypatch.setattr(search_fields, "_last", {})
    monkeypatch.setattr(
        search_fields, "popularity", lambda items: [{"views": i} for i in items]
    )
    views = search_fields._field("views")
    # Each list is gone when the next is made, so Python reuses its address.
    assert [views([n]) for n in range(50)] == [[n] for n in range(50)]
