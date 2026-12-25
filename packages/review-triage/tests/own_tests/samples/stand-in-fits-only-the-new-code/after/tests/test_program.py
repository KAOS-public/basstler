from __future__ import annotations

import program


class Client:
    address = "here"

    def send(self, text):
        return text

    def answer(self, word):
        return {"hi": "hi there"}[word]


def test_address_of_a_client():
    assert program.address(Client()) == "here"


def test_text_is_sent():
    assert program.send(Client(), "a") == "a"


def test_client_answers():
    assert program.greet(Client()) == "hi there"
