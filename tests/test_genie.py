from app.genie import YES

def test_only_a_clear_yes_places_an_order():
    for ok in ("yes", "Yes!", "haan", "place the order"): assert YES.fullmatch(ok)
    for no in ("yes but remove the naan", "no", "make it two", "yesterday"): assert not YES.fullmatch(no)
