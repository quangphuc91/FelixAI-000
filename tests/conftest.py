"""Shared pytest fixtures and lightweight fake COM objects for offline unit tests.

Every test runs completely offline without touching SOLIDWORKS, %APPDATA%\\solidworks-mcp,
or ~/FullyDefined backups/.
"""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest


def _ensure_home(tmp_path: Path) -> Path:
    home = tmp_path / "swmcp_home"
    home.mkdir(parents=True, exist_ok=True)
    return home


@pytest.fixture(autouse=True)
def isolated_server_state(tmp_path, monkeypatch):
    """Isolate settings home, backup folder, and all module-level caches per test."""
    from solidworks_mcp.core import autosave, backup, com, planes, selecting, settings, sketch, units

    home = _ensure_home(tmp_path)
    backups = tmp_path / "backups"

    monkeypatch.setenv("SWMCP_HOME", str(home))
    monkeypatch.setattr(settings, "_home", home)
    settings.set_override()
    monkeypatch.setattr(backup, "folder", lambda: backups)

    backup.forget()
    autosave.forget()
    planes._forget()
    selecting._listed.clear()
    sketch._order = {"key": None, "order": []}
    sketch._pending_sizes.clear()
    sketch._last_define.clear()
    com.end_call()
    units.set_default("mm")

    yield SimpleNamespace(home=home, backups=backups, tmp_path=tmp_path)

    settings.set_override()
    backup.forget()
    autosave.forget()
    planes._forget()
    selecting._listed.clear()
    sketch._order = {"key": None, "order": []}
    sketch._pending_sizes.clear()
    sketch._last_define.clear()
    com.end_call()
    units.set_default("mm")


class CallableCOMObject:
    """Mimics a pywin32 COM dispatch object where callable(obj) is always True."""

    def __init__(self, **attrs):
        for k, v in attrs.items():
            setattr(self, k, v)

    def __call__(self, *args, **kwargs):
        raise TypeError("COM object is not directly callable as a zero-arg getter")


class FakeFeature:
    """Minimal IFeature stand-in supporting tree walking, subfeatures, and error codes."""

    def __init__(
        self,
        name: str,
        type_name: str,
        *,
        specific=None,
        next_feature=None,
        subfeatures=None,
        error_code: int = 0,
        suppressed: bool = False,
    ):
        self.Name = name
        self._type_name = type_name
        self._specific = specific
        self._next = next_feature
        self._subs = list(subfeatures or [])
        for i in range(len(self._subs) - 1):
            self._subs[i]._next_sub = self._subs[i + 1]
        if self._subs:
            self._subs[-1]._next_sub = None
        self._next_sub = None
        self._error_code = error_code
        self._suppressed = suppressed

    def GetTypeName2(self):
        return self._type_name

    def GetSpecificFeature2(self):
        return self._specific

    def GetNextFeature(self):
        return self._next

    def GetFirstSubFeature(self):
        return self._subs[0] if self._subs else None

    def GetNextSubFeature(self):
        return self._next_sub

    def GetErrorCode(self):
        return self._error_code

    def GetErrorCode2(self, is_warning_ref):
        return self._error_code

    def IsSuppressed(self):
        return self._suppressed


def link_features(features):
    """Link a list of FakeFeature nodes via GetNextFeature and return the head."""
    for i in range(len(features) - 1):
        features[i]._next = features[i + 1]
    if features:
        features[-1]._next = None
    return features[0] if features else None


class FakeDoc:
    """Minimal IModelDoc2 stand-in for offline tests of runner, backup, autosave, planes, etc."""

    def __init__(
        self,
        title: str = "Part1",
        path: str = "",
        doc_type: int = 1,
        dirty: bool = False,
        active_sketch=None,
        features=None,
        configs=None,
        is_weldment: bool = False,
        save_result=(True, 0, 0),
    ):
        self._title = title
        self._path = path
        self._type = doc_type
        self._dirty = dirty
        self.SketchManager = SimpleNamespace(ActiveSketch=active_sketch, AddToDB=False)
        self._features = list(features or [])
        self._head = link_features(self._features)
        self._by_name = {f.Name: f for f in self._features}
        self._configs = list(configs or ["Default"])
        self._is_weldment = is_weldment
        self._save_result = save_result
        self.cleared_selection = 0
        self.saved_count = 0
        self.GetNext = None

    def GetTitle(self):
        return self._title

    def GetPathName(self):
        return self._path

    def GetType(self):
        return self._type

    def GetSaveFlag(self):
        return self._dirty

    def FirstFeature(self):
        return self._head

    def FeatureByName(self, name):
        return self._by_name.get(name)

    def ClearSelection2(self, all_flag=True):
        self.cleared_selection += 1

    def GetConfigurationNames(self):
        return list(self._configs)

    def GetConfigurationCount(self):
        return len(self._configs)

    def GetActiveConfiguration(self):
        return SimpleNamespace(Name=self._configs[0])

    def IsWeldment(self):
        return self._is_weldment

    def Save3(self, options, errors, warnings):
        self.saved_count += 1
        ok_flag, err_code, warn_code = self._save_result
        errors.value = err_code
        warnings.value = warn_code
        if ok_flag and err_code == 0 and self._path:
            Path(self._path).touch()
            self._dirty = False
        return ok_flag


class FakeApp:
    """Minimal ISldWorks stand-in."""

    def __init__(self, active_doc=None, docs=None, revision: str = "34.1.0", pid: int = 4242):
        self.ActiveDoc = active_doc
        self._docs = list(docs or ([active_doc] if active_doc is not None else []))
        for i in range(len(self._docs) - 1):
            self._docs[i].GetNext = self._docs[i + 1]
        if self._docs:
            self._docs[-1].GetNext = None
        self._revision = revision
        self._pid = pid
        self.CommandInProgress = False
        self.Visible = True

    @property
    def GetFirstDocument(self):
        return self._docs[0] if self._docs else None

    def RevisionNumber(self):
        return self._revision

    def GetProcessID(self):
        return self._pid
