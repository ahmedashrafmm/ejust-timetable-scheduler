import pytest


@pytest.mark.solver
def test_import():
    import ejust_timetable  # noqa: F401
    from ortools.sat.python import cp_model  # noqa: F401
