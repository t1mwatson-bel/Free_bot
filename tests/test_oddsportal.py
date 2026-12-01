from app.oddsportal import _challenge_marker, _full_page_url, parse_page


def test_parse_only_p1_and_p2_from_1x2_rows():
    html = """
    <table>
      <tr class="dark"><td colspan="6">Premier League</td></tr>
      <tr>
        <td>20:00</td>
        <td><a href="/football/england/team-a-team-b/abc123/">Team A - Team B</a></td>
        <td>-25%</td>
        <td><span>4.00</span><span>3.00</span></td>
        <td><span>3.20</span><span>3.10</span></td>
        <td><span>5.00</span><span>4.00</span></td>
      </tr>
    </table>
    """
    candidates = parse_page(html, "https://www.oddsportal.com/dropping-odds/")
    assert [candidate.selection for candidate in candidates] == ["P1", "P2"]
    assert candidates[0].previous_odds == 4.0
    assert candidates[0].current_odds == 3.0
    assert candidates[1].previous_odds == 5.0
    assert candidates[1].current_odds == 4.0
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



def test_full_page_url_removes_next_rsc_transport_parameter():
    url = "https://www.oddsportal.com/dropping-odds/3/2/1/overall/?_rsc=abc123&lang=en"
    assert _full_page_url(url) == (
        "https://www.oddsportal.com/dropping-odds/3/2/1/overall/?lang=en"
    )



def test_generic_captcha_word_does_not_classify_page_as_challenge():
    html = """<html><head><title>Captcha troubleshooting guide</title></head>
    <body><p>Read our captcha troubleshooting guide.</p></body></html>"""
    assert _challenge_marker(html) is None


def test_cloudflare_challenge_signature_is_detected():
    html = """<html><head><title>Checking browser</title></head>
    <body><div id="cf-chl-widget">Checking your browser</div></body></html>"""
    assert _challenge_marker(html) == "cf-chl-"


def test_access_denied_title_is_detected():
    html = "<html><head><title>Access Denied</title></head><body></body></html>"
    assert _challenge_marker(html) == "access denied"
