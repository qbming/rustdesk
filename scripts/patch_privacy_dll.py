"""Patch RustDeskTempTopMostWindow WindowInjection so WM_PAINT:
1) Loads C:\ProgramData\RustDesk\privacy_mode_1.bmp if it exists (stretched with HALFTONE),
2) Otherwise paints a solid pure-black screen (never falls back to the old RustDesk image).
"""
import re
import sys
from pathlib import Path

HELPER_CODE = r"""
// --- Custom runtime privacy mode 1 image + pure-black default ---
static bool PaintCustomOrBlackPrivacyScreen(HWND hWnd) {
    PAINTSTRUCT ps;
    HDC hdc = BeginPaint(hWnd, &ps);
    RECT rc;
    GetClientRect(hWnd, &rc);

    wchar_t path[MAX_PATH] = {0};
    DWORD n = GetEnvironmentVariableW(L"PROGRAMDATA", path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH - 40) {
        wcscpy_s(path, MAX_PATH, L"C:\\ProgramData");
    }
    wcscat_s(path, MAX_PATH, L"\\RustDesk\\privacy_mode_1.bmp");

    bool paintedImage = false;
    if (GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES) {
        HBITMAP hBmp = (HBITMAP)LoadImageW(NULL, path, IMAGE_BITMAP, 0, 0, LR_LOADFROMFILE);
        if (hBmp) {
            HDC hMemDC = CreateCompatibleDC(hdc);
            HGDIOBJ oldObj = SelectObject(hMemDC, hBmp);
            BITMAP bm;
            if (GetObjectW(hBmp, sizeof(bm), &bm) > 0 && bm.bmWidth > 0 && bm.bmHeight > 0) {
                SetStretchBltMode(hdc, HALFTONE);
                StretchBlt(
                    hdc, 0, 0, rc.right - rc.left, rc.bottom - rc.top,
                    hMemDC, 0, 0, bm.bmWidth, bm.bmHeight, SRCCOPY
                );
                paintedImage = true;
            }
            SelectObject(hMemDC, oldObj);
            DeleteDC(hMemDC);
            DeleteObject(hBmp);
        }
    }

    if (!paintedImage) {
        FillRect(hdc, &rc, (HBRUSH)GetStockObject(BLACK_BRUSH));
    }

    EndPaint(hWnd, &ps);
    return true;
}
// --- End custom runtime privacy mode 1 image + pure-black default ---
"""

def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("RustDeskTempTopMostWindow/WindowInjection")
    cpp_files = sorted(root.rglob("*.cpp"))
    print("Scanning WindowInjection .cpp files:", [str(p) for p in cpp_files])
    patched = False
    for cpp in cpp_files:
        text = cpp.read_text(encoding="utf-8", errors="ignore")
        if "WM_PAINT" not in text:
            continue
        if "PaintCustomOrBlackPrivacyScreen" in text:
            print(f"Already patched: {cpp}")
            return 0
        m_wnd = re.search(r"LRESULT\s+CALLBACK\s+\w+\s*\(\s*HWND\s+(\w+)", text)
        hwnd_var = m_wnd.group(1) if m_wnd else "hWnd"
        if m_wnd:
            insert_pos = m_wnd.start()
            text = text[:insert_pos] + HELPER_CODE + "\n" + text[insert_pos:]
        else:
            # Insert after last #include
            includes = list(re.finditer(r"^\s*#include[^\n]*\n", text, re.MULTILINE))
            pos = includes[-1].end() if includes else 0
            text = text[:pos] + HELPER_CODE + "\n" + text[pos:]
        m_paint = re.search(r"(case\s+WM_PAINT\s*:)", text)
        if not m_paint:
            continue
        inject = f"\n        if (PaintCustomOrBlackPrivacyScreen({hwnd_var})) return 0;\n"
        text = text[:m_paint.end()] + inject + text[m_paint.end():]
        cpp.write_text(text, encoding="utf-8")
        print(f"SUCCESS: Patched WM_PAINT in {cpp} (hwnd={hwnd_var})")
        patched = True
        break
    if not patched:
        print("WARNING: No WM_PAINT handler found in WindowInjection/*.cpp!")
    return 0

if __name__ == "__main__":
    sys.exit(main())
