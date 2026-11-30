"""LangGraph workflow that keeps repository inspection deterministic and reviewable."""
from typing import TypedDict, Any
from langgraph.graph import StateGraph, END

class AnalysisState(TypedDict, total=False):
    root: str
    result: dict[str, Any]

def build_graph(analyzer):
    graph=StateGraph(AnalysisState)
    graph.add_node('inspect_repository',lambda state:{'result':analyzer(state['root'])})
    graph.set_entry_point('inspect_repository')
    graph.add_edge('inspect_repository',END)
    return graph.compile()
