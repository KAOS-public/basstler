"""
Classify one item's dependencies as ready or not-ready to build on, reusing the plan
site's own live-state classification and readiness rule.
"""

from __future__ import annotations

from basstler.github.pull_request_state import LivePullRequests, LiveState
from basstler.json_model import ValidatedJSONModel
from basstler.plan.dependencies import DependencyResolver, PlanDirectory
from basstler.plan.item_bootstrap.exceptions import UnknownItemError
from basstler.plan.structure import Plan


class DependencyReadiness(ValidatedJSONModel):
    """
    One ``depends_on`` entry, and whether it is safe to build on.
    """

    identifier: str
    """
    The dependency, as ``depends_on`` names it.
    """

    title: str | None
    """
    What the dependency does, ``None`` when no known plan holds it.
    """

    live_state: LiveState | None
    """
    What its pull request and plan currently say about it, ``None`` when nothing does.
    """

    is_ready: bool
    """
    Whether it is safe to build on.
    """

    @classmethod
    def from_item(
        cls,
        *,
        plan: Plan,
        item_identifier: str,
        live_pull_requests: LivePullRequests,
        plan_directory: PlanDirectory | None = None,
    ) -> list[DependencyReadiness]:
        """
        Classify every dependency of ``item_identifier`` as ready or not.

        :param plan: The already-validated plan.
        :param item_identifier: The effective identifier (``id`` or ``branch``) of the
            item whose dependencies should be checked.
        :param live_pull_requests: What was read of every repository referenced by the
            plan's items, and by any plan they depend on.
        :param plan_directory: The other plans a ``<plan-id>/<item-id>`` dependency
            resolves against, or ``None`` when only this plan's own items are available.
        :raises UnknownItemError: If ``item_identifier`` isn't in the plan.
        :return: One readiness per entry in the item's ``depends_on``, in that order.
        """
        item = plan.items_by_identifier.get(item_identifier)
        if item is None:
            raise UnknownItemError(
                plan_identifier=plan.id, item_identifier=item_identifier
            )

        resolver = DependencyResolver(plan=plan, plan_directory=plan_directory)
        resolver.classify_live_states(live_pull_requests=live_pull_requests)
        return [
            cls(
                identifier=dependency.reference.text,
                title=dependency.title,
                live_state=dependency.live_state,
                is_ready=dependency.is_ready_to_unblock_dependents(),
            )
            for dependency in resolver.dependencies_of(item=item)
        ]
