from app.stop_rules import StopRules


def test_typing_in_two_fields_is_not_a_keyboard_trap():
    """Name, name, email, email stopped users who made normal progress."""
    rules = StopRules()
    for _ in range(8):
        rules.try_result(True)
    assert rules.reason() is None
    for field in ("#name", "#email"):
        rules.tab_stop(field)
    assert rules.reason() is None


def test_tab_key_that_stays_on_two_items_is_a_trap():
    rules = StopRules()
    for selector in ("#prefs", "#accept") * 3:
        assert rules.reason() is None
        rules.tab_stop(selector)
    assert "Tab key" in (rules.reason() or "")


def test_only_failed_tries_in_a_row_stop_the_user():
    rules = StopRules()
    for worked in (False, False, True, False, False):
        rules.try_result(worked)
    assert rules.reason() is None
    rules.try_result(False)
    assert "3 tries" in (rules.reason() or "")


def test_the_parts_of_a_date_field_are_not_a_trap():
    rules = StopRules()
    for selector in ("#from", "#from", "#from", "#from", "#to", "#to", "#to", "#to"):
        rules.tab_stop(selector, many_stops=True)
    assert rules.reason() is None
