from conftest import rewrite
from ejust_timetable.loader import load_semester
from ejust_timetable.sessions import expand_sessions

GROUPS = ("group_id,year,program,sections,students_per_section,first_section,label\n"
          "G1,1,,2,20,1,\n"
          "Y3-AID-1,3,AID,1,27,1,\n"
          "Y3-CSC,3,CSC,1,27,1,\n")


def by_id(sessions):
    return {s.id: s for s in sessions}


def test_tiny_counts(tiny):
    ss = expand_sessions(tiny)
    kinds = [s.kind for s in ss]
    assert kinds.count("lecture") == 2 and kinds.count("tutorial") == 2 and kinds.count("lab") == 2
    lec = [s for s in ss if s.kind == "lecture" and s.course == "C101"][0]
    assert lec.size == 40 and lec.length == "full" and lec.room_type == "Lecture"
    assert lec.student_units == ("Y1-S1", "Y1-S2")
    assert lec.teacher_options == (("P1",),)
    tut = [s for s in ss if s.kind == "tutorial"][0]
    assert tut.length == "half" and tut.size == 20 and tut.section == "Y1-S1"
    assert tut.teacher_options == (("T1",), ("T2",))
    lab = [s for s in ss if s.kind == "lab"][0]
    assert lab.length == "full" and lab.room_type == "Lab" and lab.pinned_room is None
    assert len({s.id for s in ss}) == len(ss)


def test_joint_row_spans_groups(tiny_copy):
    rewrite(tiny_copy, "groups.csv", GROUPS)
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,labs,lecturers,tas\nY3-AID-1;Y3-CSC,C102,1,1,P1,T1\n")
    ss = expand_sessions(load_semester(tiny_copy))
    lec = [s for s in ss if s.kind == "lecture"]
    assert len(lec) == 1 and lec[0].student_units == ("Y3-AID-S1", "Y3-CSC-S1") and lec[0].size == 54
    labs = [s for s in ss if s.kind == "lab"]
    assert sorted(s.student_units for s in labs) == [("Y3-AID-S1",), ("Y3-CSC-S1",)]


def test_practicals_per_lecture(tiny_copy):
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,labs,practicals_per,students,lecturers,tas,lab_room\n"
            "G1,C102,1,1,lecture,25,P1,T1,L1\n")
    ss = expand_sessions(load_semester(tiny_copy))
    labs = [s for s in ss if s.kind == "lab"]
    assert len(labs) == 1
    assert labs[0].size == 25 and labs[0].section is None and labs[0].student_units == ("Y1-S1", "Y1-S2")
    assert labs[0].pinned_room == "L1"
    assert [s for s in ss if s.kind == "lecture"][0].size == 25


def test_big_elective_lab_splits_into_lab_groups(tiny_copy):
    # 50 students, biggest Lab room holds 30 -> two lab groups of 25
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,labs,practicals_per,students,lecturers,tas\n"
            "G1,C102,1,1,lecture,50,P1,T1\n")
    ss = expand_sessions(load_semester(tiny_copy))
    labs = [s for s in ss if s.kind == "lab"]
    assert [s.size for s in labs] == [25, 25]
    assert len({s.unit for s in labs}) == 2 and len({s.id for s in labs}) == 2


def test_tutorial_and_lab_share_unit(tiny_copy):
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,tutorials,labs,tutorial_length,lecturers,tas\n"
            "G1,C101,1,1,1,full,P1,T1;T2\n")
    ss = expand_sessions(load_semester(tiny_copy))
    s1 = [s for s in ss if s.section == "Y1-S1"]
    assert {s.kind for s in s1} == {"tutorial", "lab"}
    assert len({s.unit for s in s1}) == 1
    assert [s for s in s1 if s.kind == "tutorial"][0].length == "full"


def test_co_taught_lecture(tiny_copy):
    rewrite(tiny_copy, "offerings.csv", "groups,course_id,lectures,lecturers\nG1,C101,1,P1;T1\n")
    (lec,) = expand_sessions(load_semester(tiny_copy))
    assert lec.teacher_options == (("P1", "T1"),)


def test_fallback_to_qualified(tiny_copy):
    rewrite(tiny_copy, "offerings.csv", "groups,course_id,lectures,tutorials\nG1,C102,1,1\n")
    ss = expand_sessions(load_semester(tiny_copy))
    lec = [s for s in ss if s.kind == "lecture"][0]
    assert lec.teacher_options == (("P1",),)          # qualified non-TA
    tut = [s for s in ss if s.kind == "tutorial"][0]
    assert tut.teacher_options == (("T1",),)          # qualified TA (T2 only has C101)


def test_fallback_lectures_of_one_row_share_a_lecturer(tiny_copy):
    rewrite(tiny_copy, "offerings.csv", "groups,course_id,lectures\nG1,C101,2\n")
    lecs = expand_sessions(load_semester(tiny_copy))
    assert len(lecs) == 2 and lecs[0].unit == lecs[1].unit


def test_lab_only_qualification_used_when_no_ta(tiny_copy):
    rewrite(tiny_copy, "instructors.csv",
            "InstructorID,Name,Role,PreferredSlots,QualifiedCourses\n"
            "P1,Dr. Demo One,Doctor,Any,\"C101,C102(lab)\"\n")
    rewrite(tiny_copy, "offerings.csv", "groups,course_id,lectures,labs\nG1,C102,0,1\n")
    ss = expand_sessions(load_semester(tiny_copy))
    assert all(s.teacher_options == (("P1",),) for s in ss)


def test_lecture_only_row(tiny_copy):
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,tutorials,labs,lecturers,tas\nG1,C101,0,1,0,P1,T1\n")
    ss = expand_sessions(load_semester(tiny_copy))
    assert [s.kind for s in ss] == ["tutorial", "tutorial"]


def test_elective_block_numbering(tiny_copy):
    rewrite(tiny_copy, "offerings.csv",
            "groups,course_id,lectures,elective_block,students,lecturers\n"
            "G1,C101,2,E1,20,P1\nG1,C102,2,E1,20,T1\n")
    ss = expand_sessions(load_semester(tiny_copy))
    assert sorted((s.course, s.block_seq) for s in ss) == [("C101", 1), ("C101", 2), ("C102", 1), ("C102", 2)]
    assert all(s.elective_block == "E1" for s in ss)
