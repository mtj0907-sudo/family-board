from pathlib import Path


def test_setup_script_is_utf8_with_bom_for_windows_powershell_5():
    """I-7: BOM이 없으면 한국어 Windows PowerShell 5.1 이 한글을 깨뜨린다."""
    raw = (Path(__file__).resolve().parent.parent / "scripts" / "setup-windows.ps1").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
