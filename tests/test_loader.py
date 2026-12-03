from datetime import time

import pytest

from conftest import excelify, rewrite
from ejust_timetable.loader import DataError, load_semester


def test_loads_tiny(tiny):
    assert len(tiny.blocks) == 4
    assert len(tiny.halves) == 8
    assert tiny.days == ["Sunday", "Monday"]
    assert tiny.half("Sun-1a").end == time(9, 50)
    assert tiny.half("Sun-1b").start == time(9, 50)
    assert tiny.group("G1").section_keys == ("Y1-S1", "Y1-S2")
    assert tiny.group("G1").size == 40
    assert tiny.teachers["T2"].unavailable_days == frozenset({"Monday"})
    assert tiny.teachers["B1"].is_pool
    assert tiny.teachers["T1"].is_ta
    c102 = [o for o in tiny.offerings if o.course_id == "C102"][0]
    assert c102.lecturers == ("P1",)
    assert c102.tutorial_length == "half" and c102.practicals_per == "section"
    assert c102.students is None
    assert tiny.config.id == "tiny" and tiny.config.name == "Tiny Demo"
    assert tiny.config.weights["gaps"] == 3


def test_excel_style_csv_loads(tiny_copy, tiny):
    excelify(tiny_copy)
    assert load_semester(tiny_copy) == tiny


def test_teacher_name_matching(tiny_copy):
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,tutorials,labs,lecturers,tas\n"
            "G1,C101,1,1,0,P1,eng.  demo two\n"
            "G1,C102,1,0,1,Dr. Nobody,T1\n")
    with pytest.raises(DataError) as e:
        load_semester(tiny_copy)
    msgs = [str(i) for i in e.value.issues]
    assert len(msgs) == 1
    assert "offerings.csv row 3" in msgs[0] and "Dr. Nobody" in msgs[0]

    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,tutorials,labs,lecturers,tas\n"
            "G1,C101,1,1,0,P1,eng.  demo two\n")
    sem = load_semester(tiny_copy)
    assert sem.offerings[0].tas == ("T1",)


def test_qualifications_parse(tiny_copy):
    rewrite(tiny_copy, "instructors.csv",
            "InstructorID,Name,Role,PreferredSlots,QualifiedCourses\n"
            'P1,Dr. Demo One,Doctor,"Not on Sunday, Not on Monday","C101,C102(lab)"\n'
            "T1,Eng. Demo Two,Teaching Assistant,Any,\n")
    rewrite(tiny_copy, "offerings.csv", "groups,course_id,lectures\nG1,C101,1\n")
    sem = load_semester(tiny_copy)
    p1 = sem.teachers["P1"]
    assert p1.qualified == frozenset({"C101"})
    assert p1.lab_only == frozenset({"C102"})
    assert p1.unavailable_days == frozenset({"Sunday", "Monday"})
    assert sem.teachers["T1"].qualified == frozenset()


def test_missing_column_and_bad_int_collect_all_issues(tiny_copy):
    rewrite(tiny_copy, "Rooms.csv", "RoomID,Type\nH1,Lecture\n")
    rewrite(tiny_copy, "groups.csv",
            "group_id,year,program,sections,students_per_section,first_section,label\n"
            "G1,1,,two,20,1,Group 1\n")
    with pytest.raises(DataError) as e:
        load_semester(tiny_copy)
    files = {i.file for i in e.value.issues}
    assert {"Rooms.csv", "groups.csv"} <= files


def test_overlapping_or_duplicate_blocks_are_issues(tiny_copy):
    rewrite(tiny_copy, "TimeSlots.csv",
            "Day,StartTime,EndTime\n"
            "Sunday,9:00 AM,10:40 AM\nSunday,9:00 AM,10:40 AM\n"
            "Monday,9:00 AM,10:40 AM\nMonday,10:00 AM,11:40 AM\n")
    with pytest.raises(DataError) as e:
        load_semester(tiny_copy)
    text = " ".join(str(i) for i in e.value.issues)
    assert "Sunday" in text and "Monday" in text and "overlap" in text


@pytest.mark.parametrize("yaml_text", ["name: X\ntime_limit_s: 5m\n", "name: X\navoid_blocks: 4\n",
                                       "name: [unclosed\n", "name: X\nweights: 3\n"])
def test_bad_semester_yaml_is_an_issue(tiny_copy, yaml_text):
    rewrite(tiny_copy, "semester.yaml", yaml_text)
    with pytest.raises(DataError) as e:
        load_semester(tiny_copy)
    assert any(i.file == "semester.yaml" for i in e.value.issues)


def test_excel_cp1252_csv_loads(tiny_copy):
    p = tiny_copy / "Courses.csv"
    p.write_bytes("CourseID,CourseName,Credits,Type\r\nC101,Calcul\xe9 1,3,L\r\nC102,Demo,3,L\r\n"
                  .encode("cp1252"))
    sem = load_semester(tiny_copy)
    assert sem.courses["C101"].name == "Calculé 1"


def test_ampm_and_24h_times(tiny_copy):
    rewrite(tiny_copy, "TimeSlots.csv",
            "Day,StartTime,EndTime\n"
            "Sunday,2:15 PM,3:55 PM\n"
            "Sunday,09:00,10:40\n")
    sem = load_semester(tiny_copy)
    b1, b2 = sem.blocks
    assert (b1.id, b1.start) == ("Sun-1", time(9, 0))
    assert (b2.id, b2.start, b2.end) == ("Sun-2", time(14, 15), time(15, 55))
    assert [h.id for h in sem.halves] == ["Sun-1a", "Sun-1b", "Sun-2a", "Sun-2b"]
