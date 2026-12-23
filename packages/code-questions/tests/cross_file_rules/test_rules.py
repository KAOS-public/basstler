"""
Tests for what each rule reports in the sample project.
"""

from __future__ import annotations

import pytest

from basstler.cross_file_rules.positional_call import PositionalCallRule
from basstler.cross_file_rules.repeated_body import RepeatedBodyRule
from basstler.cross_file_rules.repeated_field import RepeatedFieldRule
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import CrossFileRule, Hit
from basstler.cross_file_rules.rules import CROSS_FILE_RULES
from basstler.cross_file_rules.unused_method import UnusedMethodRule


def names_of(hits: list[Hit]) -> list[list[str]]:
    """
    :param hits: What a rule reports.
    :return: The names of the places of each.
    """
    return [[place.name for place in hit.places] for hit in hits]


def test_a_field_classes_document_alike_is_reported_with_every_class(
    garden: RepositoryCode,
):
    assert names_of(RepeatedFieldRule().hits(garden)) == [
        [
            "garden.plants.Tomato.bed",
            "garden.plants.Bean.bed",
            "garden.work.Watering.bed",
            "garden.work.Hoeing.bed",
        ]
    ]


def test_a_call_whose_arguments_do_not_say_their_parameter_is_reported(
    garden: RepositoryCode,
):
    assert [hit.subject for hit in PositionalCallRule().hits(garden)] == [
        "Bed(side, side + 1)",
        "Tomato(clear, 3)",
        "plan(1.0, 2.0)",
    ]


def test_a_body_written_twice_is_reported_once(garden: RepositoryCode):
    assert names_of(RepeatedBodyRule().hits(garden)) == [
        ["garden.plants.Tomato.needs_a_stick", "garden.plants.Bean.needs_a_stick"]
    ]


def test_a_method_only_the_tests_name_is_reported(garden: RepositoryCode):
    assert names_of(UnusedMethodRule().hits(garden)) == [
        ["garden.beds.Bed.outline"],
        ["garden.plants.Tomato.needs_a_stick"],
        ["garden.plants.Bean.needs_a_stick"],
    ]


@pytest.mark.parametrize("rule", CROSS_FILE_RULES.values(), ids=CROSS_FILE_RULES)
def test_the_query_finds_what_the_python_finds(
    rule: CrossFileRule, garden: RepositoryCode
):
    records = rule.records(garden)
    by_query = map(rule.hit, rule.found_by_query(records))
    assert sorted(by_query, key=lambda hit: hit.order) == rule.hits(garden)
