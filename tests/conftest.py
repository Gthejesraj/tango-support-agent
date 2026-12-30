import pytest

from tango.agents.designed import DesignedAgent
from tango.db import ledger_actions, load_rows, make_engine
from tango.offline import OfflineLLM
from tango.tools import SupportTools
from tango.worlds import WORLDS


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
