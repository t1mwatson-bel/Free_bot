from app.oddsportal import DROP, NUMBER, _full_page_url, _numbers, parse_page, parse_rsc_page


def test_parse_only_clear_outsider_from_html_1x2_row():
    html = """
    <table>
      <tr class="dark"><td colspan="6">Premier League</td></tr>
      <tr>
        <td>20:00</td>
        <td><a href="/football/england/team-a-team-b/abc123/">Team A - Team B</a></td>
        <td>-25%</td>
        <td><span>8.00</span><span>4.00</span></td>
        <td><span>3.20</span><span>3.10</span></td>
        <td><span>1.30</span><span>1.25</span></td>
      </tr>
    </table>
    """
    candidates = parse_page(html, "https://www.oddsportal.com/dropping-odds/")
    assert [candidate.selection for candidate in candidates] == ["P1", "P2"]
    assert candidates[0].previous_odds == 8.0
    assert candidates[0].current_odds == 4.0
    assert candidates[0].opponent_opening_odds == 1.3


def test_html_fallback_accepts_the_falling_outcome_without_favorite_filter():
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
    candidates = parse_page(html)
    assert len(candidates) == 1
    assert candidates[0].selection == "P2"
    assert candidates[0].previous_odds == 5.0
    assert candidates[0].current_odds == 4.0


def test_full_page_url_preserves_next_rsc_transport_parameter():
    url = "https://www.oddsportal.com/dropping-odds/3/2/1/overall/?_rsc=abc123&lang=en"
    assert _full_page_url(url) == url


def test_numeric_patterns_parse_odds_and_drop_percentages():
    assert _numbers("4.25 3,10 1.95") == [4.25, 3.1, 1.95]
    assert DROP.search("−37,5%") is not None
    assert float(DROP.search("−37,5%").group(1).replace(",", ".")) == 37.5
    assert NUMBER.findall("odds 4.25 / 3,10") == ["4.25", "3,10"]


def test_rsc_parser_keeps_underdog_when_only_its_side_has_a_drop():
    payload = r'''
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;1",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC",
        "date":"datet t1796156100-5-1-0-0"}]}],
      ["$","li","1",{"children":[
        ["$","span",null,{"children":"1.20"}],
        ["$","span",null,{"children":"1.18"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;2",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC",
        "date":"datet t1796156100-5-1-0-0"}]}],
      ["$","li","2",{"children":[
        ["$","div",null,{"children":"-46%"}],
        ["$","span",null,{"children":"8.50"}],
        ["$","span",null,{"children":"4.60"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    candidates = parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/")
    assert len(candidates) == 1
    assert candidates[0].selection == "P2"
    assert candidates[0].previous_odds == 8.5
    assert candidates[0].current_odds == 4.6
    assert candidates[0].opponent_opening_odds == 1.2


def test_rsc_parser_accepts_oddsportal_drop_without_reconstructing_favorite():
    payload = r'''
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;1",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC"}]}],
      ["$","li","1",{"children":[
        ["$","div",null,{"children":"-10%"}],
        ["$","span",null,{"children":"1.20"}],
        ["$","span",null,{"children":"1.10"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;2",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC"}]}],
      ["$","li","2",{"children":[
        ["$","span",null,{"children":"8.00"}],
        ["$","span",null,{"children":"8.00"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    candidates = parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/")
    assert len(candidates) == 1
    assert candidates[0].selection == "P1"
    assert candidates[0].previous_odds == 1.2
    assert candidates[0].current_odds == 1.1



def test_rsc_parser_skips_second_half_market_rows():
    payload = r'''
    ["$","div","0-0",{"marketName":"1X2, 2nd Half","children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;2",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC"}]}],
      ["$","li","2",{"children":[
        ["$","div",null,{"children":"-49%"}],
        ["$","span",null,{"children":"18.33"}],
        ["$","span",null,{"children":"9.40"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    assert parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/") == []
