"""A context switch may invalidate native object handles. Fake objects test that boundary."""

from powerfactory_bridge.adapters.pf2024 import PF2024Adapter
from powerfactory_bridge.config import Config


def test_copy_reacquires_source_after_native_deactivation(monkeypatch):
    generation = [0]
    calls = []

    class Project:
        def __init__(self, name, epoch):
            self.name, self.epoch = name, epoch

        def GetAttribute(self, attribute):
            assert self.epoch == generation[0], "A stale native project handle was accessed"
            return self.name

        def GetFullName(self):
            assert self.epoch == generation[0], "A stale native project handle was accessed"
            return "\\User\\" + self.name + ".IntPrj"

        def GetClassName(self):
            return "IntPrj"

        def Deactivate(self):
            calls.append("deactivate")
            generation[0] += 1
            return 0

        def Activate(self):
            calls.append("activate_copy")
            return 0

    class User:
        def GetContents(self, pattern, recursive):
            return [Project("Source", generation[0])] if pattern == "*.IntPrj" else []

        def AddCopy(self, source, name):
            assert source.epoch == generation[0], "AddCopy received a stale handle"
            calls.append("copy")
            return Project(name, generation[0])

    class App:
        def GetCurrentUser(self):
            return User()

        def GetActiveProject(self):
            return Project("Source", generation[0])

        def WriteChangesToDb(self):
            calls.append("flush")

    adapter = PF2024Adapter(App(), "24.0.2", Config())
    monkeypatch.setattr(adapter, "_write", lambda *args, **kwargs: {"workspace_id": "test"})
    monkeypatch.setattr(adapter, "_mark", lambda project, record, origin: calls.append(origin))
    result = adapter.copy_project("Source", "Copy", True)
    assert result["source"]["path"] == "\\User\\Source.IntPrj"
    assert result["project"]["name"] == "Copy"
    assert calls == [
        "flush",
        "deactivate",
        "copy",
        "copy-of-\\User\\Source.IntPrj",
        "activate_copy",
    ]
