"""
The item records a plan page re-reads while open: each item's manifest status and
pull request, as ``plan.yaml`` on the notes branch states them.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import yaml

from basstler.github.repository import PullRequestReference
from basstler.plan.model import ItemStatus
from basstler.plan.structure import Item, Plan

# %% one item's record


class ItemRecordField(StrEnum):
    """
    The keys of an item record, which the plan page's script reads.
    """

    ANCHOR = "anchor"
    """
    The ``id`` of the item's card.
    """

    STATUS = "status"
    """
    The item's status as the manifest states it.
    """

    PULL_REQUEST_NUMBER = "pull_request_number"
    """
    The number of the item's pull request, ``null`` before it has one.
    """

    PULL_REQUEST_URL = "pull_request_url"
    """
    The pull request's page.
    """

    PULL_REQUEST_API_URL = "pull_request_api_url"
    """
    The pull request's REST API address, which the script reads its live state from.
    """


@dataclass(frozen=True)
class ItemRecord:
    """
    What the manifest states of one item that its card shows.
    """

    anchor: str
    """
    The ``id`` of the item's card on its plan's page.
    """

    status: ItemStatus
    """
    The item's status as the manifest states it, before any merge marks it done.
    """

    pull_request: PullRequestReference | None
    """
    The item's pull request, ``None`` before it has one.
    """

    @classmethod
    def from_item(cls, plan: Plan, item: Item) -> ItemRecord:
        """
        :param plan: The plan holding *item*.
        :param item: An item as the manifest states it.
        :return: Its record.
        """
        pull_request = (
            None
            if item.pull_request_number is None
            else PullRequestReference(
                plan.repository_of(item), item.pull_request_number
            )
        )
        return cls(anchor=item.anchor, status=item.status, pull_request=pull_request)

    def to_json(self) -> dict[ItemRecordField, Any]:
        """
        :return: The record as the page's script reads it.
        """
        pull_request = self.pull_request
        return {
            ItemRecordField.ANCHOR: self.anchor,
            ItemRecordField.STATUS: self.status.value,
            ItemRecordField.PULL_REQUEST_NUMBER: pull_request and pull_request.number,
            ItemRecordField.PULL_REQUEST_URL: pull_request and pull_request.url,
            ItemRecordField.PULL_REQUEST_API_URL: pull_request and pull_request.api_url,
        }


# %% a plan's records


@dataclass(frozen=True)
class PlanItemRecords:
    """
    The records of every item of one plan, in manifest order.
    """

    records: tuple[ItemRecord, ...]
    """
    Each item's record.
    """

    @classmethod
    def from_plan(cls, plan: Plan) -> PlanItemRecords:
        """
        :param plan: The plan as its manifest states it, before any live state is read.
        :return: Its items' records.
        """
        return cls(tuple(ItemRecord.from_item(plan, item) for item in plan.items))

    @classmethod
    def from_manifest(cls, manifest_text: str) -> PlanItemRecords:
        """
        :param manifest_text: A plan's ``plan.yaml``.
        :return: Its items' records.
        """
        return cls.from_plan(Plan.from_mapping(yaml.safe_load(manifest_text)))

    def to_json(self) -> list[dict[ItemRecordField, Any]]:
        """
        :return: The records as the page's script reads them.
        """
        return [record.to_json() for record in self.records]

    def to_json_text(self) -> str:
        """
        :return: :meth:`to_json`, written as the records file holds it.
        """
        return json.dumps(self.to_json())
