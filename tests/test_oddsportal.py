from app.oddsportal import DROP, NUMBER, _full_page_url, _numbers, parse_page


def test_parse_only_p1_and_p2_from_1x2_rows():
    html = """
    <table>
      <tr class="dark"><td colspan="6">Premier League</td></tr>
      <tr>
        <td>20:00</td>
        <td><a href="/football/england/team-a-team-b/abc123/">Team A - Team B</a></td>
        <td>-25%</td>
        <td><span>1.20</span><span>1.10</span></td>
        <td><span>8.00</span><span>7.00</span></td>
        <td><span>8.00</span><span>7.00</span></td>
      </tr>
    </table>
    """
    candidates = parse_page(html, "https://www.oddsportal.com/dropping-odds/")
    assert [candidate.selection for candidate in candidates] == ["P1", "P2"]
    assert candidates[0].previous_odds == 1.2
    assert candidates[0].current_odds == 1.1
    assert candidates[0].opponent_opening_odds == 8.0
    assert candidates[1].previous_odds == 8.0
    assert candidates[1].current_odds == 7.0
    assert candidates[1].opponent_opening_odds == 1.2
    assert all(candidate.league == "Premier League" for candidate in candidates)


def test_rejects_non_dropping_odds():
    html = """
    <table><tr>
      <td>20:00</td>
      <td><a href="/football/england/team-a-team-b/abc123/">Team A - Team B</a></td>
      <td>-25%</td>
      <td><span>3.00</span><span>4.00</span></td>
      <td>draw</td>
      <td><span>5.00</span><span>4.00</span></td>
    </tr></table>
    """
    assert parse_page(html) == []



def test_full_page_url_preserves_next_rsc_transport_parameter():
    url = "https://www.oddsportal.com/dropping-odds/3/2/1/overall/?_rsc=abc123&lang=en"
    assert _full_page_url(url) == url


def test_numeric_patterns_parse_odds_and_drop_percentages():
    assert _numbers("4.25 3,10 1.95") == [4.25, 3.1, 1.95]
    assert DROP.search("−37,5%") is not None
    assert float(DROP.search("−37,5%").group(1).replace(",", ".")) == 37.5
    assert NUMBER.findall("odds 4.25 / 3,10") == ["4.25", "3,10"]



def test_parse_oddsportal_rsc_event_row_for_p1_and_p2():
    from app.oddsportal import parse_rsc_page

    payload = r'''
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;2",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC",
        "date":"datet t1796156100-5-1-0-0"}]}],
      ["$","li","1",{"children":[
        ["$","div",null,{"children":"-58%"}],
        ["$","span",null,{"children":"1.20"}],
        ["$","span",null,{"children":"1.10"}]
      ]}],
      ["$","li","2",{"children":[
        ["$","div",null,{"children":"-44%"}],
        ["$","span",null,{"children":"8.00"}],
        ["$","span",null,{"children":"7.00"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    candidates = parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/")
    assert [candidate.selection for candidate in candidates] == ["P1", "P2"]
    assert candidates[0].home_team == "Home FC"
    assert candidates[0].away_team == "Away FC"
    assert candidates[0].previous_odds == 1.20
    assert candidates[0].current_odds == 1.10
    assert candidates[0].opponent_opening_odds == 8.00
    assert candidates[0].drop_percent == -58
    assert candidates[1].previous_odds == 8.00
    assert candidates[1].current_odds == 7.00
    assert candidates[1].opponent_opening_odds == 1.20
    assert candidates[1].drop_percent == -44


def test_parse_rsc_page_joins_separate_outcome_rows_for_same_match():
    from app.oddsportal import parse_rsc_page

    payload = r'''
    ["$","div","0-0",{"children":[
      ["$","$L85",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;4",
        "children":[["$","$Lbc",null,{"homeParticipant":"Home FC","awayParticipant":"Away FC"}],
          ["$","$Lbb",null,{"date":"datet t1796156100-5-1-0-0"}]]}],
      ["$","ul",null,{"children":[["$","li","1",{"children":[
        ["$","div",null,{"children":"-58%"}],
        ["$","span",null,{"children":"1.20"}],
        ["$","span",null,{"children":"1.10"}]
      ]}]]}]
    ]}]
    ["$","div","0-0",{"children":[
      ["$","$L85",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;2",
        "children":[["$","$Lbc",null,{"homeParticipant":"Home FC","awayParticipant":"Away FC"}],
          ["$","$Lbb",null,{"date":"datet t1796156100-5-1-0-0"}]]}],
      ["$","ul",null,{"children":[["$","li","2",{"children":[
        ["$","div",null,{"children":"-44%"}],
        ["$","span",null,{"children":"8.00"}],
        ["$","span",null,{"children":"7.00"}]
      ]}]]}]
    ]}]
    '''
    candidates = parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/")
    assert [candidate.selection for candidate in candidates] == ["P1", "P2"]
    assert candidates[0].opponent_opening_odds == 8.00
    assert candidates[1].opponent_opening_odds == 1.20
