"""PowerFactory 2024 adapter using documented Application and DataObject methods."""

import hashlib
import json
import math
import shutil
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from ..config import Config
from ..errors import BridgeError
from ..workspace import validate

MODEL_CLASSES = {
    "ElmNet",
    "ElmTerm",
    "StaCubic",
    "ElmXnet",
    "ElmLod",
    "TypLod",
    "ElmLne",
    "TypLne",
    "ElmTr2",
    "TypTr2",
    "ElmTr3",
    "TypTr3",
    "ElmSym",
    "TypSym",
    "ElmGenstat",
    "ElmPvsys",
    "IntGrfnet",
    "IntGrf",
    "TypPvpanel",
}
QUERY_CLASSES = MODEL_CLASSES | {"IntCase", "IntPrjfolder", "ComLdf", "ElmRes", "ComRes"}
RESULT_FIELDS = {
    "ElmTerm": ["m:u", "m:phiu"],
    "ElmLne": ["m:P:bus1", "m:Q:bus1", "m:P:bus2", "m:Q:bus2", "c:loading"],
}


def summary(obj):
    if obj is None:
        return None
    return {
        "name": obj.GetAttribute("loc_name"),
        "class_name": obj.GetClassName(),
        "path": obj.GetFullName(),
    }


def native_value(value, depth=0):
    if depth > 8:
        raise BridgeError("SERIALIZATION_LIMIT", "Native attribute nesting exceeds eight levels")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise BridgeError("INVALID_NATIVE_VALUE", "Native API returned a non-finite value")
        return value
    if hasattr(value, "GetClassName"):
        return {"ref": summary(value)}
    if isinstance(value, (list, tuple)):
        if len(value) > 10000:
            raise BridgeError("SERIALIZATION_LIMIT", "Native array exceeds 10000 entries")
        return [native_value(item, depth + 1) for item in value]
    raise BridgeError(
        "UNSUPPORTED_NATIVE_VALUE", f"Unsupported native value type {type(value).__name__}"
    )


class PF2024Adapter:
    def __init__(self, app, version: str, config: Config, *, embedded=False):
        self.app = app
        self.version = version
        self.config = config
        self.session_id = uuid.uuid4().hex
        self.last_run = None
        self.references = {}
        self.embedded = embedded

    def dispatch(self, name, arguments):
        handlers = {
            "pf_export_diagram": self.export_diagram,
            "pf_prepare_load_flow": self.prepare_load_flow,
            "pf_import_project": self.import_project,
            "pf_context": self.context,
            "pf_list_projects": self.list_projects,
            "pf_activate_project": self.activate_project,
            "pf_list_study_cases": self.list_study_cases,
            "pf_activate_study_case": self.activate_study_case,
            "pf_list_objects": self.list_objects,
            "pf_list_types": self.list_types,
            "pf_get_attributes": self.get_attributes,
            "pf_topology": self.topology,
            "pf_list_diagrams": self.list_diagrams,
            "pf_create_diagram": self.create_diagram,
            "pf_run_load_flow": self.run_load_flow,
            "pf_read_results": self.read_results,
            "pf_export_results": self.export_results,
            "pf_create_demo": self.create_demo,
            "pf_copy_project": self.copy_project,
            "pf_project_folders": self.project_folders,
            "pf_create_object": self.create_object,
            "pf_set_attributes": self.set_attributes,
            "pf_save_project": self.save_project,
            "pf_native_report": self.native_report,
            "pf_bess_case": self.bess_case,
        }
        if name not in handlers:
            raise BridgeError("UNKNOWN_TOOL", name)
        return handlers[name](**arguments)

    def context(self):
        return {
            "connected": True,
            "session_id": self.session_id,
            "native_version": self.version,
            "interface_version": self.app.GetInterfaceVersion(),
            "runtime_info": getattr(self, "runtime_info", None),
            "installation": self.app.GetInstallationDirectory(),
            "workspace": self.app.GetWorkspaceDirectory(),
            "database_driver": "not-verified" if self.embedded else "sqlite",
            "mode": "embedded-read-tools"
            if self.embedded
            else "sandbox-write"
            if self.config.allow_write
            else "read-only",
            "native_database_read_only": None if self.embedded else not self.config.allow_write,
            "user": summary(self.app.GetCurrentUser()),
            "project": summary(self.app.GetActiveProject()),
            "study_case": summary(self.app.GetActiveStudyCase()),
            "license_modules": {
                m: bool(self.app.LicenceHasModule(m))
                for m in ["script", "stab", "stabemt", "qdynsim"]
            },
            "license_scope": "Native module availability only. Entitlement terms and unexecuted calculations are not certified.",
            "last_run": self.last_run,
        }

    def _project(self):
        project = self.app.GetActiveProject()
        if project is None:
            raise BridgeError("NO_ACTIVE_PROJECT", "Select a project first")
        return project

    def _study(self):
        self._project()
        case = self.app.GetActiveStudyCase()
        if case is None:
            raise BridgeError("NO_ACTIVE_STUDY_CASE", "Select a study case first")
        return case

    def _invalidate(self):
        self.last_run = None
        self.references.clear()

    def _select(self, objects, name):
        matches = [
            o for o in objects if o.GetFullName() == name or o.GetAttribute("loc_name") == name
        ]
        if not matches:
            raise BridgeError(
                "OBJECT_NOT_FOUND", "No exact object matched the supplied name or path"
            )
        if len(matches) != 1:
            raise BridgeError(
                "OBJECT_AMBIGUOUS",
                "Use the full object path",
                details={"matches": [summary(o) for o in matches[:20]]},
            )
        return matches[0]

    def _resolve(self, path):
        project = self._project()
        if path == project.GetFullName():
            return project
        root = project.GetFullName() + "\\"
        if not path.startswith(root):
            if path in self.references:
                return self.references[path]
            raise BridgeError(
                "OBJECT_SCOPE_DENIED",
                "Object is outside the active project and observed references",
            )
        return self._select(project.GetContents("*", 1), path)

    def _own_project(self, confirm):
        if confirm is not True or not self.config.allow_write or not self.config.workspace:
            raise BridgeError(
                "WRITE_DENIED",
                "Writes require allow_write, an isolated workspace, and confirm=true",
            )
        path, record = validate(self.config.workspace)
        if Path(self.app.GetWorkspaceDirectory()).resolve() != path:
            raise BridgeError(
                "WORKSPACE_MISMATCH", "The active native workspace is outside the authorization"
            )
        return record

    def _write(self, confirm, project_required=True):
        record = self._own_project(confirm)
        if project_required:
            project = self._project()
            marker = f"PFBRIDGE:{record['workspace_id']}"
            if marker not in project.GetAttribute("desc"):
                raise BridgeError(
                    "PROJECT_SCOPE_DENIED",
                    "Only a connector-created or copied project can be edited",
                )
        self._invalidate()
        return record

    def _page(self, objects, limit):
        objects = sorted(objects, key=lambda o: o.GetFullName())
        return {
            "items": [summary(o) for o in objects[:limit]],
            "total": len(objects),
            "truncated": len(objects) > limit,
        }

    def list_projects(self, limit=100):
        return self._page(self.app.GetCurrentUser().GetContents("*.IntPrj", 1), limit)

    def activate_project(self, project):
        target = self._select(self.app.GetCurrentUser().GetContents("*.IntPrj", 1), project)
        active = self.app.GetActiveProject()
        self._invalidate()
        if active is None or active.GetFullName() != target.GetFullName():
            code = target.Activate()
            if code != 0:
                raise BridgeError(
                    "ACTIVATION_FAILED", "Project activation failed", details={"native_code": code}
                )
        if self.app.GetActiveProject().GetFullName() != target.GetFullName():
            raise BridgeError(
                "ACTIVATION_MISMATCH", "Native active project differs from the requested project"
            )
        return {"project": summary(target)}

    def list_study_cases(self, limit=100):
        return self._page(self._project().GetContents("*.IntCase", 1), limit)

    def activate_study_case(self, study_case):
        target = self._select(self._project().GetContents("*.IntCase", 1), study_case)
        active = self.app.GetActiveStudyCase()
        self._invalidate()
        if active is None or active.GetFullName() != target.GetFullName():
            code = target.Activate()
            if code != 0:
                raise BridgeError(
                    "ACTIVATION_FAILED",
                    "Study case activation failed",
                    details={"native_code": code},
                )
        if self.app.GetActiveStudyCase().GetFullName() != target.GetFullName():
            raise BridgeError(
                "ACTIVATION_MISMATCH", "Native active study case differs from the request"
            )
        return {"study_case": summary(target)}

    def list_objects(self, class_name, limit=100, calculation_relevant=False):
        if class_name not in QUERY_CLASSES:
            raise BridgeError(
                "CLASS_NOT_SUPPORTED",
                "This class has not been exposed",
                details={"classes": sorted(QUERY_CLASSES)},
            )
        project = self._project()
        if calculation_relevant:
            self._study()
            objects = self.app.GetCalcRelevantObjects("*." + class_name)
        else:
            objects = project.GetContents("*." + class_name, 1)
        return self._page(objects, limit)

    def _attribute(self, obj, attribute):
        if not obj.HasAttribute(attribute):
            raise BridgeError(
                "ATTRIBUTE_NOT_FOUND",
                f"Attribute {attribute} does not exist on {obj.GetClassName()}",
            )
        value = obj.GetAttribute(attribute)
        self._remember_references(value)
        return {
            "value": native_value(value),
            "unit": obj.GetAttributeUnit(attribute),
            "description": obj.GetAttributeDescription(attribute),
            "type": str(obj.GetAttributeType(attribute)),
        }

    def list_types(self, class_name, scope="project", limit=100):
        self._project()
        parent = self._project() if scope == "project" else self.app.GetGlobalLibrary(class_name)
        objects = (
            sorted(parent.GetContents("*." + class_name, 1), key=lambda o: o.GetFullName())
            if parent
            else []
        )
        for value in objects[:limit]:
            self._remember_references(value)
        return {**self._page(objects, limit), "scope": scope}

    def _remember_references(self, value):
        if hasattr(value, "GetFullName"):
            self.references[value.GetFullName()] = value
        elif isinstance(value, (list, tuple)):
            for entry in value[:10000]:
                self._remember_references(entry)

    def get_attributes(self, object_path, attributes):
        if any(a.startswith(("m:", "c:")) for a in attributes):
            if self.last_run is None:
                raise BridgeError(
                    "STALE_RESULTS", "Run a successful load flow through this bridge first"
                )
            self._require_run(self.last_run["run_id"])
        obj = self._resolve(object_path)
        return {
            "object": summary(obj),
            "attributes": {a: self._attribute(obj, a) for a in attributes},
        }

    def project_folders(self):
        self._project()
        return {
            name: summary(self.app.GetProjectFolder(name, 0))
            for name in ["netdat", "study", "equip", "dia"]
        }

    def topology(self, limit=100):
        project = self._project()
        devices = []
        for cls, ports in {
            "ElmLne": ["bus1", "bus2"],
            "ElmTr2": ["bushv", "buslv"],
            "ElmTr3": ["bushv", "busmv", "buslv"],
            "ElmLod": ["bus1"],
            "ElmXnet": ["bus1"],
            "ElmSym": ["bus1"],
            "ElmGenstat": ["bus1"],
            "ElmPvsys": ["bus1"],
        }.items():
            for elm in project.GetContents("*." + cls, 1):
                connections = {}
                for port in ports:
                    if elm.HasAttribute(port):
                        cubic = elm.GetAttribute(port)
                        connections[port] = {
                            "cubicle": summary(cubic),
                            "terminal": summary(cubic.GetParent()) if cubic else None,
                        }
                devices.append({"object": summary(elm), "connections": connections})
        return {
            "terminals": self._page(project.GetContents("*.ElmTerm", 1), limit),
            "devices": devices[:limit],
            "total_devices": len(devices),
            "truncated": len(devices) > limit,
        }

    def list_diagrams(self, limit=100):
        diagrams = self._project().GetContents("*.IntGrfnet", 1)
        return {
            "items": [
                {"diagram": summary(o), "graphics": self._page(o.GetContents("*.IntGrf", 1), limit)}
                for o in diagrams[:limit]
            ],
            "total": len(diagrams),
            "truncated": len(diagrams) > limit,
        }

    def run_load_flow(self):
        case = self._study()
        self._invalidate()
        commands = case.GetContents("*.ComLdf", 1)
        if not commands:
            raise BridgeError(
                "COMMAND_NOT_FOUND",
                "No ComLdf exists in this study case. Creating it requires an authorized offline model workflow.",
            )
        if len(commands) != 1:
            raise BridgeError(
                "COMMAND_AMBIGUOUS", "This adapter requires one ComLdf in the active study case"
            )
        command = commands[0]
        code = command.Execute()
        valid = bool(self.app.IsLdfValid())
        if code != 0 or not valid:
            raise BridgeError(
                "LOAD_FLOW_FAILED",
                "Native load flow did not produce a valid solution",
                details={
                    "native_code": code,
                    "native_valid": valid,
                    "output_tail": self.app.GetOutputWindow().GetContent()[-30:],
                },
            )
        self.last_run = {
            "run_id": uuid.uuid4().hex,
            "session_id": self.session_id,
            "project": self._project().GetFullName(),
            "study_case": case.GetFullName(),
            "native_version": self.version,
            "return_code": code,
            "native_valid": valid,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "method": {
                a: command.GetAttribute(a)
                for a in ["iopt_net", "iopt_lim", "iopt_at"]
                if command.HasAttribute(a)
            },
        }
        return {**self.last_run, "output_tail": self.app.GetOutputWindow().GetContent()[-30:]}

    def prepare_load_flow(self, confirm):
        self._write(confirm)
        case = self._study()
        commands = case.GetContents("*.ComLdf", 1)
        if len(commands) > 1:
            raise BridgeError(
                "COMMAND_AMBIGUOUS", "Select a study case containing at most one ComLdf"
            )
        command = commands[0] if commands else self.app.GetFromStudyCase("ComLdf")
        if command is None:
            raise BridgeError("COMMAND_CREATE_FAILED", "Native ComLdf creation failed")
        command.SetAttribute("iopt_net", 0)
        return {
            "command": summary(command),
            "created": not bool(commands),
            "mode": "balanced-ac",
            "iopt_net": command.GetAttribute("iopt_net"),
        }

    def create_diagram(self, name, confirm):
        self._write(confirm)
        folder = self.app.GetProjectFolder("dia", 1)
        if folder is None:
            raise BridgeError("FOLDER_NOT_FOUND", "Native diagram folder is unavailable")
        diagram = self._create(folder, "IntGrfnet", name)
        return {"object": summary(diagram), "automatic_layout": False}

    def export_diagram(self, diagram_path, confirm, run_id=None):
        record = self._own_project(confirm)
        if f"PFBRIDGE:{record['workspace_id']}" not in self._project().GetAttribute("desc"):
            raise BridgeError("PROJECT_SCOPE_DENIED", "Export requires a marked offline project")
        if run_id is not None:
            self._require_run(run_id)
        diagram = self._resolve(diagram_path)
        if diagram.GetClassName() != "IntGrfnet":
            raise BridgeError(
                "DIAGRAM_CLASS_INVALID", "Select an IntGrfnet returned by pf_list_diagrams"
            )
        directory = (
            Path(self.config.artifact_root).expanduser().resolve() / "diagrams" / uuid.uuid4().hex
        )
        directory.mkdir(parents=True)
        destination = directory / "native-single-line.svg"
        command = self.app.GetFromStudyCase("ComWr")
        show_code = diagram.Show()
        code = command.ExportGraphicTab(diagram, str(destination)) if show_code == 0 else None
        if show_code != 0 or code != 0 or not destination.is_file():
            raise BridgeError(
                "DIAGRAM_EXPORT_BLOCKED",
                "The original renderer did not export this diagram",
                details={
                    "native_show_code": show_code,
                    "native_export_code": code,
                    "output_tail": self.app.GetOutputWindow().GetContent()[-15:],
                },
            )
        try:
            svg = ET.parse(destination).getroot()
        except (OSError, ET.ParseError) as exc:
            raise BridgeError("DIAGRAM_EXPORT_INVALID", "Native output is not valid SVG") from exc
        if svg.tag.rsplit("}", 1)[-1] != "svg":
            raise BridgeError("DIAGRAM_EXPORT_INVALID", "Native output has no SVG root")
        graphical = sum(
            element.tag.rsplit("}", 1)[-1]
            in {
                "path",
                "line",
                "polyline",
                "polygon",
                "rect",
                "circle",
                "ellipse",
                "text",
                "use",
                "image",
            }
            for element in svg.iter()
        )
        if not graphical:
            raise BridgeError(
                "DIAGRAM_EXPORT_EMPTY", "The original SVG contains no graphic elements"
            )
        result = {
            "diagram": summary(diagram),
            "file": str(destination),
            "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
            "bytes": destination.stat().st_size,
            "native_command": "ComWr.ExportGraphicTab",
            "native_show_code": show_code,
            "native_export_code": code,
            "graphical_elements": graphical,
            "model_graphic_references": len(diagram.GetContents("*.IntGrf", 1)),
            "run_id": run_id,
            "provenance": "original-powerfactory-renderer",
            "scope": "Activates the diagram inside this owned native session. No Application.Show, Computer Use, or screen capture is called.",
        }
        (directory / "export.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return result

    def _require_run(self, run_id):
        run = self.last_run
        if (
            run is None
            or run["run_id"] != run_id
            or not self.app.IsLdfValid()
            or run["project"] != self._project().GetFullName()
            or run["study_case"] != self._study().GetFullName()
        ):
            raise BridgeError(
                "STALE_RESULTS", "Results are unavailable, invalidated, or belong to another run"
            )
        return run

    def read_results(self, run_id, limit=1000):
        run = self._require_run(run_id)
        groups = {}
        counts = {}
        for cls, fields in RESULT_FIELDS.items():
            objects = sorted(
                self.app.GetCalcRelevantObjects("*." + cls, 0), key=lambda o: o.GetFullName()
            )
            counts[cls] = len(objects)
            groups[cls] = [
                {"object": summary(o), "attributes": {a: self._attribute(o, a) for a in fields}}
                for o in objects[:limit]
            ]
        return {
            "run": run,
            "groups": groups,
            "counts": counts,
            "truncated": any(n > limit for n in counts.values()),
            "sign_convention": "Native PowerFactory port-oriented values. Read port and unit for each measurement.",
        }

    def export_results(self, run_id):
        from ..reports import export_results

        return export_results(self.read_results(run_id), Path(self.config.artifact_root))

    def _mark(self, project, record, origin):
        previous = project.GetAttribute("desc") or []
        if isinstance(previous, str):
            previous = previous.splitlines()
        project.SetAttribute(
            "desc",
            list(previous)
            + [
                f"PFBRIDGE:{record['workspace_id']}",
                f"origin={origin}",
                "Offline study. Synthetic parameters are not manufacturer data.",
            ],
        )

    def import_project(self, file_path, folder_name, confirm):
        record = self._write(confirm, project_required=False)
        try:
            source = Path(file_path).expanduser().resolve(strict=True)
            if not source.is_file() or source.suffix.lower() != ".pfd":
                raise BridgeError("IMPORT_FORMAT_DENIED", "Select a PowerFactory PFD file")
            staged_directory = (
                Path(self.config.workspace).resolve() / "pfbridge-inputs" / uuid.uuid4().hex
            )
            staged_directory.mkdir(parents=True)
            staged = staged_directory / source.name

            def digest(path):
                value = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        value.update(chunk)
                return value.hexdigest()

            original_hash = digest(source)
            shutil.copy2(source, staged)
            if digest(staged) != original_hash or digest(source) != original_hash:
                raise BridgeError(
                    "SOURCE_CHANGED", "PFD source changed while creating its offline copy"
                )
        except OSError as exc:
            raise BridgeError("IMPORT_SOURCE_ERROR", str(exc)) from exc
        user = self.app.GetCurrentUser()
        folder = self._create(user, "IntFolder", folder_name)
        command = self._create(user, "ComPfdimport", "AI Import " + uuid.uuid4().hex[:12])
        code = None
        cleanup_ok = True
        try:
            for attr, value in {
                "g_file": str(staged),
                "g_target": folder,
                "activatePrj": 0,
            }.items():
                if not command.HasAttribute(attr):
                    raise BridgeError("IMPORT_API_MISMATCH", f"Native import lacks {attr}")
                command.SetAttribute(attr, value)
            self.app.WriteChangesToDb()
            code = command.Execute()
            projects = folder.GetContents("*.IntPrj", 1)
            if code != 0 or not projects:
                raise BridgeError(
                    "PFD_IMPORT_FAILED",
                    "Native PFD import did not return a project",
                    details={
                        "native_code": code,
                        "partial_folder": summary(folder),
                        "output_tail": self.app.GetOutputWindow().GetContent()[-20:],
                        "outcome_unknown": True,
                    },
                )
            for project in projects:
                self._mark(project, record, "pfd-import-sha256-" + original_hash)
            result = {
                "projects": [summary(p) for p in projects],
                "folder": summary(folder),
                "source_file": str(source),
                "source_sha256": original_hash,
                "source_preserved": digest(source) == original_hash,
                "staged_file": str(staged),
                "native_command": "ComPfdimport",
                "native_return_code": code,
                "activated": False,
            }
        finally:
            try:
                cleanup_ok = command.Delete() == 0
            except Exception:
                cleanup_ok = False
        result["temporary_command_removed"] = cleanup_ok
        return result

    def _create(self, parent, cls, name, attributes=None):
        if parent.GetContents(name + "." + cls, 0):
            raise BridgeError("OBJECT_EXISTS", "Choose a new object name")
        obj = parent.CreateObject(cls, name)
        if obj is None:
            raise BridgeError(
                "CREATE_FAILED", f"Native API could not create {cls} below {parent.GetClassName()}"
            )
        try:
            self._set(obj, attributes or {})
        except Exception:
            obj.Delete()
            raise
        return obj

    def _decode(self, value):
        if isinstance(value, dict):
            if set(value) == {"ref"} and isinstance(value["ref"], str):
                return self._resolve(value["ref"])
            raise BridgeError(
                "INVALID_ATTRIBUTE_VALUE", "Reference values must contain only a ref path"
            )
        if isinstance(value, list):
            if len(value) > 1000:
                raise BridgeError(
                    "INVALID_ATTRIBUTE_VALUE", "Attribute arrays are limited to 1000 entries"
                )
            return [self._decode(v) for v in value]
        if (
            value is None
            or type(value) in [str, int, bool]
            or type(value) is float
            and math.isfinite(value)
        ):
            return value
        raise BridgeError(
            "INVALID_ATTRIBUTE_VALUE", "Expected a finite scalar, array, or object reference"
        )

    def _set(self, obj, attributes):
        decoded, old = {}, {}
        for attr, value in attributes.items():
            if not isinstance(attr, str) or ":" in attr or not obj.HasAttribute(attr):
                raise BridgeError("ATTRIBUTE_WRITE_DENIED", f"Cannot write attribute {attr}")
            decoded[attr] = self._decode(value)
            old[attr] = obj.GetAttribute(attr)
        applied = []
        try:
            for attr, value in decoded.items():
                applied.append(attr)
                obj.SetAttribute(attr, value)
        except Exception as exc:
            failures = []
            for attr in reversed(applied):
                try:
                    obj.SetAttribute(attr, old[attr])
                except Exception:
                    failures.append(attr)
            raise BridgeError(
                "ATTRIBUTE_UPDATE_FAILED",
                str(exc),
                details={"restoration_failed": failures, "outcome_unknown": bool(failures)},
            ) from exc

    def create_demo(self, name, confirm):
        record = self._write(confirm, project_required=False)
        user = self.app.GetCurrentUser()
        project = self._create(user, "IntPrj", name)
        self._mark(project, record, "synthetic-two-bus")
        try:
            if project.Activate() != 0:
                raise BridgeError("ACTIVATION_FAILED", "Could not activate synthetic project")
            grid = self._create(self.app.GetProjectFolder("netdat", 1), "ElmNet", "Synthetic 20kV")
            case = self._create(self.app.GetProjectFolder("study", 1), "IntCase", "Base Case")
            if case.Activate() != 0 or grid.Activate() != 0:
                raise BridgeError(
                    "ACTIVATION_FAILED", "Could not activate the synthetic grid and study case"
                )
            source_bus = self._create(grid, "ElmTerm", "Source Bus", {"uknom": 20.0})
            load_bus = self._create(grid, "ElmTerm", "Load Bus", {"uknom": 20.0})
            source = self._create(grid, "ElmXnet", "Synthetic Grid")
            load = self._create(grid, "ElmLod", "Synthetic Load", {"plini": 1.0, "qlini": 0.2})
            typ = self._create(
                self.app.GetProjectFolder("equip", 1),
                "TypLne",
                "Synthetic Line Type",
                {
                    "uline": 20.0,
                    "sline": 0.4,
                    "rline": 0.2,
                    "xline": 0.1,
                    "rline0": 0.6,
                    "xline0": 0.3,
                },
            )
            line = self._create(
                grid,
                "ElmLne",
                "Synthetic Line",
                {"typ_id": {"ref": typ.GetFullName()}, "dline": 1.0},
            )
            for bus, elm, port in [
                (source_bus, source, "bus1"),
                (load_bus, load, "bus1"),
                (source_bus, line, "bus1"),
                (load_bus, line, "bus2"),
            ]:
                cubic = self._create(bus, "StaCubic", elm.GetAttribute("loc_name") + "_" + port)
                cubic.SetAttribute("obj_id", elm)
                elm.SetAttribute(port, cubic)
            command = self.app.GetFromStudyCase("ComLdf")
            command.SetAttribute("iopt_net", 0)
            return {
                "project": summary(project),
                "study_case": summary(case),
                "grid": summary(grid),
                "origin": "synthetic",
                "parameters": {
                    "nominal_voltage_kv": 20.0,
                    "load_input_mw": 1.0,
                    "load_input_mvar": 0.2,
                    "line_length_km": 1.0,
                    "line_r_ohm_per_km": 0.2,
                    "line_x_ohm_per_km": 0.1,
                },
                "persistent_changes_possible": True,
            }
        except Exception as exc:
            raise BridgeError(
                "DEMO_INCOMPLETE",
                str(exc),
                details={"partial_project": summary(project), "outcome_unknown": True},
            ) from exc

    def copy_project(self, source_project, name, confirm):
        record = self._write(confirm, project_required=False)
        user = self.app.GetCurrentUser()
        source = self._select(user.GetContents("*.IntPrj", 1), source_project)
        source_summary = summary(source)
        source_path = source_summary["path"]
        if user.GetContents(name + ".IntPrj", 1):
            raise BridgeError("OBJECT_EXISTS", "Project name already exists")
        active = self.app.GetActiveProject()
        self.app.WriteChangesToDb()
        if active:
            code = active.Deactivate()
            if code != 0:
                raise BridgeError(
                    "DEACTIVATION_FAILED", "Could not deactivate project before copying"
                )
        # Reacquire handles after changing the native project context.
        source = None
        active = None
        user = self.app.GetCurrentUser()
        source = self._select(user.GetContents("*.IntPrj", 1), source_path)
        copied = user.AddCopy(source, name)
        if copied is None:
            raise BridgeError(
                "COPY_FAILED",
                "Native project copy failed",
                details={"output_tail": self.app.GetOutputWindow().GetContent()[-20:]},
            )
        self._mark(copied, record, "copy-of-" + source_path)
        if copied.Activate() != 0:
            raise BridgeError(
                "ACTIVATION_FAILED",
                "Copied project exists but could not be activated",
                details={"project": summary(copied)},
            )
        return {"project": summary(copied), "source": source_summary}

    def create_object(self, parent_path, class_name, name, confirm, attributes=None):
        self._write(confirm)
        if class_name not in MODEL_CLASSES:
            raise BridgeError(
                "CLASS_WRITE_DENIED", "Only documented offline model classes are exposed"
            )
        parent = self._resolve(parent_path)
        if not parent.GetFullName().startswith(self._project().GetFullName() + "\\"):
            raise BridgeError("OBJECT_SCOPE_DENIED", "Create objects below the active project")
        created = self._create(parent, class_name, name, attributes)
        return {
            "object": summary(created),
            "readback": {a: self._attribute(created, a) for a in attributes or {}},
        }

    def set_attributes(self, object_path, attributes, confirm):
        self._write(confirm)
        obj = self._resolve(object_path)
        if obj.GetClassName() not in MODEL_CLASSES or not obj.GetFullName().startswith(
            self._project().GetFullName() + "\\"
        ):
            raise BridgeError(
                "OBJECT_SCOPE_DENIED",
                "Only model objects inside the active offline project may be edited",
            )
        self._set(obj, attributes)
        return {
            "object": summary(obj),
            "readback": {a: self._attribute(obj, a) for a in attributes},
        }

    def save_project(self, confirm):
        self._write(confirm)
        self.app.WriteChangesToDb()
        return {"project": summary(self._project()), "flushed": True, "reopen_verified": False}

    def native_report(self, run_id, confirm):
        self._own_project(confirm)
        self._require_run(run_id)
        # This creates only result/report objects and preserves current network results.
        record = validate(self.config.workspace)[1]
        if f"PFBRIDGE:{record['workspace_id']}" not in self._project().GetAttribute("desc"):
            raise BridgeError(
                "PROJECT_SCOPE_DENIED", "Native export requires a marked offline project"
            )
        snapshot = self.read_results(run_id)
        from ..reports import native_snapshot

        return native_snapshot(self.app, self._study(), snapshot, Path(self.config.artifact_root))

    def bess_case(self, name, active_power_mw, confirm, reactive_power_mvar=0.0):
        self._write(confirm)
        project = self._project()
        buses = project.GetContents("Load Bus.ElmTerm", 1)
        if len(buses) != 1:
            raise BridgeError(
                "DEMO_BUS_NOT_FOUND",
                "The static BESS helper requires the synthetic demo's Load Bus",
            )
        bus = buses[0]
        gen = self._create(
            bus.GetParent(),
            "ElmGenstat",
            name,
            {
                "pgini": active_power_mw,
                "qgini": reactive_power_mvar,
                "sgn": max(1.0, abs(active_power_mw) * 1.2, abs(reactive_power_mvar) * 1.2),
            },
        )
        cubic = self._create(bus, "StaCubic", name + "_bus1")
        cubic.SetAttribute("obj_id", gen)
        gen.SetAttribute("bus1", cubic)
        return {
            "object": summary(gen),
            "model": "static-injection-only",
            "active_power_input": self._attribute(gen, "pgini"),
            "reactive_power_input": self._attribute(gen, "qgini"),
            "exclusions": ["SOC integration", "dynamic controls", "manufacturer validation"],
        }
