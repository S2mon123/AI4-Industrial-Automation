# Headless H5U compiler worker (MIT)

Source: https://github.com/jkdodin2003/inovance-autoshop-mcp at commit
3a2fea780faef81c3065e3dcce3e8c7397d7f9cb (main, retrieved 2026-12-19).
License: `LICENSE` (MIT, Copyright (c) 2026 Inovance AutoShop MCP Contributors)

This snapshot is an optional backend for the bounded H5U native compile tool. It is not an
official Inovance SDK and uses undocumented interfaces in the locally licensed AutoShop
installation. No vendor binaries are included here. Build the framework-dependent worker
with .NET 8 SDK:

~~~powershell
dotnet build .\InovanceAutoshop.Worker.csproj -c Release --nologo
~~~

The Python adapter uses `doctor`, `list_models`, `create_project`, `write_ladder_il`,
`upsert_st_pou`, `inspect_project` and `compile_project` on bounded synthetic copies.
It does not expose a generic worker dispatch, online, or download action. The local change adds `interceptedDialogs` to the compile response so
suppressed message-box text can be audited.

The worker is expected to be used by `src/native_compile.py` on a fresh copy of a plugin
generated humidity build after the vendor DLL profile has been verified. Required runtime:
.NET 8 x86 (`Microsoft.NETCore.App 8.x`), plus a licensed local AutoShop installation.
