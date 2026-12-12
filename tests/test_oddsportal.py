from app.oddsportal import DROP, NUMBER, _full_page_url, _numbers, parse_page, parse_rsc_page


def test_numeric_patterns_parse_odds_and_drop_percentages():
    assert _numbers("4.25 3,10 1.95") == [4.25, 3.1, 1.95]
    assert DROP.search("−37,5%") is not None
    assert float(DROP.search("−37,5%").group(1).replace(",", ".")) == 37.5
    assert NUMBER.findall("odds 4.25 / 3,10") == ["4.25", "3,10"]


def test_full_page_url_preserves_next_rsc_transport_parameter():
    url = "https://www.oddsportal.com/dropping-odds/3/2/1/overall/?_rsc=abc123&lang=en"
    assert _full_page_url(url) == url


def test_rsc_parser_pairs_both_sides_and_selects_only_dropping_underdog():
    payload = r'''
    ["$","div","0-0",{"tournamentName":"Gamma Ethniki - Group 6","children":[
      ["$","a",null,{"href":"/football/h2h/lefkimmi-abc/atromitos-patras-def/#event:1X2;1",
        "children":[{"homeParticipant":"Lefkimmi","awayParticipant":"Atromitos Patras",
        "date":"datet t1797174000-5-1-0-0"}]}],
      ["$","li","1",{"children":[
        ["$","span",null,{"children":"1.25"}],
        ["$","span",null,{"children":"1.20"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    ["$","div","0-0",{"tournamentName":"Gamma Ethniki - Group 6","children":[
      ["$","a",null,{"href":"/football/h2h/lefkimmi-abc/atromitos-patras-def/#event:1X2;2",
        "children":[{"homeParticipant":"Lefkimmi","awayParticipant":"Atromitos Patras",
        "date":"datet t1797174000-5-1-0-0"}]}],
      ["$","li","2",{"children":[
        ["$","div",null,{"children":"-56%"}],
        ["$","span",null,{"children":"19.67"}],
        ["$","span",null,{"children":"8.67"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    candidates = parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/")
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.selection == "P2"
    assert candidate.home_team == "Lefkimmi"
    assert candidate.away_team == "Atromitos Patras"
    assert candidate.league == "Gamma Ethniki - Group 6"
    assert candidate.previous_odds == 19.67
    assert candidate.current_odds == 8.67
    assert candidate.opponent_opening_odds == 1.25
    assert candidate.goal_probability == 70.7


def test_rsc_parser_rejects_drop_on_favourite():
    payload = r'''
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/a-b/c-d/#event:1X2;1",
        "children":[{"homeParticipant":"Favourite","awayParticipant":"Outsider"}]}],
      ["$","li","1",{"children":[
        ["$","div",null,{"children":"-45%"}],
        ["$","span",null,{"children":"1.50"}],
        ["$","span",null,{"children":"1.20"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/a-b/c-d/#event:1X2;2",
        "children":[{"homeParticipant":"Favourite","awayParticipant":"Outsider"}]}],
      ["$","li","2",{"children":[
        ["$","span",null,{"children":"6.00"}],
        ["$","span",null,{"children":"5.50"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    assert parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/") == []


def test_rsc_parser_skips_first_and_second_half_market_rows():
    payload = r'''
    ["$","div","0-0",{"marketName":"1X2, 2nd Half","children":[
      ["$","a",null,{"href":"/football/h2h/a-b/c-d/#event:1X2;2",
        "children":[{"homeParticipant":"A","awayParticipant":"B"}]}],
      ["$","li","2",{"children":[
        ["$","div",null,{"children":"-49%"}],
        ["$","span",null,{"children":"18.33"}],
        ["$","span",null,{"children":"9.40"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    assert parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/") == []
