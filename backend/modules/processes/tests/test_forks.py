# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozgałęzienie równoległe: parowanie „Rozdziel” i „Połącz” oraz uwagi grafu."""

from __future__ import annotations

from modules.processes import ProcessSpec, analyze_forks, validate


def _spec(steps: dict[str, str], edges: list[str], error: set[str] | None = None) -> ProcessSpec:
    """``steps``: id → rodzaj, ``edges``: „a>b” (dalej) albo „a!b” (gdy błąd)."""
    error = error or set()
    pools = [{"id": "system", "system": True}]
    if error:
        pools.append({"id": "blad", "agent_id": "a1", "error": True})
    return ProcessSpec.model_validate(
        {
            "name": "Równoległy",
            "start": next(iter(steps)),
            "pools": pools,
            "steps": [
                {
                    "id": k,
                    "pool": "blad" if k in error else "system",
                    "kind": v,
                    "title": k,
                    "instructions": "x",
                    "ack": v == "manual",
                }
                for k, v in steps.items()
            ],
            "edges": [
                {
                    "id": f"e{i}",
                    "source": e.replace("!", ">").split(">")[0],
                    "target": e.replace("!", ">").split(">")[1],
                    "kind": "error" if "!" in e else "next",
                }
                for i, e in enumerate(edges)
            ],
        }
    )


def _codes(spec: ProcessSpec) -> set[str]:
    return {i.code.removeprefix("processes.") for i in validate(spec)}


M, F, J, E = "manual", "fork", "join", "end"


def test_two_branches_are_paired_and_valid() -> None:
    spec = _spec(
        {"f": F, "a": M, "b": M, "b2": M, "j": J, "k": E},
        ["f>a", "f>b", "a>j", "b>b2", "b2>j", "j>k"],
    )
    fork = analyze_forks(spec)["f"]
    assert fork.join == "j"
    assert [sorted(b.steps) for b in fork.branches] == [["a"], ["b", "b2"]]
    assert _codes(spec) == set()


def test_nested_forks_close_like_brackets() -> None:
    spec = _spec(
        {"f": F, "g": F, "a": M, "b": M, "jg": J, "c": M, "jf": J, "k": E},
        ["f>g", "f>c", "g>a", "g>b", "a>jg", "b>jg", "jg>jf", "c>jf", "jf>k"],
    )
    forks = analyze_forks(spec)
    assert forks["g"].join == "jg"
    assert forks["f"].join == "jf"
    assert forks["f"].body == {"g", "a", "b", "jg", "c"}
    assert _codes(spec) == set()


def test_fork_without_join() -> None:
    spec = _spec({"f": F, "a": M, "b": M, "k": E}, ["f>a", "f>b", "a>k", "b>k"])
    assert "join_orphan" in _codes(spec)


def test_join_without_fork() -> None:
    spec = _spec({"a": M, "j": J, "k": E}, ["a>j", "j>k"])
    assert "join_orphan" in _codes(spec)


def test_single_branch() -> None:
    spec = _spec({"f": F, "a": M, "j": J, "k": E}, ["f>a", "a>j", "j>k"])
    assert "fork_branches" in _codes(spec)


def test_branches_to_different_joins() -> None:
    spec = _spec(
        {"f": F, "a": M, "b": M, "j": J, "j2": J, "k": E},
        ["f>a", "f>b", "a>j", "b>j2", "j>k", "j2>k"],
    )
    assert "fork_join" in _codes(spec)


def test_empty_branch() -> None:
    spec = _spec({"f": F, "a": M, "j": J, "k": E}, ["f>a", "f>j", "a>j", "j>k"])
    assert "fork_join" in _codes(spec)


def test_leaving_a_branch() -> None:
    spec = _spec(
        {"s": M, "f": F, "a": M, "b": M, "j": J, "k": E},
        ["s>f", "f>a", "f>b", "a>j", "b>j", "a!s", "j>k"],
    )
    assert "fork_boundary" in _codes(spec)


def test_end_inside_branch() -> None:
    spec = _spec(
        {"f": F, "a": M, "b": M, "k2": E, "j": J, "k": E},
        ["f>a", "f>b", "a>j", "b>j", "b!k2", "j>k"],
    )
    assert "fork_end" in _codes(spec)


def test_entering_a_branch_from_outside() -> None:
    spec = _spec(
        {"s": "gate", "f": F, "a": M, "b": M, "j": J, "k": E},
        ["s>f", "s>a", "f>a", "f>b", "a>j", "b>j", "j>k"],
    )
    assert "fork_boundary" in _codes(spec)
