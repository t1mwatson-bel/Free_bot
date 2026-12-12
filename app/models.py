from dataclasses import dataclass


@dataclass(frozen=True)
class DropCandidate:
    event_key: str
    home_team: str
    away_team: str
    league: str
    kickoff_text: str
    selection: str
    previous_odds: float
    current_odds: float
    drop_percent: float
    match_url: str
    opponent_opening_odds: float = 0.0

    @property
    def target_team(self):
        return self.home_team if self.selection == "P1" else self.away_team

    @property
    def favorite_team(self):
        return self.away_team if self.selection == "P1" else self.home_team

    @property
    def goal_probability(self):
        """
        Heuristic display estimate derived from the observed drop intensity.
        This is a score proxy, not a statistically calibrated probability.
        """
        intensity = min(90.0, max(35.0, abs(float(self.drop_percent))))
        return round(65.0 + (intensity - 35.0) * (15.0 / 55.0), 1)
