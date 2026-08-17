from app.models.rule import Rule
from app.services.dm_service import find_matching_rules


def test_keyword_matching_case_insensitive(db_session):
    rule1 = Rule(keyword="PRICE", dm_message="Price message")
    rule2 = Rule(keyword="discount", dm_message="Discount message")
    db_session.add_all([rule1, rule2])
    db_session.commit()

    # Test exact uppercase
    matches = find_matching_rules("Can you give me the PRICE?", db_session)
    assert len(matches) == 1
    assert matches[0].keyword == "PRICE"

    # Test lowercase comment text
    matches = find_matching_rules("what is the price please?", db_session)
    assert len(matches) == 1
    assert matches[0].keyword == "PRICE"

    # Test substring embedded in sentence
    matches = find_matching_rules("I want a DISCOUNT for this product", db_session)
    assert len(matches) == 1
    assert matches[0].keyword == "discount"

    # Test multiple matches
    matches = find_matching_rules("What is the PRICE and is there a DISCOUNT?", db_session)
    assert len(matches) == 2

    # Test no match
    matches = find_matching_rules("Hello nice post", db_session)
    assert len(matches) == 0
