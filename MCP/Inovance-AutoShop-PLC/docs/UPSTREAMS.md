> 0.12.1当前状态：原生后台执行BLOCKED，等待独立安全与厂商准入评估。以下0.12.0及更早原厂记录为历史证据，不是本候选可执行能力。见MAINTAINER_REVIEW_0.12.1.zh-CN.md。

# Upstream review and commercial provenance

Reviewed 2026-12-24. Repository names and README claims do not establish local support.

| Source | Fixed revision / licence | What is used |
|---|---|---|
| [jkdodin2003/inovance-autoshop-mcp](https://github.com/jkdodin2003/inovance-autoshop-mcp) | 3a2fea780faef81c3065e3dcce3e8c7397d7f9cb, MIT | Existing bundled C# worker source and its local audited binary. Latest upstream equals the already pinned snapshot. New bounded Python entry points reuse its local model catalogue, native create/write/inspect actions and architecture dispatch. |
| [JonathanChan-geek/autoshop-mcp](https://github.com/JonathanChan-geek/autoshop-mcp) | 3b511a9be8b7b814223d96f1a84feb73181977a4, MIT | Verification approach only: first initialization separated from frozen-source builds, per-block intermediate coverage, two stable output rounds, independent reopening. No implementation or vendor files copied. |
| [xianruiyang/AutoShopAgentInterface](https://github.com/xianruiyang/AutoShopAgentInterface) | ab2eee6932fdd3a60822f0cd686d00f421339805, MIT | Existing optional external file CLI. Not bundled and not needed for the new CPU/ST synthetic workflows. |
| [13318438496-create/autoshop-mcp-server](https://github.com/13318438496-create/autoshop-mcp-server) | Read-only review | No implementation copied; no locally verified additional native API used. |

Bundled upstream worker retains the original MIT licence in native/autoshop-headless/LICENSE. Our modifications expose intercepted-dialog diagnostics; wrappers enforce local file fingerprints, child-process isolation, exclusive locking and bounded synthetic inputs. The worker uses undocumented vendor C++ interfaces, including in-worker import table hooks for install-path lookup and audited message-box interception. This is not an official API/SDK, and the fingerprint is not a vendor support promise. No external process injection or GUI automation is added. Vendor licence conditions remain separate from MIT code licensing.

No AutoShop or InoTouchPad DLLs, manuals, installers, licence files, customer projects or research-repository engineering samples are included. Vendor hashes and schema names are compatibility metadata only. Python wheel dependencies are installed separately and listed in dependency-notices.json. EngiAxis-Connector implementation remains in its own repository and retains its own licence; this module does not relicense it.
