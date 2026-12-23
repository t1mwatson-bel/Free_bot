from app.oddsportal import DROP, NUMBER, _full_page_url, _numbers, parse_page, parse_rsc_page


def test_parse_html_selects_the_side_with_higher_opening_price():
    html = """
    <table>
      <tr class="dark"><td colspan="6">Premier League</td></tr>
      <tr>
        <td>20:00</td>
        <td><a href="/football/england/team-a-team-b/abc123/#event:1X2;1">Team A - Team B</a></td>
        <td>-45%</td>
        <td><span>8.00</span><span>4.00</span></td>
        <td><span>3.20</span><span>3.10</span></td>
        <td><span>1.30</span><span>1.25</span></td>
      </tr>
    </table>
    """
    candidates = parse_page(html, "https://www.oddsportal.com/dropping-odds/")
    assert [candidate.selection for candidate in candidates] == ["P1"]
    assert candidates[0].previous_odds == 8.0
    assert candidates[0].current_odds == 4.0
    assert candidates[0].target_team == "Team A"


def test_html_parser_does_not_require_a_favorite_price_or_ratio_cutoff():
    html = """
    <table><tr>
      <td>20:00</td>
      <td><a href="/football/england/team-a-team-b/abc123/#event:1X2;2">Team A - Team B</a></td>
      <td>-45%</td>
      <td><span>3.00</span><span>4.00</span></td>
      <td>draw</td>
      <td><span>5.00</span><span>4.00</span></td>
    </tr></table>
    """
    candidates = parse_page(html)
    assert [candidate.selection for candidate in candidates] == ["P2"]


def test_full_page_url_preserves_next_rsc_transport_parameter():
    url = "https://www.oddsportal.com/dropping-odds/3/2/1/overall/?_rsc=abc123&lang=en"
    football = url.replace("/overall/", "/football/")
    assert _full_page_url(url) == football
    assert _full_page_url(football) == football
    custom = url.replace("/3/2/1/", "/1/2/1/")
    assert _full_page_url(custom) == custom


def test_numeric_patterns_parse_odds_and_drop_percentages():
    assert _numbers("4.25 3,10 1.95") == [4.25, 3.1, 1.95]
    assert DROP.search("−37,5%") is not None
    assert float(DROP.search("−37,5%").group(1).replace(",", ".")) == 37.5
    assert NUMBER.findall("odds 4.25 / 3,10") == ["4.25", "3,10"]


def test_rsc_parser_keeps_underdog_when_only_its_side_has_a_drop():
    payload = r'''
    ["$","div","0-0",{"tournamentName":"Gamma Ethniki - Group 6","children":[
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
    assert candidates[0].league == "Gamma Ethniki - Group 6"


def test_rsc_parser_keeps_marked_side_even_if_it_is_the_favorite():
    payload = r'''
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;1",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC"}]}],
      ["$","li","1",{"children":[
        ["$","div",null,{"children":"-45%"}],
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
    assert candidates[0].target_team == "Home FC"



def test_rsc_parser_uses_url_marker_not_the_other_li_side():
    payload = r'''
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/a-b/c-d/#event:1X2;1",
        "children":[{"homeParticipant":"First FC","awayParticipant":"Second FC"}]}],
      ["$","li","1",{"children":[["$","span",null,{"children":"8.00"}],
        ["$","span",null,{"children":"4.00"}]]}],
      ["$","li","2",{"children":[["$","div",null,{"children":"-55%"}],
        ["$","span",null,{"children":"9.00"}],["$","span",null,{"children":"3.00"}]]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    assert parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/") == []



def test_rsc_parser_skips_half_time_rows():
    payload = r'''
    ["$","div","0-0",{"marketName":"1X2, 1st Half","children":[
      ["$","a",null,{"href":"/football/h2h/home-abc/away-def/#event:1X2;2",
        "children":[{"homeParticipant":"Home FC","awayParticipant":"Away FC"}]}],
      ["$","li","2",{"children":[
        ["$","div",null,{"children":"-46%"}],
        ["$","span",null,{"children":"8.50"}],
        ["$","span",null,{"children":"4.60"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    assert parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/") == []



def test_rsc_parser_excludes_womens_competitions():
    payload = r'''
    ["$","div","0-0",{"tournamentName":"Women's Super League","children":[
      ["$","a",null,{"href":"/football/h2h/a-b/c-d/#event:1X2;1",
        "children":[{"homeParticipant":"Women A","awayParticipant":"Women B"}]}],
      ["$","li","1",{"children":[
        ["$","div",null,{"children":"-45%"}],
        ["$","span",null,{"children":"7.00"}],
        ["$","span",null,{"children":"4.00"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    ["$","div","0-0",{"tournamentName":"Women's Super League","children":[
      ["$","a",null,{"href":"/football/h2h/a-b/c-d/#event:1X2;2",
        "children":[{"homeParticipant":"Women A","awayParticipant":"Women B"}]}],
      ["$","li","2",{"children":[
        ["$","span",null,{"children":"1.50"}],
        ["$","span",null,{"children":"1.40"}]
      ]}],
      ["$","li","bookies",{"children":"bookmakers"}]
    ]}]
    '''
    assert parse_rsc_page(payload, "https://www.oddsportal.com/dropping-odds/") == []


def test_single_column_1x2_uses_visible_side_even_when_link_disagrees():
    row = """
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/samsunspor-pSc6z7bf/sivasspor-OvblvwLr/#l2oDph9L:1X2;2",
        "date":"datet t1798027200-5-1-0-0","homeParticipant":"Sivasspor","awayParticipant":"Samsunspor"}],
      ["$","li","1",{"children":[{"children":"-40%"},{"children":"39.84"},{"children":"23.72"}]}],
      ["$","li","bookies",{}]
    ]}]
    """
    result, = parse_rsc_page(row)
    assert (result.selection, result.target_team) == ("P1", "Sivasspor")
    for suffix in ("3", "4"):
        assert not parse_rsc_page(row.replace("1X2;2", "1X2;" + suffix))
    assert not parse_rsc_page(row.replace('"li","1"', '"li","X"'))
    assert not parse_rsc_page(row.replace("-40%", "-29%"))
    away, = parse_rsc_page(row.replace('"li","1"', '"li","2"').replace("1X2;2", "1X2;1"))
    assert (away.selection, away.target_team) == ("P2", "Samsunspor")


def test_persiku_in_second_row_does_not_merge_with_first_match():
    row = """
    ["$","div","0-1",{"children":[
      ["$","a",null,{"href":"/football/h2h/persikad-depok-AmIUX7TN/persiku-kudus-2akNiwpO/#rwIQYdyH:1X2;2",
       "homeParticipant":"Persiku Kudus","awayParticipant":"Persikad Depok","date":"datet t1798023600-5-1-0-0"}],
      ["$","li","1",{"children":[{"children":"-52%"},{"children":"7.59"},{"children":"3.63"}]}],
      ["$","li","bookies",{}]
    ]}]
    """
    first = (row.replace("0-1", "0-0", 1).replace("persiku-kudus", "another")
             .replace("Persiku Kudus", "Another FC").replace("-52%", "-24%"))
    result, = parse_rsc_page(first + row)
    assert (result.target_team, result.selection, result.drop_percent) == ("Persiku Kudus", "P1", -52)
    assert result.current_odds == 3.63


def test_full_match_has_its_own_preceding_header_and_not_next_half_header():
    full = """
    {"outcomeLeft":"1X2","outcomes":["1","Best Current Odds"]}
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/samsunspor-pSc6z7bf/sivasspor-OvblvwLr/#l2oDph9L:1X2;2",
       "homeParticipant":"Sivasspor","awayParticipant":"Samsunspor","date":"datet t1798027200-5-1-0-0"}],
      ["$","li","1",{"children":[{"children":"-44%"},{"children":"39.84"},{"children":"22.31"}]}],
      ["$","li","bookies",{}]
    ]}]
    """
    half = (full.replace('"1X2"', '"1X2, 1st Half"').replace("1X2;2", "1X2;3")
            .replace("-44%", "-30%").replace("39.84", "20.03").replace("22.31", "14.05"))
    for data in (full + half, half + full, full + half + full):
        result, = parse_rsc_page(data)
        assert (result.target_team, result.drop_percent, result.previous_odds) == ("Sivasspor", -44, 39.84)
        assert result.match_url.endswith(":1X2;2")
    assert not parse_rsc_page(half.replace("-30%", "-52%"))
    assert not parse_rsc_page(half.replace("1st Half", "2nd Half").replace("-30%", "-52%"))
    assert not parse_rsc_page(half.replace("1X2;3", "1X2;2").replace("-30%", "-52%"))


def test_repeated_full_time_row_does_not_hide_qualifying_drop():
    row = """
    ["$","div","0-0",{"children":[
      ["$","a",null,{"href":"/football/h2h/one/two/#match:1X2;2",
        "homeParticipant":"One","awayParticipant":"Two"}],
      ["$","li","1",{"children":[{"children":"-44%"},{"children":"10.00"},{"children":"5.60"}]}]
    ]}]
    """
    small = row.replace("-44%", "-30%").replace("5.60", "7.00")
    for data in (small + row, row + small):
        result, = parse_rsc_page(data)
        assert (result.drop_percent, result.current_odds) == (-44, 5.60)
