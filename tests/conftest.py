import pytest

from streamco.agents.designed import DesignedAgent
from streamco.db import ledger_actions, load_rows, make_engine
from streamco.offline import OfflineLLM
from streamco.tools import SupportTools
from streamco.worlds import WORLDS


@pytest.fixture
def world():
    def make(key, faults=()):
        engine = make_engine()
        load_rows(engine, WORLDS[key].rows)
        return SupportTools(engine, "acc_1", list(faults))
    return make


@pytest.fixture
def chat(world):
    """Play messages through the designed agent. Returns (turns, ledger)."""
    def play(key, messages, faults=(), llm=None):
        tools = world(key, faults)
        agent = DesignedAgent(llm or OfflineLLM(), tools)
        return [agent.reply(m) for m in messages], ledger_actions(tools.engine, "acc_1")
    return play
