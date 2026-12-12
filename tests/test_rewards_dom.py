"""Optional browser regressions: BING_REWARDS_DOM_TESTS=1 python -m pytest tests/test_rewards_dom.py."""
import os

import pytest
from playwright.sync_api import sync_playwright

from bing_rewardd.rewards import _find_cards_by_section

pytestmark = pytest.mark.skipif(
    os.environ.get("BING_REWARDS_DOM_TESTS") != "1",
    reason="Opt-in DOM checks require installed Playwright Chromium",
)


def test_inline_explore_submits_homepage_search(monkeypatch):
    import bing_rewardd.rewards as rewards

    monkeypatch.setattr(rewards, "sleep", lambda seconds: None)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(
                '<form onsubmit="event.preventDefault(); document.title=this.q.value">'
                '<input id="sb_form_q" name="q"></form><button>Activate</button>'
            )
            task = rewards.RewardTask(1, "Time", "available", page.locator("button"),
                                      search_term="current time in London")
            rewards.complete_section_tasks(page, [task], "keep-earning")
            assert page.title() == task.search_term
        finally:
            browser.close()


def test_compact_claim_requires_matching_unclaimed_balance():
    from bing_rewardd.rewards import _extract_bonus_points, _find_bonus_claim_target

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content('<div id="rewid-f"><iframe></iframe></div>')
            frame = page.frames[1]
            frame.set_content(
                '<div>Other promotion<span>Claim</span></div>'
                '<div id="card"><span>15 unclaimed points</span>'
                '<div><div><span id="claim">Claim</span></div></div></div>'
            )
            sidebar = page.locator("#rewid-f")
            control, text = _find_bonus_claim_target(page, sidebar)
            assert control.get_attribute("id") == "claim"
            assert _extract_bonus_points(text) == "15 points"
            frame.locator("#card").evaluate("el => el.remove()")
            assert _find_bonus_claim_target(page, sidebar) is None
        finally:
            browser.close()


def test_claim_confirmation_inside_flyout_ignores_dialog_title():
    from bing_rewardd.rewards import _claim_dashboard_bonus, _find_dashboard_claim_control

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content('<div id="rewid-f"><iframe></iframe></div>')
            frame = page.frames[1]
            frame.set_content(
                '<h2>Claim points</h2>'
                '<div><span>15</span><span>Pending</span>'
                '<div onclick="this.remove()"><span>Claim points</span></div></div>'
            )
            assert _claim_dashboard_bonus(page, page, page.locator("#rewid-f"), "100 points")
            assert frame.locator("h2").is_visible()
            assert _find_dashboard_claim_control(page) is None
        finally:
            browser.close()


@pytest.mark.parametrize(
    "markup, expected",
    [
        # The live Bing structure: daily streak progress is a separate card.
        ('<div><p>Daily Set (0/3 activities)</p><a href="/streak">Progress</a></div>'
         '<div id="daily_set_card"><p>DAILY SET</p>'
         '<div class="promo_cont"><a href="/daily"><div class="promo-title">Daily activity</div>'
         '<span class="shortPoint point">10</span></a></div></div>', ["Daily activity"]),
        # A shared section must not turn every Rewards link into a daily task.
        ('<section><div><h2>Daily set</h2><a href="/daily">Daily activity</a></div>'
         '<div><h2>Keep earning</h2><a href="/other">Other activity</a></div></section>',
         ["Daily activity"]),
        # Nonsemantic headings and containers occur in React variants.
        ('<div><div><span> Daily set </span></div><a href="/daily">Daily activity</a></div>'
         '<div><p>Keep earning</p><a href="/other">Other activity</a></div>', ["Daily activity"]),
        ('<section><div id="daily_set_card"><p>Daily set</p>'
         '<div class="dset_completion_comp">All done</div></div>'
         '<div><h2>Keep earning</h2><a href="/other">Other activity</a></div></section>', []),
        ('<section><h2>Keep earning</h2>'
         '<a href="/other">Explore your daily set</a></section>', []),
        # Hidden stale cards are ignored; offscreen rendered cards are retained.
        ('<div id="daily_set_card"><p>Daily set</p>'
         '<a href="/hidden" style="display:none">Hidden activity</a>'
         '<a href="/daily" style="display:block;margin-top:1500px">Daily activity</a></div>',
         ["Daily activity"]),
    ],
)
def test_daily_set_dom_boundaries(markup, expected):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(markup)
            tasks = _find_cards_by_section(page, "Daily set")
            assert [task.title for task in tasks] == expected
            for task in tasks:
                assert task.selector.get_attribute("href") == "/daily"
        finally:
            browser.close()


@pytest.mark.parametrize("placeholder", [True, False])
def test_daily_set_lazy_loads_inside_scrolling_iframe(placeholder):
    from bing_rewardd.rewards import list_visible_tasks

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content('<div id="rewid-f"><iframe style="height:300px"></iframe></div>')
            frame = page.frames[1]
            target_id = 'daily_set_card' if placeholder else 'pending'
            frame.set_content(
                '<div style="height:1800px">Rewards summary and streaks</div>'
                f'<div id="{target_id}" style="min-height:50px">Daily set</div>'
            )
            frame.evaluate("""() => {
                const target = document.querySelector('#daily_set_card, #pending');
                const observer = new IntersectionObserver(entries => {
                    if (!entries.some(entry => entry.isIntersecting)) return;
                    target.id = 'daily_set_card';
                    target.innerHTML = '<p>Daily set</p><a href="/daily">Daily activity</a>';
                    observer.disconnect();
                });
                observer.observe(target);
            }""")
            tasks = list_visible_tasks(page, "Daily set", page.locator('#rewid-f'))
            assert [task.title for task in tasks] == ["Daily activity"]
            assert tasks[0].selector.get_attribute('href') == '/daily'
        finally:
            browser.close()


def test_daily_set_completed_streak_without_task_cards():
    from bing_rewardd.rewards import _daily_set_is_complete

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content('<div id="rewid-f"><iframe></iframe></div>')
            page.frames[1].set_content(
                '<div class="dailycheckin_partnercard">'
                '<div class="checkins_title_text">Daily Set (3/3 activities)</div>'
                '</div>'
            )
            assert _daily_set_is_complete(page, page.locator('#rewid-f'))
        finally:
            browser.close()


@pytest.mark.parametrize("iframe", [True, False])
@pytest.mark.parametrize("text, expected", [
    ("Explore the benefits of your Microsoft Rewards\nSign in\nGift cards for the win", False),
    ("Keep your streak going\nSign in", False),
    ("Redeem them for gift cards.\nKeep your streak going\nSign in", False),
    ("Sign in", False),
    ("Welcome to Microsoft Rewards!\nRack up points and redeem them for gift cards.\n"
     "Bing Search Streak\nDaily set\nKeep earning", True),
    ("Daily set\nKeep earning\n1,234 My rewards points", True),
])
def test_rewards_auth_panel(iframe, text, expected):
    from bing_rewardd.rewards import _is_signed_in_to_rewards

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.set_content('<div id="rewid-f" style="position:fixed;right:0;width:360px;height:900px"></div>')
            if iframe:
                page.locator('#rewid-f').evaluate("el => el.innerHTML = '<iframe></iframe>'")
                page.frames[1].locator('body').evaluate('(el, text) => el.innerText = text', text)
            else:
                page.locator('#rewid-f').evaluate('(el, text) => el.innerText = text', text)
            assert _is_signed_in_to_rewards(page) is expected
        finally:
            browser.close()


@pytest.mark.parametrize("unreadable", [True, False])
def test_auth_waits_and_rejects_unconfirmed_panel(monkeypatch, unreadable):
    from bing_rewardd import rewards

    class Content:
        def inner_text(self, **kwargs):
            if unreadable:
                raise RuntimeError("Detached frame")
            return "Loading Microsoft Rewards..."

    class Page:
        waits = []
        def wait_for_timeout(self, delay):
            self.waits.append(delay)

    sidebar = Content()
    page = Page()
    monkeypatch.setattr(rewards, "find_rewards_sidebar", lambda page: sidebar)
    monkeypatch.setattr(rewards, "_task_locator_scope", lambda *args: sidebar)
    with pytest.raises(rewards.RewardsSidebarError, match="did not show a signed-in account"):
        rewards._is_signed_in_to_rewards(page)
    assert page.waits == [1000, 1000]


def test_auth_waits_for_delayed_panel(monkeypatch):
    from bing_rewardd import rewards

    class Content:
        texts = iter(["", "Loading...", "Daily set"])
        def inner_text(self, **kwargs):
            return next(self.texts)

    class Page:
        waits = []
        def wait_for_timeout(self, delay):
            self.waits.append(delay)

    sidebar = Content()
    page = Page()
    monkeypatch.setattr(rewards, "find_rewards_sidebar", lambda page: sidebar)
    monkeypatch.setattr(rewards, "_task_locator_scope", lambda *args: sidebar)
    assert rewards._is_signed_in_to_rewards(page)
    assert page.waits == [1000, 1000]

def test_keep_earning_finds_legacy_offers_outside_half_units():
    from bing_rewardd.rewards import list_visible_tasks

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content('<div id="rewid-f"><iframe style="height:300px"></iframe></div>')
            page.frames[1].set_content("""
                <div id="daily_set_card">
                    <div role="banner" aria-label="Daily quiz - Offer not Completed">
                        <a href="/daily">Daily quiz</a>
                    </div>
                </div>
                <div id="DailySet">DAILY SET</div>
                <div id="exb-activityChecklist">
                    <div id="exclusive_promo_cont">
                        <a href="/flowers">
                            <div class="promo-title">Send a smile</div>
                            <p class="promo-desc">Search on Bing for fast and fresh flower delivery options</p>
                        </a>
                    </div>
                    <div id="exclusive_promo_cont">
                        <a href="/pets" aria-label="Treat your pet Activated! Search on Bing to complete this activity 10 Points Search on Bing for toys, food, and gear for your furry friend">
                            <div class="promo-title">Treat your pet</div>
                            <div>Activated! Search on Bing to complete this activity</div>
                        </a>
                    </div>
                    <div id="exclusive_promo_cont">
                        <a href="javascript:void(0);">
                            <div class="promo-title">Sleep better</div>
                            <span id="locked_level_required_text">Available tomorrow</span>
                        </a>
                    </div>
                </div>
                <div class="flyout_control_halfUnit">
                    <div class="promo_cont" role="banner" aria-label="Offer not Completed">
                        <a href="/search">Daily Search</a>
                    </div>
                </div>
                <div class="flyout_control_halfUnit">
                    <div class="promo_cont" role="banner" aria-label="Fossil formation - Offer not Completed">
                        <a href="/fossils">Fossil formation <span class="shortPoint point">10</span></a>
                    </div>
                </div>
                <div style="margin-top:900px">
                    <div role="banner" aria-label="答えを知っていますか? - Offer is Completed">
                        <a href="/done">答えを知っていますか?</a>
                    </div>
                    <div role="banner" aria-label="答えを知っていますか? - Offer not Completed">
                        <a href="/quiz">答えを知っていますか? <span aria-label="5 Points">+5</span></a>
                    </div>
                    <div role="banner" aria-label="Hidden offer - Offer not Completed" hidden>
                        <a href="/hidden">Hidden offer</a>
                    </div>
                </div>
            """)
            sidebar = page.locator("#rewid-f")
            daily = list_visible_tasks(page, "Daily set", sidebar)
            assert [task.title for task in daily] == ["Daily quiz"]

            tasks = list_visible_tasks(page, "Keep earning", sidebar)
            assert [
                (task.title, task.status, task.selector.get_attribute("href")) for task in tasks
            ] == [
                ("Send a smile | Search on Bing for fast and fresh flower delivery options", "visible", "/flowers"),
                ("Treat your pet", "visible", "/pets"),
                ("Sleep better", "locked", "javascript:void(0);"),
                ("Fossil formation", "available", "/fossils"),
                ("答えを知っていますか?", "complete", "/done"),
                ("答えを知っていますか?", "available", "/quiz"),
            ]
            assert tasks[0].search_term == "fast and fresh flower delivery options"
            assert tasks[1].search_term == "toys, food, and gear for your furry friend"
            assert tasks[3].search_term is None
        finally:
            browser.close()

def test_keep_earning_expands_react_explore_cards():
    from bing_rewardd.rewards import list_visible_tasks

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content('<div id="rewid-f"><iframe style="height:300px"></iframe></div>')
            page.frames[1].set_content("""
                <div class="react-aria-Disclosure">
                    <h2>Explore on Bing</h2>
                    <button aria-label="Explore on Bing" aria-expanded="false"
                            onclick="this.setAttribute('aria-expanded', 'true'); this.nextElementSibling.hidden = false">
                        Expand
                    </button>
                    <div hidden>
                        <span role="link" tabindex="0">
                            <p>Translate anything</p>
                            <p>Search using Bing to translate any word you want</p>
                        </span>
                        <button onclick="this.nextElementSibling.hidden = false; this.hidden = true"><span>Show more</span></button>
                        <span role="link" aria-disabled="true" hidden><p>Sleep better</p></span>
                    </div>
                </div>
                <section>
                    <h2>Keep earning</h2>
                    <a href="/fossils"><p>Fossil formation</p></a>
                </section>
                <button onclick="this.hidden = true"><span>Show more</span></button>
            """)
            sidebar = page.locator("#rewid-f")
            tasks = list_visible_tasks(page, "Keep earning", sidebar)
            assert [(task.title, task.status) for task in tasks] == [
                ("Translate anything | Search using Bing to translate any word you want", "visible"),
                ("Sleep better", "locked"),
                ("Fossil formation", "visible"),
            ]
            assert tasks[0].selector.get_attribute("role") == "link"
            assert tasks[0].search_term == "translate any word you want"
            assert tasks[2].search_term is None
            assert tasks[1].selector.get_attribute("aria-disabled") == "true"
            assert tasks[2].selector.get_attribute("href") == "/fossils"
            assert page.frames[1].get_by_role("button", name="Show more").is_visible()
        finally:
            browser.close()

@pytest.mark.parametrize("popup", [False, True])
def test_explore_task_activates_before_searching(monkeypatch, popup):
    from urllib.parse import parse_qs, urlsplit

    from bing_rewardd import rewards

    monkeypatch.setattr(rewards, "sleep", lambda seconds: None)
    activation = "window.open('/activated')" if popup else "fetch('/activated')"
    host = "www.bing.com" if popup else "cn.bing.com"
    requests = []

    def serve(route):
        url = urlsplit(route.request.url)
        requests.append((url.hostname, url.path, parse_qs(url.query)))
        html = {
            "/start": f'<button onclick="{activation}">Activate</button>',
            "/activated": "<p>Activated! Search on Bing to complete this activity</p>",
        }.get(url.path, "<p>Search results</p>")
        route.fulfill(content_type="text/html", body=html)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            context = browser.new_context()
            context.route("https://*.bing.com/**", serve)
            page = context.new_page()
            background = context.new_page()
            page.goto(f"https://{host}/start?cc=ca")
            tasks = [rewards.RewardTask(
                1, "Send a smile", "available", page.get_by_role("button", name="Activate"),
                search_term="fresh flower delivery",
            )]

            rewards.complete_section_tasks(page, tasks, "keep-earning")

            assert requests == [
                (host, "/start", {"cc": ["ca"]}),
                (host, "/activated", {}),
                (host, "/search", {"cc": ["ca"], "q": ["fresh flower delivery"]}),
            ]
            assert context.pages == [page, background]
        finally:
            browser.close()
