"""Optional lossless object deduplication of a complete manufacturer PDF.

The original native bytes are retained alongside the compact deliverable.
No rasterization, drawing substitution or font replacement is performed.
"""
import hashlib
from pathlib import Path
from .errors import BridgeError

def compact_native(result,folder):
    from pypdf import PdfReader,PdfWriter
    source=Path(result['file']);raw_hash=hashlib.sha256(source.read_bytes()).hexdigest()
    if raw_hash!=result['sha256']:raise BridgeError('STALE_SOURCE','Native PDF changed before object deduplication.')
    target=folder/'project-compact.pdf'
    if target.exists():raise BridgeError('EXISTS','Compact PDF target already exists.')
    original=PdfReader(source,strict=True);pages=len(original.pages)
    writer=PdfWriter(clone_from=str(source));writer.compress_identical_objects(remove_identicals=True,remove_orphans=True)
    for page in writer.pages:page.compress_content_streams()
    writer.write(target)
    if len(PdfReader(target,strict=True).pages)!=pages:raise BridgeError('PDF_PAGE_MISMATCH','PDF deduplication changed page count.')
    if hashlib.sha256(source.read_bytes()).hexdigest()!=raw_hash:raise BridgeError('STALE_SOURCE','Original native PDF changed during object deduplication.')
    result.update(native_original_file=str(source),native_original_sha256=raw_hash,native_original_bytes=source.stat().st_size,
        file=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest(),bytes=target.stat().st_size,
        tier='native-FILESAVEAS-PDF-with-lossless-object-dedup',postprocessing={'operation':'pypdf identical-object deduplication and lossless content-stream compression','rasterized':False,'font_replaced':False,'page_count_verified':True,'original_native_bytes_preserved':True})
    return result
