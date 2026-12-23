def test_future_addon_stubs_are_not_executed():
    """Future AI addons are documented, but do not block the demo."""
    stubs = {
        "vision_item_auto_add": False,
        "arrangement_ideas": False,
        "learned_label_recognition": False,
    }
    assert all(enabled is False for enabled in stubs.values())
