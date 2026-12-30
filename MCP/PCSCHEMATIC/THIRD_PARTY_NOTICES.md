# Provenance and distribution boundaries

The PCSCHEMATIC 0.1.0 prototype in legacy/0.1.0 retains its original MIT LICENSE and source bytes. Its source provenance and SHA-256 manifest are in legacy/PROVENANCE.json. Original reference PR: https://github.com/S2mon123/AI4-Industrial-Automation/pull/2 . The upgraded implementation follows the structural integration pattern documented in the local EngiAxis-Connector reference without modifying that repository.

Official PCSCHEMATIC reference entry: https://www.pcschematic.com/en/downloads/pc-automation/ . API documentation 1.18: https://cdn.pcschematic.com/software/Automation/Tools/Ole/PCAutomationApiReferenceV1.18.zip . Manuals: https://www.pcschematic.com/en/materials-and-guides/pc-automation/ . Project Generator reference: https://cdn.pcschematic.com/Download/ELautomation/Manuals/UK/UK_ProjectGenerator.pdf . Newer online reference documentation does not prove V17 method support; local typelib and runtime evidence govern acceptance.

Local proprietary reference: the existing V17 installation, its type library, manuals, example projects, symbols, database and Pascal scripts. No license mechanism, vendor binary or shared COM registration is modified. Proprietary installation copies and downloaded reference material are excluded from the redistributable plugin archive. Locally generated native projects are acceptance artifacts, not a redistributed vendor runtime.

Dependency wheels are not stored in this source tree. A separately prepared offline cache must retain original wheel metadata and licenses. requirements.lock records exact distributions and wheel SHA-256 values. pywin32 is used without running any global post-install registration. No third-party library is assumed to be part of the vendor's V17 API.

The original EngiAxis V17 report module source is MIT-licensed with this project.
Its statically linked Free Pascal 3.2.2 runtime is covered by the Library GNU GPL
with the Free Pascal linking exception; copies are in native-module/FPC-RTL-LICENSE.txt
and native-module/FPC-RTL-EXCEPTION.txt. The exception permits linked objects and
libraries to be distributed without runtime source. Compiler/extractor installers,
toolchains, original vendor modules and generated vendor interop units are not
included. The original binary has a source-bound SHA256 build manifest and a
repeatable build script; it is not a patched PCSCHEMATIC file.
