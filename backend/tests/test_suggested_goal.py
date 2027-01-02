"""The first task for a page that is not a demo: it must be possible, and it must have a visible end."""
from app.models import DOMProbeFacts
from app.run_helpers import infer_goal


def _goal(tree: str, text: str = "") -> str:
    return infer_goal(DOMProbeFacts(url="https://uni.example/", title="Uni", aria_snapshot=tree, visible_text_excerpt=text))


def test_the_words_research_and_email_do_not_give_a_search_or_form_task():
    goal = _goal('- navigation:\n  - link "Research":\n    - /url: research/\n', "Research. Email us. Privacy and cookies.")
    assert goal == 'On Uni, find the link "Research" and open it.'


def test_a_link_in_the_main_part_with_a_clear_name_comes_first():
    tree = (
        '- link "Skip to content":\n  - /url: "#main"\n- banner:\n  - link "Uni home":\n    - /url: /\n  - link "Uni":\n    - /url: index.html\n  - link "All courses":\n    - /url: /courses\n'
        '- main:\n  - link "Sign in":\n    - /url: /login\n  - link "Partner site":\n    - /url: https://other.example/\n'
        '  - link "Price list":\n    - /url: /prices.pdf\n  - \'link "News: a new library"\':\n    - /url: /news/1\n'
    )
    assert _goal(tree) == 'On Uni, find the link "News: a new library" and open it.'


def test_a_page_without_a_usable_link():
    assert "search for one word" in _goal('- main:\n  - searchbox "Filter examples"\n')
    assert "main link or button" in _goal('- main:\n  - link "Top":\n    - /url: "#top"\n')
