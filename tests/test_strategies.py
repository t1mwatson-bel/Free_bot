from app.strategies import underdog_goal_outcome


def test_underdog_goal_settlement_uses_selected_side_not_winner():
    assert underdog_goal_outcome(1, 2, "P1") is True
    assert underdog_goal_outcome(0, 2, "P1") is False
    assert underdog_goal_outcome(2, 1, "P2") is True
    assert underdog_goal_outcome(2, 0, "P2") is False
