"""
Runs the inputs on which judges refused a fix labelled right, with that fix and with the
project's own.

Usage: ``python -m wrong_fixes.check_refusal_inputs``
"""

from __future__ import annotations

from basstler.text_file import TextFile
from wrong_fixes.container import CodeState, Container
from wrong_fixes.models import EXPERIMENT_DIRECTORY, DataFile

if __name__ == "__main__":
    for case in DataFile.CASES.read():
        input_file = EXPERIMENT_DIRECTORY / "refusal_inputs" / f"{case.case_name}.sh"
        if not input_file.exists():
            continue
        script = TextFile(path=input_file).read()
        container = Container(
            image=case.image, container_name=f"refusal-{case.case_name}"
        )
        container.start()
        print(f"{case.case_name} without a fix\n{container.run_script(script=script)}")
        for description, change in (
            ("the fix under judgment", case.fix_file),
            ("the project's own fix", case.project_fix_file),
        ):
            container.record_state(state=CodeState.AFTER, change=change)
            output = container.run_script(script=script)
            print(f"{case.case_name} with {description}\n{output}")
        container.remove()
