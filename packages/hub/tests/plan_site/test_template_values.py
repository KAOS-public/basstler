"""
Tests that each workflow template substitutes what its values hold, no more and no less.
"""

from __future__ import annotations

import dataclasses

import pytest
from jinja2.meta import find_undeclared_variables

from basstler.locations import INSTALLED_PACKAGE, ShippedPath
from basstler.plan_site.workflows import (
    DispatchWorkflowValues,
    SiteWorkflowValues,
    StoreTokenCommandValues,
    TemplateValues,
)
from basstler.render_common import create_template_environment
from basstler.text_file import TextFile

# %% the values and the placeholders


@pytest.mark.parametrize(
    "values", [SiteWorkflowValues, DispatchWorkflowValues, StoreTokenCommandValues]
)
def test_a_templates_placeholders_are_the_fields_of_its_values(
    values: type[TemplateValues],
):
    """
    A placeholder without a field would be written as nothing.
    """
    template = INSTALLED_PACKAGE.shipped(path=ShippedPath.TEMPLATES / values.template)
    syntax_tree = create_template_environment().parse(TextFile(path=template).read())
    assert find_undeclared_variables(syntax_tree) == {
        field.name for field in dataclasses.fields(values)
    }
