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
