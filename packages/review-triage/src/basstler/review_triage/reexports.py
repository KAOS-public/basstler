"""
Finding the module a re-exported member is defined in, for an import respelled to read
it from there.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from basstler.review_triage.member_resolver import MemberResolver
from basstler.review_triage.python_source import NameBinding, NameBindings
from basstler.review_triage.renames import ModuleMember


@dataclass(frozen=True, kw_only=True)
class ReexportResolution:
    """
    Follows an import to the module defining what it imports, where the base and the
    head commit both show that module and the one imported from bind one object.
    """

    base_commit_resolver: MemberResolver
    """
    What the base commit's names refer to.
    """

    head_commit_resolver: MemberResolver
    """
    What the head commit's names refer to.
    """

    def resolved_bindings(self, *, bindings: NameBindings) -> NameBindings:
        """
        :param bindings: The names a version of a file binds.
        :return: Them with every member imported from the module defining it.
        """
        return replace(
            bindings,
            bindings=tuple(
                self.resolved_binding(binding=binding) for binding in bindings.bindings
            ),
        )

    def resolved_binding(self, *, binding: NameBinding) -> NameBinding:
        """
        :param binding: A name a version of a file binds.
        :return: It imported from the module defining what it is bound to; itself when
            that is not proven or no import binds it.
        """
        if binding.source is None or binding.bound_path != binding.source:
            return binding
        imported = ModuleMember.from_dotted_path(dotted_path=binding.source)
        defined = self.base_commit_resolver.member_referent(
            module=imported.module, member_name=imported.member_name
        )
        if not isinstance(defined, ModuleMember) or defined == imported:
            return binding
        still_defined = self.head_commit_resolver.member_referent(
            module=defined.module, member_name=defined.member_name
        )
        if not isinstance(
            still_defined, ModuleMember
        ) or still_defined != self.head_commit_resolver.member_referent(
            module=imported.module, member_name=imported.member_name
        ):
            return binding
        return replace(
            binding, source=defined.dotted_path, bound_path=defined.dotted_path
        )
