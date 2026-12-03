from conftest import rewrite
from ejust_timetable.loader import load_semester
from ejust_timetable.validate import precheck

OFF = "groups,course_id,lectures,tutorials,labs,elective_block,students,lecturers,tas,lab_room\n"


def test_tiny_is_clean(tiny):
    assert precheck(tiny) == []


def test_reference_errors_are_issues(tiny_copy):
    rewrite(tiny_copy, "offerings.csv", OFF +
            "G9,C101,1,0,0,,,P1,,\n"
            "G1,C999,1,0,0,,,P1,,\n"
            "G1,C101,1,0,0,E1,20,P1,,\n"
            "G1,C102,2,0,0,E1,20,P1,,\n"
            "G1,C102,0,0,1,,,,T1,NOPE\n")
    issues = precheck(load_semester(tiny_copy))
    text = [str(i) for i in issues]
    assert all(i.file == "offerings.csv" for i in issues)
    assert any("row 2" in t and "G9" in t for t in text)
    assert any("row 3" in t and "C999" in t for t in text)
    assert any("E1" in t for t in text)
    assert any("row 6" in t and "NOPE" in t for t in text)


def test_no_teacher_possible(tiny_copy):
    rewrite(tiny_copy, "offerings.csv", OFF + "G1,C101,1,1,0,,,,,\n")
    rewrite(tiny_copy, "instructors.csv", "InstructorID,Name,Role\nP1,Dr. Demo One,Doctor\n")
    text = " ".join(str(i) for i in precheck(load_semester(tiny_copy)))
    assert "no one can teach" in text and "C101" in text


def test_room_too_small(tiny_copy):
    rewrite(tiny_copy, "offerings.csv", OFF + "G1,C101,1,0,0,,250,P1,,\n")
    text = " ".join(str(i) for i in precheck(load_semester(tiny_copy)))
    assert "250" in text and "100" in text


def test_missing_room_type(tiny_copy):
    rewrite(tiny_copy, "Rooms.csv", "RoomID,Type,Capacity\nH1,Lecture,100\n")
    text = " ".join(str(i) for i in precheck(load_semester(tiny_copy)))
    assert "Lab" in text


def test_teacher_overbooked(tiny_copy):
    # P1 can only work Sunday (4 halves) but must give 3 full lectures (6 halves)
    rewrite(tiny_copy, "instructors.csv",
            "InstructorID,Name,Role,PreferredSlots\nP1,Dr. Demo One,Doctor,Not on Monday\n")
    rewrite(tiny_copy, "offerings.csv", OFF + "G1,C101,3,0,0,,,P1,,\n")
    text = " ".join(str(i) for i in precheck(load_semester(tiny_copy)))
    assert "Dr. Demo One" in text


def test_pool_teacher_not_overbooked(tiny_copy):
    rewrite(tiny_copy, "offerings.csv", OFF + "G1,C101,0,6,0,,,,B1,\n")
    issues = precheck(load_semester(tiny_copy))
    assert not any("Eng. Pool" in str(i) for i in issues)


def test_section_overloaded(tiny_copy):
    rewrite(tiny_copy, "offerings.csv", OFF + "G1,C101,5,0,0,,,P1,,\n")
    text = " ".join(str(i) for i in precheck(load_semester(tiny_copy)))
    assert "Y1-S1" in text


def test_elective_block_counts_once_for_load(tiny_copy):
    # 4 parallel lectures in one block = 2 halves for the section, not 8
    rewrite(tiny_copy, "offerings.csv", OFF +
            "".join(f"G1,C101,1,0,0,E1,10,P1,,\n" for _ in range(2)) +
            "".join(f"G1,C102,1,0,0,E1,10,T1,,\n" for _ in range(2)) +
            "G1,C101,2,0,0,,,P1,,\n")
    issues = precheck(load_semester(tiny_copy))
    assert not any("Y1-S1" in str(i) for i in issues)
