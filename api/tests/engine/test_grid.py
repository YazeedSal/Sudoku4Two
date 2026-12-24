from engine.grid import BOXES, PEERS, SIZE, UNITS


def test_units_cover_every_cell_three_times():
    assert len(UNITS) == 27
    assert all(len(set(unit)) == 9 for unit in UNITS)
    assert sorted(cell for unit in UNITS for cell in unit) == sorted(list(range(SIZE)) * 3)


def test_first_box():
    assert BOXES[0] == (0, 1, 2, 9, 10, 11, 18, 19, 20)


def test_peers():
    assert len(PEERS) == SIZE
    for cell, peers in enumerate(PEERS):
        assert len(set(peers)) == 20
        assert cell not in peers
        assert all(cell in PEERS[other] for other in peers)
