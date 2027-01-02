"""Synthetischer Graph: echte Kompilierung, invoke ist nicht nötig."""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class Zustand(TypedDict):
    fertig: bool


def station(state):
    raise AssertionError("Knoten dürfen beim Ziehen nicht laufen")


def route(state):
    return "build_node" if state["fertig"] else "gegencheck_node"


def build_graph(checkpoint_db=None):
    graph = StateGraph(Zustand)
    graph.add_node("plan_node", station)
    graph.add_node("gegencheck_node", station)
    graph.add_node("build_node", station)
    graph.add_edge(START, "plan_node")
    graph.add_conditional_edges("plan_node", route, {"build_node": "build_node", "gegencheck_node": "gegencheck_node"})
    graph.add_edge("gegencheck_node", "build_node")
    graph.add_edge("build_node", END)
    return graph.compile()
