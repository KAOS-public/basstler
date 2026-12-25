import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from payslip import Payroll  # noqa: E402


@pytest.fixture
def pay():
    payroll = Payroll()
    payroll.add_employee("Ana", 2000)
    return payroll
