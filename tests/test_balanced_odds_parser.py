from app.oddsportal import parse_balanced_odds_rsc_page


def test_balanced_parser_extracts_both_current_prices_for_same_match():
    payload = r'''
    ["$","div","0-0",{"tournamentName":"League One","children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;1",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC"}]}],
      ["$","li","1",{"children":[
        ["$","span",null,{"children":"2.20"}],
        ["$","span",null,{"children":"2.05"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;2",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC"}]}],
      ["$","li","2",{"children":[
        ["$","span",null,{"children":"2.10"}],
        ["$","span",null,{"children":"2.12"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    events = parse_balanced_odds_rsc_page(
        payload, "https://www.oddsportal.com/dropping-odds/"
    )
    assert len(events) == 1
    assert events[0]["home_team"] == "Home FC"
    assert events[0]["away_team"] == "Away FC"
    assert events[0]["p1_current_odds"] == 2.05
    assert events[0]["p2_current_odds"] == 2.12


def test_balanced_parser_ignores_incomplete_matches():
    payload = r'''
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;1",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC"}]}],
      ["$","li","1",{"children":[
        ["$","span",null,{"children":"2.20"}],
        ["$","span",null,{"children":"2.05"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    assert parse_balanced_odds_rsc_page(payload) == []


def test_balanced_parser_skips_first_half_markets():
    payload = r'''
    ["$","div","0-0",{"marketName":"1X2, 1st Half","children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;1",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC"}]}],
      ["$","li","1",{"children":[
        ["$","span",null,{"children":"2.20"}],
        ["$","span",null,{"children":"2.05"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    assert parse_balanced_odds_rsc_page(payload) == []
