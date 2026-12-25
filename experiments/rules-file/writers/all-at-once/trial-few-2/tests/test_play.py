import pytest

from helpers import log, output, reach, refusal

TWO = "players 2"
# A has a tower of height 2 on a1, B a stone on e5; A to move.
TALL = [TWO, "A place a1", "B place e5", "A raise a1", "B pass"]


@pytest.mark.parametrize("line, reason", [
    ("A move a1 a1", "too far"), ("A move a1 b2", "too far"),
    ("A move a1 a4", "too far"), ("A move b1 b2", "not yours"),
    ("A move a1 f1", "off board"), ("A place a1", "occupied"),
    ("A jump a1 a3", "nothing to jump"), ("A jump a1 a2", "too far")])
def test_refusals(line, reason):
    assert refusal(*TALL, line) == reason


def test_move_distance_blocking_and_joining():
    assert "A 2" in output(*TALL, "A move a1 c1")
    near = [*TALL, "A place b1", "B pass"]
    assert refusal(*near, "A move a1 c1") == "blocked"
    assert "tower b1 A 3" in output(*near, "A move a1 b1")
    assert "tower a1 A 2" in output(*near, "A move a1 b1", "undo")
    tallest = [*near, "A raise b1", "B pass"]
    assert refusal(*tallest, "A move a1 b1") == "too high"


def test_raise_limit_and_hands():
    start = ["players 2 stones 3", "A place a1", "B place e5",
             "A raise a1", "B pass", "A raise a1", "B pass"]
    assert "A 3 left 0" in output(*start)
    assert refusal(*start, "A raise a1") == "too high"
    assert refusal(*start, "A place b1") == "no stones"
    assert refusal(*start, "A place a1") == "occupied"


def test_capture_and_points():
    record = [TWO, "A place b2", "B place c2", "A place d2"]
    assert "A 3" in output(*record)
    assert log(*record) == ["line 4: A takes c2 from B height 1"]
    assert log(*record, "undo") == []


def test_stone_put_between_stays():
    assert log(TWO, "A place a1", "B pass", "A place c1", "B place b1") == []


def test_wall_and_edge_do_not_capture():
    record = [TWO, "wall a1", "A place e5", "B place b1", "A place c1"]
    assert log(*record) == []


def test_several_captures_are_ordered():
    record = [TWO, "A place c1", "B place c2", "A place a3", "B place b3",
              "A place e5", "B pass", "A place c3"]
    assert [line.split()[4] for line in log(*record)] == ["c2", "b3"]


FULL = [TWO, "A place a1", "B place b1", "A pass", "B raise b1",
        "A pass", "B raise b1", "A place c2", "B pass"]


def test_full_tower_needs_a_taller_one():
    assert log(*FULL, "A move c2 c1") == []
    taller = [*FULL, "A raise a1", "B pass", "A move c2 c1"]
    assert log(*taller) == ["line 12: A takes b1 from B height 3"]
    assert "A 12" in output(*taller)


def test_jump():
    record = [TWO, "A place a1", "B place b1", "A pass", "B place c2"]
    assert output(*record, "A jump a1 c1 c3")[2] == "..A.."
    assert output(*record, "A jump a1 c1 a1")[0] == "AB..."
    assert refusal(*record, "A place b2", "B pass",
                   "A jump a1 c1 c3 a3") == "nothing to jump"


def test_jump_captures():
    record = [TWO, "A place a1", "B place b1", "A place e1", "B place d1",
              "A jump a1 c1"]
    assert log(*record) == ["line 6: A takes d1 from B height 1"]


def test_passes_end_the_game():
    record = [TWO, "A pass", "B pass"]
    assert output(*record)[-4:] == ["A 0", "B 0", "over", "winner A B"]
    assert refusal(*record, "B place a1") == "game over"
    assert output(*record, "undo")[-1] == "next B"


def test_resign():
    record = ["players 3 stones 5", "gem a1 4", "A place a1", "B pass",
              "C pass", "A resign"]
    assert output(*record)[0] == "*...."
    assert "A out" in output(*record)
    assert output(*record, "B pass")[-1] == "next C"
    assert output(*record, "B pass", "C pass")[-2:] == ["over", "winner B C"]


def test_last_player_wins():
    assert output(TWO, "A resign")[-2:] == ["over", "winner B"]


def test_gem_scores_under_tower():
    record = [TWO, "gem a1 4", "A place a1"]
    assert "A 5" in output(*record)
    assert output(*record, "B pass", "A move a1 b1")[0] == "*A..."


def test_lines_score_nothing():
    assert "A 3" in output(TWO, "A place a1", "B pass", "A place b1",
                           "B pass", "A place c1")


def test_territory():
    record = [TWO, "A place a1", "B pass"]
    assert "A 1" in output(*record)
    assert "A 25" in output(*record, "A pass")


TEAMS = "players 4 teams"


def test_partner_closes_in():
    record = [TEAMS, "A place a1", "B place b1", "C place c1"]
    assert log(*record) == ["line 4: C takes b1 from B height 1"]
    assert output(*record)[5:11] == [
        "A 1", "B 0", "C 2", "D 0", "AC 3", "BD 0"]
    assert refusal(*record, "D raise a1") == "not yours"


def test_team_territory_and_resignation():
    record = [TEAMS, "A place a1", "B pass", "C place e5", "D pass",
              "A pass", "B pass", "C pass"]
    assert output(*record)[5:] == [
        "A 1", "B 0", "C 1", "D 0", "AC 25", "BD 0", "over", "winner AC"]
    gone = output(TEAMS, "A resign", "B pass", "C resign")
    assert gone[-4:] == ["AC out", "BD 0", "over", "winner BD"]


def test_reach():
    record = [TWO, "A place a1", "B place b1", "A raise a1"]
    assert reach("a1", *record) == ["move a2 a3", "jump c1"]
    assert reach("e5", *record, code=1) == ["no tower"]
    assert reach("f1", *record, code=1) == ["bad cell"]
    assert reach("zz", *record, code=1) == ["bad cell"]
    assert reach("a1", "x", code=1) == ["line 1: bad header"]
    assert reach("b1", *record)[0] == "move c1 b2"


def test_full_tower_taken_with_tall_tower_on_the_far_side():
    record = [TWO, "A place c1", "B place b1", "A raise c1", "B raise b1",
              "A pass", "B raise b1", "A place a1"]
    assert log(*record) == ["line 8: A takes b1 from B height 3"]


def test_reach_over_several_hops_and_back():
    record = [TWO, "A place a1", "B place b1", "A pass", "B place c2",
              "A pass", "B place b3", "A pass", "B place a2"]
    assert reach("a1", *record)[1] == "jump c1 a3 c3"


def test_captures_of_a_resigned_player_stay_in_the_log():
    captured = ["players 3", "A place a1", "B place b1", "C pass",
                "A place c1", "B pass", "C pass", "A resign"]
    assert log(*captured) == ["line 5: A takes b1 from B height 1"]
    assert output(*captured)[5:8] == ["A out", "B 0", "C 0"]
