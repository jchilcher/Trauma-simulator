from traumasim.io.validate import validate


def test_validator_basics():
    sch = {"type": "object", "required": ["a"], "properties": {
        "a": {"type": "number", "minimum": 0}, "b": {"enum": ["x", "y"]},
        "c": {"type": "array", "items": {"type": "integer"}}}, "additionalProperties": False}
    assert validate({"a": 1, "b": "x", "c": [1, 2]}, sch) == []
    assert validate({"a": -1}, sch)
    assert validate({"b": "x"}, sch)
    assert validate({"a": 1, "b": "z"}, sch)
    assert validate({"a": 1, "c": [1.5]}, sch)
    assert validate({"a": 1, "q": 1}, sch)
