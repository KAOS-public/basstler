from __future__ import annotations


def address(client):
    return client.address


def send(client, text):
    return client.send(text)


def greet(client):
    return client.answer("hi")
