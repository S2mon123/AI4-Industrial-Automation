import argparse
import atexit
import json
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import Settings
from mcp.types import ToolAnnotations,CallToolResult,TextContent
from pcsbridge.service import Service

def create_server(config=None):
    Settings.model_rebuild()  # Resolve the SDK's lifespan forward reference before settings are read.
    service=Service(config);app=FastMCP('PCSCHEMATIC Automation',log_level='WARNING')
    atexit.register(service.close)
    def register(name,operation,description,write=False):
        # Generated named wrappers share one typed parameter contract: arguments object.
        def run(arguments:dict|None=None)->CallToolResult:
            response=service.call(operation,**(arguments or {}))
            return CallToolResult(content=[TextContent(type='text',text=json.dumps(response,ensure_ascii=False))],
                                  structuredContent=response,isError=not response['ok'])
        app.tool(name=name,description=description,annotations=ToolAnnotations(readOnlyHint=not write,destructiveHint=False,openWorldHint=False))(run)
    specs=[('health','health','Inspect transport, workspace and installation evidence; does not start CAD.'),
           ('discover','discover','Bounded file/registry discovery. Version evidence is not native acceptance.'),
           ('project','project','Index Unicode text PRO with coverage and unknown records.'),
           ('page','page','Read approximate graphics or placements using source SHA-256 and one-based page.'),
           ('records','records','Read raw record tag with source line numbers and digest.'),
           ('library_files','library_files','List installed symbol files; discovery tier only.'),
           ('connect','connect','Start and verify private native COM session; never auto-register or attach to a user process.'),
           ('disconnect','disconnect','Disconnect and clean only owned processes.'),
           ('native_inspect','native_inspect','Read a disposable copy through native COM. filename, detail optional.'),
           ('native_library','native_library','Read a workspace SYM through native COM.'),
           ('native_lists','native_lists','Generate component, terminal and cable lists through native COM on a disposable copy.'),
           ('validate_plan','validate_plan','Validate a declarative drawing plan and symbol file evidence offline.'),
           ('job','job','Reconcile a write job by job_id before retrying.')]
    for name,op,desc in specs:register('pcschematic_'+name,op,desc)
    register('pcschematic_build','build','Build a native PRO in outputs/<job_id>; requires reviewed plan SHA-256, isolated workspace and allow_write.',True)
    register('pcschematic_edit','edit','Edit a source-digest-bound PRO copy using reviewed edit plan; connected moves are refused without rewiring.',True)
    register('pcschematic_export_lists','export_lists','Export vendor-generated part/component/terminal/cable data to JSON and CSV; quantities remain unknown.',True)
    register('pcschematic_export_pdf','export_pdf','Attempt documented V17 FILESAVEAS native batch export; inspect receipt and never infer PDF success from transport.',True)
    register('pcschematic_clone','clone','Create and reopen an editable native PRO from an authorized source template, using source SHA-256 and immutable job_id.',True)
    register('pcschematic_database_schema','database_schema','Inspect the actual configured vendor component database through a read-only private snapshot.')
    register('pcschematic_components_search','components_search','Query real component records using parameterized exact/contains filters; retains article, type, symbol and pin evidence.')
    register('pcschematic_component_details','component_details','Resolve one exact article record and one unique library symbol with pin data and source hashes.')
    register('pcschematic_native_database','native_database','Read active V17 component database identity through the vendor COM interface.')
    register('pcschematic_stage_component','stage_component','Stage a real database component symbol and drawing plan inside a new output job; no invented type/article/pin values.',True)
    register('pcschematic_native_capture','native_capture','Capture full project pages, symbols, pins, lines, joins and native lists from one opened disposable copy, with source identity and SHA256 artifact.')
    register('pcschematic_native_verify','native_verify','Fresh native capture plus independent intent-to-native pin-pair comparison. Geometry/counts never establish a missing connection.')
    register('pcschematic_verify_snapshot','verify_snapshot','Offline comparison of hash-bound electrical intent and an existing snapshot; native_read_this_call is always false.')
    register('pcschematic_feature_probe','feature_probe','Fixed V17 native text/device grouping/database API probes in one new isolated job. Research candidate only.',True)
    register('pcschematic_signal_probe','signal_probe','Fixed three-page native signal positive/negative test with saved/reopened vendor terminal relations. Research candidate only.',True)
    register('pcschematic_routing_probe','routing_probe','Fixed native terminal crossing and rotation test, with fresh relationship evidence after reopen.',True)
    register('pcschematic_fanout_probe','fanout_probe','Fixed native signal fanout test, one source, two targets and one isolated negative control.',True)
    register('pcschematic_native_connection_probe','native_connection_probe','Fixed native direct-contact relationship and connection-list positive/negative probes in an isolated job.',True)
    register('pcschematic_validate_reference','validate_reference','Validate a hash-bound user-provided native reference audit, graphics, and unchanged selected stock symbol sources.')
    register('pcschematic_build_reference','build_reference','Rebuild bounded reference pages using native V17 stock symbols, source-bound pin labels, native wires/texts and independent readback; blocked relationship queries remain PARTIAL.',True)
    register('pcschematic_format_reference_texts','format_reference_texts','Position exact native page texts on a digest-bound reference copy; preserve stored geometry, pin records, text style and observed native relationships.',True)
    register('pcschematic_native_net_review','native_net_review','Verify declared electrical pin pairs and cross-net negatives through a preserved disposable V17 measurement copy. Native relation steps and reciprocal signal references are explicit; never deliver measurement objects.',True)
    register('pcschematic_native_measurement_matrix','native_measurement_matrix','Fixed V17 native positive/negative controls for wires, cross-page signals, fanout, unjoined crossings and junctions; geometry-preserving measurement copies only.',True)
    register('pcschematic_native_template_probe','native_template_probe','Load V17-shipped normal, parts and PLC page templates, save and reopen in a fixed isolated test. Loading a report template does not prove report regeneration.',True)
    register('pcschematic_database_capabilities','database_capabilities','Inspect actual selected V17 database configuration. Distinguish local MDB from unverified remote/network/cloud access; no credentials returned.')
    register('pcschematic_native_assets','native_assets','Discover hash-bound symbols, PLC files, headers and STD templates shipped with the selected V17 installation; file discovery is not native load acceptance.')
    register('pcschematic_stage_native_asset','stage_native_asset','Stage an exact selected V17 symbol/header/template in a new isolated output job; vendor resource bytes are not redistributed.',True)
    register('pcschematic_stage_device','stage_device','Stage explicitly selected real catalog representations of one device with shared stable identity, alternatives and coverage checks. Native authoring remains a separate build call.',True)
    register('pcschematic_edit_page_texts','edit_page_texts','Move exact native page text on a source-digest-bound copy. Requires page, value and original position; preserves source, stored/native geometry, styles and unselected texts. Complete electrical acceptance remains separate.',True)
    register('pcschematic_create_mechanical_layout','create_mechanical_layout','Create or append a native editable V17 layout page with exact MECTYPE envelopes, protected existing-device binding, optional row placement and factory headers. Teaching aids are excluded from hardware lists. Save/reopen/readback; installation clearances remain separate.',True)
    register('pcschematic_create_pneumatic_diagram','create_pneumatic_diagram','Create or append source-bound V17 IECPNEU port paths, including the verified generic monostable5/2 native composition. Preserve source pages and verify positive/isolation relations after reopen. Logical coil references do not simulate fluid or create cross-domain wires.',True)
    register('pcschematic_export_design_inventory','export_design_inventory','Regenerate fresh native lists and derive grouped design-device/article counts and native PLC-address rows. Purchase quantities stay blank; does not update native formula report pages.',True)
    register('pcschematic_regenerate_reports','regenerate_reports','Run native V17 UpdateLists via supported direct COM or our source/hash-bound fixed in-process module. Ensure missing factory report headers, reuse existing pages, save/reopen and require filled values/optional native design quantities. No registration or arbitrary module/script execution.',True)
    return app,service

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config');ns=p.parse_args()
    app,service=create_server(ns.config)
    try:app.run(transport='stdio')
    finally:service.close()
