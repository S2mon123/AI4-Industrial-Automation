# Original V17 native report module

`EngiAxisV17Reports.lpr` implements the documented legacy PCSCHEMATIC plugin
interface in original source. It is not vendor code or a modified vendor binary.
It exports `LoadPCschematicPlugin` and `LoadPCschematicPlugin2`, accepts the
vendor-provided application interface, obtains native IDispatch through QI, and
calls the locally declared `IPCsLists2.UpdateLists` for report functions
3/4/6/7/8/9 only. It has no UI, arbitrary commands, scripts or network access.

The shared Python core validates the exact source/build SHA256, x86 machine type,
private V17 process, document path and offline write job. It stages a versioned
copy of this original module only in the task-owned vendor installation and
invokes the documented `ExecuteModule` method with `UIInteractive=FALSE`.
A random nonce, process ID, owned request marker and exact active document are
checked again in the DLL. Python requires the returned handshake, then saves,
closes and reopens the native project and validates filled report fields.
Module success by itself never establishes report-page correctness.

There is no MIF/menu installation, COM registration, system PATH change or change
to original vendor binaries. A correct direct COM call may be used when the
installed V17 interface supports it; this original module provides a supported
in-process route otherwise. Native module loading always occurs only inside the
owned x86 V17 process. A timeout is UNKNOWN and must be reconciled, not replayed.

## Source build

Free Pascal 3.2.2 i386-win32 was used with a locally extracted compiler; its
installer was never executed. No global compiler/runtime was installed. Compiler,
original source and binary SHA256 are in `module.json`. Rebuild into a new path:

```powershell
python scripts/build_native_report_module.py --compiler <absolute-ppc386.exe> --units-root <absolute-units/i386-win32> --output <new-build-directory>
```

The build script does not replace the packaged binary or register anything.
The published source and module hash must be reviewed together if rebuilt.
An independent second build produced the identical binary in local acceptance.

Original module source is under this repository's MIT license. Statically linked
Free Pascal runtime material is covered by the supplied
`FPC-RTL-LICENSE.txt` and `FPC-RTL-EXCEPTION.txt`, permitting linked object/library
distribution without runtime source. The compiler and extractor are development
tools and are excluded from the candidate package.

Factory manuals/type libraries were used only as interface references and are
not redistributed. The exact installed V17 type library and native readback govern
support; newer online examples do not establish runtime compatibility.
