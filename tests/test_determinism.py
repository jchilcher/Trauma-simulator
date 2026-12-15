from traumasim.api import new_world, cmd, restore_world


def _script(w):
    w.submit(cmd("spawn", params={"n": 3, "template": "adult"}))
    w.submit(cmd("set_env", t=30.0, params={"ambient_c": 5.0, "wind_mps": 4.0}))


def test_same_seed_same_hash(data):
    a = new_world(11, data=data)
    b = new_world(11, data=data)
    _script(a)
    _script(b)
    a.advance(120.0)
    b.advance(120.0)
    assert a.state_hash() == b.state_hash()
    c = new_world(12, data=data)
    _script(c)
    c.advance(120.0)
    assert c.state_hash() != a.state_hash()


def test_snapshot_restore_continue(data):
    a = new_world(5, data=data)
    _script(a)
    a.advance(40.0)
    blob = a.snapshot()
    b = restore_world(blob, data)
    assert b.state_hash() == a.state_hash()
    a.advance(50.0)
    b.advance(50.0)
    assert a.state_hash() == b.state_hash()


def test_replay_from_command_log(data):
    a = new_world(9, data=data)
    _script(a)
    a.advance(90.0)
    log = a.replay_log()
    b = new_world(9, data=data)
    from traumasim.core.commands import command_from_dict
    for c in log:
        b.submit(command_from_dict(c))
    b.advance(90.0)
    assert a.state_hash() == b.state_hash()


def _trauma_script(w):
    w.submit(cmd("spawn", params={"template": "reference_male", "id": 1}))
    w.submit(cmd("spawn", params={"template": "adult", "id": 2}))
    w.submit(cmd("treat", 1, params={"action": "iv_access", "target": "arm_R"}))
    w.submit(cmd("injure", 1, t=10.0, params={"mechanism": "gsw", "projectile": "556",
                                              "at": "thigh_medial_L", "range_m": 20}))
    w.submit(cmd("injure", 2, t=15.0, params={"mechanism": "gsw", "projectile": "9mm", "at": "abdomen",
                                              "range_m": 5}))
    w.submit(cmd("treat", 1, t=70.0, params={"action": "tourniquet", "target": "leg_L"}))
    w.submit(cmd("treat", 1, t=200.0, params={"action": "infuse", "fluid": "prbc", "mode": "pressure"}))
    w.submit(cmd("give_drug", 1, t=400.0, params={"drug": "txa"}))


def test_trauma_determinism_and_restore(data):
    a = new_world(31, data=data, t0_enabled=False)
    b = new_world(31, data=data, t0_enabled=False)
    _trauma_script(a)
    _trauma_script(b)
    a.advance(150.0)
    b.advance(150.0)
    assert a.state_hash() == b.state_hash()
    c = restore_world(a.snapshot(), data)
    assert c.state_hash() == a.state_hash()
    a.advance(600.0)
    c.advance(600.0)
    assert a.state_hash() == c.state_hash()
    b.advance(600.0)
    assert a.state_hash() == b.state_hash()
