from __future__ import annotations


def address(client):
    return client.old_address


def send(client, text):
    return client.send(text, 1)


def greet(client):
    return client.answer("hello")
