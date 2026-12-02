"""Patch RustDeskTempTopMostWindow WindowInjection to load a runtime custom BMP if present.
If C:\ProgramData\RustDesk\privacy_mode_1.bmp exists, it is painted stretched to the monitor;
otherwise it falls through to the compiled-in default pure-black image.
"""
import re
import sys
from pathlib import Path

HELPER_CODE = r"""
// --- Custom runtime privacy mode 1 image loader ---
static bool TryPaintCustomPrivacyImage(HWND hWnd) {
    wchar_t path[MAX_PATH] = {0};
    DWORD n = GetEnvironmentVariableW(L"PROGRAMDATA", path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH - 40) {
        wcscpy_s(path, MAX_PATH, L"C:\\ProgramData");
    }
    wcscat_s(path, MAX_PATH, L"\\RustDesk\\privacy_mode_1.bmp");
    if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES) {
        return false;
    }
    HBITMAP hBmp = (HBITMAP)LoadImageW(NULL, path, IMAGE_BITMAP, 0, 0, LR_LOADFROMFILE);
    if (!hBmp) {
        return false;
    }
    PAINTSTRUCT ps;
    HDC hdc = BeginPaint(hWnd, &ps);
    HDC hMemDC = CreateCompatibleDC(hdc);
    HGDIOBJ oldObj = SelectObject(hMemDC, hBmp);
    BITMAP bm;
    GetObjectW(hBmp, sizeof(bm), &bm);
    RECT rc;
    GetClientRect(hWnd, &rc);
    SetStretchBltMode(hdc, HALFTONE);
    StretchBlt(
        hdc, 0, 0, rc.right - rc.left, rc.bottom - rc.top,
        hMemDC, 0, 0, bm.bmWidth, bm.bmHeight, SRCCOPY
    );
    SelectObject(hMemDC, oldObj);
    DeleteDC(hMemDC);
    DeleteObject(hBmp);
    EndPaint(hWnd, &ps);
    return true;
}
// --- End custom runtime privacy mode 1 image loader ---
"""

def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("RustDeskTempTopMostWindow/WindowInjection")
    patched = False
    for cpp in sorted(root.rglob("*.cpp")):
        text = cpp.read_text(encoding="utf-8", errors="ignore")
        if "WM_PAINT" not in text or "BeginPaint" not in text:
            continue
        if "TryPaintCustomPrivacyImage" in text:
            print(f"Already patched: {cpp}")
            return 0
        # Find HWND parameter name from WndProc signature
        m_wnd = re.search(r"LRESULT\s+CALLBACK\s+\w+\s*\(\s*HWND\s+(\w+)", text)
        hwnd_var = m_wnd.group(1) if m_wnd else "hWnd"
        # Inject helper right before the WndProc function (or at top after includes)
        if m_wnd:
            insert_pos = m_wnd.start()
            text = text[:insert_pos] + HELPER_CODE + "\n" + text[insert_pos:]
        else:
            text = HELPER_CODE + "\n" + text
        # Inject check right after `case WM_PAINT:`
        m_paint = re.search(r"(case\s+WM_PAINT\s*:)", text)
        if not m_paint:
            continue
        inject = f"\n        if (TryPaintCustomPrivacyImage({hwnd_var})) return 0;\n"
        text = text[:m_paint.end()] + inject + text[m_paint.end():]
        cpp.write_text(text, encoding="utf-8")
        print(f"Patched runtime custom BMP loader into: {cpp} (hwnd={hwnd_var})")
        patched = True
        break
    if not patched:
        print("Warning: WM_PAINT handler not found; keeping compiled-in pure-black default.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
