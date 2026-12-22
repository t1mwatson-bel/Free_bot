"""Математика изменения коэффициентов. Не принимает решений о ставке."""


def drop_percent(initial_odds: float, current_odds: float) -> float:
    """Возвращает процент снижения коэффициента; положительное число = просадка."""
    if initial_odds <= 0 or current_odds <= 0:
        raise ValueError("Коэффициенты должны быть больше нуля")
    return (initial_odds - current_odds) / initial_odds * 100.0


def implied_probability(odds: float) -> float:
    """Грубая вероятность без поправки на маржу букмекера."""
    if odds <= 1:
        raise ValueError("Коэффициент должен быть больше 1")
    return 1.0 / odds
