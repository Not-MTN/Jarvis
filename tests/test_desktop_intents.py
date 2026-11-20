import pytest

from core.desktop_intents import desktop_intent, run_desktop_intent


@pytest.mark.parametrize(('phrase', 'intent'), [
    ('Hey Jarvis, could you turn the volume up a bit for me?', ('delta', 15)),
    ('Make it a bit quieter, please.', ('delta', -15)),
    ('Put my volume at 27 percent', ('volume', 27)),
    ('Take me to Wi-Fi settings', ('settings', 'network-wifi')),
    ('Could you look up C++ & Rust for me?', ('search', 'C++ & Rust')),
    ('Why does my volume go up?', None),
    ('open arbitrary settings', None),
])
def test_casual_desktop_phrases(phrase, intent):
    assert desktop_intent(phrase) == intent


def test_relative_volume_clamps_and_does_not_guess():
    assert run_desktop_intent(('delta', 15), lambda: 98, lambda n: n) == (
        'System volume is now 100 percent.'
    )
    assert 'couldn\'t read' in run_desktop_intent(('delta', 15), lambda: None, pytest.fail)
    assert 'couldn\'t complete' in run_desktop_intent(('volume', 40), None, lambda n: None)


def test_search_encodes_query(monkeypatch):
    urls = []
    monkeypatch.setattr('webbrowser.open', lambda url: urls.append(url) or True)
    run_desktop_intent(('search', 'C++ & Rust'), None, None)
    assert urls == ['https://www.google.com/search?q=C%2B%2B+%26+Rust']
